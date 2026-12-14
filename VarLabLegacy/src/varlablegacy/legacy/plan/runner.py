"""Runner: executes a plan's kernel calls on one period's batch (ARCHITECTURE §3.6).

Single process, plan order (like legacy ``UseSingleExecutionPool=True``); results are placed by name. The batch source
(stage 1, plus the V001 batch-row step when ``batch_rows`` is set) is materialised before planning, so source calls are
skipped here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.input_reader import InputReader as DbReader
from varlablegacy.legacy.adapters.state_store import PriorState
from varlablegacy.legacy.context import RunContext
from varlablegacy.legacy.families.base import apply_batch_rows
from varlablegacy.legacy.families.inputs import Period, schema_of
from varlablegacy.legacy.grammar.registry import Registry
from varlablegacy.legacy.plan.batch import BatchFrame
from varlablegacy.legacy.plan.planner import Plan, PlanCache
from varlablegacy.legacy.runconfig import Config


@dataclass
class RunEnv:
    """What a family's ``run`` may read: context, config, the batch, the prior state (lazy) and the DB adapter."""

    ctx: RunContext
    cfg: Config
    batch: BatchFrame
    state: PriorState | None
    db: DbReader | None
    period: Period | None = None
    scratch: dict = field(default_factory=dict)   # per-run family scratch (e.g. group-level results), keyed by family
    plan: Plan | None = None                      # T3 R1: lets a family submit later calls' work early (ratings)
    registry: Registry | None = None


@dataclass
class PeriodResult:
    period: Period
    plan: Plan
    batch: BatchFrame
    stage1_columns: tuple[str, ...]
    timings: dict[str, float] = field(default_factory=dict)
    scratch: dict = field(default_factory=dict)
    prior: PriorState | None = None               # the state the period read (stage 12 rolls it forward, S2)


def run_period(registry: Registry, cache: PlanCache, ctx: RunContext, cfg: Config, period: Period,
               frame: pd.DataFrame, request, state: PriorState | None, state_version: str = "",
               db: DbReader | None = None, batch_rows: bool = False, narrow_batch: bool = False,
               extend_request=None) -> PeriodResult:
    """Run one period. ``frame`` is the stage-1 batch source. With ``batch_rows`` the V001 batch-row step (legacy
    ``CalcBaseVariables``: starter count + PlacesPaid inner join, which drops and reorders rows) is applied first, as
    legacy does in every period with ``doStatic``; the planner then sees the resulting rows and schema.

    ``narrow_batch`` (T2 F5, live updates): plan on the whole frame's schema, but build the batch from only the source
    columns the plan's calls read; the caller attaches the results to its frame. Same plan, same values.

    ``extend_request(plan) -> names`` (S2, stage 12): names to add to the request once the plan's node table is known
    (a rolling period also needs what legacy rolls forward); the plan is then rebuilt for the extended request."""
    import time

    t0 = time.perf_counter()
    stage1_columns = tuple(frame.columns)
    if batch_rows:
        frame = apply_batch_rows(frame, ctx)
    plan = cache.get(registry, ctx, cfg, request, schema_of(frame), state_version)
    if extend_request is not None and request is not None:
        extra = [n for n in extend_request(plan) if n not in set(request)]
        if extra:
            request = tuple(request) + tuple(extra)
            plan = cache.get(registry, ctx, cfg, request, schema_of(frame), state_version)
    if narrow_batch:
        read = {i for call in plan.calls for nd in call.nodes for i in nd.inputs}
        frame = frame[[c for c in frame.columns if c in read]]
    batch = BatchFrame(frame)
    timings = {"plan": time.perf_counter() - t0}
    env = RunEnv(ctx=ctx, cfg=cfg, batch=batch, state=state, db=db, period=period, plan=plan, registry=registry)
    for call in plan.calls:
        if call.call_key == k.SOURCE_CALL_KEY and call.family == "inputs":
            continue
        t = time.perf_counter()
        block = registry.family(call.family).run(call, env)
        unexpected = set(block.columns) - set(call.outputs)
        if unexpected:
            raise RuntimeError(f"{call.family} returned columns outside its call: {sorted(unexpected)[:5]}")
        batch.add(block.columns)
        timings[f"{call.family}:{call.call_key}"] = time.perf_counter() - t
    return PeriodResult(period=period, plan=plan, batch=batch, stage1_columns=stage1_columns, timings=timings,
                        scratch=env.scratch, prior=state)
