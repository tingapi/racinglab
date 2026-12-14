"""Stage 5 family: G3 = V015 (days since) + V016 (last run), one kernel call per period (V015 card, design point 1).

Legacy ``PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (203-206): the pair frame (``_GetDaysSinceData``) is
built from the all-time frame (V035 ``ExtendAllTimeData`` over the prior all-time state and this period's rows), then
``CalcDaysSinceVariables`` and ``CalcLastRunVariables`` add their columns. Both read the **prior all-time state**
(``PriorState.all_time``, lazy, like V003).

Names come from ``constants.DAYS_SINCE_EVENTS`` / ``LAST_RUN_RULES`` (fixed in legacy code) and the config
``AllTimeMetrics``: a name is generated when its ``<column>_hist`` exists, i.e. when the column is an all-time column of
the country/sport (``context.all_time_columns``), as legacy's ``'<column>_hist' in daysSinceData.columns`` tests. The
``<P>_npp`` last-run flags loop over the all-time ``*_npp`` columns.

**Rewrites (ARCHITECTURE §3.4, amendment D1, human 2026-11-28):** when ``ru_runnerweight`` is an all-time column,
legacy fills ``ru_nrwp`` (computed at stage 4, V006) with the last run's weight position where it is NaN, and recomputes
its three distance splits (Static:845-850). Those four names are rewrite nodes here (new nodes if stage 4 did not make
them). Stage-4 readers (``ru_winner_by_ru_nrwp``) keep the unfilled value, later stages and the output see the fill.

Request rule: legacy's exact-name / substring checks reduce to the planner's closure; see V016 card D3 and DISC-009 for
the one request-dependent value (the ``ru_nrwp`` fill).
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.context import RunContext, all_time_columns
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels import base as kb
from varlablegacy.legacy.kernels.all_time import extend_all_time_data
from varlablegacy.legacy.kernels.date_limits import date_id
from varlablegacy.legacy.kernels.days_since import (
    RUNS_AGO,
    days_since_values,
    fill_nrwp,
    last_run_values,
    left_lookup,
    npp_names,
    pair_frame,
)
from varlablegacy.legacy.runconfig import Config

KEYS = (k.RUNNER_ID, k.MEETING_DATE_ID, k.RUN_ID, k.RUN_COUNT)


def _split_names() -> list[str]:
    return [f"{k.NRWP}{k.DISTANCE_GROUP_SPLIT_INFIX}{g.lower()}" for g in k.DISTANCE_GROUPS]


def npp_prices(ctx: RunContext) -> list[str]:
    """``<P>`` of every all-time ``<P>_npp`` column, in config order (legacy loops over the frame's columns)."""
    return [c[: -len(k.NPP_SUFFIX)] for c in all_time_columns(ctx.country, ctx.sport) if c.endswith(k.NPP_SUFFIX)]


class DaysSinceFamily:
    """V015 + V016 (``Service._GetDaysSinceData``, ``Static.CalcDaysSinceVariables``,
    ``Static.CalcLastRunVariables``)."""

    name = "days_since"
    stage = Stage.DAYS_SINCE
    ledger_rows = "V015-V016"

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        if not all(c in schema for c in KEYS):
            return
        at = set(all_time_columns(ctx.country, ctx.sport))

        def node(name, cols, extra=(), **params):
            inputs = KEYS + tuple(c for c in dict.fromkeys(cols) if c in schema and c not in KEYS) + tuple(extra)
            return Node(name=name, family=self.name, stage=self.stage, inputs=inputs, call_key=self.name,
                        params={"dtype": None, **params})

        for name, kind, col, _v in k.DAYS_SINCE_EVENTS:
            if col in at:
                cols = (col, k.TRACK_ID, k.DISTANCE) if kind == "personal_best" else (col,)
                yield node(name, cols, part="days_since")
        for name, _kind, col, _v in k.LAST_RUN_RULES:
            if col in at:
                yield node(name, (col,), part="last_run")
        for p in npp_prices(ctx):
            flag, prod = npp_names(p)
            yield node(flag, (p + k.NPP_SUFFIX,), part="last_run")
            if p + k.PROB_NORM_LOG_SUFFIX in at:
                yield node(prod, (p + k.NPP_SUFFIX, p + k.PROB_NORM_LOG_SUFFIX), (flag,), part="last_run")
        if k.RUNNER_WEIGHT in at and k.DISTANCE_GROUP in schema:
            rw = k.NRWP in schema
            yield node(k.NRWP, (k.RUNNER_WEIGHT, k.RACE_ID), (k.NRWP,) if rw else (), part="fill", rewrites=rw,
                       dtype=np.dtype(np.float64))
            for split, g in zip(_split_names(), k.DISTANCE_GROUPS, strict=True):
                yield Node(name=split, family=self.name, stage=self.stage, inputs=(k.NRWP, k.DISTANCE_GROUP),
                           call_key=self.name, params={"dtype": np.dtype(np.float64), "part": "split", "group": g,
                                                       "rewrites": split in schema})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        from varlablegacy.legacy.adapters.state_store import StateNotAvailable

        if env.state is None:
            raise StateNotAvailable("G3 (days since / last run) needs the prior all-time state")
        if env.period is None:
            raise ValueError("G3 needs the period (window start / end)")
        want = {nd.name for nd in call.nodes}
        parts = {nd.name: nd.params["part"] for nd in call.nodes}
        ctx = env.ctx
        events = [e for e in k.DAYS_SINCE_EVENTS if e[0] in want]
        rules = [r for r in k.LAST_RUN_RULES
                 if r[0] in want or (r[0] == k.LAST_RUN_WEIGHT and k.NRWP in want)]
        prices = npp_prices(ctx)
        npp_want = {n for p in prices for n in npp_names(p) if n in want}
        fill = k.NRWP in want

        # all-time columns the names need (current side = left, earlier run = right / _hist)
        left, right = {k.RACE_ID}, set()
        for _n, kind, col, _v in events:
            right.add(col)
            if kind in ("eq_current", "ne_current"):
                left.add(col)
            if kind == "personal_best":
                left.update((k.TRACK_ID, k.DISTANCE))
                right.update((k.TRACK_ID, k.DISTANCE))
        for _n, kind, col, _v in rules:
            right.add(col)
            if kind != "hist":
                left.add(col)
        for p in prices:
            flag, prod = npp_names(p)
            if flag in npp_want or prod in npp_want:
                right.add(p + k.NPP_SUFFIX)
            if prod in npp_want:
                left.update((p + k.NPP_SUFFIX, p + k.PROB_NORM_LOG_SUFFIX))
        needed = set(KEYS) | left | right | set(k.DAYS_SINCE_KEYS)
        at_all = all_time_columns(ctx.country, ctx.sport)
        needed_at = [c for c in at_all if c in needed]

        prior = env.state.all_time
        prior = prior.loc[:, [c for c in prior.columns if c in needed]]
        batch = env.batch
        this_period = batch.to_frame([c for c in batch.columns if c in needed])
        at = extend_all_time_data(prior, this_period, [], env.period.start, env.period.end, needed_at,
                                  k.MEETING_DATE_ID)
        keys = list(k.DAYS_SINCE_KEYS)
        pairs = pair_frame(at, date_id(env.period.start), date_id(env.period.end), keys,
                           [c for c in left if c in at.columns], [c for c in right if c in at.columns])
        rows = batch.to_frame([k.MEETING_DATE_ID, *keys])
        on = [k.MEETING_DATE_ID, *keys]
        out: dict[str, np.ndarray] = {}

        if events:
            vals = days_since_values(pairs, events, keys).reset_index()
            got = left_lookup(rows, vals, on)
            for name, *_ in events:
                out[name] = got[name].to_numpy()

        lr_want = {n for n, p in parts.items() if p == "last_run"} | ({k.LAST_RUN_NRWP} if fill else set())
        if lr_want:
            last = pairs.loc[pairs[RUNS_AGO] == 1].reset_index(drop=True)
            cols = last_run_values(last, rules, prices, lr_want)
            vals = pd.concat([last[on].reset_index(drop=True), pd.DataFrame(cols)], axis=1)
            got = left_lookup(rows, vals, on)
            for name in cols:
                if name in want:
                    out[name] = got[name].to_numpy()
            if fill:
                prior_nrwp = batch.column(k.NRWP).to_numpy() if k.NRWP in batch else None
                out[k.NRWP] = fill_nrwp(prior_nrwp, got[k.LAST_RUN_NRWP].to_numpy())

        splits = [nd for nd in call.nodes if nd.params["part"] == "split"]
        if splits:
            nrwp = pd.Series(out[k.NRWP]) if k.NRWP in out else batch.column(k.NRWP)
            res = kb.group_split(nrwp, batch.column(k.DISTANCE_GROUP), [nd.params["group"] for nd in splits])
            for nd in splits:
                out[nd.name] = res[nd.params["group"]]
        return ColumnBlock(out)
