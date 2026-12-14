"""Delta family (V019): prior totals of each runner's run-to-run change in the all-time metrics (stage 9).

Legacy ``PyVarCalculator/PyVarCalculatorService.py:_GetDeltaData`` (382-390) and ``PyVarCalculatorStatic.py:
GetDeltaData`` (1047-1064), ``CalcDeltaVariables`` (1066-1077), ``_CalcFirstOrderDeltaVariables`` (1079-1095),
``_CalcFirstOrderDeltaVariableDerivatives`` (1097-1103, a no-op), ``_GetMetricTupleList`` Delta branch (1493-1494).

1. All-time frame (V035 kernel): prior all-time state outside the period + this period's rows. Legacy joins this
   period's historic results onto the period frame; here those C01 values are already batch columns (same values),
   so no result is joined.
2. Delta frame (``kernels.delta.delta_frame``): the period runners' all-time rows by (runner, date), ``<m>_delta`` =
   change since the runner's previous row.
3. One call per ``config/delta_calls.csv`` row: the C02 engine, calc type ``Delta`` (one tuple per ``_delta`` column,
   SUM/COUNT/MAX/MIN, known pre-race when the name starts with ``h``), **empty prior** (all history is in the delta
   frame), perm label ``hr`` grouped by (date, runner); result frames gathered to the batch rows on those keys.

Only the metrics the plan's closure needs are differenced and aggregated (D1 decision 3). Units: changes of the
source metrics; ``_cou_`` columns are decayed counts.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from importlib import resources

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.config_files import load_metric_list
from varlablegacy.legacy.context import RunContext, all_time_columns, metric_jurisdiction
from varlablegacy.legacy.families.historic import (
    HistoricCall,
    HistoricFamily,
    _RowPlan,
    gather_to_rows,
    load_historic_calls,
    metric_source,
)
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.kernels.all_time import extend_all_time_data
from varlablegacy.legacy.kernels.delta import DELTA_SUFFIX, delta_frame
from varlablegacy.legacy.runconfig import Config


def load_delta_calls() -> tuple[HistoricCall, ...]:
    """``config/delta_calls.csv``: same columns as ``historic_calls.csv`` (one row per legacy call site)."""
    return load_historic_calls(str(resources.files("varlablegacy.legacy.config").joinpath("delta_calls.csv")))


def base_metric(delta_column: str) -> str:
    """All-time metric behind a delta column ``<m>_delta``."""
    if not delta_column.endswith(DELTA_SUFFIX):
        raise ValueError(f"not a delta column: {delta_column}")
    return delta_column[: -len(DELTA_SUFFIX)]


def delta_metrics(ctx: RunContext) -> tuple[str, ...]:
    """The all-time metrics legacy differences (``AllTimeMetrics`` without index columns), in config order."""
    return tuple(c for c in all_time_columns(ctx.country, ctx.sport) if c not in k.ELEMENT_KEYS)


class DeltaFamily:
    name = "delta"
    stage = Stage.DELTA
    ledger_rows = "V019"

    def __init__(self, calls: Sequence[HistoricCall] | None = None, metric_list: pd.DataFrame | None = None) -> None:
        self.calls = tuple(load_delta_calls() if calls is None else calls)
        self._metric_list = metric_list

    @property
    def metric_list(self) -> pd.DataFrame:
        if self._metric_list is None:
            self._metric_list = load_metric_list()
        return self._metric_list

    # --- symbolic ------------------------------------------------------------------------------------------------
    def row_plan(self, row: HistoricCall, schema: Schema, ctx: RunContext) -> _RowPlan | None:
        pk = eng.element_key(row.primary)
        if any(c not in schema for c in (pk, k.MEETING_DATE_ID)) or (row.sports and ctx.sport.name not in row.sports):
            return None
        mets = list(delta_metrics(ctx))
        cols = [pk, k.MEETING_DATE_ID, *mets, *[m + DELTA_SUFFIX for m in mets]]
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
        return _RowPlan(row, tuple(cols), metrics, tuple(out))

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        for row in self.calls:
            rp = self.row_plan(row, schema, ctx)
            if rp is None:
                continue
            s, c, mx, mn = rp.metrics
            for label, grouped in rp.perms:
                outs = [(m, "sum") for m in s] + [(m, "count") for m in c] + [(m, "max") for m in mx] + \
                    [(m, "min") for m in mn] + [(eng.mean_metric(m), "mean") for m in s if eng.count_of_sum(m) in c]
                for metric, kind in outs:
                    src = base_metric(metric_source(metric))
                    inputs = tuple(grouped) + ((src,) if src in schema and src not in grouped else ())
                    yield Node(name=f"{label}_{metric}", family=self.name, stage=self.stage, inputs=inputs,
                               call_key=row.row_id,
                               params={"row": rp, "label": label, "metric": metric, "kind": kind,
                                       "dtype": np.dtype(np.float32), "state_frames": (k.STATE_ALLTIME,)})

    # --- run -------------------------------------------------------------------------------------------------------
    def deltas(self, pk: str, wanted: set[str], env) -> pd.DataFrame:
        """The delta frame of the wanted metrics (legacy column and row order)."""
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable("V019 (delta) needs the prior all-time state")
        at_cols = all_time_columns(env.ctx.country, env.ctx.sport)
        needed = {k.MEETING_DATE_ID, pk} | wanted
        prior = env.state.all_time
        prior = prior.loc[:, [c for c in prior.columns if c in needed]]
        this_period = env.batch.to_frame([c for c in env.batch.columns if c in needed])
        if pk not in this_period.columns:
            return pd.DataFrame()
        at = extend_all_time_data(prior, this_period, [], env.period.start, env.period.end,
                                  [c for c in at_cols if c in needed], k.MEETING_DATE_ID)
        if pk not in at.columns or k.MEETING_DATE_ID not in at.columns:
            return pd.DataFrame()
        index_cols = [c for c in k.ELEMENT_KEYS if c in at.columns]
        mets = [c for c in at.columns if c in wanted and c not in index_cols]
        return delta_frame(at, this_period[pk], pk, k.MEETING_DATE_ID, index_cols, mets)

    def run(self, call: KernelCall, env) -> ColumnBlock:
        rp: _RowPlan = next(nd.params["row"] for nd in call.nodes if "row" in nd.params)
        row = rp.row
        pk = eng.element_key(row.primary)
        wanted = {base_metric(metric_source(nd.params["metric"])) for nd in call.nodes}
        data = self.deltas(pk, wanted, env)
        out: dict[str, np.ndarray] = {nd.name: np.full(env.batch.n_rows, np.nan, dtype=np.float32)
                                      for nd in call.nodes}
        if data.empty:
            return ColumnBlock(out)
        present = {base_metric(c) for c in data.columns if c.endswith(DELTA_SUFFIX)}
        nodes = [nd for nd in call.nodes if base_metric(metric_source(nd.params["metric"])) in present]
        res = eng.add_prior_totals(
            derivative_level=row.derivative_level, primary=row.primary, secondaries=row.secondaries,
            max_depth=row.max_depth, prior=pd.DataFrame(), results=[], data=data, run_from=env.period.start,
            run_to=env.period.end, half_lives=row.half_lives, calc_type=row.calc_type, variables=[],
            metric_list=self.metric_list, jurisdiction=metric_jurisdiction(env.ctx.country, env.ctx.sport),
            selected=HistoricFamily.selected_metrics(nodes, rp))
        env.scratch.setdefault(self.name, {})[row.row_id] = res
        frames: dict[str, pd.DataFrame] = {}
        for f in res.result_list:
            for c in f.columns:
                frames.setdefault(c, f)
        grouped_of = dict(rp.perms)
        cache: dict[int, tuple] = {}
        for nd in nodes:
            f = frames.get(nd.name)
            if f is not None:
                out[nd.name] = gather_to_rows(f, nd.name, grouped_of[nd.params["label"]], env.batch, cache)
        return ColumnBlock(out)
