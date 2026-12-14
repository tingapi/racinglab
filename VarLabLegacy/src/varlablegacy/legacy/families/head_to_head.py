"""Head-to-head family (V018): each runner's / trainer's record against the competitors it meets today (stage 8).

Legacy ``PyVarCalculator/PyVarCalculatorService.py:_GetHeadToHeadData`` (364-371), ``_GetHeadToHeadColumnsRequested``
(373-377) and ``PyVarCalculatorStatic.py:GetHeadToHeadData`` (942-971), ``CalcHeadToHeadVariables`` (973-984),
``_CalcFirstOrderHeadToHeadVariables`` (986-1005), ``_CalcFirstOrderHeadToHeadVariableDerivatives`` (1007-1045).

1. All-time frame (V035 kernel): prior all-time state outside the period + this period's rows, no results joined.
2. Pair rows per element (``kernels.head_to_head.head_to_head_pairs``): the past and present meetings of the pairs
   that meet this period, with ``<m>_comp`` and ``<m>_diff``.
3. One call per ``config/head_to_head_calls.csv`` row (Jockey for Harness only): the C02 engine, calc type
   ``HeadToHead``, secondaries = the element, **empty prior** (all history is in the pair rows), perm label ``hrr`` /
   ``htt`` / ``hjj`` grouped by (date, element, element_comp). Aggregated metrics: the ``HEADTOHEAD`` rows of
   ``MetricList.csv`` with competitor suffixes.
4. Roll-up of every result frame to (date, race, element) over the pair rows (sums / counts ``min_count=1``, max, min,
   mean = sum / count), gathered to the batch rows on those keys.

Only the metrics the plan's closure needs are paired and aggregated (D1 decision 3). Spec card S1 (approved): a
trainer pair counts once per runner pair. Units: as the source metrics; ``_cou_`` columns are decayed counts.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import resources

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.config_files import load_metric_list
from varlablegacy.legacy.context import RunContext, all_time_columns, metric_jurisdiction
from varlablegacy.legacy.families.historic import HistoricCall, HistoricFamily, gather_to_rows, load_historic_calls, metric_source
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.kernels import head_to_head as hk
from varlablegacy.legacy.kernels.all_time import extend_all_time_data
from varlablegacy.legacy.kernels.date_limits import date_id
from varlablegacy.legacy.runconfig import Config

_SUFFIXES = (k.COMPETITOR_KEY_SUFFIX, hk.DIFF_SUFFIX)


def load_head_to_head_calls() -> tuple[HistoricCall, ...]:
    """``config/head_to_head_calls.csv``: same columns as ``historic_calls.csv`` (one row per legacy call site)."""
    return load_historic_calls(str(resources.files("varlablegacy.legacy.config").joinpath("head_to_head_calls.csv")))


def base_metric(pair_column: str) -> str:
    """All-time metric behind a pair column ``<m>_{comp,diff}``."""
    for s in _SUFFIXES:
        if pair_column.endswith(s):
            return pair_column[: -len(s)]
    raise ValueError(f"not a head-to-head pair column: {pair_column}")


def pair_metrics(ctx: RunContext) -> tuple[str, ...]:
    """The all-time metrics legacy pairs (``AllTimeMetrics`` without index columns), in config order."""
    return tuple(c for c in all_time_columns(ctx.country, ctx.sport) if c not in k.ELEMENT_KEYS)


@dataclass(frozen=True)
class _RowPlan:
    """Everything a row's kernel call needs (attribute names as ``historic._RowPlan``, used by ``selected_metrics``)."""

    row: HistoricCall
    input_columns: tuple[str, ...]      # pair-frame columns
    metrics: eng.Metrics
    perms: tuple[tuple[str, tuple[str, ...]], ...]


class HeadToHeadFamily:
    name = "head_to_head"
    stage = Stage.HEAD_TO_HEAD
    ledger_rows = "V018"

    def __init__(self, calls: Sequence[HistoricCall] | None = None, metric_list: pd.DataFrame | None = None) -> None:
        self.calls = tuple(load_head_to_head_calls() if calls is None else calls)
        self._metric_list = metric_list

    @property
    def metric_list(self) -> pd.DataFrame:
        if self._metric_list is None:
            self._metric_list = load_metric_list()
        return self._metric_list

    # --- symbolic ------------------------------------------------------------------------------------------------
    def row_plan(self, row: HistoricCall, schema: Schema, ctx: RunContext) -> _RowPlan | None:
        pk = eng.element_key(row.primary)
        if any(c not in schema for c in (pk, k.MEETING_DATE_ID, k.RACE_ID)) or (
                row.sports and ctx.sport.name not in row.sports):
            return None
        mets = list(pair_metrics(ctx))
        comp = pk + k.COMPETITOR_KEY_SUFFIX
        cols = [k.MEETING_DATE_ID, k.RACE_ID, pk, *mets, comp] + [m + k.COMPETITOR_KEY_SUFFIX for m in mets] + \
            [m + hk.DIFF_SUFFIX for m in mets]
        tuples = eng.metric_tuples(self.metric_list, cols, row.derivative_level, row.primary, row.calc_type,
                                   metric_jurisdiction(ctx.country, ctx.sport))
        metrics = eng.aggregate_metric_names(cols, tuples, row.primary, row.secondaries, row.half_lives, row.calc_type)
        valid = [x for x in row.secondaries if eng.element_key(x) in cols]
        perms = sorted(eng.all_permutations(row.primary, valid, row.max_depth, row.calc_type), key=len, reverse=True)
        out = []
        for perm in perms:
            grouped = [eng.DATE_ID_COLUMN] + eng.element_keys(list(dict.fromkeys(perm))) + [comp]
            if all(g in cols for g in grouped):
                out.append((eng.variable_label(perm, True), tuple(grouped)))
        return _RowPlan(row, tuple(cols), metrics, tuple(out))

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        for row in self.calls:
            rp = self.row_plan(row, schema, ctx)
            if rp is None:
                continue
            pk = eng.element_key(row.primary)
            keys = (k.MEETING_DATE_ID, k.RACE_ID, pk)
            s, c, mx, mn = rp.metrics
            for label, _grouped in rp.perms:
                outs = [(m, "sum") for m in s] + [(m, "count") for m in c] + [(m, "max") for m in mx] + \
                    [(m, "min") for m in mn] + [(eng.mean_metric(m), "mean") for m in s if eng.count_of_sum(m) in c]
                for metric, kind in outs:
                    src = base_metric(metric_source(metric))
                    inputs = keys + ((src,) if src in schema and src not in keys else ())
                    yield Node(name=f"{label}_{metric}", family=self.name, stage=self.stage, inputs=inputs,
                               call_key=row.row_id,
                               params={"row": rp, "label": label, "metric": metric, "kind": kind,
                                       "dtype": np.dtype(np.float32), "state_frames": (k.STATE_ALLTIME,)})

    # --- run -------------------------------------------------------------------------------------------------------
    def pairs(self, pk: str, wanted: set[str], env) -> pd.DataFrame:
        """The element's head-to-head pair rows for the wanted metrics (legacy column and row order)."""
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable("V018 (head-to-head) needs the prior all-time state")
        at_cols = all_time_columns(env.ctx.country, env.ctx.sport)
        needed = {k.MEETING_DATE_ID, k.RACE_ID, pk} | wanted
        prior = env.state.all_time
        prior = prior.loc[:, [c for c in prior.columns if c in needed]]
        this_period = env.batch.to_frame([c for c in env.batch.columns if c in needed])
        at = extend_all_time_data(prior, this_period, [], env.period.start, env.period.end,
                                  [c for c in at_cols if c in needed], k.MEETING_DATE_ID)
        if pk not in at.columns or k.RACE_ID not in at.columns:
            return pd.DataFrame()
        mets = [c for c in at.columns if c in wanted and c not in k.ELEMENT_KEYS]
        return hk.head_to_head_pairs(at, this_period, k.MEETING_DATE_ID, k.RACE_ID, pk, mets)

    def run(self, call: KernelCall, env) -> ColumnBlock:
        rp: _RowPlan = next(nd.params["row"] for nd in call.nodes if "row" in nd.params)
        row = rp.row
        pk = eng.element_key(row.primary)
        comp = pk + k.COMPETITOR_KEY_SUFFIX
        wanted = {base_metric(metric_source(nd.params["metric"])) for nd in call.nodes}
        pairs = self.pairs(pk, wanted, env)
        out: dict[str, np.ndarray] = {nd.name: np.full(env.batch.n_rows, np.nan, dtype=np.float32)
                                      for nd in call.nodes}
        if pairs.empty:
            return ColumnBlock(out)
        present = {base_metric(c) for c in pairs.columns if c.endswith(_SUFFIXES) and c != comp}
        nodes = [nd for nd in call.nodes if base_metric(metric_source(nd.params["metric"])) in present]
        res = eng.add_prior_totals(
            derivative_level=row.derivative_level, primary=row.primary, secondaries=row.secondaries,
            max_depth=row.max_depth, prior=pd.DataFrame(), results=[], data=pairs, run_from=env.period.start,
            run_to=env.period.end, half_lives=row.half_lives, calc_type=row.calc_type, variables=[],
            metric_list=self.metric_list, jurisdiction=metric_jurisdiction(env.ctx.country, env.ctx.sport),
            selected=HistoricFamily.selected_metrics(nodes, rp))
        env.scratch.setdefault(self.name, {})[row.row_id] = res
        # roll-up over this period's pair rows: rows of other dates join no result group (legacy: NaN-only groups)
        d = pairs[k.MEETING_DATE_ID].to_numpy().astype(np.float64)
        in_period = (d >= date_id(env.period.start)) & (d <= date_id(env.period.end))
        keys = pairs.loc[in_period, [k.MEETING_DATE_ID, k.RACE_ID, pk, comp]].reset_index(drop=True)
        group = (k.MEETING_DATE_ID, k.RACE_ID, pk)
        cache: dict[int, tuple] = {}
        want = {nd.name for nd in nodes}
        for i, f in enumerate(res.result_list):
            if f.empty or not len(f.columns):
                continue
            cols = list(f.columns)

            def pick(metrics: Sequence[str], cols: list[str] = cols) -> list[str]:
                """Legacy: result columns ending with one of the result object's metric names, in column order."""
                return [x for x in cols if x.endswith(tuple(metrics))] if metrics else []
            rolled = hk.roll_up_to_race(keys, f, group, pick(res.sum_metrics[i]), pick(res.count_metrics[i]),
                                        pick(res.max_metrics[i]), pick(res.min_metrics[i]))
            for c in rolled.columns:
                if c in want:
                    out[c] = gather_to_rows(rolled, c, group, env.batch, cache)
        return ColumnBlock(out)
