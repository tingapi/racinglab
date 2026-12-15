"""What trouble costs, and the trouble-corrected speed figure (docs/COMMENTS_COMPARISON.html; idea from VariableFilter,
written as VarLab's own code from VarLab's comment parse).

  speed_par = a[dog x quarter] + trap x track + sum_L b_L x_L + breaks + line + e     clean runs, FIT years only
x_L = severity-weighted count of trouble tokens of type L in the run's comment (cmt.token: 1, 2 if badly, 3 if very
badly). The dog x quarter term (ability at the time) is removed exactly by demeaning; breaks and running line are
controls (how a dog leaves the traps is part of its ability, so they are not "lost").
  trouble_lost  = -sum_L b_L x_L   speed_par points lost to trouble in the run (every run with a comment)
  speed_par_net = speed_par + trouble_lost
The coefficients are fitted once on FIT (2014-2016, the warm-up years) and stored in meas.trouble_cost, so they hold
no information from the selection years or later; trouble_lost depends only on the run's own comment.
"""
import numpy as np
import pyarrow as pa

TROUBLE = ("crowded", "crowded_mild", "bumped", "checked", "baulked", "stumbled", "impeded", "struck_rail",
           "knocked_over", "forced_wide", "awkward", "interfered")
BREAKS = ("slow", "vslow", "missed", "quick", "vquick", "moderate")
FIT = ("2014-01-01", "2016-12-31")


def _events_sql(events, runs_table):
    tr = ", ".join(f"sum(CASE WHEN k.cat = 'trouble' AND k.label = '{L}' THEN 1 + coalesce(k.badly::INT, 0)"
                   f" + coalesce((k.badly AND k.very)::INT, 0) ELSE 0 END)::DOUBLE AS tr_{L}" for L in TROUBLE)
    br = ", ".join(f"max(CASE WHEN k.cat = 'break' AND k.label = '{B}' THEN 1.0 ELSE 0.0 END) AS brk_{B}"
                   for B in BREAKS)
    return f"""
        WITH u AS (SELECT race_id, runner_id, trim(unnest(string_split(comment_raw, ','))) AS token
                   FROM {events} WHERE comment_raw IS NOT NULL),
        x AS (SELECT u.race_id, u.runner_id, {tr}, {br},
                     avg(CASE k.line_end WHEN 'rails' THEN 0.0 WHEN 'middle' THEN 1.0 WHEN 'wide' THEN 2.0 END)
                         FILTER (WHERE k.cat = 'line') AS line_end
              FROM u JOIN cmt.token k USING (token) GROUP BY 1, 2)
        SELECT s.race_id, s.runner_id, s.runner_id AS dog, s.race_date, s.venue_id, s.start_pos, s.speed_par,
               x.race_id IS NOT NULL AS has_comment, s.entry_status IN ('ran', 'dnf', 'disqualified') AS took_part,
               {", ".join(f"coalesce(x.tr_{L}, 0.0) AS tr_{L}" for L in TROUBLE)},
               {", ".join(f"coalesce(x.brk_{B}, 0.0) AS brk_{B}" for B in BREAKS)},
               coalesce(x.line_end >= 1.5, FALSE)::DOUBLE AS line_wide, (x.line_end IS NULL)::DOUBLE AS line_none
        FROM {runs_table} s LEFT JOIN x USING (race_id, runner_id)"""


def _demean(X, g):
    cnt = np.bincount(g)
    return X - (np.stack([np.bincount(g, weights=X[:, j]) for j in range(X.shape[1])], 1) / cnt[:, None])[g]


def fit(con, events="canon.event", speed_par="meas.speed_par", table="meas.trouble_cost", log=print):
    """Fit the trouble costs on FIT's clean runs -> `table` (term, coef, runs, fit_from, fit_to)."""
    d = con.execute(_events_sql(events, speed_par) + f"""
        WHERE s.speed_par IS NOT NULL AND s.race_date BETWEEN DATE '{FIT[0]}' AND DATE '{FIT[1]}'
          AND s.start_pos BETWEEN 1 AND 8""").fetchnumpy()
    terms = [f"tr_{L}" for L in TROUBLE] + [f"brk_{B}" for B in BREAKS] + ["line_wide", "line_none"]
    coef = dict.fromkeys(terms, 0.0)
    n = len(d["race_id"])
    if n:
        days = d["race_date"].astype("datetime64[D]")
        yr = days.astype("datetime64[Y]").astype(int) + 1970
        q = (days.astype("datetime64[M]").astype(int) % 12) // 3
        _, grp = np.unique(np.stack([np.asarray(d["dog"], np.int64), yr * 4 + q]), axis=1, return_inverse=True)
        grp = grp.ravel()
        keep = np.bincount(grp)[grp] >= 2                       # a dog-quarter with one run carries no information
        if keep.sum() > len(terms) + 50:
            _, grp = np.unique(grp[keep], return_inverse=True)
            tt = np.asarray(d["venue_id"], np.int64)[keep] * 10 + np.asarray(d["start_pos"], np.int64)[keep]
            levels, tti = np.unique(tt, return_inverse=True)
            D = np.zeros((keep.sum(), len(levels) - 1))
            m = tti > 0
            D[np.flatnonzero(m), tti[m] - 1] = 1.0                    # trap x track dummies, first level dropped
            X = np.column_stack([np.asarray(d[c], float)[keep] for c in terms] + [D])
            y = np.asarray(d["speed_par"], float)[keep]
            Xd, yd = _demean(X, grp), y - (np.bincount(grp, weights=y) / np.bincount(grp))[grp]
            b = np.linalg.lstsq(Xd, yd, rcond=None)[0]
            coef = {c: float(v) for c, v in zip(terms, b[:len(terms)])}
        n = int(keep.sum())
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    con.register("_tc", pa.table({"term": list(coef), "coef": list(coef.values())}))
    con.execute(f"""CREATE OR REPLACE TABLE {table} AS SELECT term, coef, {n} AS runs, DATE '{FIT[0]}' AS fit_from,
                    DATE '{FIT[1]}' AS fit_to FROM _tc""")
    con.unregister("_tc")
    log(f"{table}: fitted on {n:,} clean runs; " + ", ".join(f"{k} {v:+.2f}" for k, v in coef.items() if k.startswith("tr_")))
    return coef


def lost_sql(events, speed_par="meas.speed_par", cost="meas.trouble_cost"):
    """SQL giving (race_id, runner_id, trouble_lost) for every run that took part with a comment (also runs without a
    clean speed_par: how often a dog meets trouble is information of its own; speed_par_net needs both)."""
    coef = " + ".join(f"tr_{L} * (SELECT coef FROM {cost} WHERE term = 'tr_{L}')" for L in TROUBLE)
    return f"""SELECT race_id, runner_id, -({coef}) AS trouble_lost
               FROM ({_events_sql(events, speed_par)}) WHERE has_comment AND took_part"""
