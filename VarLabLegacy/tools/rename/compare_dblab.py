"""Mapping check (V3 gate V3b): the converted code on the DBLab-fed month vs the same code on the legacy-fed month,
on runs matched by race and trap (tools/mapping/match.py). Both from an empty state; this checks the inputs, it is
not a comparison with legacy's own outputs. Prints the share of matched runs agreeing per variable."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ym = sys.argv[1].replace("-", "")
leg = pd.read_parquet(ROOT / f"outputs/rename_check/after_{ym}.parquet")
db = pd.read_parquet(ROOT / f"outputs/rename_check/dblab_{ym}.parquet")
mt = pd.read_parquet(ROOT / f"outputs/mapping/matched1_{ym}.parquet")
mt = mt[mt.D_race_status_db == "resulted"][["L_ra_csr_raceid", "L_ru_startingtrap", "D_race_id", "D_trap"]]
leg = leg.merge(mt, left_on=["key_ra_race_id", "key_ru_trap"], right_on=["L_ra_csr_raceid", "L_ru_startingtrap"])
both = leg.merge(db, left_on=["D_race_id", "D_trap"], right_on=["key_ra_race_id", "key_ru_trap"], suffixes=("_l", "_d"))
print(f"matched runs: {len(both):,} (legacy-fed {len(leg):,}, DBLab-fed {len(db):,})")
cols = [c for c in db.columns if not c.startswith("key_")]
rows = []
for c in cols:
    x, y = both[c + "_l"].astype(float).to_numpy(), both[c + "_d"].astype(float).to_numpy()
    same = np.isclose(x, y, rtol=1e-5, atol=1e-6, equal_nan=True)
    rows.append((c, same.mean()))
r = pd.DataFrame(rows, columns=["variable", "agree"]).sort_values("agree")
print("variables agreeing on >= 99% of runs:", (r.agree >= 0.99).sum(), "of", len(r),
      "; >= 95%:", (r.agree >= 0.95).sum(), "; median", round(r.agree.median(), 4))
pd.set_option("display.width", 200)
print(r.head(25).to_string(index=False))
r.to_csv(ROOT / f"outputs/rename_check/dblab_agree_{ym}.csv", index=False)

# how close, not only how often exactly equal: correlation per variable on runs where both have a value
corr = []
for c in cols:
    x, y = both[c + "_l"].astype(float), both[c + "_d"].astype(float)
    ok = x.notna() & y.notna() & np.isfinite(x) & np.isfinite(y)
    corr.append((c, ok.mean(), x[ok].corr(y[ok]) if ok.sum() > 2 and x[ok].std() > 0 and y[ok].std() > 0 else np.nan))
cr = pd.DataFrame(corr, columns=["variable", "both_present", "corr"])
r = r.merge(cr, on="variable")
r.to_csv(ROOT / f"outputs/rename_check/dblab_agree_{ym}.csv", index=False)
print("correlation: median", round(cr["corr"].median(), 4), "; >= 0.99:", int((cr["corr"] >= 0.99).sum()),
      "; >= 0.95:", int((cr["corr"] >= 0.95).sum()), "; < 0.9:", int((cr["corr"] < 0.9).sum()), "of", len(cr))
print(r.sort_values("corr").head(12)[["variable", "agree", "corr"]].to_string(index=False))
