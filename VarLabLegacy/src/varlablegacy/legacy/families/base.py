"""Stage 2 (base) families: the V001 batch-row step, base level 1, and the generic V022 / distance-group-split wrappers.

- :func:`apply_batch_rows`: the tail of the batch source (V001 Gate A, approved 2026-11-27). Legacy
  ``CalcBaseVariables`` drops and reorders rows (PlacesPaid inner join), so it runs before planning, always (as legacy
  does in every period with ``doStatic``). Its two columns are source nodes (``InputsFamily``), stage 2.
- :class:`BaseLevelOneFamily`: ``ru_count``, ``ra_logdistance``, ``ra_distancegroup``, ``ru_act_runnerage``.
  Legacy's ``if column in df`` conditions become schema conditions.
- :class:`NormalisedPositionFamily`: V022 call sites as config rows (``config/normalised_positions.csv``), one family
  instance per stage. Rows are added by the port that owns each call site.
- :class:`DistanceGroupSplitFamily`: ``<value>_by_ra_distancegroup_eq_<group>`` call sites as config rows
  (``config/distance_group_splits.csv``), one instance per stage; group names from the ``DistanceGroup`` enum.
- :class:`TrapPositionFamily` (V002): flags on ``ru_ntp``, front/back-row flags and products.
- :class:`FirstRunFamily` (V003): ``ru_first_runnerrun`` from the batch and the prior all-time state.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from importlib import resources

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.context import RunContext, distance_groupings, places_paid, starter_column
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import base as kb
from varlablegacy.legacy.kernels.positions import add_normalised_position
from varlablegacy.legacy.runconfig import Config


def apply_batch_rows(frame: pd.DataFrame, ctx: RunContext) -> pd.DataFrame:
    """Batch-row step: every row operation of legacy ``CalcBaseVariables``, before planning.

    1. V001 ``kernels.base.batch_rows``: starter count + PlacesPaid inner join (drops and reorders rows).
    2. V003 ``kernels.base.group_rows_by_key`` on (runner, date): the row order of L3's inner merge (Static:112), which
       groups duplicate runner/date rows (G1 Gate A, approved 2026-11-27). The base values computed in between
       (V001, V002) are row-order independent, so applying it here gives legacy's final order.
    3. V004 (G2 Gate A, 2026-11-28): when ``ru_finishingposition`` is present, ``group_rows_by_key`` on the race id: the
       row order of outcome L1's inner merge with the race maximum (Static:135; rows grouped by race, first appearance,
       verified in the legacy venv). Stages 2-3 in between are row-order independent within a race and the grouping
       is stable, so the order equals legacy's. Its NaN race ids are already dropped by step 1 (no starter count).
       Identity on every golden (races contiguous).
    """
    out = kb.batch_rows(frame, k.RACE_ID, starter_column(ctx.country), places_paid(ctx.country), k.PLACES_PAID_COLUMN)
    out = kb.group_rows_by_key(out, (k.RUNNER_ID, k.MEETING_DATE_ID))
    if k.FINISHING_POSITION in out.columns:
        out = kb.group_rows_by_key(out, (k.RACE_ID,))
    return out


def _read_rows(filename: str, path=None) -> list[dict[str, str]]:
    if path is None:
        text = resources.files("varlablegacy.legacy.config").joinpath(filename).read_text(encoding="utf-8")
    else:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    return list(csv.DictReader(text.splitlines()))


def _float_dtype(*dtypes) -> np.dtype:
    """Result dtype of legacy float arithmetic on these columns: float32 only if every input is float32."""
    dts = [np.dtype(d) if d is not None else np.dtype(np.float64) for d in dtypes]
    return np.dtype(np.float32) if all(d == np.float32 for d in dts) else np.dtype(np.float64)


class BaseLevelOneFamily:
    """V001 level-1 columns (``PyVarCalculatorStatic.py:_CalcBaseVariablesLevelOne``, lines 51-72)."""

    name = "base_l1"
    stage = Stage.BASE
    ledger_rows = "V001"

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        def node(name, inputs, dtype, op, **params):
            return Node(name=name, family=self.name, stage=self.stage, inputs=inputs, call_key=self.name,
                        params={"dtype": dtype, "op": op, **params})

        yield node(k.RUN_COUNT, (), np.dtype(np.uint8), "count")
        if k.DISTANCE in schema:
            yield node(k.LOG_DISTANCE, (k.DISTANCE,), _float_dtype(schema[k.DISTANCE]), "log")
            if k.DISTANCE_GROUP not in schema:
                yield node(k.DISTANCE_GROUP, (k.DISTANCE,), np.dtype(object), "group",
                           groupings=distance_groupings(ctx.country, ctx.sport))
        if k.RUNNER_DOB in schema:                       # legacy reads the date id without a check
            yield node(k.RUNNER_AGE, (k.MEETING_DATE_ID, k.RUNNER_DOB),
                       _float_dtype(schema.get(k.MEETING_DATE_ID), schema[k.RUNNER_DOB]), "age")

    def run(self, call: KernelCall, env) -> ColumnBlock:
        b = env.batch
        out: dict[str, np.ndarray] = {}
        for nd in call.nodes:
            op = nd.params["op"]
            if op == "count":
                out[nd.name] = np.ones(b.n_rows, dtype=np.uint8)
            elif op == "log":
                out[nd.name] = kb.log_nonzero(b.column(k.DISTANCE))
            elif op == "group":
                out[nd.name] = kb.distance_group(b.column(k.DISTANCE), nd.params["groupings"])
            elif op == "age":
                out[nd.name] = kb.age_years(b.column(k.MEETING_DATE_ID), b.column(k.RUNNER_DOB), k.DAYS_PER_YEAR)
            else:  # pragma: no cover
                raise ValueError(op)
        return ColumnBlock(out)


@dataclass(frozen=True)
class NormalisedPositionRow:
    input: str
    output: str
    stage: Stage
    legacy_site: str


def load_normalised_positions(path=None) -> tuple[NormalisedPositionRow, ...]:
    """``config/normalised_positions.csv``: one row per legacy ``AddNormalisedPosition`` call site."""
    return tuple(NormalisedPositionRow(r["input"], r["output"], Stage[r["stage"]], r["legacy_site"])
                 for r in _read_rows("normalised_positions.csv", path))


class NormalisedPositionFamily:
    """V022 wrapper: ``output`` = centred within-race position of ``input`` (float64), for the rows of one stage.

    Generated when ``input`` and the race key are in the schema (legacy returns the frame unchanged when the field is
    missing). The all-null early exit (all-NaN column) is the kernel's.
    """

    ledger_rows = "V022"

    def __init__(self, stage: Stage, rows: Iterable[NormalisedPositionRow] | None = None) -> None:
        self.stage = stage
        self.name = f"normalised_position_{stage.name.lower()}"
        self.rows = tuple(r for r in (load_normalised_positions() if rows is None else rows) if r.stage == stage)

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        for r in self.rows:
            if r.input in schema and k.RACE_ID in schema:
                yield Node(name=r.output, family=self.name, stage=self.stage, inputs=(r.input, k.RACE_ID),
                           call_key=r.output, params={"dtype": np.dtype(np.float64), "input": r.input})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        (nd,) = call.nodes
        src = env.batch.to_frame([k.RACE_ID, nd.params["input"]])
        return ColumnBlock({nd.name: add_normalised_position(src, nd.params["input"], nd.name)[nd.name].to_numpy()})


@dataclass(frozen=True)
class DistanceGroupSplitRow:
    value: str
    stage: Stage
    legacy_site: str


def load_distance_group_splits(path=None) -> tuple[DistanceGroupSplitRow, ...]:
    """``config/distance_group_splits.csv``: one row per legacy ``<value>_by_ra_distancegroup_eq_*`` call site."""
    return tuple(DistanceGroupSplitRow(r["value"], Stage[r["stage"]], r["legacy_site"])
                 for r in _read_rows("distance_group_splits.csv", path))


class DistanceGroupSplitFamily:
    """``<value>_by_ra_distancegroup_eq_<g>`` = ``value * (ra_distancegroup == G)`` for every ``DistanceGroup`` member
    (V001 Static:69; later V002/V004/V016 call sites add rows). Generated when both inputs are in the schema."""

    ledger_rows = "V001 (+ V002, V004, V016 rows)"

    def __init__(self, stage: Stage, rows: Iterable[DistanceGroupSplitRow] | None = None) -> None:
        self.stage = stage
        self.name = f"distance_group_split_{stage.name.lower()}"
        self.rows = tuple(r for r in (load_distance_group_splits() if rows is None else rows) if r.stage == stage)

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        for r in self.rows:
            if r.value in schema and k.DISTANCE_GROUP in schema:
                for g in k.DISTANCE_GROUPS:
                    yield Node(name=f"{r.value}{k.DISTANCE_GROUP_SPLIT_INFIX}{g.lower()}", family=self.name,
                               stage=self.stage, inputs=(r.value, k.DISTANCE_GROUP), call_key=r.value,
                               params={"dtype": np.dtype(np.float64), "value": r.value, "group": g})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        value = call.nodes[0].params["value"]
        groups = [nd.params["group"] for nd in call.nodes]
        res = kb.group_split(env.batch.column(value), env.batch.column(k.DISTANCE_GROUP), groups)
        return ColumnBlock({nd.name: res[nd.params["group"]] for nd in call.nodes})


class TrapPositionFamily:
    """V002 (``PyVarCalculatorStatic.py:_CalcBaseVariablesLevelTwo``, lines 74-102). Rules, row values and the
    multiplied columns come from ``constants`` (fixed in legacy code). ``ru_ntp`` itself is a V022 config row.

    Flags need ``ru_ntp`` (present only when ``ru_startingtrap`` is). The row block needs ``ru_startingrow`` and the
    flags (legacy reads them unchecked: ``KeyError`` without a starting trap)."""

    name = "trap_position"
    stage = Stage.BASE
    ledger_rows = "V002"

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        if k.TRAP_NTP not in schema:
            return
        i32 = np.dtype(k.LEGACY_WHERE_INT_DTYPE)
        for name, _op, _thr in k.NTP_FLAG_RULES:
            yield Node(name=name, family=self.name, stage=self.stage, inputs=(k.TRAP_NTP,), call_key="ntp_flags",
                       params={"dtype": i32, "kind": "ntp_flag"})
        if k.STARTING_ROW not in schema:
            return
        for row_flag, value in k.ROW_FLAGS:
            yield Node(name=row_flag, family=self.name, stage=self.stage, inputs=(k.STARTING_ROW,), call_key="rows",
                       params={"dtype": i32, "kind": "row", "value": value})
            for x in k.ROW_PRODUCT_INPUTS:
                dt = np.dtype(np.float64) if x == k.TRAP_NTP else i32
                yield Node(name=f"{x}_by_{row_flag}", family=self.name, stage=self.stage, inputs=(x, row_flag),
                           call_key="rows", params={"dtype": dt, "kind": "product", "value_col": x, "flag": row_flag})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        b = env.batch
        out: dict[str, np.ndarray] = {}
        if call.call_key == "ntp_flags":
            want = {nd.name for nd in call.nodes}
            rules = [r for r in k.NTP_FLAG_RULES if r[0] in want]
            out.update(kb.threshold_flags(b.column(k.TRAP_NTP), rules, k.LEGACY_WHERE_INT_DTYPE))
            return ColumnBlock(out)
        for nd in call.nodes:          # plan order: a row flag precedes its products
            if nd.params["kind"] == "row":
                out[nd.name] = kb.equal_flag(b.column(k.STARTING_ROW), nd.params["value"], k.LEGACY_WHERE_INT_DTYPE)
            else:
                flag = out[nd.params["flag"]] if nd.params["flag"] in out else b.column(nd.params["flag"])
                out[nd.name] = kb.flag_product(b.column(nd.params["value_col"]), flag)
        return ColumnBlock(out)


class FirstRunFamily:
    """V003 ``ru_first_runnerrun`` (``PyVarCalculatorStatic.py:_CalcBaseVariablesLevelThree``, lines 104-116). Reads the
    prior all-time state (``PriorState.all_time``, lazy). Its row grouping is in :func:`apply_batch_rows`."""

    name = "first_run"
    stage = Stage.BASE
    ledger_rows = "V003"

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        inputs = (k.RUNNER_ID, k.MEETING_DATE_ID, k.RUN_COUNT)
        if all(c in schema for c in inputs):
            yield Node(name=k.FIRST_RUN, family=self.name, stage=self.stage, inputs=inputs, call_key=self.name,
                       params={"dtype": np.dtype(k.LEGACY_WHERE_INT_DTYPE), "state_frames": (k.STATE_ALLTIME,)})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable(f"{k.FIRST_RUN} needs the prior all-time state")
        st = env.state.all_time
        b = env.batch
        flags = kb.first_run_flags(b.column(k.RUNNER_ID), b.column(k.MEETING_DATE_ID), b.column(k.RUN_COUNT),
                                   st[k.RUNNER_ID], st[k.MEETING_DATE_ID], st[k.RUN_COUNT], k.LEGACY_WHERE_INT_DTYPE)
        return ColumnBlock({k.FIRST_RUN: flags})
