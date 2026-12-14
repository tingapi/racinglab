"""Diagnostic for the legacy as-at harness: which of (a) day D's results or (b) later days in the month changes the
variables of day D. Runs full, 'upto' (days <= D, D's results kept) and 'blanked' (asat_legacy truncation)."""
import sys
from datetime import date, timedelta

import numpy as np

from varlablegacy import asat_legacy as al, build, source
from varlablegacy.legacy.adapters.parquet_store import ParquetStateStore
from varlablegacy.legacy.plan.output import index_request
from varlablegacy.legacy.plan.roll_forward import roll_request
from varlablegacy.legacy.runconfig import Config
from varlablegacy.market import LEGACY_PRICE_COLUMNS
import tempfile
import pandas as pd


def main(day):
    day = date.fromisoformat(day)
    con = source.connect(retries=0, log=lambda *a: None)
    b = build.Builder(con, 60, log=lambda *a: None)
    start = day.replace(day=1)
    end = (start + pd.offsets.MonthEnd(0)).date()
    first = (pd.Timestamp(start) - pd.DateOffset(months=1)).date()
    with tempfile.TemporaryDirectory() as tmp:
        state = ParquetStateStore(root=tmp).load(build.context(first), first, intramonth=False)
        for s, e in build.months(first, start - timedelta(days=1)):
            _, _, _, _, state = b.month(s, e, state)
        ctx = build.context(end); cfg = Config(ctx); variables = list(cfg.variable_list)
        ext = lambda plan: index_request(plan) + roll_request(plan, variables, ctx)
        runs = {
            "full": al._run(b, ctx, cfg, start, end, b.reader_off, tuple(variables), state, ext),
            "upto": al._run(b, ctx, cfg, start, day, al._Truncated(b.reader_off, day, ()), tuple(variables), state, ext),
            "blanked": al._run(b, ctx, cfg, start, day, al._Truncated(b.reader_off, day, al.POST_RACE + tuple(LEGACY_PRICE_COLUMNS)),
                               tuple(variables), state, ext)}
        rows = {k: al._day_rows(r, ctx, cfg, day, variables) for k, r in runs.items()}
    con.close()
    for a, c in [("full", "upto"), ("upto", "blanked")]:
        diff = {v: int((~np.isclose(rows[a][v].to_numpy(float), rows[c][v].to_numpy(float), rtol=0, atol=0, equal_nan=True)).sum())
                for v in variables if v in rows[a] and v in rows[c]}
        diff = {v: n for v, n in diff.items() if n}
        print(f"{a} vs {c}: {len(diff)} variables differ:", sorted(diff.items(), key=lambda x: -x[1])[:20])




def detail(day, names):
    """Per variable: runs where both have a value and differ, value only in full, value only in blanked."""
    day = date.fromisoformat(day)
    con = source.connect(retries=0, log=lambda *a: None)
    b = build.Builder(con, 60, log=lambda *a: None)
    start = day.replace(day=1)
    first = (pd.Timestamp(start) - pd.DateOffset(months=1)).date()
    with tempfile.TemporaryDirectory() as tmp:
        state = ParquetStateStore(root=tmp).load(build.context(first), first, intramonth=False)
        for s, e in build.months(first, start - timedelta(days=1)):
            _, _, _, _, state = b.month(s, e, state)
        ctx = build.context(day); cfg = Config(ctx); variables = list(cfg.variable_list)
        ext = lambda plan: index_request(plan) + roll_request(plan, variables, ctx)
        up = al._run(b, ctx, cfg, start, day, al._Truncated(b.reader_off, day, ()), tuple(variables), state, ext)
        bl = al._run(b, ctx, cfg, start, day, al._Truncated(b.reader_off, day, al.POST_RACE + tuple(LEGACY_PRICE_COLUMNS)),
                     tuple(variables), state, ext)
        u, k = al._day_rows(up, ctx, cfg, day, variables), al._day_rows(bl, ctx, cfg, day, variables)
        for v in names:
            x, y = u[v].to_numpy(float), k[v].to_numpy(float)
            both = ~np.isnan(x) & ~np.isnan(y)
            d = both & (x != y)
            if d.any():
                print("   e.g. upto / blanked:", list(zip(x[d][:5].round(6), y[d][:5].round(6))),
                      "median |rel diff|", float(np.median(np.abs(x[d] - y[d]) / np.maximum(np.abs(x[d]), 1e-12))))
            print(f"{v}: both {both.sum()}, differ when both {int((both & (x != y)).sum())}, only upto "
                  f"{int((~np.isnan(x) & np.isnan(y)).sum())}, only blanked {int((np.isnan(x) & ~np.isnan(y)).sum())}")
        node = up.plan.table.nodes
        for v in names:
            n = node[v]
            print(v, n.family, n.call_key, n.stage, list(n.inputs)[:6], {k2: n.params[k2] for k2 in list(n.params)[:6]})
    con.close()


if __name__ == "__main__":
    if len(sys.argv) > 2:
        detail(sys.argv[1], sys.argv[2:])
    else:
        main(sys.argv[1])
