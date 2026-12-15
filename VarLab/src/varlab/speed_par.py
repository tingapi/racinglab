"""E2 speed vs par (docs/PILOT.md step 2): meas.speed_par = meas.run + geometry + pars, day allowance and speed_par.

As-at: a run on day D gets pars from races of the 365 days before D (never day D), and the day allowance from day D's
own races. Both are results of days <= D, so a speed_par is known from the day after, like every other run measure, and
a speed_par never changes when later data arrives (tested): the harness can use meas.speed_par cut to earlier days.

  par_s        median of race-median finish times at the track x distance, races of [D-365, D-1] (at least
               PAR_MIN races; else all earlier races, at least PAR_MIN_ALL)
  grade_adj    median of (race median / par) for the track x grade over [D-365, D-1] (1 if under GRADE_MIN races)
  allowance    the day's track allowance: median over day D's races at the track of race median / (par x grade_adj)
               - 1 (races only; NULL when the track had no such race that day; e.g. trial-only mornings)
  speed_par          100 x par x (1 + allowance) / cap_time_s: 100 = par on a normal day; higher = faster
  early_speed_par    100 x early par / cap_early_s (early par as par_s, from race-median early times)
  late_speed_par     100 x late par x (1 + allowance) / late_s (the last lap)
  lap_speed    lap_m / late_s (m/s over the last lap: comparable across distances and tracks)
  early_speed  x_early_m / cap_early_s (m/s from the traps to the first pass of the line)
Trials get speed_par from race pars and that day's race allowance (`allowance_known` false when there was none).

Version 2 (2026-12-14, docs/COMMENTS_COMPARISON.html, tools/speed_v2): two ingredients that made VariableFilter's
figure better, written here as VarLab's own code.
  clean_run       the run says something about ability: took part, timed, |ln(time / par)| < ln 1.12, and not
                  hand-timed, hand-slipped, eased, stopped, lame or fell (meas.cmt, when built first)
  allowance_proj  the day allowance judged from the runners' incoming ratings instead of the race medians:
                    R_j = runner j's 30-day decayed mean of clean version-1 figures before the day (>= 1.5 runs)
                    x_j = t_j R_j / (100 par_j) - 1, the allowance j's time implies given its rating
                    allowance_proj_i = (sum of x_j over the OTHER rated clean race runs at the venue that day
                                        + K allowance_i) / (n_others + K)
  speed_par       100 x par x (1 + allowance_proj) / cap_time_s, clean runs only (NULL otherwise)
  late_speed_par  as before with allowance_proj, clean runs only
  speed_par_v1    the version-1 figure (reference only; no feature reads it)
As-at: allowance_proj uses ratings from earlier days and results of day D only, so speed_par is still known from
the next day and never changes when later data arrives.
"""
import numpy as np
import pyarrow as pa
from numba import njit

PAR_DAYS, PAR_MIN, PAR_MIN_ALL, GRADE_MIN = 365, 20, 5, 20
CLEAN_BAND = float(np.log(1.12))
PROJ_K = 12.0                    # shrinkage of the projection allowance towards the race-median allowance (runs)
RATING_HL, RATING_MIN = 30.0, 1.5

SQL = """
CREATE OR REPLACE TABLE {table} AS
WITH g AS (
    SELECT m.*, e.going_value, r.lap_m, r.x_early_m, r.laps, r.n_bends, r.dist_band, r.lap_band, r.hare,
           r.run_to_bend_m
    FROM {runs} m JOIN {events} e USING (race_id, runner_id) LEFT JOIN geo.race r USING (race_id)
), races AS (   -- one row per race (races and trials); medians only for races
    SELECT race_id, any_value(venue_id) AS venue_id, any_value(distance_m) AS distance_m,
           any_value(race_date) AS race_date, any_value(grade_raw) AS grade_raw, any_value(race_kind) AS race_kind,
           CASE WHEN any_value(race_kind) = 'race' THEN any_value(med_time_s) END AS m_t,
           CASE WHEN any_value(race_kind) = 'race' THEN any_value(med_early_s) END AS m_e,
           CASE WHEN any_value(race_kind) = 'race'
                THEN median(late_s) FILTER (WHERE entry_status = 'ran') END AS m_l
    FROM g GROUP BY race_id
), p AS (
    SELECT *,
        median(m_t) OVER w365 AS p365_t, count(m_t) OVER w365 AS n365_t,
        median(m_t) OVER wall AS pall_t, count(m_t) OVER wall AS nall_t,
        median(m_e) OVER w365 AS p365_e, count(m_e) OVER w365 AS n365_e,
        median(m_e) OVER wall AS pall_e, count(m_e) OVER wall AS nall_e,
        median(m_l) OVER w365 AS p365_l, count(m_l) OVER w365 AS n365_l,
        median(m_l) OVER wall AS pall_l, count(m_l) OVER wall AS nall_l
    FROM races
    WINDOW w365 AS (PARTITION BY venue_id, distance_m ORDER BY race_date
                    RANGE BETWEEN INTERVAL {days} DAYS PRECEDING AND INTERVAL 1 DAY PRECEDING),
           wall AS (PARTITION BY venue_id, distance_m ORDER BY race_date
                    RANGE BETWEEN UNBOUNDED PRECEDING AND INTERVAL 1 DAY PRECEDING)
), pars AS (
    SELECT *,
        CASE WHEN n365_t >= {pmin} THEN p365_t WHEN nall_t >= {pmin_all} THEN pall_t END AS par_s,
        CASE WHEN n365_e >= {pmin} THEN p365_e WHEN nall_e >= {pmin_all} THEN pall_e END AS par_early_s,
        CASE WHEN n365_l >= {pmin} THEN p365_l WHEN nall_l >= {pmin_all} THEN pall_l END AS par_late_s
    FROM p
), gr AS (
    SELECT *, m_t / par_s AS rel_t,
        median(m_t / par_s) OVER wg AS g365, count(m_t / par_s) OVER wg AS ng365
    FROM pars
    WINDOW wg AS (PARTITION BY venue_id, grade_raw ORDER BY race_date
                  RANGE BETWEEN INTERVAL {days} DAYS PRECEDING AND INTERVAL 1 DAY PRECEDING)
), ga AS (
    SELECT *, CASE WHEN ng365 >= {gmin} THEN g365 ELSE 1.0 END AS grade_adj FROM gr
), day AS (
    SELECT venue_id, race_date, median(m_t / (par_s * grade_adj)) - 1 AS allowance, count(*) AS n_day
    FROM ga WHERE race_kind = 'race' AND m_t IS NOT NULL AND par_s IS NOT NULL
    GROUP BY 1, 2
)
SELECT g.*, ga.par_s, ga.par_early_s, ga.par_late_s, ga.grade_adj, d.allowance, d.n_day AS allowance_races,
       d.allowance IS NOT NULL AS allowance_known,
       100 * ga.par_s * (1 + coalesce(d.allowance, 0)) / g.cap_time_s AS speed_par,
       100 * ga.par_early_s / g.cap_early_s AS early_speed_par,
       100 * ga.par_late_s * (1 + coalesce(d.allowance, 0)) / g.late_s AS late_speed_par,
       CASE WHEN g.x_early_m IS NOT NULL AND g.late_s > 0 THEN g.lap_m / g.late_s END AS lap_speed,
       CASE WHEN g.cap_early_s > 0 THEN g.x_early_m / g.cap_early_s END AS early_speed
FROM g JOIN ga USING (race_id) LEFT JOIN day d ON d.venue_id = g.venue_id AND d.race_date = g.race_date
ORDER BY g.event_seq, g.start_pos, g.runner_id
"""


@njit(cache=True)
def _prev_days_kernel(dog, day, x, lam):
    n = len(x)
    mean = np.full(n, np.nan)
    cnt = np.zeros(n)
    i = 0
    while i < n:
        S = 0.0
        W = 0.0
        last = day[i]
        g = dog[i]
        while i < n and dog[i] == g:
            j = i
            while j < n and dog[j] == g and day[j] == day[i]:
                j += 1                                     # rows i..j-1: one day of this dog
            f = np.exp(-lam * (day[i] - last))
            S *= f
            W *= f
            last = day[i]
            for k in range(i, j):
                cnt[k] = W
                if W > 0:
                    mean[k] = S / W
            for k in range(i, j):
                if np.isfinite(x[k]):
                    S += x[k]
                    W += 1.0
            i = j
    return mean, cnt


def _prev_days_mean(dog, day, x, hl):
    """Decayed mean of x over each row's EARLIER days of the same dog, and the effective count at the row's day.
    Rows sorted by (dog, day); NaN x carries no weight. Carried forward day by day (exact at any career length)."""
    return _prev_days_kernel(np.asarray(dog, np.int64), np.asarray(day, np.int64), np.asarray(x, np.float64),
                             np.log(2) / hl)


def _version2(con, table, cmt, log):
    """Adds clean_run, allowance_proj and speed_par_v1; speed_par / late_speed_par become version 2."""
    try:
        con.execute(f"SELECT 1 FROM {cmt} LIMIT 0")
        has_cmt = True
    except Exception:          # duckdb.CatalogException: comments not built (or no comments capability)
        has_cmt = False
    flag = ("coalesce(c.hand_timed, FALSE) OR coalesce(c.handslip, FALSE) OR coalesce(c.unhealthy, FALSE)"
            if has_cmt else "FALSE")
    join = f"LEFT JOIN {cmt} c USING (race_id, runner_id)" if has_cmt else ""
    d = con.execute(f"""
        SELECT s.race_id, s.runner_id, s.runner_id AS dog, (s.race_date - DATE '2000-01-01')::BIGINT AS day,
               s.race_kind = 'race' AS is_race, s.venue_id, s.par_s, coalesce(s.allowance, 0.0) AS allowance,
               s.cap_time_s, s.entry_status IN ('ran', 'dnf', 'disqualified') AS took, {flag} AS unclean
        FROM {table} s {join}
        ORDER BY s.runner_id, day, s.race_id""").fetchnumpy()
    f = {k: (v.filled(np.nan) if np.ma.isMaskedArray(v) and v.dtype.kind == "f" else
             v.filled(False) if np.ma.isMaskedArray(v) and v.dtype.kind == "b" else
             v.filled(-1) if np.ma.isMaskedArray(v) else np.asarray(v)) for k, v in d.items()}
    t, P, a = f["cap_time_s"].astype(float), f["par_s"].astype(float), f["allowance"].astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        base = 100 * P * (1 + a) / t
        r = np.log(t / P)
    clean = f["took"].astype(bool) & np.isfinite(base) & (np.abs(r) < CLEAN_BAND) & ~f["unclean"].astype(bool)
    R, w = _prev_days_mean(f["dog"], f["day"], np.where(clean, base, np.nan), RATING_HL)
    R = np.where(w >= RATING_MIN, R, np.nan)
    with np.errstate(invalid="ignore"):
        x = t * R / (100 * P) - 1
    use = clean & np.isfinite(x) & f["is_race"].astype(bool)
    _, key = np.unique(np.stack([f["venue_id"].astype(np.int64), f["day"].astype(np.int64)]), axis=1,
                       return_inverse=True)
    key = key.ravel()
    xs = np.where(use, x, 0.0)
    S = np.bincount(key, weights=xs)[key] - xs                     # the other runners at the venue that day
    N = np.bincount(key, weights=use.astype(float))[key] - use
    a2 = (S + PROJ_K * a) / (N + PROJ_K)
    p = pa.table({"race_id": f["race_id"], "runner_id": f["runner_id"], "allowance_proj": a2, "clean_run": clean})
    con.register("_v2", p)
    con.execute(f"""
        CREATE OR REPLACE TABLE {table} AS
        SELECT t.* REPLACE (
                   CASE WHEN v.clean_run THEN 100 * t.par_s * (1 + v.allowance_proj) / t.cap_time_s END AS speed_par,
                   CASE WHEN v.clean_run THEN 100 * t.par_late_s * (1 + v.allowance_proj) / t.late_s END
                       AS late_speed_par),
               t.speed_par AS speed_par_v1, v.allowance_proj, coalesce(v.clean_run, FALSE) AS clean_run
        FROM {table} t LEFT JOIN _v2 v USING (race_id, runner_id)
        ORDER BY t.event_seq, t.start_pos, t.runner_id""")
    con.unregister("_v2")
    log(f"{table}: version 2: clean runs {clean.mean():.1%}{'' if has_cmt else ' (no comments: time band only)'}; "
        f"rated clean race runs {use.mean():.1%}")


def build(con, runs="meas.run", events="canon.event", table="meas.speed_par", cmt="meas.cmt", log=print):
    """meas.speed_par. Build meas.cmt (varlab.comments.build) first so the clean-run rule can read the comments."""
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    con.execute(SQL.format(table=table, runs=runs, events=events, days=PAR_DAYS, pmin=PAR_MIN,
                           pmin_all=PAR_MIN_ALL, gmin=GRADE_MIN))
    _version2(con, table, cmt, log)
    n = con.execute(f"SELECT count(*), count(speed_par), count(early_speed_par), count(lap_speed), "
                    f"count(*) FILTER (WHERE allowance_known) FROM {table}").fetchone()
    log(f"{table}: {n[0]:,} runs; speed_par {n[1]:,}, early_speed_par {n[2]:,}, lap_speed {n[3]:,}, allowance known {n[4]:,}")
    return n[0]
