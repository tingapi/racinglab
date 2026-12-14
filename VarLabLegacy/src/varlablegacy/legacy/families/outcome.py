"""Stage 4 (outcome) family: G2 = V004, V005, V006 in one kernel call (V004 card, design point 2).

- :class:`OutcomeFamily`: generates every name legacy ``CalcOutcomeVariables`` (levels 1-3) can produce for the schema
  (``kernels.outcome.outcome_layout``, legacy order, schema conditions) and runs the vectorised kernel once for the
  plan's closure. Two raw columns are **rewritten** (ARCHITECTURE §3.4 C03 amendment): ``ru_finishingposition`` (DNF
  fill, V004) and ``ru_secondstofinish`` (fill from the race time + median-speed screen, V006).
- The V022 / V023 call sites of these levels run inside the kernel. The ``<x>_by_ra_distancegroup_eq_<g>`` sites of
  V006 are rows of ``DistanceGroupSplitFamily(Stage.OUTCOME)`` (``config/distance_group_splits.csv``).
- The level-1 row step (inner merge on the race id) is in ``families.base.apply_batch_rows``.
"""

from __future__ import annotations

from collections.abc import Iterable

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.context import (
    RunContext,
    average_floor_speed,
    gain_loss_ratings,
    median_race_speed_bounds,
    starter_column,
)
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels.outcome import OutcomeConfig, OutcomeLayout, outcome_layout, outcome_variables
from varlablegacy.legacy.runconfig import Config


def outcome_config(ctx: RunContext) -> OutcomeConfig:
    return OutcomeConfig(starter_column=starter_column(ctx.country),
                         gain_loss_ratings=gain_loss_ratings(ctx.country, ctx.sport),
                         median_race_speed_bounds=median_race_speed_bounds(ctx.country, ctx.sport),
                         average_floor_speed=average_floor_speed(ctx.country, ctx.sport))


class OutcomeFamily:
    """V004-V006 outcome variables (``PyVarCalculatorStatic.py:CalcOutcomeVariables``, lines 120-305)."""

    name = "outcome"
    stage = Stage.OUTCOME
    ledger_rows = "V004-V006"

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        ocfg = outcome_config(ctx)
        lay = outcome_layout(schema, ocfg)
        for name in lay.names:
            rewrite = name in lay.rewrites
            # data-dependent dtypes (e.g. uint32 flags, float64 when a race has no result): schema only, None
            yield Node(name=name, family=self.name, stage=self.stage, inputs=lay.reads[name], call_key=self.name,
                       params={"dtype": schema[name] if rewrite else None, "rewrites": rewrite, "layout": lay,
                               "config": ocfg})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        lay: OutcomeLayout = call.nodes[0].params["layout"]
        ocfg: OutcomeConfig = call.nodes[0].params["config"]
        want = set(call.outputs)
        sources = {r for n in want for r in lay.reads[n]} | {k.RACE_ID, ocfg.starter_column, ocfg.starter_count}
        frame = env.batch.to_frame([c for c in env.batch.columns if c in sources])
        return ColumnBlock(outcome_variables(frame, lay, want, ocfg))
