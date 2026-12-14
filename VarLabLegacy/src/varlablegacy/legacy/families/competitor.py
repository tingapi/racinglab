"""Competitor family (V017): "match-up" aggregates over the competitors each runner / trainer met (stage 7).

Legacy ``PyVarCalculator/PyVarCalculatorService.py:_GetCompetitorData`` (354-362) and
``PyVarCalculatorStatic.py:GetCompetitorData`` (856-883), ``CalcCompetitorVariables`` (885-903),
``_CalcFirstOrderCompetitorVariables`` (905-924), ``_CalcFirstOrderCompetitorVariableDerivatives`` (926-940).

1. Pair rows: every ordered pair of runners in a race (inner self-merge on the race id, self pairs included), each
   pair carrying the competitor's value of every competitor metric (``_comp``) and that value where the competitor
   finished ahead of me (``_beat``) / behind me (``_lost``). The pair metrics are the batch columns matching the
   Runner element's ``COMPETITOR`` rows of ``MetricList.csv``; missing non-known-pre-race sources and a missing
   ``ru_nfp`` are NaN (legacy dummies). Historic results (C01) are ordinary batch columns here: legacy joins the
   historic result frames onto the period frame first, on the same keys as the row gather.
2. One call per ``config/competitor_calls.csv`` row (legacy's ``_AddPriorTotals`` call sites; Jockey for Harness only):
   the C02 engine, calc type ``Competitor``, prior state = the element's frame of ``endperiodcompetitoraggs``. The
   engine drops pairs with ``key == key_comp`` (spec card S1: for Trainer, every same-trainer pair).
3. ``X_beat_minus_X_lost`` on each result frame for the ``hr_rw30_mea_*_beat`` columns with a ``_lost`` partner.
4. Group-level results gathered to the batch rows on (date, element key), as legacy ``PrepareDataFrameToReturn``.

Only the metrics the plan's closure needs are paired and aggregated (D1 decision 3). The pair row order is legacy's
(group sums accumulate in row order). Units: as the source metrics; ``_cou_`` columns are decayed counts.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import resources

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.config_files import load_metric_list
from varlablegacy.legacy.context import RunContext, metric_jurisdiction
from varlablegacy.legacy.families.historic import HistoricCall, HistoricFamily, gather_to_rows, load_historic_calls, metric_source
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.kernels import competitor as ck
from varlablegacy.legacy.runconfig import Config

_SUFFIXES = (k.COMPETITOR_KEY_SUFFIX, ck.BEAT_SUFFIX, ck.LOST_SUFFIX)


def load_competitor_calls() -> tuple[HistoricCall, ...]:
    """``config/competitor_calls.csv``: same columns as ``historic_calls.csv`` (one row per legacy call site)."""
    return load_historic_calls(str(resources.files("varlablegacy.legacy.config").joinpath("competitor_calls.csv")))


@dataclass(frozen=True)
class PairPlan:
    """The pair frame legacy would build for a schema (names only)."""

    metrics: tuple[str, ...]            # pair metrics (batch columns or dummies), legacy order
    columns: tuple[str, ...]            # full legacy pair-frame column list


@dataclass(frozen=True)
class _RowPlan:
    """Everything a row's kernel call needs (attribute names as ``historic._RowPlan``, used by ``selected_metrics``)."""

    row: HistoricCall
    input_columns: tuple[str, ...]      # pair-frame columns
    metrics: eng.Metrics
    perms: tuple[tuple[str, tuple[str, ...]], ...]
    pair: PairPlan


def base_metric(pair_column: str) -> str:
    """Batch column behind a pair metric column ``<m>_{comp,beat,lost}``."""
    for s in _SUFFIXES:
        if pair_column.endswith(s):
            return pair_column[: -len(s)]
    raise ValueError(f"not a competitor pair column: {pair_column}")


class CompetitorFamily:
    name = "competitor"
    stage = Stage.COMPETITOR
    ledger_rows = "V017"

    def __init__(self, calls: Sequence[HistoricCall] | None = None, metric_list: pd.DataFrame | None = None) -> None:
        self.calls = tuple(load_competitor_calls() if calls is None else calls)
        self._metric_list = metric_list

    @property
    def metric_list(self) -> pd.DataFrame:
        if self._metric_list is None:
            self._metric_list = load_metric_list()
        return self._metric_list

    # --- symbolic ------------------------------------------------------------------------------------------------
    def pair_plan(self, columns: Sequence[str], ctx: RunContext) -> PairPlan:
        """Legacy ``GetCompetitorData`` lines 860-871, names only: metric tuples of the pair element, dummies, the
        matching columns (``useCompetitorSuffixes=False``), index columns, and the merge / beat / lost column order."""
        cols = list(columns)
        tuples = eng.metric_tuples(self.metric_list, cols, 1, k.COMPETITOR_PAIR_ELEMENT, k.CALC_COMPETITOR,
                                   metric_jurisdiction(ctx.country, ctx.sport))
        dummy = [t[0] for t in tuples if (not t[4]) and t[0] not in cols] + ([] if k.NFP in cols else [k.NFP])
        cols = cols + [c for c in dict.fromkeys(dummy)]
        mets = eng.field_list_from_tuples(cols, tuples, k.COMPETITOR_PAIR_ELEMENT, [], False)
        left = [c for c in k.ELEMENT_KEYS if c in cols] + mets + [k.NFP]
        right = [c + k.COMPETITOR_KEY_SUFFIX for c in left if c != k.RACE_ID]
        full = left + right + [m + ck.BEAT_SUFFIX for m in mets] + [m + ck.LOST_SUFFIX for m in mets]
        return PairPlan(tuple(mets), tuple(full))

    def row_plan(self, row: HistoricCall, pair: PairPlan, ctx: RunContext) -> _RowPlan | None:
        cols = list(pair.columns)
        pk = eng.element_key(row.primary)
        if pk not in cols or k.RACE_ID not in cols or (row.sports and ctx.sport.name not in row.sports):
            return None
        tuples = eng.metric_tuples(self.metric_list, cols, row.derivative_level, row.primary, row.calc_type,
                                   metric_jurisdiction(ctx.country, ctx.sport))
        metrics = eng.aggregate_metric_names(cols, tuples, row.primary, row.secondaries, row.half_lives, row.calc_type)
        valid = [x for x in row.secondaries if eng.element_key(x) in cols]
        perms = sorted(eng.all_permutations(row.primary, valid, row.max_depth, row.calc_type), key=len, reverse=True)
        out = []
        for perm in perms:
            grouped = [eng.DATE_ID_COLUMN] + eng.element_keys(list(dict.fromkeys(perm)))
            if all(g in cols for g in grouped):
                out.append((eng.variable_label(perm, True), tuple(grouped)))
        return _RowPlan(row, tuple(cols), metrics, tuple(out), pair)

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        pair = self.pair_plan(list(schema), ctx)
        for row in self.calls:
            rp = self.row_plan(row, pair, ctx)
            if rp is None:
                continue
            s, c, mx, mn = rp.metrics
            for label, grouped in rp.perms:
                outs = [(m, "sum") for m in s] + [(m, "count") for m in c] + [(m, "max") for m in mx] + \
                    [(m, "min") for m in mn] + [(eng.mean_metric(m), "mean") for m in s if eng.count_of_sum(m) in c]
                keys = (k.RACE_ID,) + tuple(grouped) + ((k.NFP,) if k.NFP in schema else ())
                names = []
                for metric, kind in outs:
                    src = base_metric(metric_source(metric))
                    inputs = tuple(dict.fromkeys(keys + ((src,) if src in schema else ())))
                    name = f"{label}_{metric}"
                    names.append(name)
                    yield Node(name=name, family=self.name, stage=self.stage, inputs=inputs, call_key=row.row_id,
                               params={"row": rp, "label": label, "metric": metric, "kind": kind,
                                       "dtype": np.dtype(np.float32),
                                       "state_frames": (k.STATE_COMPETITOR_AGGREGATES,)})
                for name, beat, lost in ck.beat_minus_lost_names(names, k.COMPETITOR_BEAT_MINUS_LOST_PREFIX):
                    yield Node(name=name, family=self.name, stage=self.stage, inputs=(beat, lost),
                               call_key=row.row_id, params={"kind": "derived", "label": label,
                                                            "dtype": np.dtype(np.float32)})

    # --- run -------------------------------------------------------------------------------------------------------
    @staticmethod
    def _pairs(env) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Pair row positions and beat / lost masks, once per run (shared by the element calls)."""
        scratch = env.scratch.setdefault(CompetitorFamily.name, {})
        if "pairs" not in scratch:
            left, right = ck.pair_indices(env.batch.column(k.RACE_ID).to_numpy())
            nfp = (env.batch.column(k.NFP).to_numpy() if k.NFP in env.batch
                   else np.full(env.batch.n_rows, np.nan))
            beat, lost = ck.beat_lost_masks(nfp, left, right)
            scratch["pairs"] = (left, right, beat, lost)
        return scratch["pairs"]

    def pair_data(self, rp: _RowPlan, wanted: set[str], env) -> pd.DataFrame:
        """The engine's input: date, element key, competitor key and the ``_comp / _beat / _lost`` columns of the
        wanted pair metrics, in legacy column order (comp block, beat block, lost block)."""
        left, right, beat, lost = self._pairs(env)
        pk = eng.element_key(rp.row.primary)
        out: dict[str, np.ndarray] = {}
        for g in dict.fromkeys(g for _lab, grouped in rp.perms for g in grouped):
            out[g] = env.batch.column(g).to_numpy()[left]
        out[pk + k.COMPETITOR_KEY_SUFFIX] = env.batch.column(pk).to_numpy()[right]
        blocks: dict[str, list[tuple[str, np.ndarray]]] = {s: [] for s in _SUFFIXES}
        for m in rp.pair.metrics:
            if m not in wanted:
                continue
            values = env.batch.column(m).to_numpy() if m in env.batch else np.full(env.batch.n_rows, np.nan)
            comp, b, lo = ck.competitor_columns(values, right, beat, lost)
            blocks[k.COMPETITOR_KEY_SUFFIX].append((m + k.COMPETITOR_KEY_SUFFIX, comp))
            blocks[ck.BEAT_SUFFIX].append((m + ck.BEAT_SUFFIX, b))
            blocks[ck.LOST_SUFFIX].append((m + ck.LOST_SUFFIX, lo))
        for s in _SUFFIXES:
            out.update(blocks[s])
        return pd.DataFrame(out)

    @staticmethod
    def prior_frame(env, pk: str) -> pd.DataFrame:
        """The element's frame of the prior competitor aggregates (legacy: ``[]`` -> empty frame, else the frame whose
        index holds the element key; ``IndexError`` if none, as legacy)."""
        frames = env.state.competitor_aggregates if env.state is not None else []
        if len(frames) == 0:
            return pd.DataFrame()
        return [x for x in frames if pk in x.index.names][0]

    def run(self, call: KernelCall, env) -> ColumnBlock:
        rp: _RowPlan = next(nd.params["row"] for nd in call.nodes if "row" in nd.params)
        row = rp.row
        pk = eng.element_key(row.primary)
        aggs = [nd for nd in call.nodes if nd.params.get("kind") != "derived"]
        wanted = {base_metric(metric_source(nd.params["metric"])) for nd in aggs}
        data = self.pair_data(rp, wanted, env)
        key_cache = (env.state.key_cache(f"{k.STATE_COMPETITOR_AGGREGATES}:{pk}") if env.state is not None
                     else None)
        res = eng.add_prior_totals(
            derivative_level=row.derivative_level, primary=row.primary, secondaries=row.secondaries,
            max_depth=row.max_depth, prior=self.prior_frame(env, pk), results=[], data=data,
            run_from=env.period.start, run_to=env.period.end, half_lives=row.half_lives, calc_type=row.calc_type,
            variables=[], metric_list=self.metric_list,
            jurisdiction=metric_jurisdiction(env.ctx.country, env.ctx.sport),
            selected=HistoricFamily.selected_metrics(aggs, rp), key_cache=key_cache)
        env.scratch.setdefault(self.name, {})[row.row_id] = res
        frames: dict[str, pd.DataFrame] = {}
        for f in res.result_list:
            if any(nd.params.get("kind") == "derived" for nd in call.nodes):
                new = ck.beat_minus_lost(f, k.COMPETITOR_BEAT_MINUS_LOST_PREFIX)
                if len(new.columns):
                    f = pd.concat([f, new], axis=1)
            for c in f.columns:
                frames.setdefault(c, f)
        grouped_of = dict(rp.perms)
        out: dict[str, np.ndarray] = {}
        cache: dict[int, tuple] = {}
        for nd in call.nodes:
            f = frames.get(nd.name)
            if f is None:
                out[nd.name] = np.full(env.batch.n_rows, np.nan, dtype=np.float32)
                continue
            out[nd.name] = gather_to_rows(f, nd.name, grouped_of[nd.params["label"]], env.batch, cache)
        return ColumnBlock(out)
