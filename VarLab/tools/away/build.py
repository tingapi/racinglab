"""Builds the E16 prototype away par v2 (tools/away).
  python tools/away/build.py fit     (read-only store) -> outputs/reports/away/{away_par, away_rating}.parquet, away.json
  python tools/away/build.py load    -> cmp.away_par (allow_e, early_v2 per run), cmp.bayes_away (per race entry)
fit:
  1. the early day allowance and figure v2 for every run; how v2 carries to the next run against v1 (by change kind)
  2. three ratings (settings fitted on E10's FIT years):
       bea  figure v2 + the change term (q, s2, nu0, P0, c_trk, c_dst free; the rest E10's)
       ben  figure v2, no change term (q, s2, nu0, P0 free)
       bec  figure v1 (E10's) + the change term (c_trk, c_dst free; E10's PARAMS)
     and each one's lam (P(lead) scale) as E10's fit_lam
  3. race features of every declared entry: bea with the first-bend features, ben and bec without."""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import away_par as A  # noqa: E402
from varlab.features import e10  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "away"
DB = ROOT / "outputs" / "varlab.duckdb"
EVENTS, RUNS = "canon.event", "meas.feat"

CARRY = """
WITH r AS (SELECT f.runner_id, f.race_date, f.event_seq, f.race_id, f.venue_id, f.distance_m,
                  f.early_speed_par AS v1, f.early_speed_par * (1 + a.allow_e) AS v2
           FROM meas.feat f JOIN _away_allow a USING (race_id, runner_id)
           WHERE f.race_kind = 'race' AND {rule} AND f.early_speed_par BETWEEN 85 AND 115
             AND f.race_date BETWEEN DATE '2015-01-01' AND DATE '2019-12-31'),
p AS (SELECT *, lag(v1) OVER w AS p1, lag(v2) OVER w AS p2, lag(venue_id) OVER w AS pv, lag(distance_m) OVER w AS pd,
             lag(race_date) OVER w AS pdate
      FROM r WINDOW w AS (PARTITION BY runner_id ORDER BY race_date, event_seq, race_id))
SELECT CASE WHEN venue_id = pv AND distance_m = pd THEN 'same track and distance'
            WHEN venue_id = pv THEN 'same track, other distance' ELSE 'other track' END AS kind,
       count(*) AS pairs, corr(v1, p1) AS corr_v1, corr(v2, p2) AS corr_v2, stddev(v1 - p1) AS sd_v1,
       stddev(v2 - p2) AS sd_v2
FROM p WHERE p1 IS NOT NULL AND race_date - pdate <= 90 GROUP BY 1 ORDER BY 1"""


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    rid, nid, a, v2 = A.allowance(con, RUNS)
    pd.DataFrame({"race_id": rid, "runner_id": nid, "allow_e": a.astype(np.float32),
                  "early_v2": v2.astype(np.float32)}).to_parquet(OUTD / "away_par.parquet", index=False)
    print(f"1. allowance for {len(a):,} runs: sd {np.nanstd(a) * 100:.3f}% (5-95%: {np.nanpercentile(a, 5) * 100:.2f}"
          f" .. {np.nanpercentile(a, 95) * 100:.2f}); figure v2 for {np.isfinite(v2).sum():,} ({time.time() - t0:.0f} s)",
          flush=True)
    rule = e10.RULE                     # its columns are meas.feat's only: unqualified is fine in the join
    con.register("_away_allow", pd.DataFrame({"race_id": rid, "runner_id": nid, "allow_e": a}))
    carry = con.execute(CARRY.format(rule=rule)).df()
    print("   carry to the next race run (within 90 days), v1 against v2:\n" + carry.round(3).to_string(index=False),
          flush=True)
    runs2 = A.runs_v2(con, RUNS)
    res = {"allowance": {"sd": float(np.nanstd(a)), "carry": carry.to_dict("records")}}
    d2 = A.load(con, runs2, EVENTS)
    print(f"2. ratings ({len(d2['x']):,} rows, {time.time() - t0:.0f} s)", flush=True)
    base = {**e10.PARAMS, **A._START_C}
    p_bea, i_bea = A.fit(d2, base, ["q", "s2", "nu0", "P0", "c_trk", "c_dst"])
    p_ben, i_ben = A.fit(d2, {**e10.PARAMS, "c_trk": 0.0, "c_dst": 0.0}, ["q", "s2", "nu0", "P0"])
    r_bea, r_ben = A.run(d2, p_bea), A.run(d2, p_ben)
    lam_bea, ll_bea = A.fit_lam(con, d2, r_bea, RUNS)
    lam_ben, ll_ben = A.fit_lam(con, d2, r_ben, RUNS)
    rtb = A.bend(con, d2["race_id"][e10._targets(d2)])
    ids, f = A.features(d2, r_bea, lam_bea, rtb, "bea")
    _, g = A.features(d2, r_ben, lam_ben, rtb, "ben", bend_feats=False)
    del d2, r_bea, r_ben
    d1 = A.load(con, RUNS, EVENTS)
    p_bec, i_bec = A.fit(d1, base, ["c_trk", "c_dst"])
    r_bec = A.run(d1, p_bec)
    r_e10 = A.run(d1, {**e10.PARAMS, "c_trk": 0.0, "c_dst": 0.0}, e10._fit_mask(d1))
    lam_bec, ll_bec = A.fit_lam(con, d1, r_bec, RUNS)
    print(f"   E10 as stored: mean loglik {r_e10['ll'] / r_e10['n_fit']:.5f}, lam {e10.OUTCOME['lam']}", flush=True)
    ids1, h = A.features(d1, r_bec, lam_bec, rtb, "bec", bend_feats=False)
    assert (ids1["race_id"] == ids["race_id"]).all() and (ids1["runner_id"] == ids["runner_id"]).all()
    out = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in {**f, **g, **h}.items()}})
    out.to_parquet(OUTD / "away_rating.parquet", index=False)
    res["ratings"] = {"bea": {"params": p_bea, **i_bea, "lam": lam_bea, "lead_ll": ll_bea},
                      "ben": {"params": p_ben, **i_ben, "lam": lam_ben, "lead_ll": ll_ben},
                      "bec": {"params": p_bec, **i_bec, "lam": lam_bec, "lead_ll": ll_bec},
                      "e10": {"loglik": r_e10["ll"] / r_e10["n_fit"], "lam": e10.OUTCOME["lam"]}}
    res["coverage"] = {k: round(float(np.isfinite(v).mean()), 4) for k, v in {**f, **g, **h}.items()}
    res["new_share"] = {"trk": float(np.nanmean(f["bea__new_trk"])), "dst": float(np.nanmean(f["bea__new_dst"]))}
    res["seconds"] = round(time.time() - t0)
    (OUTD / "away.json").write_text(json.dumps(res, indent=1, default=float))
    print(f"3. {len(out):,} entries; new track {res['new_share']['trk']:.3%}, new distance "
          f"{res['new_share']['dst']:.3%}; done ({time.time() - t0:.0f} s)", flush=True)


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    for t, f in (("away_par", "away_par"), ("bayes_away", "away_rating")):
        con.execute(f"CREATE OR REPLACE TABLE cmp.{t} AS SELECT * FROM read_parquet('{(OUTD / f).as_posix()}.parquet')")
        print(f"cmp.{t} {con.execute(f'SELECT count(*) FROM cmp.{t}').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
