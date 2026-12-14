"""Rename check (V3 step 5): run the copied code on one probed legacy month from an empty state and save the 818
UK variables. Run before and after the input rename; compare with compare.py. A refactoring check only (same code
before and after), not a comparison with legacy outputs.

    python tools/rename/run_month.py 2019-06 before   # unrenamed code
    python tools/rename/run_month.py 2019-06 after    # renamed code (its update-cell mapping carries the new names)
"""
import json
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from varlablegacy.legacy import api
from varlablegacy.legacy.adapters.parquet_store import ParquetStateStore
from varlablegacy.legacy.context import Country, RunContext, RunMode, Sport
from varlablegacy.legacy.families.inputs import Period
from varlablegacy.legacy.kernels.update_cell import (assemble_update_cell_months, postprocess_update_cell_sql,
                                                    rename_update_cell)
from varlablegacy.legacy.plan.planner import PlanCache
from varlablegacy.legacy.plan.runner import run_period
from varlablegacy.legacy.runconfig import Config

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "rename_check"


def main(ym, tag):
    OUT.mkdir(parents=True, exist_ok=True)
    y, m = map(int, ym.split("-"))
    start = date(y, m, 1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    ctx = RunContext(Country.UK, Sport.GreyhoundRacing, RunMode.STATIC, end, is_post_race=True)
    cfg = Config(ctx)
    raw = pd.read_parquet(ROOT / "outputs" / "mapping" / f"month_{y}{m:02d}.parquet")
    if tag == "after":   # renamed code: the identity-mapped raw columns carry the new names too
        raw = raw.rename(columns=json.loads((ROOT / "mapping" / "rename.json").read_text(encoding="utf-8")))
    frame = assemble_update_cell_months([postprocess_update_cell_sql(raw, retain_empty_columns=False)], start, end)
    frame = rename_update_cell(frame, cfg.update_cell_mapping)
    with tempfile.TemporaryDirectory() as tmp:
        state = ParquetStateStore(root=tmp).load(ctx, start, intramonth=False)
        t0 = time.time()
        res = run_period(api.default_registry(), PlanCache(), ctx, cfg, Period(start, end, "walk", start - end), frame,
                         tuple(cfg.variable_list), state, batch_rows=True)
    cols = [c for c in cfg.variable_list if c in res.batch]
    out = res.batch.to_frame(cols)
    out.to_parquet(OUT / f"{tag}_{y}{m:02d}.parquet")
    print(f"{tag}: {len(out):,} rows x {len(cols)} of {len(cfg.variable_list)} variables in {time.time() - t0:,.0f}s")


if __name__ == "__main__":
    main(*sys.argv[1:])
