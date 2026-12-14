"""Stage 12: roll the prior state forward after a period (build step S2, ``docs/migration/build/S2.md``).

Legacy: ``PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (lines 140-265) with ``doEndOfPeriodRollUps``:
the end-of-period aggregates (``PyVarCalculatorStatic.py:CalcHistoricVariables`` lines 329-331), the competitor
aggregates (``CalcCompetitorVariables`` lines 892-897), the end-of-period all-time frame
(``Utils.py:ExtendAllTimeData``, line 227), then the V034 date limits (lines 244-247). V173 is applied by the store
on the written copy only (``ParquetStateStore.save``).

Runs on a finished :class:`~varlablegacy.legacy.plan.runner.PeriodResult`, not as planner nodes: it produces state, not batch
columns. The kernels are the DONE ones (V012 ``calc_end_of_period_historic_variables``, V035
``extend_all_time_data``, V034 ``apply_date_limits``); this module only assembles their inputs from the period's
batch and the historic / competitor families' kept results (``PeriodResult.scratch``), in legacy's call order.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.state_store import PriorState
from varlablegacy.legacy.context import RunContext, all_time_columns
from varlablegacy.legacy.grammar.registry import Registry
from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.kernels import competitor as ck
from varlablegacy.legacy.kernels.all_time import extend_all_time_data
from varlablegacy.legacy.kernels.date_limits import apply_date_limits, apply_date_limits_list
from varlablegacy.legacy.plan.runner import PeriodResult

HISTORIC_FAMILY = "historic"
_PAIR_SUFFIXES = (k.COMPETITOR_KEY_SUFFIX, ck.BEAT_SUFFIX, ck.LOST_SUFFIX)
COMPETITOR_FAMILY = "competitor"


@dataclass
class RolledState:
    """The three state frames legacy returns from a rolling period (``endOfThisPeriod*``)."""

    all_time: pd.DataFrame
    aggregates: pd.DataFrame
    competitor_aggregates: list[pd.DataFrame]

    def frames(self) -> dict[str, object]:
        """For ``StateStore.save``. The competitor list is this object's own list (V173 replaces its elements in
        place, as legacy's ``OptimiseDataFrames`` does)."""
        return {k.STATE_ALLTIME: self.all_time, k.STATE_AGGREGATES: self.aggregates,
                k.STATE_COMPETITOR_AGGREGATES: self.competitor_aggregates}

    def as_prior(self, source: str) -> PriorState:
        """The in-memory state the next period of the same run reads (legacy passes these frames on)."""
        frames = self.frames()
        return PriorState({c: (lambda c=c: frames[c]) for c in frames}, source=source)


def _kept_results(result: PeriodResult, registry: Registry, family: str) -> list[eng.PriorTotalsResult]:
    """The family's ``PriorTotalsResult`` per call row, in legacy order (the order of the family's call table: legacy
    appends results as it runs the rows, order by order). Column order of the rolled frames follows from it."""
    kept = {key: v for key, v in result.scratch.get(family, {}).items() if isinstance(v, eng.PriorTotalsResult)}
    order = [c.row_id for c in registry.family(family).calls]
    return [kept[r] for r in order if r in kept]


def roll_aggregates(result: PeriodResult, prior: pd.DataFrame, registry: Registry) -> pd.DataFrame:
    """V012 (historic): ``_CalcEndOfPeriodHistoricVariables(prior, thisPeriodData, results, elements, Straight)``,
    elements = every element but Day and Run whose key is a batch column."""
    results = _kept_results(result, registry, HISTORIC_FAMILY)
    batch = result.batch
    elements = [e for e in eng.all_elements(exclude=k.END_OF_PERIOD_EXCLUDED_ELEMENTS)
                if eng.element_key(e) in batch]
    sum_m, count_m, max_m, min_m = eng.end_of_period_metric_lists(results)
    sources = {"_".join(m.split("_")[2:]) for m in sum_m + count_m + max_m + min_m}
    keys = [eng.element_key(e) for e in eng.all_elements() if eng.element_key(e) in batch]
    cols = list(dict.fromkeys(keys + [k.MEETING_DATE_ID] + [c for c in batch.columns if c in sources]))
    data = batch.to_frame([c for c in cols if c in batch])
    return eng.calc_end_of_period_historic_variables(prior, data, results, elements, result.period.start,
                                                     result.period.end, k.CALC_STRAIGHT)


def roll_competitor_aggregates(result: PeriodResult, prior: Sequence[pd.DataFrame], registry: Registry,
                               ctx: RunContext) -> list[pd.DataFrame]:
    """V012 (competitor): one frame per competitor call row's primary element, in call-table order (legacy: jockey
    for harness, runner, trainer), each from the prior frame holding that element's key (``[]`` -> empty)."""
    fam = registry.family(COMPETITOR_FAMILY)
    results = _kept_results(result, registry, COMPETITOR_FAMILY)
    if not results:
        return []
    sum_m, count_m, max_m, min_m = eng.end_of_period_metric_lists(results)
    from varlablegacy.legacy.families.competitor import base_metric
    from varlablegacy.legacy.families.historic import metric_source

    # pair metric sources (``<m>_{comp,beat,lost}``); the forced ``rw0_max_me_race_date_id`` reads the date,
    # which ``pair_data`` carries as a grouping key
    sources = {metric_source(m) for m in sum_m + count_m + max_m + min_m}
    wanted = {base_metric(x) for x in sources if x.endswith(_PAIR_SUFFIXES)}
    pair = fam.pair_plan(list(result.batch.columns), ctx)
    env = _ScratchEnv(result)
    out = []
    for row in fam.calls:
        if row.sports and ctx.sport.name not in row.sports:
            continue
        rp = fam.row_plan(row, pair, ctx)
        if rp is None:
            continue
        pk = eng.element_key(row.primary)
        data = fam.pair_data(rp, wanted, env)
        p = [x for x in prior if pk in x.index.names][0] if len(prior) else pd.DataFrame()
        out.append(eng.calc_end_of_period_historic_variables(p, data, results, [row.primary], result.period.start,
                                                             result.period.end, k.CALC_COMPETITOR))
    return out


class _ScratchEnv:
    """The parts of ``RunEnv`` that ``CompetitorFamily.pair_data`` reads (batch and the family scratch)."""

    def __init__(self, result: PeriodResult) -> None:
        self.batch = result.batch
        self.scratch = result.scratch


def roll_all_time(result: PeriodResult, prior: pd.DataFrame, ctx: RunContext) -> pd.DataFrame:
    """V035 end-of-period all-time frame: ``ExtendAllTimeData(element keys + AllTimeMetrics)``. The joined result
    columns of legacy are batch columns here (the families gathered them to rows), so no result list is joined."""
    wanted = all_time_columns(ctx.country, ctx.sport)
    this_period = result.batch.to_frame([c for c in result.batch.columns if c in set(wanted)])
    return extend_all_time_data(prior, this_period, [], result.period.start, result.period.end, wanted,
                                k.MEETING_DATE_ID)


def roll_forward(result: PeriodResult, prior: PriorState, registry: Registry, ctx: RunContext) -> RolledState:
    """The rolled state before V034 (what legacy writes as the intra-month state)."""
    return RolledState(all_time=roll_all_time(result, prior.all_time, ctx),
                       aggregates=roll_aggregates(result, prior.aggregates, registry),
                       competitor_aggregates=roll_competitor_aggregates(result, prior.competitor_aggregates,
                                                                        registry, ctx))


_KIND_AGG = {"sum": k.AGG_SUM, "count": k.AGG_COUNT, "max": k.AGG_MAX, "min": k.AGG_MIN}


def roll_request(plan, request: Sequence[str], ctx: RunContext) -> list[str]:
    """What a rolling period must compute beyond its request, so that stage 12 sees legacy's period frame:

    - the all-time columns (element keys + AllTimeMetrics; e.g. ``ra_distancegroup``, a derived key the request may not
      need) that the plan can produce;
    - the historic / competitor aggregate metrics legacy's request filter selects (``_AddPriorTotals`` lines 1220-1223:
      substring match on the dot-joined request, ``agg_engine._requested``). Legacy rolls forward the union of the
      metric lists it computed, and the filter selects more than the requested values need (S2 build, C01: 18
      aggregate and 4 competitor metrics). Requested values are unchanged; the plan only produces more.

    The calculate-all walk (request ``None``) needs nothing."""
    table = plan.table
    joined = ".".join(request) + "."
    out = [c for c in all_time_columns(ctx.country, ctx.sport) if c in table.nodes]
    for nd in table.order:
        if nd.family not in (HISTORIC_FAMILY, COMPETITOR_FAMILY):
            continue
        agg = _KIND_AGG.get(nd.params.get("kind"))
        if agg is None or table.nodes.get(nd.name) is not nd:
            continue
        if eng._requested([nd.params["metric"]], nd.params["label"], joined, agg):
            out.append(nd.name)
    return list(dict.fromkeys(out))


def _limit_all_time(df: pd.DataFrame, run_start: date) -> pd.DataFrame:
    return apply_date_limits(df, run_start, k.MAX_DAYS_IN_ALL_TIME_DATA, k.MEETING_DATE_ID)


def _limit_aggs(df: pd.DataFrame, run_start: date) -> pd.DataFrame:
    return apply_date_limits(df, run_start, k.MAX_DAYS_IN_AGGREGATE_HISTORY, k.END_OF_PERIOD_FORCED_MAX_METRIC)


def _limit_comp(frames: list[pd.DataFrame], run_start: date) -> list[pd.DataFrame]:
    return apply_date_limits_list(frames, run_start, k.MAX_DAYS_IN_AGGREGATE_HISTORY,
                                  k.END_OF_PERIOD_FORCED_MAX_METRIC)


def carry_state(result: PeriodResult, prior: PriorState, registry: Registry, ctx: RunContext, *, final: bool,
                store=None) -> PriorState:
    """Stage 12 of a rolling period: the state the next period reads, and (with ``store``) the write.

    Legacy order (``_CalcSinglePeriodVariables`` lines 233-261):
    - walk month (``final=False``): V034 on the rolled frames, then the monthly write;
    - resulter final period (``final=True``): the intra-month write of the rolled frames, then V034.
    V173 copies the all-time and aggregates frames for the write (the carried ones keep their dtypes) but replaces the
    competitor list's frames in place, so the carried competitor frames are the optimised ones in both orders.

    Without ``store`` (sessions on a read-only reference store, e.g. the parity tests on ``LegacyBinaryStore``), each
    frame is rolled lazily on first access, in the same order, and nothing is written. A frame whose family is not in
    ``registry`` (a cut-down test registry) then raises ``StateNotAvailable`` on access; with ``store`` it raises at
    once (an incomplete state is never written)."""
    from varlablegacy.legacy.adapters.state_store import StateNotAvailable
    from varlablegacy.legacy.context import Country
    from varlablegacy.legacy.kernels.dtypes import optimise_dataframes

    start = result.period.start
    retain = ctx.country == Country.OZ or k.RETAIN_EMPTY_COLUMNS   # VarLabLegacy: constants
    label = f"rolled {start}..{result.period.end}"

    def comp_pre() -> list[pd.DataFrame]:
        try:
            registry.family(COMPETITOR_FAMILY)
        except KeyError:
            raise StateNotAvailable(f"{label}: no competitor family in the registry") from None
        return roll_competitor_aggregates(result, prior.competitor_aggregates, registry, ctx)

    def aggs_pre() -> pd.DataFrame:
        try:
            registry.family(HISTORIC_FAMILY)
        except KeyError:
            raise StateNotAvailable(f"{label}: no historic family in the registry") from None
        return roll_aggregates(result, prior.aggregates, registry)

    if store is not None:
        rolled = RolledState(roll_all_time(result, prior.all_time, ctx), aggs_pre(), comp_pre())
        if final:
            store.save(ctx, rolled.frames(), "intramonth")            # V173 in place on the competitor list
            carried = RolledState(_limit_all_time(rolled.all_time, start), _limit_aggs(rolled.aggregates, start),
                                  _limit_comp(rolled.competitor_aggregates, start))
        else:
            carried = RolledState(_limit_all_time(rolled.all_time, start), _limit_aggs(rolled.aggregates, start),
                                  _limit_comp(rolled.competitor_aggregates, start))
            store.save(ctx, carried.frames(), "monthly", (start, result.period.end))
        return carried.as_prior(label)

    def comp_carried() -> list[pd.DataFrame]:
        if final:
            return _limit_comp(optimise_dataframes(comp_pre(), retain_empty_columns=retain), start)
        return optimise_dataframes(_limit_comp(comp_pre(), start), retain_empty_columns=retain)

    loaders = {k.STATE_ALLTIME: lambda: _limit_all_time(roll_all_time(result, prior.all_time, ctx), start),
               k.STATE_AGGREGATES: lambda: _limit_aggs(aggs_pre(), start),
               k.STATE_COMPETITOR_AGGREGATES: comp_carried}
    return PriorState(loaders, source=label)


def apply_state_limits(state: RolledState, run_start: date) -> RolledState:
    """V034 (legacy lines 244-247): all-time by ``MaxDaysInAllTimeData`` on the meeting date, aggregates and
    competitor aggregates by ``MaxDaysInAggregateHistory`` on ``rw0_max_me_race_date_id``."""
    agg_col = k.END_OF_PERIOD_FORCED_MAX_METRIC
    return RolledState(
        all_time=apply_date_limits(state.all_time, run_start, k.MAX_DAYS_IN_ALL_TIME_DATA, k.MEETING_DATE_ID),
        aggregates=apply_date_limits(state.aggregates, run_start, k.MAX_DAYS_IN_AGGREGATE_HISTORY, agg_col),
        competitor_aggregates=apply_date_limits_list(state.competitor_aggregates, run_start,
                                                     k.MAX_DAYS_IN_AGGREGATE_HISTORY, agg_col))
