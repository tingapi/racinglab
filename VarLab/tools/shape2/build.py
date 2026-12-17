"""Builds cmp.shape2: E14 prototype race shape v2 (sh2__*) for every declared race entry (tools/shape2).
  python tools/shape2/build.py fit     (read-only store) -> outputs/reports/shape2/{shape2.parquet, shape2.json}
  python tools/shape2/build.py load    -> cmp.shape2
fit: delta and k on 2015-2016 (early trouble in the comments against trap + crowding index), the features for every
entry, and the direct check on 2017-2019: early-trouble rate by decile of the crowding index and one-variable
log-likelihoods for sh2 crowd / interference, shp__crowd_risk and the joint model's P(crowded)."""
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
import shape2 as S2  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "shape2"
DB = ROOT / "outputs" / "varlab.duckdb"


def _trouble(con, d):
    """tr_early of each row's run (NaN when it did not take part or has no parsed comment)."""
    y = con.execute("""SELECT race_id, runner_id, tr_early::DOUBLE AS y FROM meas.feat
                       WHERE race_kind = 'race' AND n_tokens > 0""").df()
    k = pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]})
    return k.merge(y, on=["race_id", "runner_id"], how="left")["y"].to_numpy(np.float64)


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    d = S2.load(con)
    y = _trouble(con, d)
    year = pd.to_datetime(d["race_date"]).year.to_numpy()
    print(f"{len(d['race_id']):,} entries, {np.isfinite(y).sum():,} with a comment ({time.time() - t0:.0f} s)",
          flush=True)
    fm = (year >= 2015) & (year <= 2016)
    st = S2.fit({k: v[fm] for k, v in d.items()}, y[fm], np.ones(fm.sum(), bool))   # whole races (one year each)
    print(f"fitted: delta {st['delta']}, k {st['k']} (loglik {st['ll']:.6f}, traps only {st['ll_traps']:.6f})",
          flush=True)
    ids, f = S2.features(d, st["delta"], st["k"])
    out = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in f.items()}})
    out.to_parquet(OUTD / "shape2.parquet", index=False)
    cover = {k: round(float(np.isfinite(v).mean()), 4) for k, v in f.items()}
    for k, v in f.items():
        print(f"  {k:22s} cover {cover[k]:.3f}  mean {np.nanmean(v):9.4f}  sd {np.nanstd(v):8.4f}", flush=True)
    direct = check(con, d, y, year, f)
    (OUTD / "shape2.json").write_text(json.dumps({**st, "coverage": cover, "direct": direct,
                                                  "seconds": round(time.time() - t0)}, indent=1))
    print(f"done ({time.time() - t0:.0f} s)", flush=True)


def check(con, d, y, year, f):
    """2017-2019: early trouble by decile of sh2__crowd; one-variable (plus traps) log-likelihoods."""
    ev = (year >= 2017) & (year <= 2019) & np.isfinite(y)
    k = pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]})
    other = k.merge(con.execute("SELECT race_id, runner_id, shp__crowd_risk FROM feat.shp").df(),
                    on=["race_id", "runner_id"], how="left").merge(
        con.execute("SELECT race_id, runner_id, jp_int__p_crowded FROM cmp.bayes_joint").df(),
        on=["race_id", "runner_id"], how="left")
    cand = {"sh2__crowd": f["sh2__crowd"], "sh2__interf": f["sh2__interf"], "sh2__crowd_nb": f["sh2__crowd_nb"],
            "shp__crowd_risk": other["shp__crowd_risk"].to_numpy(np.float64),
            "jp_int__p_crowded": other["jp_int__p_crowded"].to_numpy(np.float64)}
    m = ev & np.all([np.isfinite(v) for v in cand.values()], 0)
    trap = np.nan_to_num(d["trap"][m])
    base, _ = S2._logit_ll(S2.trap_design(trap), y[m])
    res = {"rows": int(m.sum()), "rate": float(y[m].mean()), "ll_traps": base}
    print(f"direct check 2017-2019, {m.sum():,} runs, early-trouble rate {y[m].mean():.4f}; traps only {base:.6f}",
          flush=True)
    for n, v in cand.items():
        x = (v[m] - v[m].mean()) / max(v[m].std(), 1e-12)
        ll, b = S2._logit_ll(S2.trap_design(trap, x), y[m])
        res[n] = {"ll": ll, "gain": ll - base, "slope_per_sd": float(b[-1])}
        print(f"  {n:20s} loglik {ll:.6f}  gain {ll - base:+.6f}  slope per sd {b[-1]:+.4f}", flush=True)
    x = f["sh2__crowd"][m]
    q = pd.qcut(pd.Series(x).rank(method="first"), 10, labels=False).to_numpy()
    res["deciles"] = [{"decile": int(i), "crowd": float(x[q == i].mean()), "rate": float(y[m][q == i].mean())}
                      for i in range(10)]
    print("  by decile of sh2__crowd: " + ", ".join(f"{r['rate']:.3f}" for r in res["deciles"]), flush=True)
    return res


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"CREATE OR REPLACE TABLE cmp.shape2 AS SELECT * FROM "
                f"read_parquet('{(OUTD / 'shape2.parquet').as_posix()}')")
    print(f"cmp.shape2 {con.execute('SELECT count(*) FROM cmp.shape2').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
