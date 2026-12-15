"""Builds cmp.bayes_refine from the variants of refine.py (settings, prior and lam fitted on 2015-2016).
  python tools/bayes_refine/build.py fit <variant>   (read-only store; variants can run at once) ->
                                                    outputs/reports/bayes_refine/<v>.parquet and <v>.json
  python tools/bayes_refine/build.py merge          -> cmp.bayes_refine"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "bayes_speed"))
sys.path.insert(0, str(ROOT / "tools" / "bayes_early"))
import early as EA  # noqa: E402
import refine as R  # noqa: E402
import variants as V  # noqa: E402
from varlab.features import e9, e10  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes_refine"
DB = ROOT / "outputs" / "varlab.duckdb"


def fit_one(v):
    t0 = time.time()
    kind, t, prior = R.VARIANTS[v]
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    d, A = R.load(con, kind)
    base = dict(e9.PARAMS) if kind == "speed" else dict(e10.PARAMS)
    info = {}
    prior_row = None
    if prior:
        X, names, y, _ = R.prior_design(con, d, A, base, kind)
        beta, bi = R.fit_beta(X, y, A)
        info["prior"] = {"beta": dict(zip(names, map(float, beta))), **bi}
        prior_row = (X @ beta)[np.searchsorted(A["runner_id"], d["dog"])]
        print(f"{v}: prior on {bi['dogs']:,} dogs, r2 {bi['r2']:.3f}, resid sd {bi['resid_sd']:.3f}; "
              + ", ".join(f"{k} {b:+.3f}" for k, b in zip(names[:9], beta[:9])), flush=True)
    p, m0row, fi = R.fit(d, kind, t, prior_row, base)
    r = R.run(d, p, m0row, p.get("nut", 0.0), kind)
    lam, li = (V.fit_lam(con, d, r) if kind == "speed" else EA.fit_lam(con, d, r))
    li = {"winner_loglik": li} if kind == "speed" else li
    info.update(params=p, **fi, lam=lam, **li, seconds=round(time.time() - t0))
    print(f"  {v}: loglik {fi['loglik']:.5f} ({fi['iterations']} it); " + ", ".join(f"{k} {x:.4g}" for k, x in p.items())
          + f"; lam {lam:.3f}; {li} ({time.time() - t0:.0f} s)", flush=True)
    cols = V.features(d, r, lam, v) if kind == "speed" else EA.features(d, r, lam, v)
    pq.write_table(pa.table(cols), OUTD / f"{v}.parquet")
    (OUTD / f"{v}.json").write_text(json.dumps(info, indent=1))


def merge():
    con = duckdb.connect(str(DB))
    vs = [v for v in R.VARIANTS if (OUTD / f"{v}.parquet").exists()]
    sel = ", ".join(f"{v}.* EXCLUDE (race_id, runner_id)" for v in vs)
    src = f"read_parquet('{(OUTD / (vs[0] + '.parquet')).as_posix()}') {vs[0]}" + "".join(
        f" JOIN read_parquet('{(OUTD / (v + '.parquet')).as_posix()}') {v} USING (race_id, runner_id)" for v in vs[1:])
    con.execute(f"CREATE OR REPLACE TABLE cmp.bayes_refine AS SELECT race_id, runner_id, {sel} FROM {src}")
    n = con.execute("SELECT count(*) FROM cmp.bayes_refine").fetchall()[0][0]
    print(f"cmp.bayes_refine {n:,} rows, variants {vs}")


if __name__ == "__main__":
    fit_one(sys.argv[2]) if sys.argv[1] == "fit" else merge()
