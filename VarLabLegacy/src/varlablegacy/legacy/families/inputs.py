"""Stage 1 (inputs): the batch source of each period, built from V036 + V173 kernels (B1.md §5).

Stage 1 always runs, before planning: legacy keeps every column of ``thisPeriodData`` and the rows define the batch.
Its output schema keys the plan. The family's ``generate`` emits one source node per stage-1 column, so requested info
columns resolve to it.

Period selection reproduces ``PyVarCalculatorService.CalcVariablesStatic`` (lines 108-133): for a resulter, a month
walk over months the state store does not have (``thisPeriodData`` empty -> whole month from the DB), then the final
period ``[run_start, live_end]`` with ``run_start`` = 1st of ``live_start``'s month (resulter) or ``live_start``; the
final period's frame is the converted cell, with plug rows from the DB prepended when ``plug_data_range`` says so
(``_CalcSinglePeriodVariables`` lines 180-186).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
from dateutil.relativedelta import relativedelta

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.db import DbReader, available_columns, database_name, update_cell_sql
from varlablegacy.legacy.adapters.state_store import StateStore
from varlablegacy.legacy.context import RunContext, batch_row_columns
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels.update_cell import (
    assemble_update_cell_months,
    plug_data_range,
    postprocess_update_cell_sql,
    prepend_plug_data,
    rename_update_cell,
)
from varlablegacy.legacy.runconfig import Config

# PyDatabaseConnectorService.py:26: columns forced into the update-cell select when t_updatecell lacks them.
FORCED_UPDATE_CELL_COLUMNS: tuple[str, ...] = ("ra_racenumber", "ra_gradegroup")
UPDATE_CELL_TABLE = "t_updatecell"


@dataclass(frozen=True)
class Period:
    """One ``_CalcSinglePeriodVariables`` call."""

    start: date
    end: date
    kind: str                     # "walk" (month walk, request = all) or "final"
    run_period: timedelta         # legacy runPeriodInDays


def resulter_walk_months(ctx: RunContext, store: StateStore, live_start: date) -> list[Period]:
    """Months legacy's resulter walk computes: from ``GlobalDataStartDate`` to ``live_start`` - 1 month, skipping
    months whose monthly binaries exist (``CalcVariablesStatic`` lines 112-120)."""
    year = k.GLOBAL_DATA_START_YEAR_OZ if ctx.country.name == "OZ" else k.GLOBAL_DATA_START_YEAR
    m, out = date(year, 1, 1), []
    while m <= live_start - relativedelta(months=1):
        end = m + relativedelta(months=1) - timedelta(days=1)
        if not store.period_done(ctx, m, end):
            out.append(Period(m, end, "walk", m - end))      # legacy passes thisRunFromDate - thisRunToDate
        m += relativedelta(months=1)
    return out


def final_period(live_start: date, live_end: date, is_resulter: bool) -> Period:
    return Period(live_start.replace(day=1) if is_resulter else live_start, live_end, "final", live_end - live_start)


class UpdateCellSource:
    """DB side of V036: per-month SQL pulls (legacy SQL text) -> post-process -> assemble -> rename."""

    def __init__(self, db: DbReader, ctx: RunContext, cfg: Config) -> None:
        self.db, self.ctx, self.cfg = db, ctx, cfg
        self.database = database_name(ctx.country, ctx.sport, "master")
        self._forced: tuple[str, ...] | None = None

    def forced_columns(self) -> tuple[str, ...]:
        if self._forced is None:   # legacy asks once per connector instance; the answer is the same each time
            have = available_columns(self.db, self.database, UPDATE_CELL_TABLE)
            self._forced = tuple(c for c in FORCED_UPDATE_CELL_COLUMNS if c not in have)
        return self._forced

    def months(self, start: date, end: date) -> pd.DataFrame:
        """``DatabaseConnectorService.GetUpdateCellData(start, end)`` + ``rename(UpdateCellColumnDictionary)``."""
        frames, m = [], start.replace(day=1)
        forced = self.forced_columns()
        while m <= end:
            m_end = m + relativedelta(months=1) - timedelta(days=1)
            raw = self.db.query(update_cell_sql(m, m_end, forced), self.database)
            frames.append(postprocess_update_cell_sql(raw, retain_empty_columns=self.cfg.retain_empty_columns))
            m += relativedelta(months=1)
        return rename_update_cell(assemble_update_cell_months(frames, start, end), self.cfg.update_cell_mapping)


def build_period_frame(period: Period, cell: pd.DataFrame | None, source: UpdateCellSource) -> pd.DataFrame:
    """``thisPeriodData`` after ``_CalcSinglePeriodVariables`` lines 180-186."""
    if period.kind == "walk" or cell is None or cell.empty:
        if source.ctx.country.name != "UK":
            raise NotImplementedError("non-UK DB periods attach live prices (_AttachLivePrices, V029): not yet ported")
        return source.months(period.start, period.end)
    plug = plug_data_range(period.start, period.end, period.run_period)
    return cell if plug is None else prepend_plug_data(source.months(*plug), cell)


def schema_of(frame: pd.DataFrame) -> dict:
    return dict(zip(frame.columns, frame.dtypes))      # T2 F5: no per-column Series (same mapping, same order)


class InputsFamily:
    """Source nodes for every batch-source column (``call_key`` ``"source"``); ``run`` is never called (the batch source
    is built before planning by the runner). The two columns of the V001 batch-row step (``ra_cou_<starter>``,
    ``ra_numplacespaid``) are stage-2 source nodes; every other column is stage 1."""

    name = "inputs"
    stage = Stage.INPUTS
    ledger_rows = "V036, V173"

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        tail = set(batch_row_columns(ctx.country))
        for c in schema:
            yield Node(name=c, family=self.name, stage=Stage.BASE if c in tail else self.stage,
                       call_key=k.SOURCE_CALL_KEY, params={"dtype": schema[c]})

    def run(self, call: KernelCall, env) -> ColumnBlock:  # pragma: no cover - guarded by the runner
        raise RuntimeError("stage-1 source nodes are materialised before planning")


def request_list(cfg: Config, info_columns: Sequence[str], is_walk: bool) -> tuple[str, ...] | None:
    """``_CalcSinglePeriodVariables`` line 146: ``[]`` for the month walk (calculate all), else
    ``set(AllTimeMetrics + infoColumns + modelVariables)``. Returned in first-appearance order (legacy uses a set;
    order does not affect values: R3)."""
    if is_walk:
        return None
    return tuple(dict.fromkeys(list(cfg.all_time_metrics) + list(info_columns) + list(cfg.variable_list)))
