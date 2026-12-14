"""Historic family: the C02 aggregation engine behind the registry (build step B2).

One config row per legacy ``_AddPriorTotals`` call site (``config/historic_calls.csv``; rows are extracted from the
legacy code with C01, every call site included: ARCHITECTURE §3.3, §6). For each row the generator lists every output
legacy can produce for the schema: perm label x (sum / count / mean / max / min metric), named ``<label>_<metric>``
(e.g. ``hdkp_rw0_sum_ru_count``). ``run`` computes only the metrics the plan's closure needs (D1 decision 3: no
substring request filter) and gathers each perm's group-level result to the batch rows on the perm's keys (legacy joins
results on their index names: ``PrepareDataFrameToReturn``, ``Static`` order derivatives).

C01 (Gate A approved 2026-11-28): the Straight rows are the legacy orders 1-4 (``derivative_level``), generated order
by order. A row sees the schema as it stood at its order's start (legacy passes every row of an order the same frame and
the earlier orders' results), so earlier orders' result columns and derivative columns reach it as **batch columns**:
what legacy's V014 join of ``thisPeriodResults`` does. After each order's rows come its derivative ops
(``families.historic_derivatives``): group-level ones (inv, plus_10, logadj) run inside the row's call on its result
frames, run-level ones in one call per order (call key ``deriv<k>``). Node inputs include each metric's source column,
so the closure computes it. Calculate-all (``request=None``) produces every node (modelling path, §3.8).
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import resources

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.config_files import load_metric_list
from varlablegacy.legacy.context import RunContext, metric_jurisdiction, starter_column
from varlablegacy.legacy.families import historic_derivatives as hd
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.runconfig import Config

HISTORIC_CALL_COLUMNS = ("row_id", "calc_type", "derivative_level", "primary", "secondaries", "max_depth",
                         "half_lives", "results_from", "sports")


@dataclass(frozen=True)
class HistoricCall:
    """One legacy ``_AddPriorTotals`` call site: as legacy passes them (elements / half-lives by enum name)."""

    row_id: str
    calc_type: str
    derivative_level: int
    primary: str
    secondaries: tuple[str, ...]
    max_depth: int
    half_lives: tuple[str, ...]
    results_from: tuple[str, ...] = ()       # earlier rows whose results legacy passes as thisPeriodResults
    sports: tuple[str, ...] = ()             # empty = every sport (e.g. Jockey perms only for Harness)


def load_historic_calls(path=None) -> tuple[HistoricCall, ...]:
    """``config/historic_calls.csv``: ``/``-separated lists; empty in B2 (rows come with C01)."""
    if path is None:
        src = resources.files("varlablegacy.legacy.config").joinpath("historic_calls.csv")
        text = src.read_text(encoding="utf-8")
    else:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    rows = list(csv.DictReader(text.splitlines()))
    if text.strip() and tuple(text.splitlines()[0].split(",")) != HISTORIC_CALL_COLUMNS:
        raise ValueError("unexpected historic_calls.csv header")

    def lst(v: str) -> tuple[str, ...]:
        return tuple(x for x in v.split("/") if x)
    return tuple(HistoricCall(r["row_id"], r["calc_type"], int(r["derivative_level"]), r["primary"],
                              lst(r["secondaries"]), int(r["max_depth"]), lst(r["half_lives"]), lst(r["results_from"]),
                              lst(r["sports"])) for r in rows)


@dataclass(frozen=True)
class _RowPlan:
    """Everything a row's kernel call needs, shared by all its nodes (one object per row)."""

    row: HistoricCall
    input_columns: tuple[str, ...]
    metrics: eng.Metrics                               # full (sum, count, max, min) lists, legacy order
    perms: tuple[tuple[str, tuple[str, ...]], ...]     # (label, grouped fields) in legacy perm order


class HistoricFamily:
    name = "historic"
    stage = Stage.HISTORIC
    ledger_rows = "C02 engine (V012-V014); call-site rows: C01, V017-V019"

    def __init__(self, calls: Sequence[HistoricCall] | None = None, metric_list: pd.DataFrame | None = None) -> None:
        self.calls = tuple(load_historic_calls() if calls is None else calls)
        self._metric_list = metric_list

    @property
    def metric_list(self) -> pd.DataFrame:
        if self._metric_list is None:
            self._metric_list = load_metric_list()
        return self._metric_list

    # --- symbolic ------------------------------------------------------------------------------------------------
    def row_plan(self, row: HistoricCall, schema: Schema, ctx: RunContext) -> _RowPlan | None:
        cols = list(schema)
        pk = eng.element_key(row.primary)
        if pk not in cols or (row.sports and ctx.sport.name not in row.sports):
            return None                                 # legacy returns before V014 when the primary key is missing
        tuples = eng.metric_tuples(self.metric_list, cols, row.derivative_level, row.primary, row.calc_type,
                                   metric_jurisdiction(ctx.country, ctx.sport))
        metrics = eng.aggregate_metric_names(cols, tuples, row.primary, row.secondaries, row.half_lives, row.calc_type)
        valid = [x for x in row.secondaries if eng.element_key(x) in cols]
        perms = sorted(eng.all_permutations(row.primary, valid, row.max_depth, row.calc_type), key=len, reverse=True)
        out = []
        for perm in perms:
            grouped = [eng.DATE_ID_COLUMN] + eng.element_keys(list(dict.fromkeys(perm))) + \
                ([pk + eng.COMPETITOR_KEY_SUFFIX] if row.calc_type == eng.CALC_HEAD_TO_HEAD else [])
            if all(g in cols for g in grouped):
                out.append((eng.variable_label(perm, True), tuple(grouped)))
        return _RowPlan(row, tuple(cols), metrics, tuple(out))

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        rows = [r for r in self.calls if not r.sports or ctx.sport.name in r.sports]
        for level in sorted({r.derivative_level for r in rows}):
            frozen = {c: schema[c] for c in schema}         # legacy: every row of an order sees the same frame
            frames: list[hd.FrameInfo] = []
            for row in [r for r in rows if r.derivative_level == level]:
                rp = self.row_plan(row, frozen, ctx)
                if rp is None:
                    continue
                s, c, mx, mn = rp.metrics
                for label, grouped in rp.perms:
                    outs = [(m, "sum") for m in s] + [(m, "count") for m in c] + [(m, "max") for m in mx] + \
                        [(m, "min") for m in mn] + [(eng.mean_metric(m), "mean") for m in s if eng.count_of_sum(m) in c]
                    names = []
                    for metric, kind in outs:
                        src = metric_source(metric)
                        inputs = grouped + ((src,) if src in frozen and src not in grouped else ())
                        name = f"{label}_{metric}"
                        names.append(name)
                        yield Node(name=name, family=self.name, stage=self.stage, inputs=inputs, call_key=row.row_id,
                                   params={"row": rp, "label": label, "metric": metric, "kind": kind,
                                           "dtype": np.dtype(np.float32), "state_frames": ("endperiodaggs",)})
                    frames.append(hd.FrameInfo(row.row_id, label, grouped, tuple(names)))
            if not frames or any(r.calc_type != k.CALC_STRAIGHT for r in rows if r.derivative_level == level):
                continue
            for op in hd.plan_order(level, frames, list(schema), ctx.sport.name):
                if op.level == "group":
                    yield Node(name=op.name, family=self.name, stage=self.stage, inputs=op.inputs,
                               call_key=op.frame.row_id, params={"op": op, "kind": "derived", "label": op.frame.label,
                                                                  "dtype": None})
                else:
                    yield Node(name=op.name, family=self.name, stage=self.stage, inputs=op.inputs,
                               call_key=f"{DERIV_CALL_PREFIX}{level}", params={"op": op, "dtype": None})

    # --- run -------------------------------------------------------------------------------------------------------
    @staticmethod
    def selected_metrics(nodes: Sequence[Node], rp: _RowPlan) -> dict[str, eng.Metrics]:
        """Exact per-perm metric lists for the requested nodes, in the row's legacy metric order."""
        want: dict[str, tuple[set, set, set, set]] = {}
        for nd in nodes:
            if nd.params.get("kind") == "derived":
                continue
            s, c, mx, mn = want.setdefault(nd.params["label"], (set(), set(), set(), set()))
            m, kind = nd.params["metric"], nd.params["kind"]
            if kind == "mean":
                sm = m.replace(f"_{eng.AGG_MEAN}_", f"_{eng.AGG_SUM}_", 1)
                s.add(sm)
                c.add(eng.count_of_sum(sm))
            else:
                {"sum": s, "count": c, "max": mx, "min": mn}[kind].add(m)
        full = rp.metrics
        return {lab: tuple([m for m in full[i] if m in sets[i]] for i in range(4)) for lab, sets in want.items()}

    def run_groups(self, call: KernelCall, env) -> tuple[eng.PriorTotalsResult, _RowPlan]:
        rp: _RowPlan = next(nd.params["row"] for nd in call.nodes if "row" in nd.params)
        row = rp.row
        needed = {g for _lab, grouped in rp.perms for g in grouped}
        needed |= {i for nd in call.nodes for i in nd.inputs}
        if row.calc_type in (eng.CALC_COMPETITOR, eng.CALC_HEAD_TO_HEAD):   # engine drops self pairs on <pk>_comp
            needed.add(eng.element_key(row.primary) + eng.COMPETITOR_KEY_SUFFIX)
        data =env.batch.to_frame([c for c in rp.input_columns if c in needed and c in env.batch])
        prior = env.state.aggregates if env.state is not None else pd.DataFrame()
        key_cache = env.state.key_cache(k.STATE_AGGREGATES) if env.state is not None else None
        res = eng.add_prior_totals(
            derivative_level=row.derivative_level, primary=row.primary, secondaries=row.secondaries,
            max_depth=row.max_depth, prior=prior, results=[], data=data, run_from=env.period.start,
            run_to=env.period.end, half_lives=row.half_lives, calc_type=row.calc_type, variables=[],
            metric_list=self.metric_list, jurisdiction=metric_jurisdiction(env.ctx.country, env.ctx.sport),
            selected=self.selected_metrics(call.nodes, rp), key_cache=key_cache)
        env.scratch.setdefault(self.name, {})[row.row_id] = res
        return res, rp

    def run(self, call: KernelCall, env) -> ColumnBlock:
        if call.call_key.startswith(DERIV_CALL_PREFIX):
            ops = [nd.params["op"] for nd in call.nodes]
            return ColumnBlock(hd.run_run_ops(env.batch.column, env.batch.n_rows, ops,
                                              starter_column(env.ctx.country)))
        res, rp = self.run_groups(call, env)
        frames: dict[str, pd.DataFrame] = {}
        for f in res.result_list:
            for c in f.columns:
                frames.setdefault(c, f)
        derived = [nd for nd in call.nodes if nd.params.get("kind") == "derived"]
        if derived:                                      # group level, on the result frames (legacy order)
            by_label = {_frame_label(f): f for f in res.result_list if len(f.columns)}
            for lab in dict.fromkeys(nd.params["label"] for nd in derived):
                f = by_label.get(lab)
                if f is None:
                    continue
                new = hd.run_group_ops(f, [nd.params["op"] for nd in derived if nd.params["label"] == lab])
                f2 = pd.concat([f, new], axis=1)
                for c in new.columns:
                    frames[c] = f2
        grouped_of = dict(rp.perms)
        out: dict[str, np.ndarray] = {}
        cache: dict[int, pd.MultiIndex] = {}
        for nd in call.nodes:
            f = frames.get(nd.name)
            if f is None:
                out[nd.name] = np.full(env.batch.n_rows, np.nan, dtype=np.float32)
                continue
            out[nd.name] = gather_to_rows(f, nd.name, grouped_of[nd.params["label"]], env.batch, cache)
        return ColumnBlock(out)


DERIV_CALL_PREFIX = "deriv"


def metric_source(metric: str) -> str:
    """Source column of a metric name ``rw{h}_{sum,cou,max,min,mea}_<source>`` (V014 naming)."""
    return metric.split("_", 2)[2]


def _frame_label(frame: pd.DataFrame) -> str:
    """Perm label of a result frame (every column is ``<label>_...``)."""
    return frame.columns[0].split("_")[0]


def gather_to_rows(frame: pd.DataFrame, column: str, grouped: Sequence[str], batch, cache: dict) -> np.ndarray:
    """Row values of a group-level result column: the row's keys looked up in the frame's index (left join).

    T2 F4: the row -> group indexer is computed once per result frame (``cache``, keyed by the frame object, which the
    caller keeps alive for the whole call); each float column is then a ``take`` with NaN for rows without a group,
    exactly what ``Series.reindex`` returns for a unique index. Other dtypes keep the ``reindex`` route (its upcast)."""
    key = id(frame)
    if key not in cache:
        levels = frame.index.levels if isinstance(frame.index, pd.MultiIndex) else [frame.index]
        arrays = []
        for g, lev in zip(grouped, levels, strict=True):
            v = batch.column(g)
            arrays.append(v.to_numpy(dtype=lev.dtype) if lev.dtype.kind in "iuf" else v.to_numpy())
        target = pd.MultiIndex.from_arrays(arrays, names=list(grouped)) if len(arrays) > 1 else pd.Index(
            arrays[0], name=grouped[0])
        indexer = frame.index.get_indexer(target) if frame.index.is_unique else None
        cache[key] = (frame, target, indexer)
    _frame, target, indexer = cache[key]
    s = frame[column]
    if indexer is None or s.dtype.kind != "f":
        return s.reindex(target).to_numpy()
    values = s.to_numpy()
    if len(values) == 0:
        return np.full(len(indexer), np.nan, dtype=values.dtype)
    out = values.take(indexer)
    out[indexer < 0] = np.nan
    return out

