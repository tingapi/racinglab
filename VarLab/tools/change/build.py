"""Builds cmp.circumstance: E13 prototype change-of-circumstance variables (cc__*) for every race entry (tools/change).
  python tools/change/build.py fit     (read-only store) -> outputs/reports/change/{change.parquet, change.json}
  python tools/change/build.py load    -> cmp.circumstance
Settings (constants, from 2014-2016 races only): the band of each track x distance (its most common grade letter) and
the rating step per class number for each letter (2015-2016, neighbouring classes at the same track)."""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import change as CH  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "change"
DB = ROOT / "outputs" / "varlab.duckdb"
DAY = lambda s: (pd.Timestamp(s) - pd.Timestamp("2000-01-01")).days  # noqa: E731


def settings(con, races):
    bmap = CH.band_map(con)
    slopes = CH.fit_slopes(races, DAY("2015-01-01"), DAY("2016-12-31"))
    return bmap, slopes


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    d, races, venue = CH.load(con)
    print(f"{len(d['runner_id']):,} rows, {len(races['race_id']):,} rated races ({time.time() - t0:.0f} s)", flush=True)
    bmap, slopes = settings(con, races)
    print("slopes per class:", {k: round(v, 3) for k, v in sorted(slopes.items())}, flush=True)
    ids, f = CH.features(d, races, venue, bmap, slopes)
    out = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in f.items()}})
    out.to_parquet(OUTD / "change.parquet", index=False)
    cover = {k: round(float(np.isfinite(v).mean()), 4) for k, v in f.items()}
    (OUTD / "change.json").write_text(json.dumps({
        "slopes": slopes, "bands": {f"{v}|{dm}": b for (v, dm), b in bmap.items()}, "coverage": cover,
        "seconds": round(time.time() - t0)}, indent=1))
    print(f"{len(out):,} entries, {len(f)} features ({time.time() - t0:.0f} s)", flush=True)
    for k, c in cover.items():
        x = np.asarray(f[k], np.float64)
        print(f"  {k:24s} cover {c:.3f}  mean {np.nanmean(x):9.4f}  sd {np.nanstd(x):8.4f}", flush=True)


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"CREATE OR REPLACE TABLE cmp.circumstance AS SELECT * FROM "
                f"read_parquet('{(OUTD / 'change.parquet').as_posix()}')")
    print(f"cmp.circumstance {con.execute('SELECT count(*) FROM cmp.circumstance').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
