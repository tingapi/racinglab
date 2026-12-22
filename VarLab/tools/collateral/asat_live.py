"""Live as-at check of collateral form: for each race, reload the clean runs from the store with race_date before the
race day only (nothing of that day), solve cold, and compare with cf.parquet (the warm-started daily build).
  python -u tools/collateral/asat_live.py [--races 450338 597291]"""
import argparse
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import build as B  # noqa: E402
import model as M  # noqa: E402
from varlab.features import e1, e9  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--races", nargs="*", type=int, default=[450338, 597291])
    a = ap.parse_args()
    s = json.loads((B.OUTD / "settings.json").read_text())["best"]
    cf = pd.read_parquet(B.OUTD / "cf.parquet")
    con = duckdb.connect(str(B.DB), read_only=True)
    worst = 0.0
    for rid in a.races:
        rdate, day = con.execute(f"SELECT race_date, (race_date - {e1.DAY0})::BIGINT FROM canon.event "
                                 f"WHERE race_id = {rid} LIMIT 1").fetchone()
        runs = con.execute(f"""
            SELECT runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_id, x FROM (
                SELECT runner_id, race_date, race_id, race_kind, {e9._x_sql()} AS x FROM meas.feat
                WHERE race_date < DATE '{rdate}' AND race_date >= DATE '{rdate}' - INTERVAL {M.WINDOW} DAYS)
            WHERE race_kind = 'race' AND x IS NOT NULL""").fetchnumpy()
        dogs = con.execute(f"SELECT runner_id FROM canon.event WHERE race_id = {rid} ORDER BY runner_id").fetchnumpy()
        D = M.Data(np.asarray(runs["runner_id"]), np.asarray(runs["day"]), np.asarray(runs["race_id"]),
                   np.asarray(runs["x"]))
        assert D.day.max() < day
        it, _ = M.solve(D, day - M.WINDOW, day, s["q_r"], s["p0_r"], rtol=1e-10, maxiter=5000)
        mu, sd, n, nm, dd = M.targets(D, M.state_counts(D), np.asarray(dogs["runner_id"]), day, s["q_r"], s["p0_r"],
                                      s["s2"])
        got = cf[cf.race_id == rid].sort_values("runner_id")
        d_mu, d_sd = np.abs(got["cf__mu"].to_numpy() - mu).max(), np.abs(got["cf__sd"].to_numpy() - sd).max()
        same_n = (got["cf__n_runs"].to_numpy() == n).all()
        worst = max(worst, d_mu, d_sd)
        print(f"race {rid} ({rdate}): {len(mu)} runners, cold solve {it} CG iterations; max |mu diff| {d_mu:.2e}, "
              f"max |sd diff| {d_sd:.2e}, runs equal {same_n}", flush=True)
        print(pd.DataFrame({"runner_id": dogs["runner_id"], "mu_live": mu, "mu_build": got["cf__mu"].to_numpy(),
                            "sd_live": sd, "n_runs": n}).round(4).to_string(index=False), flush=True)
    print(("CLEAN" if worst < 1e-4 else "DIFFERENT") + f" (max difference {worst:.1e})", flush=True)


if __name__ == "__main__":
    main()
