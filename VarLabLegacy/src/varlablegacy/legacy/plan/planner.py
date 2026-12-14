"""Planner (ARCHITECTURE §3.5, decision 3: compute the exact closure of requested names).

``make_plan`` propagates the registry symbolically over the stage-1 schema, takes the closure of the requested names,
groups the nodes into kernel calls by ``(family, call_key)`` in stage order, and reports names nothing produces
(``missing``) separately from names of families still TODO (``not_yet_ported``). Plans are cached per session.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from varlablegacy.legacy.context import RunContext
from varlablegacy.legacy.grammar.registry import NodeTable, Registry
from varlablegacy.legacy.grammar.types import KernelCall, Node, Schema, Stage
from varlablegacy.legacy.runconfig import Config


@dataclass(frozen=True)
class Plan:
    calls: tuple[KernelCall, ...]
    requested: tuple[str, ...] | None          # None = legacy [] ("calculate all")
    produced: tuple[str, ...]                  # names the plan produces (closure), in stage/generation order
    missing: tuple[str, ...]
    not_yet_ported: tuple[str, ...]
    state_frames_needed: frozenset[str]        # state frames any call reads (B1: none)
    table: NodeTable = field(repr=False, compare=False)


def closure_nodes(table: NodeTable, names: Sequence[str]) -> set[Node]:
    """Every node needed for ``names``: walk ``Node.inputs`` back to stage-1 sources, resolving each input by the
    reader's stage (:meth:`NodeTable.producer`, rewrites). Requested names resolve to their final version. Unknown names
    are ignored."""
    seen: set[Node] = set()
    stack = [table.nodes[n] for n in names if n in table.nodes]
    while stack:
        nd = stack.pop()
        if nd in seen:
            continue
        seen.add(nd)
        for i in nd.inputs:
            p = table.producer(i, nd)
            if p is not None and p not in seen:
                stack.append(p)
    return seen


def closure(table: NodeTable, names: Sequence[str]) -> set[str]:
    """Names of every node needed for ``names`` (see :func:`closure_nodes`)."""
    return {nd.name for nd in closure_nodes(table, names)}


def make_plan(registry: Registry, ctx: RunContext, cfg: Config, request: Sequence[str] | None,
              input_schema: Schema) -> Plan:
    table = registry.propagate(input_schema, ctx, cfg)
    if request is None:
        keep = set(table.order)
        unproduced: list[str] = []
    else:
        keep = closure_nodes(table, request)
        unproduced = list(dict.fromkeys(n for n in request if n not in table.nodes))
    nyp, missing = registry.classify_unproduced(unproduced)
    ordered: list[Node] = [node for node in table.order if node in keep]
    ordered.sort(key=lambda nd: int(nd.stage))                         # stable: generation order within a stage
    groups: dict[tuple, list[Node]] = {}
    for nd in ordered:
        groups.setdefault((int(nd.stage), nd.family, nd.call_key), []).append(nd)
    calls = tuple(KernelCall(family=fam, stage=Stage(st), call_key=ck, nodes=tuple(nds))
                  for (st, fam, ck), nds in groups.items())
    needed = frozenset(s for nd in ordered for s in nd.params.get("state_frames", ()))
    return Plan(calls=calls, requested=None if request is None else tuple(request),
                produced=tuple(dict.fromkeys(nd.name for nd in ordered)), missing=missing, not_yet_ported=nyp,
                state_frames_needed=needed, table=table)


class PlanCache:
    """Plans keyed by (context, request, input schema, state version). Live calls and repeated statics reuse them."""

    def __init__(self) -> None:
        self._plans: dict[tuple, Plan] = {}
        self.hits = 0
        self.misses = 0

    def get(self, registry: Registry, ctx: RunContext, cfg: Config, request: Sequence[str] | None,
            input_schema: Schema, state_version: str = "") -> Plan:
        # T3 L1: dtype objects are hashable; str(dtype) per column cost ~10 ms per live call (~900 columns)
        key = (ctx, None if request is None else tuple(request),
               tuple(input_schema.items()), state_version, id(registry))
        plan = self._plans.get(key)
        if plan is None:
            self.misses += 1
            plan = self._plans[key] = make_plan(registry, ctx, cfg, request, input_schema)
        else:
            self.hits += 1
        return plan
