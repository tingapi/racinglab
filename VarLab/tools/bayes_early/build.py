"""Builds cmp.bayes_early from variants ee, ec, et of early.py (settings and lam fitted on 2015-2016).
  python tools/bayes_early/build.py fit ee     one variant (read-only store; the three can run at once) ->
                                               outputs/reports/bayes_early/<v>.parquet and <v>.json
  python tools/bayes_early/build.py merge      -> cmp.bayes_early and outputs/reports/bayes_early.json"""
import json
import sys
import time
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import early as E  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes_early"
DB = ROOT / "outputs" / "varlab.duckdb"


def fit_one(v):
    t0 = time.time()
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    d = E.load(con, v)
    print(f"{v}: {len(d['x']):,} rows, {int((d['x'] == d['x']).sum()):,} figures", flush=True)
    p, fi = E.fit(d)
    r = E.filt(d, p)
    lam, li = E.fit_lam(con, d, r)
    info = {"params": p, **fi, "lam": lam, **li, "seconds": round(time.time() - t0)}
    print(f"  {v}: loglik {fi['loglik']:.5f} ({fi['iterations']} it); " + ", ".join(f"{k} {x:.4g}" for k, x in p.items())
          + f"; lam {lam:.3f}, lead loglik {li['lead_loglik']:.5f} (unscaled {li['unscaled']:.5f}, uniform "
          f"{li['uniform']:.5f}, {li['races']:,} races) ({time.time() - t0:.0f} s)", flush=True)
    pq.write_table(pa.table(E.features(d, r, lam, v)), OUTD / f"{v}.parquet")
    (OUTD / f"{v}.json").write_text(json.dumps(info, indent=1))


def merge():
    con = duckdb.connect(str(DB))
    vs = [v for v in E.RULES if (OUTD / f"{v}.parquet").exists()]
    sel = ", ".join(f"{v}.* EXCLUDE (race_id, runner_id)" for v in vs)
    src = f"read_parquet('{(OUTD / (vs[0] + '.parquet')).as_posix()}') {vs[0]}" + "".join(
        f" JOIN read_parquet('{(OUTD / (v + '.parquet')).as_posix()}') {v} USING (race_id, runner_id)" for v in vs[1:])
    con.execute(f"CREATE OR REPLACE TABLE cmp.bayes_early AS SELECT race_id, runner_id, {sel} FROM {src}")
    n = con.execute("SELECT count(*) FROM cmp.bayes_early").fetchall()[0][0]
    info = {v: json.loads((OUTD / f"{v}.json").read_text()) for v in vs}
    (ROOT / "outputs" / "reports" / "bayes_early.json").write_text(json.dumps(info, indent=1))
    print(f"cmp.bayes_early {n:,} rows, variants {vs}")


if __name__ == "__main__":
    fit_one(sys.argv[2]) if sys.argv[1] == "fit" else merge()
