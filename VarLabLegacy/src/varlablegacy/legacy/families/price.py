"""C03 (V024-V028) price family: one kernel call per stage (C03 Gate A design point 2, approved 2026-11-27).

- :class:`PriceFamily`: generates every name legacy ``CalcPriceVariables`` can produce for the stage's price columns
  (``kernels.price.price_layout``) and runs the vectorised kernel once for the plan's closure. Names already in the
  schema are **rewrites** (``params["rewrites"]``, ARCHITECTURE §3.4 amendment): the screened raw price/volume columns
  in a static run, and the recomputed static price columns in a live update.
  Stage 3 (``PRICE_FINAL``) uses the final price columns (``PyVarCalculatorService.py:194``); stage 11
  (``PRICE_LIVE``) the live columns not in final (:229; none for UK). The live update uses an instance with explicit,
  loop-renamed columns (``api.live``, ``PyVarCalculatorService.py:102-107``).
- :func:`legacy_price_request`: legacy's request rule (substring matching) applied to a layout: the names legacy would
  compute for a request list. Used by the live update, whose request is legacy's ``priceColumnsToCalculate``.
- :func:`loop_rename`: ``_liv_`` / ``_fin_`` -> ``_<loop>_`` (``PyVarCalculatorService.py:104-105``).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.context import (
    Country,
    RunContext,
    live_minus_final_price_columns,
    places_paid_from_column,
    price_columns,
    starter_column,
)
from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage
from varlablegacy.legacy.kernels.price import PriceConfig, PriceLayout, price_layout, price_variables, to_all
from varlablegacy.legacy.runconfig import Config

_FLOAT32_KINDS = ("mid", "wgt", "vol_tot", "vol_share")


def price_config(ctx: RunContext) -> PriceConfig:
    return PriceConfig(starter_column=starter_column(ctx.country),
                       places_from_column=places_paid_from_column(ctx.country),
                       tote_totals=ctx.country not in (Country.UK, Country.US))


def loop_rename(name: str, loop: str) -> str:
    """``x.replace('_liv_', '_' + loop + '_').replace('_fin_', '_' + loop + '_')`` (Service:104-105); ``loop`` is
    ``LoopType.<member>.name.lower()``, e.g. ``liv`` for ``LoopType.Liv`` (identity)."""
    return name.replace("_liv_", "_" + loop + "_").replace("_fin_", "_" + loop + "_")


def legacy_price_request(layout: PriceLayout, request: Sequence[str] | None) -> list[str]:
    """Names of ``layout`` legacy computes for ``request`` (``None`` / ``[]`` = calculate all), in layout order.

    Legacy computes a name when it is a substring of a requested name (``any(name in x for x in request)``), with
    these rules from the code: the screened raw columns and missing pools always (levels 1-2 run on every available
    column); the three ``_by_ra_grade_group_eq_`` columns together (Price:252); a tote part's ``prob_norm`` also for its
    ``_tot_all_`` name (Price:146); a ``_tot_all_`` total only when a part's ``prob_norm`` exists (Price:169).
    Every other condition in the code tests a substring of the name it guards, so it is implied."""
    if not request:
        return layout.names
    req = list(request)

    def hit(s: str) -> bool:
        return any(s in x for x in req)

    out: list[str] = []
    for name in layout.names:
        kind, info = layout.kind[name], layout.info[name]
        if kind in ("screened_price", "screened_volume", "pool"):
            ok = True
        elif kind == "grade":
            ok = hit(info["log"] + "_by_" + k.RACE_GRADE + "_eq_")
        elif kind == "prob_norm":
            ok = hit(name) or hit(to_all(info["price"]) + "_prob_norm")
        elif kind in ("tot_all", "pool_total", "tot_all_prob_norm"):
            total = name if kind == "tot_all" else info.get("total", info.get("price"))
            parts = layout.info[total]["parts"]
            ok = hit(total) and (hit(total + "_prob_norm") or any(hit(p + "_prob_norm") for p in parts))
        else:
            ok = hit(name)
        if ok:
            out.append(name)
    return out


class PriceFamily:
    """C03 price variables for one stage (or the live update, with explicit columns)."""

    ledger_rows = "V024-V028"

    def __init__(self, stage: Stage, columns: Sequence[str] | None = None, name: str | None = None) -> None:
        self.stage = stage
        self._columns = None if columns is None else tuple(columns)
        self.name = name or f"price_{stage.name.lower()}"

    def columns(self, ctx: RunContext) -> tuple[str, ...]:
        if self._columns is not None:
            return self._columns
        if self.stage == Stage.PRICE_FINAL:
            return price_columns(ctx.country, ctx.sport, final=True)
        if self.stage == Stage.PRICE_LIVE:
            return live_minus_final_price_columns(ctx.country, ctx.sport)
        raise ValueError(f"PriceFamily: no default price columns for stage {self.stage.name}")

    def layout(self, schema: Iterable[str], ctx: RunContext) -> PriceLayout | None:
        pcfg = price_config(ctx)
        names = list(schema)
        if not all(c in names for c in (k.RACE_ID, pcfg.starter_column, pcfg.starter_count)):
            return None
        lay = price_layout(self.columns(ctx), names, pcfg)
        return lay if lay.p0 else None

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]:
        lay = self.layout(schema, ctx)
        if lay is None:
            return
        pcfg = price_config(ctx)
        for name in lay.names:
            kind = lay.kind[name]
            if name in schema:
                dtype = schema[name]
            elif kind in _FLOAT32_KINDS:
                dtype = np.dtype(np.float32)
            else:
                dtype = np.dtype(np.float64)
            yield Node(name=name, family=self.name, stage=self.stage, inputs=lay.reads[name], call_key=self.name,
                       params={"dtype": dtype, "rewrites": name in schema, "kind": kind, "layout": lay,
                               "config": pcfg})

    def run(self, call: KernelCall, env) -> ColumnBlock:
        lay: PriceLayout = call.nodes[0].params["layout"]
        pcfg: PriceConfig = call.nodes[0].params["config"]
        sources = {r for n in lay.names for r in lay.reads[n]}
        sources |= {k.RACE_ID, pcfg.starter_column, pcfg.starter_count}
        frame = env.batch.to_frame([c for c in env.batch.columns if c in sources])
        return ColumnBlock(price_variables(frame, lay, call.outputs, pcfg))
