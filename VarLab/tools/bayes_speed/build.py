"""Builds cmp.bayes_feat in outputs/varlab.duckdb: per race runner, the Bayesian speed state before the race day and
the race probabilities it implies, in two variants: bz_ (dog-specific noise) and bp_ (one pooled noise).
Hyperparameters fitted on 2015-2016 (kalman.fit); sanity checks and parameters to outputs/reports/bayes_build.json.
Usage: python tools/bayes_speed/build.py"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import kalman as K  # noqa: E402
import race_prob as RP  # noqa: E402

STORE = ROOT / "outputs" / "varlab.duckdb"
OUT = ROOT / "outputs" / "reports" / "bayes_build.json"


def features(d, p, prefix, field):
    """State for every row, then race probabilities over the target rows (`field`: every declared entry), by race."""
    K.with_kappa(d, p["k_trl"])
    r = K.run(d, p)
    idx = np.flatnonzero(field)
    idx = idx[np.lexsort((d["runner_id"][idx], d["race_id"][idx]))]
    cols = {"race_id": d["race_id"][idx], "runner_id": d["runner_id"][idx]}
    for k in ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs"):
        cols[f"{prefix}_{k}"] = r[k][idx]
    pr = RP.probabilities(cols["race_id"], cols[f"{prefix}_mu"], cols[f"{prefix}_sd_pred"])
    for k, v in pr.items():
        cols[f"{prefix}_{k}"] = v
    return cols, r


def holdout(d, r, p, year):
    """Mean predictive log-likelihood and RMSE of race-run predictions in a held-out year."""
    yr = d["race_date"].astype("datetime64[Y]").astype(int) + 1970
    m = (yr == year) & np.isfinite(d["x"]) & ~d["trial"] & ~d["target"]
    e = d["x"][m] - r["mu"][m]
    V = r["sd_pred"][m] ** 2
    return {"loglik": float(np.mean(-0.5 * (np.log(2 * np.pi * V) + e ** 2 / V))), "rmse": float(np.sqrt(np.mean(e ** 2))),
            "runs": int(m.sum())}


def main():
    t0 = time.time()
    con = duckdb.connect(str(STORE))
    d = K.load(con, targets="canon.event")
    print(f"{len(d['x']):,} rows loaded", flush=True)
    field = d["target"]
    info, out = {}, None
    for prefix, pooled in (("bz", False), ("bp", True)):
        p, fi = K.fit(d, pooled=pooled)
        cols, r = features(d, p, prefix, field)
        info[prefix] = {"params": p, "fit": fi, "holdout_2017": holdout(d, r, p, 2017)}
        if out is None:
            out = cols
        else:
            assert (out["race_id"] == cols["race_id"]).all() and (out["runner_id"] == cols["runner_id"]).all()
            out.update({k: v for k, v in cols.items() if k.startswith(prefix)})
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.register("bf_arrow", pa.table(out))
    con.execute("CREATE OR REPLACE TABLE cmp.bayes_feat AS SELECT * FROM bf_arrow")
    con.unregister("bf_arrow")
    # sanity: against the decayed means, uncertainty by run count, sums of probabilities
    q = lambda s: con.execute(s).fetchall()  # noqa: E731
    info["corr"] = dict(zip(("hl4r", "hl30d", "hl365d"), q("""
        SELECT corr(b.bz_mu, h."rnr__speed_par__mean__hl4r"), corr(b.bz_mu, h."rnr__speed_par__mean__hl30d"),
               corr(b.bz_mu, h."rnr__speed_par__mean__hl365d")
        FROM cmp.bayes_feat b JOIN feat.hist_speed_par h USING (race_id, runner_id) WHERE b.bz_n_runs > 0""")[0]))
    info["by_runs"] = [dict(zip(("runs", "rows", "sd_post", "sd_noise", "sd_pred"), r)) for r in q("""
        SELECT least(bz_n_runs, 20)::INT AS n, count(*), avg(bz_sd_post), avg(bz_sd_noise), avg(bz_sd_pred)
        FROM cmp.bayes_feat GROUP BY 1 ORDER BY 1""")]
    info["sums"] = dict(zip(("win", "top2", "top3", "races"), q("""
        SELECT avg(w), avg(t2), avg(t3), count(*) FROM (SELECT race_id, sum(bz_p_win) w, sum(bz_p_top2) t2,
               sum(bz_p_top3) t3 FROM cmp.bayes_feat GROUP BY 1 HAVING count(*) >= 3)""")[0]))
    # decayed-mean baseline on the same 2017 race runs (RMSE only: it has no variance)
    info["rmse_2017_hl4r"] = q("""
        SELECT sqrt(avg(power(s.speed_par - h."rnr__speed_par__mean__hl4r", 2))), count(*)
        FROM meas.speed_par s JOIN feat.hist_speed_par h USING (race_id, runner_id)
        JOIN cmp.bayes_feat b USING (race_id, runner_id)
        WHERE year(s.race_date) = 2017 AND s.race_kind = 'race' AND s.clean_run AND b.bz_n_runs > 0
          AND h."rnr__speed_par__mean__hl4r" IS NOT NULL""")[0]
    info["rmse_2017_bz_same_rows"] = q("""
        SELECT sqrt(avg(power(s.speed_par - b.bz_mu, 2))) FROM meas.speed_par s
        JOIN feat.hist_speed_par h USING (race_id, runner_id) JOIN cmp.bayes_feat b USING (race_id, runner_id)
        WHERE year(s.race_date) = 2017 AND s.race_kind = 'race' AND s.clean_run AND b.bz_n_runs > 0
          AND h."rnr__speed_par__mean__hl4r" IS NOT NULL""")[0][0]
    info["rows"] = len(out["race_id"])
    info["seconds"] = round(time.time() - t0)
    OUT.write_text(json.dumps(info, indent=1, default=float))
    print(json.dumps({k: v for k, v in info.items() if k != "by_runs"}, indent=1, default=float))


if __name__ == "__main__":
    main()
