"""Entry points (ARCHITECTURE §3.8): ``static`` (live-service static and resulter) and ``live``.

``Session`` plays the role of the legacy ``wcfInterface`` instance: run context (``setParams``), plan cache, prior
state held between statics (``endOfPriorPeriod*``), and ``global_data`` (last static output). Single race and batch are
the same call with a different update cell.

Flow of ``static`` = legacy ``wcfInterface.performStaticUpdate`` (lines 227-264) + ``VarCalculatorService
.CalcVariablesStatic`` (lines 108-133):
stage 0 (empty cell, convert, ``RacesToDo``) -> resulter month walk -> final period -> provisional output.

The output holds the produced requested columns only (no NaN columns for unproduced names, that is V033).

Stage 12 (build step S2, ``plan/roll_forward.py``): each walk month and the resulter's final period roll the state
forward; the next period reads the rolled state in memory and, with ``Session.save_state``, the store is written
(monthly after each walk month, intra-month after the final period). Live-service statics do not roll (legacy
``doEndOfPeriodRollUps=False`` returns the prior frames, ``_CalcSinglePeriodVariables`` line 265); the session
keeps its loaded state (DISC-014 withdrawn: probe C05).
A walk whose months are not contiguous with the carried state raises (DISC-015, approved at gate S2-A).

Output archive (build step S3, ``adapters/output_archive.py``): with ``save_state`` and a writable ``ParquetStateStore``
each walk month also writes its exact period output (legacy ``useGlobalBinaries`` periods, Service lines 122,
250-257), keyed by the fingerprint of its stage-1 source frame and the identities of the state it read and wrote
(DISC-016). The final period is never archived. Reuse is ``api.historic``'s (V033).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

import pandas as pd
from dateutil.relativedelta import relativedelta

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.input_reader import InputReader as DbReader
from varlablegacy.legacy.adapters.state_store import PriorState, StateNotAvailable, StateStore
from varlablegacy.legacy.context import RunContext, price_columns
from varlablegacy.legacy.families.base import (
    BaseLevelOneFamily,
    DistanceGroupSplitFamily,
    FirstRunFamily,
    NormalisedPositionFamily,
    TrapPositionFamily,
)
from varlablegacy.legacy.families.competitor import CompetitorFamily
from varlablegacy.legacy.families.days_since import DaysSinceFamily
from varlablegacy.legacy.families.delta import DeltaFamily
from varlablegacy.legacy.families.head_to_head import HeadToHeadFamily
from varlablegacy.legacy.families.historic import HistoricFamily
from varlablegacy.legacy.families.inputs import (
    InputsFamily,
    Period,
    UpdateCellSource,
    build_period_frame,
    final_period,
    request_list,
    resulter_walk_months,
)
from varlablegacy.legacy.families.outcome import OutcomeFamily
from varlablegacy.legacy.families.pending import PENDING
from varlablegacy.legacy.families.price import PriceFamily, legacy_price_request, loop_rename
from varlablegacy.legacy.families.ratings import GPRRatingsFamily, MatchupRatingsFamily, RunRatingsFamily
from varlablegacy.legacy.grammar.registry import Registry
from varlablegacy.legacy.grammar.types import Stage
from varlablegacy.legacy.kernels.date_limits import date_id
from varlablegacy.legacy.kernels.update_cell import convert_update_cell
from varlablegacy.legacy.plan.batch import BatchFrame
from varlablegacy.legacy.plan.output import assemble_output, index_request
from varlablegacy.legacy.plan.planner import PlanCache
from varlablegacy.legacy.plan.roll_forward import carry_state, roll_request
from varlablegacy.legacy.plan.runner import PeriodResult, apply_batch_rows, run_period, schema_of
from varlablegacy.legacy.run_control import (
    cut_to_races,
    empty_global_data,
    is_static_required,
    merge_live_prices,
    races_to_do,
    static_list,
    update_global_data,
)
from varlablegacy.legacy.runconfig import Config

log = logging.getLogger(__name__)


def default_registry() -> Registry:
    """Families registered so far, plus placeholders for TODO ledger rows.

    B1: stage-1 inputs. B2: historic (rows from ``historic_calls.csv``). V001: base level 1, V022 and
    distance-group-split wrappers. V002: trap position. V003: first run. C03: price variables at stage 3 (final
    columns) and stage 11 (live columns not in final). G2: outcome levels 1-3 at stage 4 (+ distance-split rows). G3: days since / last run at stage 5. V017: competitor at stage 7. V018: head-to-head at stage 8.
    V019: delta at stage 9. V030: run ratings at stage 10. V031: match-up ratings at stage 10.
    Within a stage, registration order is generation order."""
    return Registry(families=[InputsFamily(), BaseLevelOneFamily(), NormalisedPositionFamily(Stage.BASE),
                              DistanceGroupSplitFamily(Stage.BASE), TrapPositionFamily(), FirstRunFamily(),
                              PriceFamily(Stage.PRICE_FINAL), OutcomeFamily(), DistanceGroupSplitFamily(Stage.OUTCOME),
                              DaysSinceFamily(), HistoricFamily(), CompetitorFamily(), HeadToHeadFamily(),
                              DeltaFamily(), RunRatingsFamily(), MatchupRatingsFamily(), GPRRatingsFamily(),
                              PriceFamily(Stage.PRICE_LIVE)],
                    pending=PENDING)


def registry_through(stage: Stage, registry: Registry | None = None) -> Registry:
    """The default registry (or ``registry``) cut to the families of stages ``<= stage``: the chain up to that stage,
    e.g. legacy's end-of-``CalcBaseVariables`` frame for ``Stage.BASE`` (later stages may rewrite columns, C03)."""
    reg = registry or default_registry()
    return Registry(families=[f for f in reg.families if f.stage <= stage], pending=reg.pending)


@dataclass
class Session:
    ctx: RunContext
    store: StateStore
    db: DbReader
    live_start: date
    live_end: date
    is_resulter: bool
    registry: Registry = field(default_factory=default_registry)
    plan_cache: PlanCache = field(default_factory=PlanCache)
    global_data: pd.DataFrame = field(default_factory=empty_global_data)
    state: PriorState | None = None
    save_state: bool = True          # stage 12 writes the store; False = carry in memory only (read-only stores)
    state_end: date | None = None    # end of the period the in-memory state was rolled to (None: loaded state)
    state_identity: str | None = None      # store identity of the in-memory state (S3 archive key), when known

    def __post_init__(self) -> None:
        # legacy builds its config with isPostRace = isResulter (wcfInterface.py:87): a resulter session uses the
        # post-race config (InfoColumns gain ru_position/ru_nap/ru_nfp/ru_floorspeed + final prices,
        # Utils.py:861; US/OZ tote mapping and _xxx_ -> _fin_ variable names). Found in V033a.
        if self.ctx.is_post_race != self.is_resulter:
            self.ctx = replace(self.ctx, is_post_race=self.is_resulter)
        self.cfg = Config(self.ctx)
        self.source = UpdateCellSource(self.db, self.ctx, self.cfg)
        self._live_registries: dict[tuple[str, ...], Registry] = {}

    def live_registry(self, columns: tuple[str, ...]) -> Registry:
        """One live registry per loop-renamed column list (its plans stay cached in ``plan_cache``)."""
        if columns not in self._live_registries:
            self._live_registries[columns] = live_registry(columns)
        return self._live_registries[columns]


@dataclass
class StaticResult:
    required: bool
    message: str = ""
    races: tuple = ()
    output: pd.DataFrame | None = None
    periods: list[PeriodResult] = field(default_factory=list)

    @property
    def final(self) -> PeriodResult | None:
        return self.periods[-1] if self.periods else None

    @property
    def missing(self) -> tuple[str, ...]:
        return self.final.plan.missing if self.final else ()

    @property
    def not_yet_ported(self) -> tuple[str, ...]:
        return self.final.plan.not_yet_ported if self.final else ()


def _state(session: Session, run_start: date) -> PriorState:
    """Legacy loads the prior frames on the first period whose passed-in frames are all empty (Service line 152).

    DISC-015 (approved 2026-11-30, gate S2-A decision 4): a state rolled in memory must end the day before
    ``run_start``. Legacy carries it across months the walk skipped (a month is missing, the next exists, the one
    after is missing), silently computing from a state one month stale; here that raises."""
    if session.state is None:
        session.state = session.store.load(session.ctx, run_start, intramonth=not session.is_resulter)
        session.state_end = None
        version = getattr(session.store, "version", None)
        session.state_identity = (version(session.ctx, run_start, intramonth=not session.is_resulter)
                                  if version is not None else None)
    elif session.state_end is not None and session.state_end + timedelta(days=1) != run_start:
        raise StateNotAvailable(f"DISC-015: the in-memory state was rolled to {session.state_end}, but the next period "
                                f"starts {run_start}: a month in between was skipped by the walk")
    return session.state


def _roll(session: Session, result: PeriodResult, prior: PriorState, final: bool) -> None:
    """Stage 12 (S2): the rolled state becomes the session's state; written when ``save_state``."""
    session.state = carry_state(result, prior, session.registry, session.ctx, final=final,
                                store=session.store if session.save_state else None)
    session.state_end = result.period.end
    identity = getattr(session.store, "period_identity", None)
    session.state_identity = (identity(session.ctx, (result.period.start, result.period.end))
                              if session.save_state and not final and identity is not None else None)


def static(session: Session, update_cell: pd.DataFrame, is_static_from_live_update: bool = False,
           races: tuple = ()) -> StaticResult:
    if update_cell.empty:
        return StaticResult(required=False, message=k.EMPTY_UPDATE_CELL_MESSAGE)
    cell = convert_update_cell(update_cell, session.cfg.update_cell_mapping)
    if not is_static_from_live_update:
        decision = races_to_do(session.global_data, cell, session.cfg.update_cell_groups)
        if not decision.required:
            return StaticResult(required=False)
        races = decision.races
    # ModelService.CalcVariablesStatic (PyModelService.py:137): info = set(InfoColumns + cell columns); order is
    # irrelevant to values (legacy uses a set)
    info_columns = list(dict.fromkeys(list(session.cfg.info_columns) + list(cell.columns)))
    cell = cut_to_races(cell, races)

    out = StaticResult(required=True, races=tuple(races))
    periods = resulter_walk_months(session.ctx, session.store, session.live_start) if session.is_resulter else []
    for p in periods:
        st = _state(session, p.start)
        frame = build_period_frame(p, None, session.source)
        out.periods.append(run_period(session.registry, session.plan_cache, session.ctx, session.cfg, p, frame,
                                      request_list(session.cfg, (), is_walk=True), st, db=session.db, batch_rows=True))
        _roll(session, out.periods[-1], st, final=False)
    fp = final_period(session.live_start, session.live_end, session.is_resulter)
    st = _state(session, fp.start)
    frame = build_period_frame(fp, cell, session.source)
    request = request_list(session.cfg, info_columns, is_walk=False)
    # V033a: legacy's final frame always holds the index fields it can make (e.g. ra_distancegroup, V001), and
    # PrepareDataFrameToReturn keeps them; a resulter also needs what stage 12 rolls (S2)
    def extend(plan):
        extra = index_request(plan)
        return extra + roll_request(plan, request, session.ctx) if session.is_resulter else extra
    res = run_period(session.registry, session.plan_cache, session.ctx, session.cfg, fp, frame, request, st,
                     db=session.db, batch_rows=True, extend_request=extend)
    out.periods.append(res)
    if session.is_resulter:
        _roll(session, res, st, final=True)
    # V033a: legacy PrepareDataFrameToReturn (Service:136, screenFirstRunElements=False) + the window cut (line 138)
    out.output = assemble_output(res.batch, info_columns, list(session.cfg.variable_list), session.live_start,
                                 session.live_end)
    if not session.is_resulter:
        session.global_data = update_global_data(session.global_data, out.output)
    return out


@dataclass
class HistoricResult:
    """``ModelService.CalcVariablesHistoric`` (V033b). ``periods``: the months computed (reused months are not);
    ``reused``: months served from the output archive (S3); ``variables``: legacy's ``variables.csv`` content
    ``(name, is_info)`` when the run ends on a month end (S4: returned, not written)."""

    output: pd.DataFrame
    periods: list[PeriodResult] = field(default_factory=list)
    reused: list[tuple[date, date]] = field(default_factory=list)
    variables: list[tuple[str, bool]] | None = None


def historic_months(run_start: date, run_end: date) -> list[Period]:
    """``CalcVariablesHistoric`` lines 46-50: calendar months from ``run_start``'s month to ``run_end``."""
    out, m = [], run_start.replace(day=1)
    while m <= run_end:
        end = m + relativedelta(months=1) - timedelta(days=1)
        out.append(Period(m, end, "walk", m - end))
        m = end + timedelta(days=1)
    return out


def _require_committed(session: Session, month_start: date) -> None:
    """Gate A decision 4 (human 2026-12-01, reading approved 2026-12-02): a historic month needs its prior state
    committed in the store (the month before it is done); legacy's start month needs none. Otherwise refused: the
    resulter commits months."""
    year = k.GLOBAL_DATA_START_YEAR_OZ if session.ctx.country.name == "OZ" else k.GLOBAL_DATA_START_YEAR
    if month_start <= date(year, 1, 1):
        return
    prev_end = month_start - timedelta(days=1)
    if not session.store.period_done(session.ctx, prev_end.replace(day=1), prev_end):
        raise StateNotAvailable(f"historic: the state before {month_start} is not committed in the store (month "
                                f"{prev_end:%Y-%m} not done); run the resulter for it first")


def historic(session: Session, run_start: date, run_end: date, info: Sequence[str] = (),
             model: Sequence[str] = ()) -> HistoricResult:
    """The modelling path (ARCHITECTURE §3.8; V033b): legacy ``ModelService.CalcVariablesHistoric`` (``PyModelService
    .py:127``) + ``VarCalculatorService.CalcVariablesHistoric`` (Service 40-55), reached via ``RacingModelDriver
    .GetOrCalculateVariables`` with the post-race config (build the session with ``is_resulter=True``).

    - ``info``: ``[]`` stays ``[]``; else ``set(InfoColumns + info)``. ``model == []`` is calculate-all.
    - Each calendar month is a walk month (same flags as the resulter walk, Service line 122): calculate-all from the
      carried state, rolled forward in memory only. The store is read, never written (gate A decision 4); a month
      whose prior state is not committed is refused.
    - VarLabLegacy copy: the output archive and the ``t_varrecords*`` path are not copied (docs/COPY_MANIFEST.md).
    - Per month ``PrepareDataFrameToReturn(screenFirstRunElements=True)``; months concatenated (``ignore_index``) and
      cut to ``[run_start, run_end]`` (labels kept)."""
    from varlablegacy.legacy.plan.output import assemble_historic_period

    if not session.is_resulter:
        raise ValueError("historic runs use the post-race config (RacingModelDriver: isPostRace=True); "
                         "build the Session with is_resulter=True")
    ctx, cfg = session.ctx, session.cfg
    info_req = [] if not info else list(dict.fromkeys(list(cfg.info_columns) + list(info)))
    model = list(model)
    targets = set(cfg.update_cell_mapping.values())
    months = historic_months(run_start, run_end)
    out = HistoricResult(output=pd.DataFrame())
    frames, carried = [], None
    for i, p in enumerate(months):
        last = i == len(months) - 1
        if carried is None:
            _require_committed(session, p.start)
        frame = build_period_frame(p, None, session.source)
        st = carried if carried is not None else session.store.load(ctx, p.start, intramonth=False)
        res = run_period(session.registry, session.plan_cache, ctx, cfg, p, frame, None, st, db=session.db,
                         batch_rows=True)
        # L3 (final checkpoint, human 2026-12-03): the last month's rolled state has no reader, so it is not built
        carried = None if last else carry_state(res, st, session.registry, ctx, final=False, store=None)
        batch, plan = res.batch, res.plan
        out.periods.append(res)
        # legacy pickles a computed month's results with V173 in place (Service 250-257) before assembling it
        df, variables = assemble_historic_period(batch, plan, ctx, (p.start, p.end), info_req, model, None, targets,
                                                 write_variable_list=last and p.end == run_end,
                                                 optimise_results=True,
                                                 retain_empty_columns=cfg.retain_empty_columns)
        if variables is not None:
            out.variables = variables
        frames.append(df)
    whole = pd.concat(frames, axis=0, ignore_index=True)
    d = whole[k.MEETING_DATE_ID]
    out.output = whole.loc[((d >= date_id(run_start)) & (d <= date_id(run_end))).to_numpy()]
    return out


@dataclass
class LiveResult:
    """``performLiveUpdate`` up to the variables. ``output`` is legacy's ``CalcVariablesPrice`` result: the race's
    static rows with live prices and the live price variables (recomputed in place, plus new columns ``added``)."""

    static_required: bool
    message: str = ""
    races: tuple = ()
    output: pd.DataFrame | None = None
    added: tuple[str, ...] = ()
    static: StaticResult | None = None
    period: PeriodResult | None = None


def live(session: Session, update_cell: pd.DataFrame, loop: str = k.LIVE_UPDATE_LOOP) -> LiveResult:
    """Live update = legacy ``wcfInterface.performLiveUpdate`` lines 111-148 (the variables; lines, tickets and bets
    after line 150 are later tranches) + ``VarCalculatorService.CalcVariablesPrice`` (lines 102-107).

    1. Empty cell: legacy's message (it also requires bank and strategy cells, which only the betting part reads).
    2. Convert the cell (V036); the race's rows of ``session.global_data``.
    3. Line-up changed (``isStaticRequired``): a static on those races with the static list of columns, no prices.
    4. Else live prices merged into the static rows, then the price family with the loop-renamed live columns and
       legacy's request (price names among the info and model columns, live price columns excluded), matched as legacy
       matches it (substring rule, ``legacy_price_request``). Existing price columns are recomputed in place."""
    if update_cell.empty:
        return LiveResult(static_required=False, message=k.EMPTY_LIVE_CELL_MESSAGE)
    cfg, ctx = session.cfg, session.ctx
    cell = convert_update_cell(update_cell, cfg.update_cell_mapping)
    local = session.global_data[session.global_data[k.RACE_ID].isin(cell[k.RACE_ID].unique())].copy()
    decision = is_static_required(local, cell, cfg.update_cell_groups)
    if decision.required:
        res = static(session, cell[static_list(cfg.update_cell_mapping, cfg.update_cell_groups, session.is_resulter)],
                     is_static_from_live_update=True, races=decision.races)
        return LiveResult(static_required=True, message=res.message, races=decision.races, static=res)
    frame = merge_live_prices(local, cell, cfg.update_cell_groups)
    live_columns = price_columns(ctx.country, ctx.sport, final=False)
    request = [loop_rename(x, loop) for x in list(cell.columns) + list(cfg.variable_list)
               if x.startswith(k.PRICE_VARIABLE_PREFIXES) and x not in live_columns]
    columns = tuple(loop_rename(x, loop) for x in live_columns)
    registry = session.live_registry(columns)
    family = registry.family(_LIVE_PRICE_FAMILY)
    layout = family.layout(frame.columns, ctx)
    wanted = legacy_price_request(layout, request) if layout is not None else []
    period = final_period(session.live_start, session.live_end, session.is_resulter)
    res = run_period(registry, session.plan_cache, ctx, cfg, period, frame, wanted, None, db=session.db,
                     narrow_batch=True)
    # T2 F5: the batch holds only what the price plan reads; attach its results to the merged frame once (recomputed
    # columns replaced in place, new ones appended in plan order: the column order the whole-frame batch produced)
    written = {o for call in res.plan.calls if call.call_key != k.SOURCE_CALL_KEY for o in call.outputs}
    produced = [c for c in res.batch.columns if c in written]
    out = frame.reset_index(drop=True)
    replaced = [c for c in produced if c in out.columns]
    if replaced:
        out[replaced] = pd.DataFrame({c: res.batch.column(c) for c in replaced})
    new = [c for c in produced if c not in frame.columns]
    if new:
        out = pd.concat([out, pd.DataFrame({c: res.batch.column(c) for c in new})], axis=1)
    return LiveResult(static_required=False, output=out, added=tuple(c for c in out.columns if c not in frame.columns),
                      period=res)


_LIVE_PRICE_FAMILY = "price_live_update"


def live_registry(columns: tuple[str, ...]) -> Registry:
    """Registry of the live update: stage-1 sources (the merged frame) and the price family with ``columns``."""
    return Registry(families=[InputsFamily(), PriceFamily(Stage.PRICE_LIVE, columns=columns,
                                                          name=_LIVE_PRICE_FAMILY)])
