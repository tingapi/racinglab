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
"""
PAR_DAYS, PAR_MIN, PAR_MIN_ALL, GRADE_MIN = 365, 20, 5, 20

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


def build(con, runs="meas.run", events="canon.event", table="meas.speed_par", log=print):
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    con.execute(SQL.format(table=table, runs=runs, events=events, days=PAR_DAYS, pmin=PAR_MIN,
                           pmin_all=PAR_MIN_ALL, gmin=GRADE_MIN))
    n = con.execute(f"SELECT count(*), count(speed_par), count(early_speed_par), count(lap_speed), "
                    f"count(*) FILTER (WHERE allowance_known) FROM {table}").fetchone()
    log(f"{table}: {n[0]:,} runs; speed_par {n[1]:,}, early_speed_par {n[2]:,}, lap_speed {n[3]:,}, allowance known {n[4]:,}")
    return n[0]
