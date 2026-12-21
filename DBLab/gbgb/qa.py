"""Quality gates run after each build. Results go to core.qa_result and are printed.

status: PASS / WARN (explainable, review) / FAIL (should not happen; investigate before use)
"""
import datetime as dt
import json
import os

import pyarrow as pa

from . import config, db


def load_date_pages(con, log=print):
    """Load DatePages winners (one row per winner) into raw.date_winner, replacing it."""
    rows = []
    paths = {}  # later folders (the fetcher's) replace earlier ones for the same day
    for root in config.DATE_DIRS:
        if root.is_dir():
            for name in os.listdir(root):
                if name.endswith(".json"):
                    paths[name] = root / name
    for name in sorted(paths):
        with open(paths[name], encoding="utf-8") as f:
            doc = json.load(f)
        for it in doc.get("items") or []:
            rows.append((name[:10], it.get("raceId"), it.get("dogId"), str(it.get("trapNumber")),
                         it.get("resultPosition"), it.get("meetingId")))
    t = pa.table({
        "day": pa.array([r[0] for r in rows], pa.string()),
        "race_id": pa.array([r[1] for r in rows], pa.int64()),
        "dog_id": pa.array([r[2] for r in rows], pa.int64()),
        "trap": pa.array([r[3] for r in rows], pa.string()),
        "position": pa.array([r[4] for r in rows], pa.int32()),
        "meeting_id": pa.array([r[5] for r in rows], pa.int64()),
    })
    con.execute("CREATE OR REPLACE TABLE raw.date_winner AS SELECT * FROM t")
    log(f"DatePages winners loaded: {len(rows):,}")


_DUP_POS = """SELECT {what} FROM (SELECT race_id, position FROM core.run WHERE position IS NOT NULL AND status <> 'dnf'
    AND race_kind = '{kind}' GROUP BY 1, 2 HAVING count(*) > 1) d
    WHERE NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = d.race_id AND u.position = d.position AND u.btn_code = 'DH') {limit}"""

_IN_CORE_RANGE = """w.day BETWEEN (SELECT min(race_date)::VARCHAR FROM core.race)
                     AND (SELECT max(race_date)::VARCHAR FROM core.race)"""

# start_to_first_crossing_m = distance_m - k * circumference_m for a whole k >= 0 (within 3 m)
_FIRST_CROSSING = """SELECT {what} FROM (SELECT d.track_id, d.distance_m, d.start_to_first_crossing_m, g.circumference_m,
        (d.distance_m - d.start_to_first_crossing_m) / g.circumference_m AS laps
    FROM model.track_distance d JOIN model.track_geometry g ON g.track_id = d.track_id
     AND d.valid_from <= coalesce(g.valid_to, DATE '9999-12-31') AND g.valid_from <= coalesce(d.valid_to, DATE '9999-12-31')
    WHERE d.start_to_first_crossing_m IS NOT NULL AND g.circumference_m IS NOT NULL) x
    WHERE abs(laps - round(laps)) * circumference_m > 3"""

CHECKS = [
    # (name, sql returning a single number = count of problems, level if > 0, detail sql)
    ("unmapped track names",
     "SELECT count(*) FROM core.parse_issue WHERE field = 'trackName'", "FAIL",
     "SELECT raw_value, count(*) FROM core.parse_issue WHERE field = 'trackName' GROUP BY 1"),
    ("duplicate meeting_id",
     "SELECT count(*) FROM (SELECT meeting_id FROM core.meeting GROUP BY 1 HAVING count(*) > 1)", "FAIL",
     "SELECT meeting_id, list(rel_path) FROM core.meeting GROUP BY 1 HAVING count(*) > 1 LIMIT 10"),
    ("duplicate race_id",
     "SELECT count(*) FROM (SELECT race_id FROM core.race GROUP BY 1 HAVING count(*) > 1)", "FAIL",
     "SELECT race_id, list(meeting_id) FROM core.race GROUP BY 1 HAVING count(*) > 1 LIMIT 10"),
    ("dog counted twice in a race (excluding entries marked duplicate_entry)",
     "SELECT count(*) FROM (SELECT 1 FROM core.run WHERE status <> 'duplicate_entry' GROUP BY race_id, dog_id HAVING count(*) > 1)", "FAIL",
     "SELECT race_id, dog_id, count(*) FROM core.run WHERE status <> 'duplicate_entry' GROUP BY 1, 2 HAVING count(*) > 1 LIMIT 10"),
    ("duplicate trap within a race (excluding duplicate_entry copies, already handled)",
     "SELECT count(*) FROM (SELECT 1 FROM core.run WHERE status <> 'duplicate_entry' GROUP BY race_id, trap HAVING count(*) > 1)", "WARN",
     "SELECT race_id, trap, list(dog_id) FROM core.run WHERE status <> 'duplicate_entry' GROUP BY 1, 2 HAVING count(*) > 1 LIMIT 10"),
    ("resulted races (non-trial) with more than one winner and no dead heat",
     """SELECT count(*) FROM (
          SELECT r.race_id, count(*) FILTER (WHERE u.position = 1) AS w,
                 bool_or(u.dead_heat AND u.position = 1) AS dh
          FROM core.race r JOIN core.run u USING (race_id)
          WHERE r.race_kind = 'race' AND r.status = 'resulted' GROUP BY 1)
        WHERE w > 1 AND NOT dh""", "FAIL", None),
    ("resulted races (non-trial) with no winner listed",
     """SELECT count(*) FROM core.race r WHERE race_kind = 'race' AND status = 'resulted'
        AND NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = r.race_id AND u.position = 1)""", "WARN",
     """SELECT race_id, race_date FROM core.race r WHERE race_kind = 'race' AND status = 'resulted'
        AND NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = r.race_id AND u.position = 1) LIMIT 10"""),
    ("shared positions not flagged dead heat (non-trial races)",
     _DUP_POS.format(kind="race", what="count(*)", limit=""), "WARN",
     _DUP_POS.format(kind="race", what="d.race_id, d.position", limit="LIMIT 10")),
    ("shared positions not flagged dead heat (trials)",
     _DUP_POS.format(kind="trial", what="count(*)", limit=""), "WARN",
     _DUP_POS.format(kind="trial", what="d.race_id, d.position", limit="LIMIT 10")),
    ("prize totals that do not add up (races flagged ok)",
     """SELECT count(*) FROM core.race r
        WHERE prize_check IN ('ok_declared', 'ok_ran')
          AND abs(prize_total_stated - prize_unallocated - (SELECT coalesce(sum(prize_won), 0) FROM core.run u WHERE u.race_id = r.race_id)) > 0.01""",
     "FAIL", None),
    ("racetime_number repeated within a meeting (non-trial)",
     "SELECT count(*) FROM (SELECT meeting_id, racetime_number FROM core.race WHERE race_kind = 'race' AND racetime_number IS NOT NULL GROUP BY 1, 2 HAVING count(*) > 1)",
     "WARN",
     "SELECT meeting_id, racetime_number, list(race_no) FROM core.race WHERE race_kind = 'race' GROUP BY 1, 2 HAVING count(*) > 1 LIMIT 10"),
    ("non-trial races with no off time",
     "SELECT count(*) FROM core.race WHERE race_kind = 'race' AND off_time IS NULL", "WARN",
     "SELECT race_id, class_raw, race_date FROM core.race WHERE race_kind = 'race' AND off_time IS NULL LIMIT 10"),
    ("non-trial resulted races where no finisher has an SP",
     """SELECT count(*) FROM core.race r WHERE race_kind = 'race' AND status = 'resulted'
        AND NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = r.race_id AND u.sp_decimal IS NOT NULL)""",
     "WARN",
     """SELECT class_raw, count(*) FROM core.race r WHERE race_kind = 'race' AND status = 'resulted'
        AND NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = r.race_id AND u.sp_decimal IS NOT NULL) GROUP BY 1 ORDER BY 2 DESC LIMIT 10"""),
    ("DatePages winners missing from core",
     """SELECT count(*) FROM raw.date_winner w WHERE """ + _IN_CORE_RANGE + """ AND NOT EXISTS
        (SELECT 1 FROM core.run u WHERE u.race_id = w.race_id AND u.dog_id = w.dog_id AND u.position = 1)""",
     "WARN",
     """SELECT w.day, w.race_id, w.dog_id, (SELECT list(u.position) FROM core.run u WHERE u.race_id = w.race_id AND u.dog_id = w.dog_id) AS core_pos
        FROM raw.date_winner w WHERE """ + _IN_CORE_RANGE + """ AND NOT EXISTS
        (SELECT 1 FROM core.run u WHERE u.race_id = w.race_id AND u.dog_id = w.dog_id AND u.position = 1) LIMIT 10"""),
    ("core winners (non-trial) missing from DatePages",
     """SELECT count(*) FROM core.run u WHERE u.position = 1 AND u.race_kind = 'race'
        AND NOT EXISTS (SELECT 1 FROM raw.date_winner w WHERE w.race_id = u.race_id AND w.dog_id = u.dog_id)""",
     "WARN",
     """SELECT u.race_date, count(*) FROM core.run u WHERE u.position = 1 AND u.race_kind = 'race'
        AND NOT EXISTS (SELECT 1 FROM raw.date_winner w WHERE w.race_id = u.race_id AND w.dog_id = u.dog_id)
        GROUP BY 1 ORDER BY 2 DESC LIMIT 10"""),
    ("raw files that failed to parse",
     "SELECT count(*) FROM raw.source_file WHERE is_current AND parse_error IS NOT NULL", "FAIL",
     "SELECT rel_path, parse_error FROM raw.source_file WHERE is_current AND parse_error IS NOT NULL LIMIT 10"),
    ("unknown JSON keys (schema drift)",
     "SELECT (SELECT count(*) FROM raw.meeting WHERE extra_json IS NOT NULL) + (SELECT count(*) FROM raw.race WHERE extra_json IS NOT NULL) + (SELECT count(*) FROM raw.run WHERE extra_json IS NOT NULL)",
     "WARN",
     "SELECT extra_json, count(*) FROM raw.run WHERE extra_json IS NOT NULL GROUP BY 1 LIMIT 10"),
    ("new names similar to an existing name, pending review (review/candidates_new.csv)",
     "SELECT count(*) FROM core.name_review_pending WHERE auto_decision IS NULL", "WARN",
     "SELECT entity_type, a_name, b_name, suggested FROM core.name_review_pending WHERE auto_decision IS NULL "
     "ORDER BY entity_type LIMIT 10"),
    ("track_distance start_to_first_crossing_m is not distance minus whole laps (G2)",
     _FIRST_CROSSING.format(what="count(*)"), "WARN", _FIRST_CROSSING.format(what="*") + " LIMIT 10"),
    ("automatic name decisions not yet verified (review UI: Automatic, unverified)",
     "SELECT count(*) FROM core.name_review_pending WHERE auto_decision IS NOT NULL", "WARN",
     "SELECT entity_type, a_name, b_name, auto_decision FROM core.name_review_pending WHERE auto_decision IS NOT NULL "
     "ORDER BY entity_type LIMIT 10"),
    ("dogIds that look like one dog, pending review (review/dog_duplicates.csv)",
     "SELECT count(DISTINCT grp) FROM core.dog_review_pending", "WARN",
     "SELECT grp, list(dog_id), any_value(dog_name), any_value(suggested) FROM core.dog_review_pending GROUP BY 1 LIMIT 10"),
    ("same dog twice in a race after dogId aliases (check ref/dog_alias.csv)",
     "SELECT count(*) FROM (SELECT 1 FROM core.run WHERE status <> 'duplicate_entry' GROUP BY race_id, dog_uid HAVING count(*) > 1)",
     "FAIL",
     "SELECT race_id, dog_uid, list(dog_id) FROM core.run WHERE status <> 'duplicate_entry' GROUP BY 1, 2 HAVING count(*) > 1 LIMIT 10"),
    ("model.run rows differ from core.run excluding duplicate entries (dog missing from core.dog?)",
     "SELECT abs((SELECT count(*) FROM model.run) - (SELECT count(*) FROM core.run WHERE status <> 'duplicate_entry'))",
     "FAIL",
     "SELECT r.dog_uid, count(*) FROM core.run r LEFT JOIN core.dog d ON d.dog_id = r.dog_uid WHERE d.dog_id IS NULL GROUP BY 1 LIMIT 10"),
    ("forecast traps differ from the traps placed 1st and 2nd (single combination, no dead heat)",
     """WITH w AS (SELECT race_id, max(trap) FILTER (WHERE position = 1) t1, max(trap) FILTER (WHERE position = 2) t2,
                         count(*) FILTER (WHERE position = 1) n1, count(*) FILTER (WHERE position = 2) n2
                  FROM core.run WHERE status <> 'duplicate_entry' GROUP BY 1)
        SELECT count(*) FROM model.race r JOIN w USING (race_id)
        WHERE r.forecast_n_combos = 1 AND w.n1 = 1 AND w.n2 = 1 AND (r.forecast_p1 <> w.t1 OR r.forecast_p2 <> w.t2)""",
     "WARN",
     """WITH w AS (SELECT race_id, max(trap) FILTER (WHERE position = 1) t1, max(trap) FILTER (WHERE position = 2) t2,
                         count(*) FILTER (WHERE position = 1) n1, count(*) FILTER (WHERE position = 2) n2
                  FROM core.run WHERE status <> 'duplicate_entry' GROUP BY 1)
        SELECT r.race_id, r.race_date, r.forecast_raw, w.t1, w.t2 FROM model.race r JOIN w USING (race_id)
        WHERE r.forecast_n_combos = 1 AND w.n1 = 1 AND w.n2 = 1 AND (r.forecast_p1 <> w.t1 OR r.forecast_p2 <> w.t2) LIMIT 10"""),
    ("field values that failed to parse",
     "SELECT count(*) FROM core.parse_issue WHERE field <> 'trackName'", "WARN",
     "SELECT field, count(*), any_value(raw_value) FROM core.parse_issue WHERE field <> 'trackName' GROUP BY 1 ORDER BY 2 DESC"),
]

INFO = [
    ("trainer source in model.run by race kind (thedogs = race-day trainer from thedogs.co.uk; gbgb_late = GBGB copy scraped >8 days after the race)",
     "SELECT race_kind, trainer_source, count(*) FROM model.run GROUP BY ALL ORDER BY 1, 2"),
    ("owner source in model.run by race kind (gbgb_late = owner as at a scrape >8 days after the race, DATA_NOTES S6)",
     "SELECT race_kind, owner_source, count(*) FROM model.run GROUP BY ALL ORDER BY 1, 2"),
    ("thedogs.co.uk runner rows matched to a run (DATA_NOTES S6)",
     "SELECT count(*), count(td_trainer_id) FROM core.run_thedogs"),
    ("LiveData races by link result (DATA_NOTES B6)",
     "SELECT coalesce(CASE WHEN link_ok THEN 'linked' END, unlinked_reason, 'traps_not_declared'), count(*) FROM core.bf_race_link GROUP BY ALL ORDER BY 2 DESC"),
    ("exchange coverage by year: races linked, Betfair win off/m060, place off/m060, exacta off, Betdaq win off, races with dog-name mismatches (DATA_NOTES B7)",
     """SELECT year(race_date), count(*) FILTER (WHERE has_bf), count(*) FILTER (WHERE bf_win_off),
               count(*) FILTER (WHERE bf_win_m060), count(*) FILTER (WHERE bf_place_off), count(*) FILTER (WHERE bf_place_m060),
               count(*) FILTER (WHERE bf_exacta_off), count(*) FILTER (WHERE bd_win_off), count(*) FILTER (WHERE bf_n_name_mismatch > 0)
        FROM model.race_bf WHERE race_kind = 'race' GROUP BY 1 HAVING count(*) FILTER (WHERE has_bf) > 0 ORDER BY 1"""),
    ("favourite agreement at the off: Betfair shortest win back price vs GBGB SP favourite (linked races)",
     """WITH f AS (SELECT race_id, arg_min(dog_id, back0) AS bf_fav FROM core.bf_price
                   WHERE exchange = 'BF' AND market = 'WIN' AND point = 'off' AND back0 IS NOT NULL GROUP BY ALL)
        SELECT count(*), count(*) FILTER (WHERE r.is_fav) FROM f JOIN core.run r ON r.race_id = f.race_id AND r.dog_id = f.bf_fav"""),
    ("runs whose race-day sire/dam differs from the dog record (model.run uses the dog record)",
     "SELECT count(*) FILTER (WHERE pedigree_differs_race_day), count(DISTINCT dog_id) FILTER (WHERE pedigree_differs_race_day) FROM model.run"),
    ("meetings saved in more than one file (latest scrape used; see core.meeting_source_conflict)",
     """SELECT count(DISTINCT meeting_id), count(DISTINCT meeting_id) FILTER (WHERE n_distinct_contents > 1)
        FROM core.meeting_source WHERE n_copies > 1"""),
    ("prize_check by value (non-trial races)",
     "SELECT prize_check, count(*) FROM core.race WHERE race_kind = 'race' GROUP BY 1 ORDER BY 2 DESC"),
    ("run status", "SELECT status, count(*) FROM core.run GROUP BY 1 ORDER BY 2 DESC"),
    ("entities", """SELECT 'dogs', count(*) FROM core.dog UNION ALL SELECT 'trainers', count(*) FROM core.trainer
                   UNION ALL SELECT 'owner groups', count(*) FROM core.owner_group
                   UNION ALL SELECT 'owner people', count(*) FROM core.owner_person
                   UNION ALL SELECT 'sires/dams', count(*) FROM core.parent_dog"""),
    ("names with more than one raw spelling (auto-merged on identical key)",
     """SELECT 'trainer', count(*) FROM core.trainer WHERE len(raw_spellings) > 1
        UNION ALL SELECT 'owner group', count(*) FROM core.owner_group WHERE len(raw_spellings) > 1
        UNION ALL SELECT 'sire/dam', count(*) FROM core.parent_dog WHERE len(raw_spellings) > 1"""),
    ("track geometry coverage of races since 2017 (share with lap length / with a track_distance row, G1-G2)",
     """WITH r AS (SELECT track_id, distance_m, race_date FROM model.race WHERE race_kind = 'race' AND race_date >= '2017-01-01')
        SELECT round(avg((EXISTS (SELECT 1 FROM model.track_geometry g WHERE g.track_id = r.track_id
                    AND g.circumference_m IS NOT NULL
                    AND r.race_date BETWEEN g.valid_from AND coalesce(g.valid_to, DATE '9999-12-31')))::INT), 3),
               round(avg((EXISTS (SELECT 1 FROM model.track_distance d WHERE d.track_id = r.track_id
                    AND d.distance_m = r.distance_m
                    AND r.race_date BETWEEN d.valid_from AND coalesce(d.valid_to, DATE '9999-12-31')))::INT), 3)
        FROM r"""),
]


def run(con=None, log=print, reload_date_pages=True):
    own = con is None
    con = con or db.connect()
    if reload_date_pages or not con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema='raw' AND table_name='date_winner'").fetchone()[0]:
        load_date_pages(con, log)
    con.execute("""CREATE TABLE IF NOT EXISTS core.qa_result (
        run_at TIMESTAMP, check_name VARCHAR, status VARCHAR, n_problems BIGINT, detail VARCHAR)""")
    now = dt.datetime.now()
    fails = 0
    con.execute("CREATE TABLE IF NOT EXISTS core.dog_review_pending (grp INTEGER, dog_id BIGINT, dog_name VARCHAR, "
                "suggested VARCHAR, main_dog_id BIGINT)")
    con.execute("CREATE TABLE IF NOT EXISTS core.name_review_pending (entity_type VARCHAR, a_name VARCHAR, "
                "b_name VARCHAR, string_score DOUBLE, suggested VARCHAR, notes VARCHAR, checked_at TIMESTAMP, "
                "auto_decision VARCHAR)")
    con.execute("ALTER TABLE core.name_review_pending ADD COLUMN IF NOT EXISTS auto_decision VARCHAR")
    for name, sql, level, detail_sql in CHECKS:
        n = con.execute(sql).fetchone()[0]
        status = "PASS" if n == 0 else level
        fails += status == "FAIL"
        detail = None
        if n and detail_sql:
            detail = json.dumps(con.execute(detail_sql).fetchall(), default=str)[:2000]
        con.execute("INSERT INTO core.qa_result VALUES (?,?,?,?,?)", [now, name, status, n, detail])
        log(f"[{status:4}] {name}: {n:,}" + (f"\n        e.g. {detail[:300]}" if detail else ""))
    for name, sql in INFO:
        log(f"[INFO] {name}: {con.execute(sql).fetchall()}")
    if own:
        con.close()
    return fails
