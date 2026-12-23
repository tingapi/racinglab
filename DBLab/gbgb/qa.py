"""Quality gates run after each build. Results go to core.qa_result and are printed.

status: PASS / WARN (explainable, review) / FAIL (should not happen; investigate before use) /
KNOWN (only items reported by an earlier run). Known items are in core.qa_known; list them with
`gbgb qa --legacy`.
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


_DUP_POS = """SELECT d.race_id || '|' || d.position, d.race_id FROM (SELECT race_id, position FROM core.run
    WHERE position IS NOT NULL AND status <> 'dnf' AND race_kind = '{kind}' GROUP BY 1, 2 HAVING count(*) > 1) d
    WHERE NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = d.race_id AND u.position = d.position AND u.btn_code = 'DH')"""

_IN_CORE_RANGE = """w.day BETWEEN (SELECT min(race_date)::VARCHAR FROM core.race)
                     AND (SELECT max(race_date)::VARCHAR FROM core.race)"""

# start_to_first_crossing_m = distance_m - k * circumference_m for a whole k >= 0 (within 3 m)
_FIRST_CROSSING = """SELECT track_id || '|' || distance_m, start_to_first_crossing_m, circumference_m, laps
    FROM (SELECT d.track_id, d.distance_m, d.start_to_first_crossing_m, g.circumference_m,
        (d.distance_m - d.start_to_first_crossing_m) / g.circumference_m AS laps
    FROM model.track_distance d JOIN model.track_geometry g ON g.track_id = d.track_id
     AND d.valid_from <= coalesce(g.valid_to, DATE '9999-12-31') AND g.valid_from <= coalesce(d.valid_to, DATE '9999-12-31')
    WHERE d.start_to_first_crossing_m IS NOT NULL AND g.circumference_m IS NOT NULL) x
    WHERE abs(laps - round(laps)) * circumference_m > 3"""

_FORECAST_W = """WITH w AS (SELECT race_id, max(trap) FILTER (WHERE position = 1) t1, max(trap) FILTER (WHERE position = 2) t2,
                         count(*) FILTER (WHERE position = 1) n1, count(*) FILTER (WHERE position = 2) n2
                  FROM core.run WHERE status <> 'duplicate_entry' GROUP BY 1)"""

# Each check lists its problem items: one row per item, the first column a stable item key, the rest detail.
# mode 'new': items already reported are known (core.qa_known); the log shows new items only and one summary
#   line for the known ones (full list: gbgb qa --legacy). An item is new the first time QA finds it.
# mode 'all': every item is reported every run (FAIL checks, and review queues that need action).
CHECKS = [
    # (name, items sql, level if any item, mode)
    ("unmapped track names",
     "SELECT raw_value, count(*) FROM core.parse_issue WHERE field = 'trackName' GROUP BY 1", "FAIL", "all"),
    ("duplicate meeting_id",
     "SELECT meeting_id::VARCHAR, list(rel_path) FROM core.meeting GROUP BY meeting_id HAVING count(*) > 1", "FAIL", "all"),
    ("duplicate race_id",
     "SELECT race_id::VARCHAR, list(meeting_id) FROM core.race GROUP BY race_id HAVING count(*) > 1", "FAIL", "all"),
    ("dog counted twice in a race (excluding entries marked duplicate_entry)",
     """SELECT race_id || '|' || dog_id, count(*) FROM core.run WHERE status <> 'duplicate_entry'
        GROUP BY race_id, dog_id HAVING count(*) > 1""", "FAIL", "all"),
    ("duplicate trap within a race (excluding duplicate_entry copies, already handled)",
     """SELECT race_id || '|' || trap, list(dog_id ORDER BY dog_id) FROM core.run WHERE status <> 'duplicate_entry'
        GROUP BY race_id, trap HAVING count(*) > 1""", "WARN", "new"),
    ("resulted races (non-trial) with more than one winner and no dead heat",
     """SELECT race_id::VARCHAR, w FROM (
          SELECT r.race_id, count(*) FILTER (WHERE u.position = 1) AS w,
                 bool_or(u.dead_heat AND u.position = 1) AS dh
          FROM core.race r JOIN core.run u USING (race_id)
          WHERE r.race_kind = 'race' AND r.status = 'resulted' GROUP BY 1)
        WHERE w > 1 AND NOT dh""", "FAIL", "all"),
    ("resulted races (non-trial) with no winner listed",
     """SELECT race_id::VARCHAR, race_date FROM core.race r WHERE race_kind = 'race' AND status = 'resulted'
        AND NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = r.race_id AND u.position = 1)""", "WARN", "new"),
    ("shared positions not flagged dead heat (non-trial races)", _DUP_POS.format(kind="race"), "WARN", "new"),
    ("shared positions not flagged dead heat (trials)", _DUP_POS.format(kind="trial"), "WARN", "new"),
    ("prize totals that do not add up (races flagged ok)",
     """SELECT race_id::VARCHAR, race_date FROM core.race r
        WHERE prize_check IN ('ok_declared', 'ok_ran')
          AND abs(prize_total_stated - prize_unallocated - (SELECT coalesce(sum(prize_won), 0) FROM core.run u WHERE u.race_id = r.race_id)) > 0.01""",
     "FAIL", "all"),
    ("racetime_number repeated within a meeting (non-trial)",
     """SELECT meeting_id || '|' || racetime_number, list(race_no ORDER BY race_no) FROM core.race
        WHERE race_kind = 'race' AND racetime_number IS NOT NULL
        GROUP BY meeting_id, racetime_number HAVING count(*) > 1""", "WARN", "new"),
    ("non-trial races with no off time",
     "SELECT race_id::VARCHAR, race_date, class_raw FROM core.race WHERE race_kind = 'race' AND off_time IS NULL",
     "WARN", "new"),
    ("weights published outside 18-45 kg, weight_kg set NULL (0 = not given is not listed; DATA_NOTES F3)",
     """SELECT race_id::VARCHAR || '|' || dog_id::VARCHAR, race_date, weight_raw FROM core.run
        WHERE weight_kg IS NULL AND TRY_CAST(weight_raw AS DOUBLE) <> 0""",
     "WARN", "new"),
    ("non-trial resulted races where no finisher has an SP",
     """SELECT race_id::VARCHAR, race_date, class_raw FROM core.race r WHERE race_kind = 'race' AND status = 'resulted'
        AND NOT EXISTS (SELECT 1 FROM core.run u WHERE u.race_id = r.race_id AND u.sp_decimal IS NOT NULL)""",
     "WARN", "new"),
    ("DatePages winners missing from core",
     """SELECT w.race_id || '|' || w.dog_id, w.day,
               (SELECT list(u.position) FROM core.run u WHERE u.race_id = w.race_id AND u.dog_id = w.dog_id) AS core_pos
        FROM raw.date_winner w WHERE """ + _IN_CORE_RANGE + """ AND NOT EXISTS
        (SELECT 1 FROM core.run u WHERE u.race_id = w.race_id AND u.dog_id = w.dog_id AND u.position = 1)""",
     "WARN", "new"),
    ("core winners (non-trial) missing from DatePages",
     """SELECT u.race_id || '|' || u.dog_id, u.race_date FROM core.run u WHERE u.position = 1 AND u.race_kind = 'race'
        AND NOT EXISTS (SELECT 1 FROM raw.date_winner w WHERE w.race_id = u.race_id AND w.dog_id = u.dog_id)""",
     "WARN", "new"),
    ("raw files that failed to parse",
     "SELECT rel_path, parse_error FROM raw.source_file WHERE is_current AND parse_error IS NOT NULL", "FAIL", "all"),
    ("unknown JSON keys (schema drift; item = table.key, detail = rows)",
     """SELECT tbl || '.' || k, count(*) FROM (
            SELECT 'meeting' AS tbl, unnest(json_keys(extra_json::JSON)) AS k FROM raw.meeting WHERE extra_json IS NOT NULL
            UNION ALL SELECT 'race', unnest(json_keys(extra_json::JSON)) FROM raw.race WHERE extra_json IS NOT NULL
            UNION ALL SELECT 'run', unnest(json_keys(extra_json::JSON)) FROM raw.run WHERE extra_json IS NOT NULL)
        GROUP BY tbl, k""", "WARN", "new"),
    ("new names similar to an existing name, pending review (review/candidates_new.csv)",
     """SELECT entity_type || '|' || a_name || '|' || b_name, suggested FROM core.name_review_pending
        WHERE auto_decision IS NULL ORDER BY entity_type""", "WARN", "all"),
    ("track_distance start_to_first_crossing_m is not distance minus whole laps (G2)", _FIRST_CROSSING, "WARN", "new"),
    ("automatic name decisions not yet verified (review UI: Automatic, unverified)",
     """SELECT entity_type || '|' || a_name || '|' || b_name, auto_decision FROM core.name_review_pending
        WHERE auto_decision IS NOT NULL ORDER BY entity_type""", "WARN", "all"),
    ("dogIds that look like one dog, pending review (review/dog_duplicates.csv)",
     "SELECT grp::VARCHAR, list(dog_id), any_value(dog_name), any_value(suggested) FROM core.dog_review_pending GROUP BY grp",
     "WARN", "all"),
    ("same dog twice in a race after dogId aliases (check ref/dog_alias.csv)",
     """SELECT race_id || '|' || dog_uid, list(dog_id) FROM core.run WHERE status <> 'duplicate_entry'
        GROUP BY race_id, dog_uid HAVING count(*) > 1""", "FAIL", "all"),
    ("model.run rows differ from core.run excluding duplicate entries (dog missing from core.dog?)",
     """SELECT 'row count difference', n FROM (SELECT abs((SELECT count(*) FROM model.run)
            - (SELECT count(*) FROM core.run WHERE status <> 'duplicate_entry')) AS n) WHERE n > 0""", "FAIL", "all"),
    ("forecast traps differ from the traps placed 1st and 2nd (single combination, no dead heat)",
     _FORECAST_W + """
        SELECT r.race_id::VARCHAR, r.race_date, r.forecast_raw, w.t1, w.t2 FROM model.race r JOIN w USING (race_id)
        WHERE r.forecast_n_combos = 1 AND w.n1 = 1 AND w.n2 = 1 AND (r.forecast_p1 <> w.t1 OR r.forecast_p2 <> w.t2)""",
     "WARN", "new"),
    ("field values that failed to parse",
     """SELECT level || '|' || row_key || '|' || field, raw_value FROM core.parse_issue WHERE field <> 'trackName'""",
     "WARN", "new"),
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


def _setup(con):
    con.execute("""CREATE TABLE IF NOT EXISTS core.qa_result (
        run_at TIMESTAMP, check_name VARCHAR, status VARCHAR, n_problems BIGINT, detail VARCHAR)""")
    con.execute("ALTER TABLE core.qa_result ADD COLUMN IF NOT EXISTS n_new BIGINT")
    con.execute("ALTER TABLE core.qa_result ADD COLUMN IF NOT EXISTS n_resolved BIGINT")
    con.execute("""CREATE TABLE IF NOT EXISTS core.qa_known (
        check_name VARCHAR, item_key VARCHAR, first_seen TIMESTAMP, detail VARCHAR)""")
    con.execute("CREATE TABLE IF NOT EXISTS core.qa_seeded (check_name VARCHAR, seeded_at TIMESTAMP)")
    con.execute("CREATE TABLE IF NOT EXISTS core.dog_review_pending (grp INTEGER, dog_id BIGINT, dog_name VARCHAR, "
                "suggested VARCHAR, main_dog_id BIGINT)")
    con.execute("CREATE TABLE IF NOT EXISTS core.name_review_pending (entity_type VARCHAR, a_name VARCHAR, "
                "b_name VARCHAR, string_score DOUBLE, suggested VARCHAR, notes VARCHAR, checked_at TIMESTAMP, "
                "auto_decision VARCHAR)")
    con.execute("ALTER TABLE core.name_review_pending ADD COLUMN IF NOT EXISTS auto_decision VARCHAR")


def _eg(items, n=10):
    return json.dumps([list(i) for i in items[:n]], default=str)[:2000]


def run(con=None, log=print, reload_date_pages=True, checks=None):
    """Run the checks. Returns the number of FAIL checks.

    'new' checks report only items not seen by an earlier run; known items get one summary line at the end.
    The first run of a check (or after it is renamed) takes its current items as the known baseline.
    """
    own = con is None
    con = con or db.connect()
    if reload_date_pages or not con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema='raw' AND table_name='date_winner'").fetchone()[0]:
        load_date_pages(con, log)
    _setup(con)
    now = dt.datetime.now()
    fails = 0
    seeded = {r[0] for r in con.execute("SELECT check_name FROM core.qa_seeded").fetchall()}
    known_lines = []
    for name, sql, level, mode in (checks or CHECKS):
        items = [(str(r[0]),) + tuple(r[1:]) for r in con.execute(sql).fetchall()]
        n_new = n_resolved = None
        shown = items
        if mode == "new":
            keys = {i[0] for i in items}
            known = {r[0] for r in con.execute("SELECT item_key FROM core.qa_known WHERE check_name = ?", [name]).fetchall()}
            if name not in seeded:  # first run of this check: current items are the known baseline
                con.execute("INSERT INTO core.qa_seeded VALUES (?, ?)", [name, now])
                known = set()
                baseline = True
            else:
                baseline = False
            new = [i for i in items if i[0] not in known]
            resolved = known - keys
            if new:
                con.executemany("INSERT INTO core.qa_known VALUES (?,?,?,?)",
                                [[name, i[0], now, json.dumps(list(i[1:]), default=str, ensure_ascii=False)[:500]] for i in new])
            if resolved:
                con.execute("DELETE FROM core.qa_known WHERE check_name = ? AND item_key IN (SELECT unnest(?))",
                            [name, sorted(resolved)])
            if baseline and items:
                log(f"[BASE] {name}: {len(items):,} current items taken as known")
                new = []
            n_new, n_resolved = len(new), len(resolved)
            shown = new
            status = level if new else ("KNOWN" if items else "PASS")
        else:
            status = level if items else "PASS"
        fails += status == "FAIL"
        detail = _eg(shown) if shown else None
        con.execute("INSERT INTO core.qa_result VALUES (?,?,?,?,?,?,?)",
                    [now, name, status, len(items), detail, n_new, n_resolved])
        res = f", {n_resolved:,} resolved" if n_resolved else ""
        if mode == "new" and status == "KNOWN":
            known_lines.append(f"  {name}: {len(items):,}{res}")
            continue
        if mode == "new":
            msg = f"{n_new:,} new" + (f" ({len(items) - n_new:,} known{res})" if len(items) - n_new or res else "")
        else:
            msg = f"{len(items):,}"
        log(f"[{status:4}] {name}: {msg}" + (f"\n        e.g. {detail[:300]}" if detail else ""))
    if known_lines:
        log("Known issues, no new items (details: gbgb qa --legacy):\n" + "\n".join(known_lines))
    for name, sql in INFO:
        log(f"[INFO] {name}: {con.execute(sql).fetchall()}")
    if own:
        con.close()
    return fails


def legacy(con=None, log=print, limit=20):
    """Print the known (legacy) items per check from core.qa_known; nothing is changed."""
    own = con is None
    con = con or db.connect(read_only=True)
    rows = con.execute("""SELECT check_name, count(*), min(first_seen)::DATE, max(first_seen)::DATE
                          FROM core.qa_known GROUP BY 1 ORDER BY 1""").fetchall()
    for name, n, first, last in rows:
        log(f"{name}: {n:,} known (first seen {first}" + (f" to {last})" if last != first else ")"))
        for key, detail, seen in con.execute(
                "SELECT item_key, detail, first_seen::DATE FROM core.qa_known WHERE check_name = ? ORDER BY item_key LIMIT ?",
                [name, limit]).fetchall():
            log(f"    {key}  {detail}  ({seen})")
        if n > limit:
            log(f"    ... {n - limit:,} more (core.qa_known)")
    if own:
        con.close()
