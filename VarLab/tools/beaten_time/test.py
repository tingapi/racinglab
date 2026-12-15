"""Would a better beaten time help? (the human, 2026-12-15). GBGB publishes a beaten dog's time as the winner's time +
0.08 s per length beaten, at every distance and speed. If a length is a fixed distance (about L metres), its time is
L / speed. Variants of the time behind the winner for a dog b lengths behind (b = lengths_behind_winner):
  flat    0.08 b, as published (current)
  wspeed  b L / v_w, v_w = distance / the winner's time
  own     the dog's own average speed: t = t_w / (1 - b L / d), so t - t_w = t_w b L / (d - b L)
L is set so that the mean seconds per length over 2015-2016 beaten finishers is 0.08 (the published scale).
Each variant changes only the beaten part of the published time (rounding kept): time' = time + (new - 0.08 b);
the speed figure is scaled by time / time' (speed_par and the net figure; pars and allowances are left as built, a
second-order effect). Tested by the E9 rating (net figure): settings refitted on 2015-2016 per variant (predictive
log-likelihood of the next run, comparable across variants), lam refitted, then the winner log score of p_win over
the 2017-2019 races with one winner.
Usage: python tools/beaten_time/test.py [variant ...]  (one variant per process; results to outputs/reports/beaten_time)"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab.features import e9  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "beaten_time"
SPL = 0.08


def runs_sql(variant, L):
    if variant == "flat":
        new = f"{SPL} * b"
    elif variant == "wspeed":
        new = f"b * {L} * tw / distance_m"
    else:
        new = f"tw * b * {L} / (distance_m - b * {L})"
    return f"""
        WITH e AS (SELECT race_id, runner_id, finish_time_s AS t, lengths_behind_winner AS b,
                          min(finish_time_s) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1)
                              OVER (PARTITION BY race_id) AS tw
                   FROM v.canon.event),
        f AS (SELECT m.*, e.t, e.b, e.tw,
                     CASE WHEN e.b > 0 AND e.tw > 0 AND e.t > 0 AND m.place > 1 AND m.distance_m > 100
                          THEN e.t / (e.t + ({new}) - {SPL} * e.b) ELSE 1.0 END AS r
              FROM v.meas.feat m LEFT JOIN e USING (race_id, runner_id))
        SELECT source, race_id, runner_id, race_date, event_seq, race_kind, n_took_part, clean_run, r,
               speed_par * coalesce(r, 1) AS speed_par,
               speed_par * coalesce(r, 1) + (speed_par_net - speed_par) AS speed_par_net
        FROM f"""


def calibrate(con):
    """L with mean(L / v_w) = 0.08 over 2015-2016 beaten finishers (b in [0.5, 15]; races with a distance)."""
    v = con.execute(f"""
        WITH e AS (SELECT race_id, race_date, distance_m, lengths_behind_winner AS b, entry_status, finish_pos,
                          min(finish_time_s) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1)
                              OVER (PARTITION BY race_id) AS tw FROM v.canon.event WHERE race_kind = 'race')
        SELECT avg(tw / distance_m) FROM e WHERE race_date BETWEEN DATE '{e9.FIT[0]}' AND DATE '{e9.FIT[1]}'
          AND entry_status = 'ran' AND finish_pos > 1 AND b BETWEEN 0.5 AND 15 AND tw > 0 AND distance_m > 100
        """).fetchall()[0][0]
    return SPL / v


def winner_score(con, d, r, lam):
    i = np.flatnonzero(d["target"])
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    dates = d["race_date"][i].astype("datetime64[D]")
    i = i[(dates >= np.datetime64("2017-01-01")) & (dates <= np.datetime64("2019-12-31"))]
    res = con.execute("""SELECT race_id, runner_id, entry_status IN ('ran', 'dnf', 'disqualified') AS took,
                         coalesce(entry_status = 'ran' AND finish_pos = 1, FALSE) AS won FROM v.canon.event
                         WHERE race_kind = 'race' AND race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31'
                         ORDER BY race_id, runner_id""").fetchnumpy()
    assert (np.asarray(res["race_id"]) == d["race_id"][i]).all()
    race, took, won = d["race_id"][i], np.asarray(res["took"], bool), np.asarray(res["won"], float)
    p = e9.probabilities(race, r["mu"][i], e9.sd_out(r["sd_pred"][i], lam))["bys__p_win"] * took
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    nw, nt = np.add.reduceat(won, st), np.add.reduceat(took.astype(float), st)
    ok = (nw == 1) & (nt >= 2)
    g = (np.log(np.maximum(np.add.reduceat(p * won, st), 1e-300) / np.add.reduceat(p, st)) + np.log(nt))[ok]
    yr = d["race_date"][i][st][ok].astype("datetime64[Y]").astype(int) + 1970
    return g, yr


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"ATTACH '{(ROOT / 'outputs' / 'varlab.duckdb').as_posix()}' AS v (READ_ONLY)")
    L = calibrate(con)
    for variant in sys.argv[1:] or ["flat", "wspeed", "own"]:
        t0 = time.time()
        con.execute(f"CREATE OR REPLACE TEMP TABLE runs AS {runs_sql(variant, L)}")
        rs = con.execute("""SELECT count(*) FILTER (WHERE r <> 1), avg(abs(100 * (r - 1))) FILTER (WHERE r <> 1),
                            quantile_cont(100 * (r - 1), [0.01, 0.5, 0.99]) FILTER (WHERE r <> 1)
                            FROM runs WHERE clean_run""").fetchall()[0]
        p, fi = e9.fit(con, "runs", log=lambda *a: None)
        d = e9.load(con, "runs", "v.canon.event")
        r = e9.run(d, p)
        o, oi = e9.fit_outcome(con, "v.canon.event", "runs", p, log=lambda *a: None)
        g, yr = winner_score(con, d, r, o)
        np.save(OUTD / f"{variant}.npy", g)
        info = {"L": L, "changed": rs[0], "mean_abs_pct": rs[1], "pct_q01_q50_q99": rs[2], "params": p, **fi,
                "outcome": o, "outcome_fit": oi, "winner_score": float(g.mean()),
                "by_year": {int(y): float(g[yr == y].mean()) for y in (2017, 2018, 2019)},
                "seconds": round(time.time() - t0)}
        (OUTD / f"{variant}.json").write_text(json.dumps(info, indent=1))
        print(f"{variant}: L {L:.3f} m; {rs[0]:,} clean figures changed, mean |change| {rs[1] or 0:.3f}%; "
              f"loglik {fi['loglik']:.5f}; lam {o['lam']:.3f}; winner score {g.mean():.5f} "
              f"({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
