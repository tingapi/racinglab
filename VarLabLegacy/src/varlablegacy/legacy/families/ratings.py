"""Ratings families at stage 10 (``RATINGS``): run ratings (V030, ``<h-label>_rw<hl>_runrate_<base>``,
this docstring), match-up ratings (V031, ``MatchupRatingsFamily`` below) and GPR ratings (V032,
``GPRRatingsFamily``, redesigned under DISC-013).

Legacy ``PyVarCalculator/PyVarCalculatorRatings.py:CalcRatingsVariables`` (27-64, run branch),
``CalcRunRatingsVariables`` (66-80), ``_CalcRunRatings`` (136-179). Spec card ``docs/migration/variables/V030.md``.

- Fit configuration per sport: ``config/run_ratings_calls.csv`` (dimensions, half-life, history cap, LSMR tolerance,
  shrink cap; legacy ``_CalcRunRatings:144-151``). Base variables per country: ``config/run_ratings_base_vars.csv``
  (legacy's calculate-all default list, ``Ratings:72``). A node is generated for every (dimension, base var) whose
  base var is an all-time column present in the schema (legacy skips base vars missing from the all-time frame).
  Calculate-all therefore produces legacy's default list; a request selects nodes, and all dimensions of a base var
  come from one solve (legacy computes all five and returns the requested ones later).
- Run: the all-time frame (V035 kernel, prior all-time state + this period's batch rows, only the columns the fit
  reads), the legacy row filter, one fit per day of the period (``kernels.run_ratings``), results gathered to the
  batch rows on (date, race, runner). Rows without a rating stay NaN (legacy join in ``PrepareDataFrameToReturn``).
- The per-date work (system, solve, result frame) runs in the process-wide ratings pool on arrays shared once per
  call (T3 R1, ``plan/ratings_pool.py``, ``families/ratings_tasks.py``); ``NEWCALC_RATINGS_WORKERS`` caps the pool
  (``1`` = in process). The first V030 / V031 call of a period submits every V030 / V031 call whose inputs are ready,
  so all their dates share one queue (``_take_pending``).
- The ratings memo cache (``Binaries\\Variables\\Ratings\\RunRatings\\...``) is not ported here: pure memoisation of
  this output, part of the state-store design (D2).
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field
from importlib import resources

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.context import RunContext, all_time_columns
from varlablegacy.legacy.families.historic import gather_to_rows
from varlablegacy.legacy.families.ratings_tasks import mu_date, mu_date_task, rr_date, rr_date_task
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.kernels.all_time import extend_all_time_data
from varlablegacy.legacy.kernels.date_limits import date_id
from varlablegacy.legacy.kernels.gpr_ratings import GPRRatingsSpec, gpr_pairs
from varlablegacy.legacy.kernels.gpr_ratings import assemble as gpr_assemble
from varlablegacy.legacy.kernels.gpr_ratings import prepare_systems as gpr_prepare_systems
from varlablegacy.legacy.kernels.gpr_ratings import solve_task as gpr_solve_task
from varlablegacy.legacy.kernels.matchup_ratings import MatchupRatingsSpec, PairIndex, RatingPairs, rating_pairs
from varlablegacy.legacy.kernels.matchup_ratings import assemble_frames as mu_assemble_frames
from varlablegacy.legacy.kernels.matchup_ratings import current_run_date_id as mu_current_run_date_id
from varlablegacy.legacy.kernels.run_ratings import (
    RatingFrame,
    RunRatingsSpec,
    assemble_frames,
    current_run_date_id,
    period_date_ids,
    rating_rows,
)
from varlablegacy.legacy.plan.ratings_pool import SharedArrays, get_pool, ratings_workers
from varlablegacy.legacy.runconfig import Config

RUN_RATINGS_CALL_COLUMNS = ("row_id", "dimensions", "half_life", "max_days_hist", "tolerance", "shrink_cap", "center",
                            "recency_weight_obs", "sports")
JOIN_FIELDS = (k.MEETING_DATE_ID, k.RACE_ID, k.RUNNER_ID)


@dataclass(frozen=True)
class RunRatingsCall:
    row_id: str
    dimensions: tuple[tuple[str, ...], ...]          # element names per dimension, e.g. ('Track', 'Distance', 'Trap')
    half_life: int
    max_days_hist: int
    tolerance: float
    shrink_cap: float
    center: bool
    recency_weight_obs: bool
    sports: tuple[str, ...]

    def spec(self) -> RunRatingsSpec:
        return RunRatingsSpec(
            dimensions=tuple(tuple(eng.element_key(e) for e in dim) for dim in self.dimensions),
            labels=tuple(eng.variable_label(list(dim), True) for dim in self.dimensions),
            join_fields=JOIN_FIELDS, half_life=self.half_life, max_days_hist=self.max_days_hist,
            tolerance=self.tolerance, shrink_cap=self.shrink_cap, center=self.center,
            recency_weight_obs=self.recency_weight_obs)


def _read_config(name: str) -> list[dict]:
    text = resources.files("varlablegacy.legacy.config").joinpath(name).read_text(encoding="utf-8")
    return list(csv.DictReader(text.splitlines()))


def load_run_ratings_calls() -> tuple[RunRatingsCall, ...]:
    """``config/run_ratings_calls.csv``: dimensions ``/``-separated, a composite dimension ``+``-joined."""
    rows = _read_config("run_ratings_calls.csv")
    if rows and tuple(rows[0].keys()) != RUN_RATINGS_CALL_COLUMNS:
        raise ValueError("unexpected run_ratings_calls.csv header")

    def flag(v: str) -> bool:
        if v not in ("True", "False"):
            raise ValueError(f"not a flag: {v}")
        return v == "True"
    return tuple(RunRatingsCall(
        r["row_id"], tuple(tuple(d.split("+")) for d in r["dimensions"].split("/") if d), int(r["half_life"]),
        int(r["max_days_hist"]), float(r["tolerance"]), float(r["shrink_cap"]), flag(r["center"]),
        flag(r["recency_weight_obs"]), tuple(x for x in r["sports"].split("/") if x)) for r in rows)


def run_ratings_base_vars(country: str) -> tuple[str, ...]:
    """``config/run_ratings_base_vars.csv``: legacy's default base variables for a country, in legacy order."""
    return tuple(r["base_var"] for r in _read_config("run_ratings_base_vars.csv") if r["country"] == country)


@dataclass
class _Pending:
    """One ratings call's submitted per-date work (T3 R1): per result key, the tasks' futures (pool) or results (in
    process), in date order; the shared arrays are released at collection."""

    results: dict[str, list] = field(default_factory=dict)
    shared: SharedArrays | None = None

    def frames(self, key: str) -> list[pd.DataFrame]:
        out = []
        for r in self.results.get(key, []):
            frame = r.result() if isinstance(r, Future) else r
            if frame is not None:
                out.append(frame)
        return out

    def close(self) -> None:
        if self.shared is not None:
            for r in (r for rs in self.results.values() for r in rs):
                if isinstance(r, Future):
                    r.cancel()
            self.shared.close()
            self.shared = None


def _submit_dates(units: dict[str, tuple], dates: Sequence[int], local_fn, task_fn, task_args) -> _Pending:
    """Per unit (result key -> (object holding the arrays, ...)), one task per date: in the pool when there is more
    than one task and every array is shareable, else in process (same functions, same arrays)."""
    n_tasks = len(units) * len(dates)
    pending = _Pending()
    arrays = {key: unit[0].arrays() for key, unit in units.items()}
    parallel = ratings_workers(n_tasks) > 1 and all(SharedArrays.shareable(a) for d in arrays.values()
                                                    for a in d.values())
    if not parallel:
        for key, unit in units.items():
            pending.results[key] = [local_fn(unit[0], int(d)) for d in dates]
        return pending
    pending.shared = SharedArrays()
    pool = get_pool()
    try:
        for key, unit in units.items():
            refs = pending.shared.put_all(arrays[key])
            pending.results[key] = [pool.submit(task_fn, task_args(refs, unit, int(d))) for d in dates]
    except BaseException:
        pending.close()
        raise
    return pending


PREFETCH_FAMILIES = ("run_ratings", "matchup_ratings")


def _take_pending(family, call: KernelCall, env) -> _Pending:
    """The call's pending work: prefetched by an earlier ratings call of this period, or submitted now. The first
    V030 / V031 call of a period submits every V030 / V031 call of the plan whose inputs are already in the batch
    (``env.plan`` / ``env.registry``; T3 R1), so their dates share the pool's queue."""
    store = env.scratch.setdefault("_ratings_pending", {})
    plan, registry = getattr(env, "plan", None), getattr(env, "registry", None)
    if plan is not None and registry is not None and not store.get("_prefetched"):
        store["_prefetched"] = True
        have = set(env.batch.columns)
        for c in plan.calls:
            if (c.family in PREFETCH_FAMILIES and c.stage == Stage.RATINGS and (c.family, c.call_key) not in store
                    and all(i in have for nd in c.nodes for i in nd.inputs)):
                store[(c.family, c.call_key)] = registry.family(c.family).submit(c, env)
    pending = store.pop((call.family, call.call_key), None)
    return family.submit(call, env) if pending is None else pending


class RunRatingsFamily:
    name = "run_ratings"
    stage = Stage.RATINGS
    ledger_rows = "V030"

    def __init__(self, calls: Sequence[RunRatingsCall] | None = None,
                 base_vars: Sequence[str] | None = None) -> None:
        self.calls = tuple(load_run_ratings_calls() if calls is None else calls)
        self._base_vars = None if base_vars is None else tuple(base_vars)

    def base_vars(self, ctx: RunContext) -> tuple[str, ...]:
        return self._base_vars if self._base_vars is not None else run_ratings_base_vars(ctx.country.name)

    # --- symbolic ------------------------------------------------------------------------------------------------
    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        at_cols = set(all_time_columns(ctx.country, ctx.sport))
        for row in self.calls:
            if row.sports and ctx.sport.name not in row.sports:
                continue
            spec = row.spec()
            for base in self.base_vars(ctx):
                fields = spec.required_fields(base)
                if base not in at_cols or any(c not in schema for c in fields):
                    continue
                for label in spec.labels:
                    yield Node(name=spec.output_name(label, base), family=self.name, stage=self.stage,
                               inputs=tuple(fields), call_key=row.row_id,
                               params={"spec": spec, "base": base, "dtype": np.dtype(np.float64),
                                       "state_frames": (k.STATE_ALLTIME,)})

    # --- run -------------------------------------------------------------------------------------------------------
    def rating_frames(self, spec: RunRatingsSpec, bases: Sequence[str], env) -> dict[str, pd.DataFrame]:
        """Per base var: the all-time frame's rating rows (legacy ``_CalcRunRatings:157-163``)."""
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable("V030 (run ratings) needs the prior all-time state")
        at_cols = all_time_columns(env.ctx.country, env.ctx.sport)
        needed = set(JOIN_FIELDS) | {c for dim in spec.dimensions for c in dim} | set(bases)
        prior = env.state.all_time
        prior = prior.loc[:, [c for c in prior.columns if c in needed]]
        this_period = env.batch.to_frame([c for c in env.batch.columns if c in needed])
        at = extend_all_time_data(prior, this_period, [], env.period.start, env.period.end,
                                  [c for c in at_cols if c in needed], k.MEETING_DATE_ID)
        current = current_run_date_id(int(date_id(env.period.start)), int(date_id(env.period.end)))
        return {b: rating_rows(at, b, spec, current) for b in bases
                if all(c in at.columns for c in spec.required_fields(b))}

    def submit(self, call: KernelCall, env) -> _Pending:
        """Rating frames per base var, then one task per (base var, date) (T3 R1)."""
        spec: RunRatingsSpec = call.nodes[0].params["spec"]
        bases = list(dict.fromkeys(nd.params["base"] for nd in call.nodes))
        frames = self.rating_frames(spec, bases, env)
        dates = period_date_ids(int(date_id(env.period.start)), int(date_id(env.period.end)))
        units = {b: (RatingFrame(rows, b, spec),) for b, rows in frames.items()}
        return _submit_dates(units, dates, rr_date, rr_date_task,
                             lambda refs, unit, d: (refs, unit[0].spec, unit[0].base, tuple(unit[0].n_codes), d))

    def run(self, call: KernelCall, env) -> ColumnBlock:
        spec: RunRatingsSpec = call.nodes[0].params["spec"]
        out: dict[str, np.ndarray] = {nd.name: np.full(env.batch.n_rows, np.nan) for nd in call.nodes}
        pending = _take_pending(self, call, env)
        try:
            results = {b: assemble_frames(pending.frames(b), spec) for b in pending.results}
        finally:
            pending.close()
        env.scratch.setdefault(self.name, {}).update(results)
        cache: dict[int, tuple] = {}
        for nd in call.nodes:
            res = results.get(nd.params["base"])
            if res is not None and not res.empty and nd.name in res.columns:
                out[nd.name] = gather_to_rows(res, nd.name, JOIN_FIELDS, env.batch, cache)
        return ColumnBlock(out)


# --- V031: match-up ratings ----------------------------------------------------------------------------------------
MATCHUP_CALL_COLUMNS = ("row_id", "sports", "element", "base_var", "half_life", "max_days_hist", "weight_floor",
                        "tolerance")
MATCHUP_CALL_KEY = "matchup_ratings"


@dataclass(frozen=True)
class MatchupRatingsCall:
    """One row of ``config/matchup_ratings_calls.csv`` (legacy ``CalcMatchupRatingsVariables:88-108``, one
    ``_CalcMatchUpRatings`` call each)."""

    row_id: str
    sports: tuple[str, ...]
    element: str
    base_var: str
    half_life: int
    max_days_hist: int
    weight_floor: float
    tolerance: float

    def spec(self) -> MatchupRatingsSpec:
        return MatchupRatingsSpec(date_field=k.MEETING_DATE_ID, race_field=k.RACE_ID,
                                  id_field=eng.element_key(self.element),
                                  label=eng.variable_label([self.element], True),
                                  base=self.base_var, half_life=self.half_life, max_days_hist=self.max_days_hist,
                                  weight_floor=self.weight_floor, tolerance=self.tolerance)


def load_matchup_ratings_calls() -> tuple[MatchupRatingsCall, ...]:
    """``config/matchup_ratings_calls.csv`` in legacy call order; ``sports`` ``/``-separated."""
    rows = _read_config("matchup_ratings_calls.csv")
    if rows and tuple(rows[0].keys()) != MATCHUP_CALL_COLUMNS:
        raise ValueError("unexpected matchup_ratings_calls.csv header")
    return tuple(MatchupRatingsCall(r["row_id"], tuple(x for x in r["sports"].split("/") if x), r["element"],
                                    r["base_var"], int(r["half_life"]), int(r["max_days_hist"]),
                                    float(r["weight_floor"]), float(r["tolerance"])) for r in rows)


class MatchupRatingsFamily:
    """Match-up ratings (V031): ``<label>_rw<hl>_matchuprate_<base>`` at stage 10 (``RATINGS``).

    Legacy ``PyVarCalculatorRatings.py:CalcRatingsVariables`` (27-64, match-up branch), ``CalcMatchupRatingsVariables``
    (82-112), ``_CalcMatchUpRatings`` (310-356). Spec card ``docs/migration/variables/V031.md``; DISC-011 (solve's
    norm), DISC-012 (disconnected groups; legacy behaviour kept pending Gate C).

    - One node per config row whose sport matches and whose base var is an all-time column present in the schema
      (legacy skips calls whose base var is missing from the all-time frame). Each node is one legacy call, so a request
      fits only the requested ratings, as legacy does (``_CalcMatchUpRatings:323``); calculate-all fits every row.
    - All match-up nodes run in one kernel call: one all-time frame and one race self-join (``PairIndex``) per period,
      shared by every call; the per-date solves of all calls run in one process pool (PERF-030).
    - Results join to the batch rows on (entity id, date); runners without history stay NaN.
    - The match-up memo cache (``Binaries\\Variables\\Ratings\\MatchupRatings\\...``) is not ported: D2.
    """

    name = "matchup_ratings"
    stage = Stage.RATINGS
    ledger_rows = "V031"

    def __init__(self, calls: Sequence[MatchupRatingsCall] | None = None) -> None:
        self.calls = tuple(load_matchup_ratings_calls() if calls is None else calls)

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        at_cols = set(all_time_columns(ctx.country, ctx.sport))
        for row in self.calls:
            if row.sports and ctx.sport.name not in row.sports:
                continue
            spec = row.spec()
            fields = (spec.date_field, spec.race_field, spec.id_field, spec.base)
            if spec.base not in at_cols or any(c not in schema for c in fields):
                continue
            yield Node(name=spec.output_name, family=self.name, stage=self.stage, inputs=fields,
                       call_key=MATCHUP_CALL_KEY,
                       params={"spec": spec, "dtype": np.dtype(np.float64), "state_frames": (k.STATE_ALLTIME,)})

    def all_time_frame(self, specs: Sequence[MatchupRatingsSpec], env) -> pd.DataFrame:
        """The all-time frame with only the columns the fits read (legacy ``CalcRatingsVariables:29``)."""
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable("V031 (match-up ratings) needs the prior all-time state")
        at_cols = all_time_columns(env.ctx.country, env.ctx.sport)
        needed = {c for s in specs for c in (s.date_field, s.race_field, s.id_field, s.base)}
        prior = env.state.all_time
        prior = prior.loc[:, [c for c in prior.columns if c in needed]]
        this_period = env.batch.to_frame([c for c in env.batch.columns if c in needed])
        return extend_all_time_data(prior, this_period, [], env.period.start, env.period.end,
                                    [c for c in at_cols if c in needed], k.MEETING_DATE_ID)

    def submit(self, call: KernelCall, env) -> _Pending:
        """One all-time frame and race self-join, then one task per (match-up call, date) (T3 R1)."""
        specs = [nd.params["spec"] for nd in call.nodes]
        at = self.all_time_frame(specs, env)
        start, end = int(date_id(env.period.start)), int(date_id(env.period.end))
        units = {name: (rp,) for name, rp in matchup_pairs(at, specs, start, end).items()}
        return _submit_dates(units, period_date_ids(start, end), mu_date, mu_date_task,
                             lambda refs, unit, d: (refs, unit[0].spec, d))

    def results(self, specs: Sequence[MatchupRatingsSpec], env) -> dict[str, pd.DataFrame]:
        """Per output name, legacy's ``_CalcMatchUpRatings`` result frame (indexed by id, date)."""
        call = KernelCall(family=self.name, call_key=MATCHUP_CALL_KEY, stage=self.stage,
                          nodes=tuple(Node(name=s.output_name, family=self.name, stage=self.stage, inputs=(),
                                           call_key=MATCHUP_CALL_KEY, params={"spec": s}) for s in specs))
        return self._collect(self.submit(call, env), specs)

    @staticmethod
    def _collect(pending: _Pending, specs: Sequence[MatchupRatingsSpec]) -> dict[str, pd.DataFrame]:
        by_name = {s.output_name: s for s in specs}
        try:
            return {name: mu_assemble_frames(by_name[name], pending.frames(name)) for name in pending.results}
        finally:
            pending.close()

    def run(self, call: KernelCall, env) -> ColumnBlock:
        specs = [nd.params["spec"] for nd in call.nodes]
        out: dict[str, np.ndarray] = {nd.name: np.full(env.batch.n_rows, np.nan) for nd in call.nodes}
        results = self._collect(_take_pending(self, call, env), specs)
        env.scratch.setdefault(self.name, {}).update(results)
        cache: dict[int, tuple] = {}
        for nd in call.nodes:
            res = results.get(nd.name)
            spec: MatchupRatingsSpec = nd.params["spec"]
            if res is not None and not res.empty:
                out[nd.name] = gather_to_rows(res, nd.name, (spec.id_field, spec.date_field), env.batch, cache)
        return ColumnBlock(out)


def matchup_pairs(at: pd.DataFrame, specs: Sequence[MatchupRatingsSpec], start: int,
                  end: int) -> dict[str, RatingPairs]:
    """Per match-up call (output name), its filtered pair rows; one race self-join shared by every call. Calls whose
    fields are missing from the frame are skipped (legacy)."""
    current = mu_current_run_date_id(start, end)
    pairs: dict[str, PairIndex] = {}
    out: dict[str, RatingPairs] = {}
    for s in specs:
        if any(c not in at.columns for c in (s.date_field, s.race_field, s.id_field, s.base)):
            continue
        if s.race_field not in pairs:
            pairs[s.race_field] = PairIndex(at, s.race_field)
        out[s.output_name] = rating_pairs(at, pairs[s.race_field], s, current)
    return out


# --- GPR ratings (V032, DISC-013) -------------------------------------------------------------------------------------
GPR_CALL_COLUMNS = ("row_id", "sports", "element", "base_var", "half_life", "mode", "function",
                    "increases_with_quality", "nfp_var", "max_days_hist", "weight_floor", "tau", "prior_lambda")
GPR_CALL_KEY = "gpr_ratings"
GPR_SERIAL_MAX = 8          # GPR solves take well under a second: a pool only pays off for many dates (month walk)


@dataclass(frozen=True)
class GPRRatingsCall:
    """One row of ``config/gpr_ratings_calls.csv`` (legacy ``CalcGPRRatingsVariables:120-127``, one ``_CalcGPRRatings``
    call each; ``tau`` and ``prior_lambda`` are the DISC-013 parameters)."""

    row_id: str
    sports: tuple[str, ...]
    element: str
    base_var: str
    half_life: int
    mode: str
    function: str
    increases_with_quality: bool
    nfp_var: str
    max_days_hist: int
    weight_floor: float
    tau: float
    prior_lambda: float

    def spec(self) -> GPRRatingsSpec:
        return GPRRatingsSpec(date_field=k.MEETING_DATE_ID, race_field=k.RACE_ID,
                              id_field=eng.element_key(self.element), label=eng.variable_label([self.element], True),
                              base=self.base_var, half_life=self.half_life, mode=self.mode, function=self.function,
                              increases_with_quality=self.increases_with_quality, nfp_field=self.nfp_var,
                              max_days_hist=self.max_days_hist, weight_floor=self.weight_floor, tau=self.tau,
                              prior_lambda=self.prior_lambda)


def load_gpr_ratings_calls() -> tuple[GPRRatingsCall, ...]:
    """``config/gpr_ratings_calls.csv`` in legacy call order; ``sports`` ``/``-separated."""
    rows = _read_config("gpr_ratings_calls.csv")
    if rows and tuple(rows[0].keys()) != GPR_CALL_COLUMNS:
        raise ValueError("unexpected gpr_ratings_calls.csv header")

    def flag(v: str) -> bool:
        if v not in ("True", "False"):
            raise ValueError(f"bad boolean {v!r} in gpr_ratings_calls.csv")
        return v == "True"

    return tuple(GPRRatingsCall(r["row_id"], tuple(x for x in r["sports"].split("/") if x), r["element"],
                                r["base_var"], int(r["half_life"]), r["mode"], r["function"],
                                flag(r["increases_with_quality"]), r["nfp_var"], int(r["max_days_hist"]),
                                float(r["weight_floor"]), float(r["tau"]), float(r["prior_lambda"])) for r in rows)


class GPRRatingsFamily:
    """GPR ratings (V032): ``<label>_rw<hl>_gprrate_<beaten|relprob>_[<fn>_]<base>`` at stage 10 (``RATINGS``).

    **Redesigned** (DISC-013, approved 2026-11-29): regularised, recency-weighted Rank Centrality
    (``kernels/gpr_ratings.py``) instead of legacy's PageRank. Kept from legacy (``PyVarCalculatorRatings.py``:
    ``CalcRatingsVariables:56-62``, ``CalcGPRRatingsVariables:114-131``, ``_CalcGPRRatings:478-551``): the calls, their
    names, the trigger (a call is fitted iff its own name is requested or calculate-all), the pair frame, windows, rated
    rows and NaN rule. Spec card ``docs/migration/variables/V032.md``.

    - One node per config row whose sport matches and whose base var (and ``ru_nfp``) are all-time columns present in
      the schema (legacy checks this for every call but the logcap one, which it runs unconditionally).
    - All GPR nodes run in one kernel call: one all-time frame and one race self-join per period; the per-date solves
      run in one process pool when there are many (``NEWCALC_RATINGS_WORKERS``).
    - Results join to the batch rows on (entity id, date); runners without history stay NaN.
    - The GPR memo cache (``Binaries\\Variables\\Ratings\\GPR\\...``) is not ported: D2.
    """

    name = "gpr_ratings"
    stage = Stage.RATINGS
    ledger_rows = "V032"

    def __init__(self, calls: Sequence[GPRRatingsCall] | None = None) -> None:
        self.calls = tuple(load_gpr_ratings_calls() if calls is None else calls)

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        at_cols = set(all_time_columns(ctx.country, ctx.sport))
        for row in self.calls:
            if row.sports and ctx.sport.name not in row.sports:
                continue
            spec = row.spec()
            fields = tuple(dict.fromkeys((spec.date_field, spec.race_field, spec.id_field, spec.base,
                                          spec.nfp_field)))
            if any(c not in at_cols for c in (spec.base, spec.nfp_field)) or any(c not in schema for c in fields):
                continue
            yield Node(name=spec.output_name, family=self.name, stage=self.stage, inputs=fields,
                       call_key=GPR_CALL_KEY,
                       params={"spec": spec, "dtype": np.dtype(np.float32), "state_frames": (k.STATE_ALLTIME,)})

    def all_time_frame(self, specs: Sequence[GPRRatingsSpec], env) -> pd.DataFrame:
        """The all-time frame with only the columns the fits read (legacy ``CalcRatingsVariables:29``)."""
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable("V032 (GPR ratings) needs the prior all-time state")
        at_cols = all_time_columns(env.ctx.country, env.ctx.sport)
        needed = {c for s in specs for c in (s.date_field, s.race_field, s.id_field, s.base, s.nfp_field)}
        prior = env.state.all_time
        prior = prior.loc[:, [c for c in prior.columns if c in needed]]
        this_period = env.batch.to_frame([c for c in env.batch.columns if c in needed])
        return extend_all_time_data(prior, this_period, [], env.period.start, env.period.end,
                                    [c for c in at_cols if c in needed], k.MEETING_DATE_ID)

    def results(self, specs: Sequence[GPRRatingsSpec], env) -> dict[str, pd.DataFrame]:
        """Per output name, the result frame indexed by (id, date)."""
        at = self.all_time_frame(specs, env)
        start, end = int(date_id(env.period.start)), int(date_id(env.period.end))
        return gpr_results(at, specs, start, end)

    def run(self, call: KernelCall, env) -> ColumnBlock:
        specs = [nd.params["spec"] for nd in call.nodes]
        out: dict[str, np.ndarray] = {nd.name: np.full(env.batch.n_rows, np.nan, dtype=np.float32)
                                      for nd in call.nodes}
        results = self.results(specs, env)
        env.scratch.setdefault(self.name, {}).update(results)
        cache: dict[int, tuple] = {}
        for nd in call.nodes:
            res = results.get(nd.name)
            spec: GPRRatingsSpec = nd.params["spec"]
            if res is not None and not res.empty:
                out[nd.name] = gather_to_rows(res, nd.name, (spec.id_field, spec.date_field), env.batch, cache)
        return ColumnBlock(out)


def gpr_results(at: pd.DataFrame, specs: Sequence[GPRRatingsSpec], start: int, end: int) -> dict[str, pd.DataFrame]:
    """All GPR calls of a period on one all-time frame (one race self-join, one pool). Calls whose fields are missing
    from the frame are skipped."""
    dates = period_date_ids(start, end)
    pairs: dict[str, PairIndex] = {}
    prepared: dict[str, tuple[GPRRatingsSpec, list]] = {}
    for s in specs:
        if any(c not in at.columns for c in (s.date_field, s.race_field, s.id_field, s.base, s.nfp_field)):
            continue
        if s.race_field not in pairs:
            pairs[s.race_field] = PairIndex(at, s.race_field)
        gp = gpr_pairs(at, pairs[s.race_field], s, start, end)
        prepared[s.output_name] = (s, gpr_prepare_systems(gp, dates))
    tasks = [(system, s.prior_lambda) for s, systems in prepared.values() for system in systems]
    if len(tasks) > GPR_SERIAL_MAX and ratings_workers(len(tasks)) > 1:
        rs = list(get_pool().map(gpr_solve_task, tasks))         # T3 R1: the process-wide pool
    else:
        rs = [gpr_solve_task(t) for t in tasks]
    out: dict[str, pd.DataFrame] = {}
    i = 0
    for name, (s, systems) in prepared.items():
        out[name] = gpr_assemble(s, systems, rs[i:i + len(systems)])
        i += len(systems)
    return out
