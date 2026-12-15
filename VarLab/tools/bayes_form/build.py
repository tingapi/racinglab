"""Builds cmp.bayes_form: shrunk event rates (br__*) and trainer form (btf__*) for every race entry (tools/bayes_form).
  python tools/bayes_form/build.py fit     (read-only store) -> outputs/reports/bayes_form/{form.parquet, form.json}
  python tools/bayes_form/build.py load    -> cmp.bayes_form"""
import gc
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
import form as F  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes_form"
DB = ROOT / "outputs" / "varlab.duckdb"


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    d = F.load_rates(con)
    print(f"rates: {len(d['dog']):,} rows ({time.time() - t0:.0f} s)", flush=True)
    rp = F.fit_rates(d)
    ids, feats = F.rate_features(d, rp)
    R = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in feats.items()}})
    del d, feats
    gc.collect()
    print(f"rates done ({time.time() - t0:.0f} s)", flush=True)
    dt = F.load_trainer(con)
    print(f"trainer: {len(dt['key']):,} rows ({time.time() - t0:.0f} s)", flush=True)
    tp, ti = F.fit_trainer(dt)
    ids, feats = F.trainer_features(dt, tp)
    T = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in feats.items()}})
    del dt
    gc.collect()
    out = R.merge(T, on=["race_id", "runner_id"], how="left")
    out.to_parquet(OUTD / "form.parquet", index=False)
    (OUTD / "form.json").write_text(json.dumps({"rates": rp, "trainer": tp, "trainer_fit": ti,
                                                "seconds": round(time.time() - t0)}, indent=1))
    print(f"{len(out):,} entries, {out.shape[1] - 2} features; trainer missing for "
          f"{out['btf__form'].isna().mean():.2%} ({time.time() - t0:.0f} s)", flush=True)


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"CREATE OR REPLACE TABLE cmp.bayes_form AS SELECT * FROM "
                f"read_parquet('{(OUTD / 'form.parquet').as_posix()}')")
    print(f"cmp.bayes_form {con.execute('SELECT count(*) FROM cmp.bayes_form').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
