"""Run-measures layer (docs/FEATURE_FRAMEWORK.md section 5, step 1): one row per run that took part, with the bounded
per-run measures every family aggregates. Canonical columns only, so it works for every source.

Every measure is a function of its own race's rows only (within-race windows). So the measures of a past race never
change when later data arrives, and the as-at harness can use this table cut to earlier days (asat.check runs=...).

Rows: canon.event entries with entry_status in (ran, dnf, disqualified) in races with race_status = 'resulted'.
Trials are included (race_kind says which); each family decides whether to use them.

Measures (agreed with the human 2026-12-12):
  place        finishing place among the finishers (rank by published position, which can skip numbers), dead
               heats sharing the mean of their places
  nfp          0.5 - (place - 1) / (n - 1); n = runners that took part; dead heats share the mean of their places;
               dnf / disqualified -> -0.5; NULL when n = 1.
  cap_time_s   finish time clipped to [TIME_LO, TIME_HI] x the race's median finisher time (finishers with a time);
               no time -> TIME_HI x median; NULL if the race has no median.  [primer: 0.9, 1.015]
  speed_mps    distance_m / cap_time_s;  raw_speed_mps  distance_m / finish_time_s (finishers only)
  behind_s     cap_time_s - the race's fastest cap_time_s
  cap_early_s  early time clipped to [EARLY_LO, EARLY_HI] x the race's median early time (finishers with one); no
               early time -> EARLY_HI x median. Early times <= 0 or >= the finish time are treated as missing.
  early_rel    cap_early_s / median early;  time_rel  cap_time_s / median finish time
  late_s       cap_time_s - cap_early_s (the section after the first timing point)
  late_rel     late_s / the race's median late_s
  Solo runs (n = 1, mostly trials): nfp NULL and every *_rel = 1; compare their speed with a par instead.
  early_rank   rank by early time among runners with a valid one (ties share the lowest rank)
  pos_gain     early_rank - place, finishers with both: places gained (+) or lost (-) after the first point
Screened events (varlab.quality, docs/DATA_QUALITY.md): a run with qa_time = 'invalid' has no time measures at all
(cap_time_s, cap_early_s NULL, time_capped 'invalid', out of the race medians); its place and NFP stay.
"""
TIME_LO, TIME_HI = 0.9, 1.015
EARLY_LO, EARLY_HI = 0.9, 1.025   # upper matched to TIME_HI's share capped (6.6% of finishers), 2026-12-12

SQL = """
CREATE OR REPLACE TABLE {table} AS
WITH e AS (
    SELECT source, race_id, runner_id, race_date, event_seq, race_kind, venue_id, distance_m, grade_raw,
           start_pos, entry_status, finish_pos, {t_bad} AS t_bad,
           CASE WHEN {t_bad} THEN NULL ELSE finish_time_s END AS finish_time_s,
           CASE WHEN NOT {t_bad} AND early_time_s > 0 AND (finish_time_s IS NULL OR early_time_s < finish_time_s)
                THEN early_time_s END AS early_s
    FROM {events}
    WHERE race_status = 'resulted' AND entry_status IN ('ran', 'dnf', 'disqualified')
), m AS (
    SELECT *,
           count(*) OVER r AS n_took_part,
           median(finish_time_s) FILTER (WHERE entry_status = 'ran' AND finish_time_s > 0) OVER r AS med_time_s,
           median(early_s) FILTER (WHERE entry_status = 'ran') OVER r AS med_early_s,
           -- place = rank of the finishers by published position (published positions can skip, e.g. 1,2,3,5,6
           -- with five finishers); dead heats: k finishers share rank p -> mean place p + (k - 1) / 2
           CASE WHEN entry_status = 'ran'
                THEN rank() OVER (PARTITION BY race_id, entry_status = 'ran' ORDER BY finish_pos)
                     + (count(*) OVER (PARTITION BY race_id, entry_status, finish_pos) - 1) / 2.0 END
               AS place,
           CASE WHEN early_s IS NOT NULL
                THEN rank() OVER (PARTITION BY race_id, early_s IS NOT NULL ORDER BY early_s) END AS early_rank
    FROM e WINDOW r AS (PARTITION BY race_id)
), c AS (
    SELECT *,
           CASE WHEN med_time_s IS NULL OR t_bad THEN NULL
                WHEN finish_time_s IS NULL OR finish_time_s <= 0 THEN {time_hi} * med_time_s
                ELSE least(greatest(finish_time_s, {time_lo} * med_time_s), {time_hi} * med_time_s) END AS cap_time_s,
           CASE WHEN med_early_s IS NULL OR t_bad THEN NULL
                WHEN early_s IS NULL THEN {early_hi} * med_early_s
                ELSE least(greatest(early_s, {early_lo} * med_early_s), {early_hi} * med_early_s) END AS cap_early_s
    FROM m
), l AS (
    SELECT *, cap_time_s - cap_early_s AS late_s FROM c
)
SELECT source, race_id, runner_id, race_date, event_seq, race_kind, venue_id, distance_m, grade_raw, start_pos,
       entry_status, n_took_part, place,
       CASE WHEN n_took_part < 2 THEN NULL
            WHEN entry_status = 'ran' THEN 0.5 - (place - 1) / (n_took_part - 1)
            ELSE -0.5 END AS nfp,
       med_time_s, cap_time_s, cap_time_s / med_time_s AS time_rel,
       CASE WHEN t_bad THEN 'invalid'
            WHEN finish_time_s IS NULL OR finish_time_s <= 0 THEN 'missing'
            WHEN finish_time_s < {time_lo} * med_time_s THEN 'low'
            WHEN finish_time_s > {time_hi} * med_time_s THEN 'high' END AS time_capped,
       distance_m / cap_time_s AS speed_mps,
       CASE WHEN entry_status = 'ran' AND finish_time_s > 0 THEN distance_m / finish_time_s END AS raw_speed_mps,
       cap_time_s - min(cap_time_s) OVER r AS behind_s,
       med_early_s, cap_early_s, cap_early_s / med_early_s AS early_rel,
       late_s, late_s / median(late_s) FILTER (WHERE entry_status = 'ran') OVER r AS late_rel,
       early_rank,
       CASE WHEN entry_status = 'ran' THEN early_rank - place END AS pos_gain
FROM l
WINDOW r AS (PARTITION BY race_id)
ORDER BY event_seq, start_pos, runner_id
"""


def build(con, events="canon.event", table="meas.run", log=print):
    """Create `table` (default meas.run) from `events`."""
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    sch, tbl = events.split(".") if "." in events else ("main", events)
    screened = con.execute("""SELECT count(*) FROM duckdb_columns() WHERE schema_name = ? AND table_name = ?
                              AND column_name = 'qa_time'""", [sch, tbl]).fetchone()[0] > 0
    con.execute(SQL.format(table=table, events=events, time_lo=TIME_LO, time_hi=TIME_HI,
                           early_lo=EARLY_LO, early_hi=EARLY_HI,
                           t_bad="coalesce(qa_time = 'invalid', FALSE)" if screened else "FALSE"))
    n = con.execute(f"SELECT count(*), count(nfp), count(cap_time_s), count(cap_early_s) FROM {table}").fetchone()
    log(f"{table}: {n[0]:,} runs; nfp {n[1]:,}, cap_time {n[2]:,}, cap_early {n[3]:,}")
    return n[0]
