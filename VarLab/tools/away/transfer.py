"""E16 step 1 (tools/away): how a dog's away figure carries across tracks and distances (read-only study).

Race runs 2015-2019 that are clean (clean_run), with an away time and early_speed_par in [85, 115]. Each run is
paired with the dog's previous race run. Measures compared:
  pct     early_speed_par (100 x early par / away time; the current scale)
  pct_d   pct less its venue-day mean and its track x distance x trap mean (a rough day and trap correction; uses
          the same day, so a diagnostic only, not a feature)
  sec     seconds lost to par: away time - early par (lower = faster), with the same corrections (sec_d)
  mps     early_speed (m/s over the away distance)
Tables:
  A  correlation of each measure with the previous run's, by change type
  B  track or distance changes: slope of pct_d on the previous pct_d, and of sec_d on the previous sec_d, by the
     ratio of early pars (new / old): a fixed seconds offset (a break) predicts a flat slope in seconds and a
     percent slope that falls with the ratio; a pure percent ability predicts the reverse
  C  the same by the change in the published run to the first bend (both known)
  D  mean change of pct_d after a change, by trap group and by whether the dog was quick or slow away before
Output: outputs/reports/away/transfer.json and the printed tables.
Usage: python tools/away/transfer.py"""
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUTD = ROOT / "outputs" / "reports" / "away"

SQL = """
WITH r AS (
  SELECT runner_id, race_id, race_date, event_seq, venue_id, distance_m, start_pos, early_speed_par AS pct,
         cap_early_s - par_early_s AS sec, early_speed AS mps, par_early_s AS par, x_early_m AS x,
         run_to_bend_m AS rtb
  FROM meas.speed_par
  WHERE race_kind = 'race' AND clean_run AND early_speed_par BETWEEN 85 AND 115 AND par_early_s > 0
    AND race_date BETWEEN DATE '2015-01-01' AND DATE '2019-12-31'),
d AS (
  SELECT *, pct - avg(pct) OVER (PARTITION BY venue_id, race_date) AS pct_v,
         sec - avg(sec) OVER (PARTITION BY venue_id, race_date) AS sec_v FROM r),
t AS (
  SELECT *, pct_v - avg(pct_v) OVER (PARTITION BY venue_id, distance_m, start_pos) AS pct_d,
         sec_v - avg(sec_v) OVER (PARTITION BY venue_id, distance_m, start_pos) AS sec_d FROM d)
SELECT *, lag(pct) OVER w AS p_pct, lag(pct_d) OVER w AS p_pct_d, lag(sec) OVER w AS p_sec,
       lag(sec_d) OVER w AS p_sec_d, lag(mps) OVER w AS p_mps, lag(venue_id) OVER w AS p_venue,
       lag(distance_m) OVER w AS p_dist, lag(par) OVER w AS p_par, lag(rtb) OVER w AS p_rtb,
       lag(race_date) OVER w AS p_date
FROM t WINDOW w AS (PARTITION BY runner_id ORDER BY race_date, event_seq, race_id)"""


def _slope(y, x):
    x, y = x - x.mean(), y - y.mean()
    return float((x * y).sum() / (x * x).sum())


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    p = con.execute(SQL).df()
    p = p[p["p_pct"].notna() & ((p["race_date"] - p["p_date"]).dt.days <= 90)].copy()
    p["kind"] = np.where((p.venue_id == p.p_venue) & (p.distance_m == p.p_dist), "same track and distance",
                         np.where(p.venue_id == p.p_venue, "same track, other distance", "other track"))
    out = {}
    print("A  correlation with the previous run (within 90 days)")
    A = []
    for k, g in p.groupby("kind"):
        row = {"kind": k, "pairs": len(g)}
        for m in ("pct", "pct_d", "sec", "sec_d", "mps"):
            row[m] = round(float(g[m].corr(g[f"p_{m}"])), 3)
        A.append(row)
    A = pd.DataFrame(A)
    print(A.to_string(index=False))
    out["A"] = A.to_dict("records")

    ch = p[p.kind != "same track and distance"].copy()
    ch["ratio"] = ch["par"] / ch["p_par"]
    bins = [0, 0.8, 0.95, 1.05, 1.25, 10]
    ch["rbin"] = pd.cut(ch["ratio"], bins)
    print("\nB  after a track or distance change: slope on the previous run by early par ratio (new / old)")
    B = []
    for b, g in ch.groupby("rbin", observed=True):
        B.append({"ratio": str(b), "pairs": len(g), "slope_pct_d": round(_slope(g.pct_d, g.p_pct_d), 3),
                  "slope_sec_d": round(_slope(g.sec_d, g.p_sec_d), 3),
                  "corr_pct_d": round(float(g.pct_d.corr(g.p_pct_d)), 3),
                  "corr_sec_d": round(float(g.sec_d.corr(g.p_sec_d)), 3)})
    B = pd.DataFrame(B)
    print(B.to_string(index=False))
    out["B"] = B.to_dict("records")

    cb = ch[ch.rtb.notna() & ch.p_rtb.notna()].copy()
    cb["drtb"] = pd.cut(cb.rtb - cb.p_rtb, [-1000, -25, -5, 5, 25, 1000])
    print("\nC  after a change, by the change in the published run to the first bend (m)")
    C = []
    for b, g in cb.groupby("drtb", observed=True):
        C.append({"d_run_to_bend": str(b), "pairs": len(g), "slope_pct_d": round(_slope(g.pct_d, g.p_pct_d), 3),
                  "corr_pct_d": round(float(g.pct_d.corr(g.p_pct_d)), 3),
                  "mean_change_quick": round(float((g.pct_d - g.p_pct_d)[g.p_pct_d > 1].mean()), 3),
                  "mean_change_slow": round(float((g.pct_d - g.p_pct_d)[g.p_pct_d < -1].mean()), 3)})
    C = pd.DataFrame(C)
    print(C.to_string(index=False))
    out["C"] = C.to_dict("records")

    ch["trapg"] = pd.cut(ch.start_pos, [0, 2, 4, 8], labels=["1-2", "3-4", "5-6"])
    ch["was"] = np.where(ch.p_pct_d > 1, "quick away before", np.where(ch.p_pct_d < -1, "slow away before", "middle"))
    print("\nD  after a change: mean pct_d now and before, by trap group and earlier away speed")
    D = ch.groupby(["trapg", "was"], observed=True).agg(pairs=("pct_d", "size"), now=("pct_d", "mean"),
                                                         before=("p_pct_d", "mean")).reset_index()
    D["kept_share"] = (D.now / D.before).round(3)
    print(D.round(3).to_string(index=False))
    out["D"] = D.astype({"trapg": str}).round(4).to_dict("records")
    (OUTD / "transfer.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
