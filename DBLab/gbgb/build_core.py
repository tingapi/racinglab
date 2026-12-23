"""Build the core layer from the current raw revisions + ref mappings + res ID registry.

full:        rebuild every meeting
incremental: rebuild only meetings whose current raw file is newer than the last build
             (new days and revised files)
"""
import csv
import datetime as dt
import json
import time
from collections import defaultdict
from contextlib import contextmanager

import pyarrow as pa

from . import config, db
from . import parsers as P
from .normalize import clean_name, name_key

CORE_TABLES_BY_MEETING = ["core.meeting", "core.race", "core.run"]


# ----------------------------------------------------------------------------- ref data

def load_ref(con):
    """(Re)load ref CSVs into ref.* tables."""
    for name in ("track", "track_alias"):
        path = config.REF_DIR / f"{name}.csv"
        con.execute(f"CREATE OR REPLACE TABLE ref.{name} AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                    [str(path)])
    dec = config.REF_DIR / "alias_decisions.csv"
    if not dec.exists():
        dec.write_text("entity_type,from_name_key,to_name_key,decision,decided_on,notes,from_entries,to_entries\n",
                       encoding="utf-8")
    con.execute("CREATE OR REPLACE TABLE ref.alias_decision AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                [str(dec)])
    dogs = config.REF_DIR / "dog_alias.csv"
    if not dogs.exists():
        dogs.write_text("from_dog_id,to_dog_id,decision,decided_on,notes\n", encoding="utf-8")
    con.execute("""CREATE OR REPLACE TABLE ref.dog_alias AS SELECT * FROM read_csv(?, header=true,
                   columns={'from_dog_id': 'BIGINT', 'to_dog_id': 'BIGINT', 'decision': 'VARCHAR',
                            'decided_on': 'VARCHAR', 'notes': 'VARCHAR'})""", [str(dogs)])
    load_track_geometry(con)


GEOMETRY_COLS = {"track_id": "INTEGER", "valid_from": "DATE", "valid_to": "DATE", "circumference_m": "DOUBLE",
                 "home_straight_m": "DOUBLE", "back_straight_m": "DOUBLE", "bend_radius_m": "DOUBLE",
                 "bend_severity": "VARCHAR", "banking": "VARCHAR", "surface": "VARCHAR",
                 "run_to_first_bend_m": "DOUBLE", "source_url": "VARCHAR", "retrieved_on": "DATE",
                 "confidence": "VARCHAR", "notes": "VARCHAR"}
TRACK_DISTANCE_COLS = {"track_id": "INTEGER", "distance_m": "DOUBLE", "valid_from": "DATE", "valid_to": "DATE",
                       "n_bends": "INTEGER", "run_to_first_bend_m": "DOUBLE", "start_to_first_crossing_m": "DOUBLE",
                       "source_url": "VARCHAR", "retrieved_on": "DATE", "confidence": "VARCHAR", "notes": "VARCHAR"}
TRACK_HARE_COLS = {"track_id": "INTEGER", "valid_from": "DATE", "valid_to": "DATE", "hare_side": "VARCHAR",
                   "hare_make": "VARCHAR", "source_url": "VARCHAR", "retrieved_on": "DATE", "confidence": "VARCHAR",
                   "notes": "VARCHAR"}
_GEOMETRY_RULES = {  # (sql that returns offending rows, message)
    "track_geometry": [
        ("track_id NOT IN (SELECT track_id::INTEGER FROM ref.track)", "unknown track_id"),
        ("valid_from IS NULL OR valid_to < valid_from", "missing valid_from or valid_to before valid_from"),
        ("circumference_m NOT BETWEEN 300 AND 600", "circumference_m outside 300-600 m"),
        ("run_to_first_bend_m NOT BETWEEN 10 AND 200", "run_to_first_bend_m outside 10-200 m"),
        ("bend_severity NOT IN ('tight', 'medium', 'galloping')", "bend_severity not tight/medium/galloping"),
        ("confidence IS NULL OR confidence NOT IN ('high', 'medium', 'low', 'derived')", "bad confidence"),
        ("source_url IS NULL OR retrieved_on IS NULL", "missing source_url or retrieved_on"),
    ],
    "track_distance": [
        ("track_id NOT IN (SELECT track_id::INTEGER FROM ref.track)", "unknown track_id"),
        ("distance_m IS NULL OR valid_from IS NULL OR valid_to < valid_from", "missing key or bad validity"),
        ("n_bends NOT BETWEEN 1 AND 12", "n_bends outside 1-12"),
        ("run_to_first_bend_m NOT BETWEEN 10 AND 200", "run_to_first_bend_m outside 10-200 m"),
        ("start_to_first_crossing_m <= 0 OR start_to_first_crossing_m > distance_m", "start_to_first_crossing_m"),
        ("confidence IS NULL OR confidence NOT IN ('high', 'medium', 'low', 'derived')", "bad confidence"),
        ("source_url IS NULL OR retrieved_on IS NULL", "missing source_url or retrieved_on"),
    ],
    "track_hare": [
        ("track_id NOT IN (SELECT track_id::INTEGER FROM ref.track)", "unknown track_id"),
        ("valid_from IS NULL OR valid_to < valid_from", "missing valid_from or valid_to before valid_from"),
        ("hare_side IS NULL OR hare_side NOT IN ('outside', 'inside')", "hare_side not outside/inside"),
        ("hare_make NOT IN ('swaffham', 'mcgee', 'bramich', 'sumner', 'other')",
         "hare_make not swaffham/mcgee/bramich/sumner/other"),
        ("confidence IS NULL OR confidence NOT IN ('high', 'medium', 'low', 'derived')", "bad confidence"),
        ("source_url IS NULL OR retrieved_on IS NULL", "missing source_url or retrieved_on"),
    ],
}


def load_track_geometry(con):
    """ref/track_geometry.csv, track_distance.csv, track_hare.csv (curated, sourced; DATA_NOTES G1-G3) -> ref.*.

    An invalid row fails the build, like an unmapped track: bad values, an unknown track, or two
    validity periods that overlap for the same key."""
    for name, cols, key in (("track_geometry", GEOMETRY_COLS, "track_id"),
                            ("track_distance", TRACK_DISTANCE_COLS, "track_id, distance_m"),
                            ("track_hare", TRACK_HARE_COLS, "track_id")):
        path = config.REF_DIR / f"{name}.csv"
        spec = ", ".join(f"'{c}': '{t}'" for c, t in cols.items())
        if path.exists():
            con.execute(f"CREATE OR REPLACE TABLE ref.{name} AS SELECT * FROM read_csv(?, header=true, "
                        f"columns={{{spec}}}, dateformat='%Y-%m-%d')", [str(path)])
        else:
            con.execute(f"CREATE OR REPLACE TABLE ref.{name} ({', '.join(f'{c} {t}' for c, t in cols.items())})")
        bad = []
        for cond, msg in _GEOMETRY_RULES[name]:
            n = con.execute(f"SELECT count(*) FROM ref.{name} WHERE {cond}").fetchone()[0]
            if n:
                bad.append(f"{msg} ({n} rows)")
        n = con.execute(f"""SELECT count(*) FROM ref.{name} a JOIN ref.{name} b USING ({key})
            WHERE a.rowid < b.rowid AND a.valid_from <= coalesce(b.valid_to, DATE '9999-12-31')
              AND b.valid_from <= coalesce(a.valid_to, DATE '9999-12-31')""").fetchone()[0]
        if n:
            bad.append(f"overlapping validity periods ({n} pairs)")
        if bad:
            raise ValueError(f"ref/{name}.csv: " + "; ".join(bad))


def merge_map(rows, log=print):
    """Merge decisions -> {(type, key): canonical key}.

    rows: (entity_type, from_key, to_key, decision, from_entries, to_entries). 'same' pairs are
    joined into groups (a spelling may be paired with several others). Each group maps to its
    member with the most entries; ties go to the alphabetically first key, so the result does
    not depend on row order.
    """
    parent, entries = {}, defaultdict(int)

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    rows = [(t, f, to, (d or "").strip().lower(), nf, nt) for t, f, to, d, nf, nt in rows]
    for t, f, to, d, nf, nt in rows:
        if d != "same":
            continue
        a, b = (t, f), (t, to)
        # without counts, the 'to' side (the name with more entries when decided) is preferred
        entries[a] = max(entries[a], int(nf) if nf not in (None, "") else 0)
        entries[b] = max(entries[b], int(nt) if nt not in (None, "") else 1)
        parent[find(a)] = find(b)
    groups = defaultdict(list)
    for x in list(parent):
        groups[find(x)].append(x)
    merge = {}
    for members in groups.values():
        canon = min(members, key=lambda m: (-entries[m], m[1]))
        for m in members:
            if m != canon:
                merge[m] = canon[1]
    for t, f, to, d, *_ in rows:  # a 'different' pair that ended up in one group needs a person
        if d == "different" and (t, f) in parent and (t, to) in parent and find((t, f)) == find((t, to)):
            log(f"WARNING: {t} {f} / {to} marked different but joined through other 'same' decisions")
    return merge


class Registry:
    """Stable IDs for names that have no GBGB id."""

    def __init__(self, con):
        self.ids = {}
        self.next_id = defaultdict(lambda: 1)
        for t, k, i in con.execute("SELECT entity_type, name_key, entity_id FROM res.entity").fetchall():
            self.ids[(t, k)] = i
            self.next_id[t] = max(self.next_id[t], i + 1)
        self.new_rows = []
        self.merge = self._merge_map(con)
        # dogIds that a person confirmed are the same dog as another dogId (GBGB re-issued the id)
        alias = {f: t for f, t, d in con.execute(
            "SELECT from_dog_id, to_dog_id, lower(trim(decision)) FROM ref.dog_alias").fetchall() if d == "same"}
        self.dog_alias = {}
        for f in alias:
            t, hops = alias[f], 0
            while t in alias and hops < 10:
                t, hops = alias[t], hops + 1
            self.dog_alias[f] = t

    def dog_uid(self, dog_id):
        return self.dog_alias.get(dog_id, dog_id)

    @staticmethod
    def _merge_map(con, log=print):
        """Merges approved by a person: (type, key) -> canonical key (see merge_map)."""
        cols = {r[0] for r in con.execute("DESCRIBE ref.alias_decision").fetchall()}
        has_n = {"from_entries", "to_entries"} <= cols
        rows = con.execute(
            "SELECT entity_type, from_name_key, to_name_key, lower(trim(decision)), "
            + ("from_entries, to_entries" if has_n else "NULL, NULL")
            + " FROM ref.alias_decision").fetchall()
        return merge_map(rows, log)

    def get(self, etype, raw, seen_date):
        key = name_key(raw)
        if key is None:
            return None
        key = self.merge.get((etype, key), key)  # approved merges, resolved to one name per group
        i = self.ids.get((etype, key))
        if i is None:
            i = self.next_id[etype]
            self.next_id[etype] += 1
            self.ids[(etype, key)] = i
            self.new_rows.append((etype, key, i, seen_date, dt.datetime.now()))
        return i

    def flush(self, con):
        if self.new_rows:
            con.executemany("INSERT INTO res.entity VALUES (?,?,?,?,?)", self.new_rows)
            self.new_rows = []


# ----------------------------------------------------------------------------- helpers

class Issues:
    def __init__(self):
        self.rows = []

    def call(self, fn, raw, level, row_key, field, file_id):
        try:
            return fn(raw)
        except P.ParseError as e:
            self.rows.append((level, row_key, field, raw, str(e), file_id))
            return None


def _arrow(rows, schema):
    cols = list(zip(*rows)) if rows else [[] for _ in schema]
    return pa.table({n: pa.array(list(c), t) for (n, t), c in zip(schema, cols)})


MEETING_SCHEMA = [("meeting_id", pa.int64()), ("meeting_date", pa.date32()), ("track_id", pa.int32()),
                  ("track_name_raw", pa.string()), ("file_id", pa.int64()), ("rel_path", pa.string()),
                  ("revision_no", pa.int32())]
F, I, S, B, D, T = pa.float64(), pa.int32(), pa.string(), pa.bool_(), pa.date32(), pa.time64("us")
RACE_SCHEMA = [("race_id", pa.int64()), ("meeting_id", pa.int64()), ("race_date", D), ("track_id", I),
               ("race_kind", S), ("status", S), ("race_no", I), ("off_time", T), ("racetime_number", I),
               ("class_raw", S), ("distance_m", F), ("race_type", S), ("handicap", B), ("title", S),
               ("going_raw", S), ("going_hundredths", I), ("prize_raw", S),
               ("prize_1st", F), ("prize_2nd", F), ("prize_3rd", F), ("prize_4th", F), ("prize_5th", F),
               ("prize_6th", F), ("prize_others", F), ("prize_trainers", F), ("prize_bgrf_added", F),
               ("prize_total_stated", F), ("prize_total_calc", F), ("prize_unallocated", F), ("prize_check", S),
               ("forecast_raw", S), ("forecast_combos", pa.list_(S)), ("forecast_dividends", pa.list_(F)),
               ("tricast_raw", S), ("tricast_combos", pa.list_(S)), ("tricast_dividends", pa.list_(F)),
               ("n_declared", I), ("n_ran", I), ("win_margin_lengths", F), ("win_margin_raw", S),
               ("file_id", pa.int64()), ("revision_no", I)]
RUN_SCHEMA = [("race_id", pa.int64()), ("meeting_id", pa.int64()), ("race_date", D), ("track_id", I),
              ("race_kind", S), ("trap", I), ("trap_handicap", S), ("dog_id", pa.int64()),
              ("dog_uid", pa.int64()), ("dog_name_raw", S), ("dog_name_clean", S), ("dog_name_key", S),
              ("trainer_id", I), ("trainer_name_raw", S), ("owner_group_id", I), ("owner_name_raw", S),
              ("sire_id", I), ("sire_name_raw", S), ("dam_id", I), ("dam_name_raw", S),
              ("dog_born_raw", S), ("dog_sex", S), ("dog_colour", S), ("dog_origin", S),
              ("status", S), ("position", I), ("dead_heat", B),
              ("sp_raw", S), ("sp_num", I), ("sp_den", I), ("sp_decimal", F), ("sp_flag", S), ("is_fav", B),
              ("market_pos", I), ("market_cnt", I),
              ("btn_raw", S), ("btn_lengths", F), ("btn_code", S), ("cum_btn_lengths", F),
              ("run_time", F), ("adj_time", F), ("sectional", F), ("weight_raw", S), ("weight_kg", F),
              ("comment_raw", S), ("season_raw", S), ("season_status", S), ("season_date", D),
              ("season_month_only", B), ("prize_won", F), ("file_id", pa.int64()),
              ("dog_name_latest", S), ("trainer_name_latest", S), ("owner_name_latest", S),
              ("season_raw_latest", S), ("connections_from_file_id", pa.int64())]

# Fields GBGB overwrites with the dog's *current* value when it re-serves old results
# (DATA_NOTES S6). core.run takes them from the first published version of the run.
FIRST_PUBLISHED_FIELDS = ["dogName", "trainerName", "ownerName", "dogSeason"]


def _first_published(con):
    """{(raceId, dogId): {field: (value, file_id)}} for meetings stored more than once.

    For each field, the earliest stored version (by file mtime) with a non-blank value.
    Meetings with a single stored copy need no lookup: that copy is the first published.
    """
    sel = ",\n".join(
        f"arg_min({{'v': ru.\"{f}\", 'f': ru.file_id}}, (f.mtime, f.file_id)) "
        f"FILTER (WHERE nullif(trim(ru.\"{f}\"), '') IS NOT NULL) AS \"{f}\""
        for f in FIRST_PUBLISHED_FIELDS)
    rows = con.execute(f"""
        WITH multi AS (
            SELECT m.meetingId FROM raw.meeting m JOIN raw.source_file f USING (file_id)
            WHERE f.parse_error IS NULL GROUP BY 1 HAVING count(*) > 1)
        SELECT ru.raceId, ru.dogId, {sel}
        FROM raw.run ru
        JOIN raw.meeting m USING (file_id, meeting_idx)
        JOIN raw.source_file f USING (file_id)
        WHERE f.parse_error IS NULL AND m.meetingId IN (SELECT meetingId FROM multi)
          AND ru.dogId IS NOT NULL
        GROUP BY 1, 2""").fetchall()
    out = {}
    for race_id, dog_id, *vals in rows:
        out[(str(race_id), str(dog_id))] = {
            f: ((v["v"], v["f"]) if v else (None, None)) for f, v in zip(FIRST_PUBLISHED_FIELDS, vals)}
    return out

RAW_RUN_FIELDS = ["trapNumber", "trapHandicap", "dogId", "dogName", "dogSire", "dogDam", "dogBorn", "dogColour",
                  "dogSex", "dogSeason", "trainerName", "ownerName", "SP", "resultPosition", "resultMarketPos",
                  "resultMarketCnt", "resultBtnDistance", "resultSectionalTime", "resultComment",
                  "resultRunTime", "resultDogWeight", "resultAdjustedTime"]


# ----------------------------------------------------------------------------- build one batch of meetings

def _build_batch(con, file_ids, reg, track_map, issues, owner_members, chosen, first_pub=None):
    fid_list = ",".join(str(int(f)) for f in file_ids)
    meetings = con.execute(f"""
        SELECT m.file_id, m.meeting_idx, m.meetingId, m.meetingDate, m.trackName, f.rel_path, f.revision_no
        FROM raw.meeting m JOIN raw.source_file f USING (file_id)
        WHERE m.file_id IN ({fid_list})""").fetchall()
    races = con.execute(f"""
        SELECT file_id, meeting_idx, race_idx, raceId, raceTime, raceDate, raceTitle, raceNumber, raceType,
               raceHandicap, raceClass, raceDistance, racePrizes, raceGoing, raceForecast, raceTricast
        FROM raw.race WHERE file_id IN ({fid_list})
        ORDER BY file_id, meeting_idx, race_idx""").fetchall()
    cols = ", ".join(f'"{c}"' for c in RAW_RUN_FIELDS)
    runs = con.execute(f"""
        SELECT file_id, meeting_idx, race_idx, trap_idx, {cols}, extra_json
        FROM raw.run WHERE file_id IN ({fid_list})
        ORDER BY file_id, meeting_idx, race_idx, trap_idx""").fetchall()

    runs_by_race = defaultdict(list)
    for r in runs:
        d = dict(zip(RAW_RUN_FIELDS, r[4:-1]))
        extra = json.loads(r[-1]) if r[-1] else {}
        d["dogOrigin"] = extra.get("dogOrigin")  # field added by the source from Jul 2026
        # keep the latest values, then swap in the first-published ones (S6)
        for f in FIRST_PUBLISHED_FIELDS:
            d[f + "_latest"] = d[f]
        d["conn_fid"] = None
        runs_by_race[(r[0], r[1], r[2])].append(d)

    meet_rows, race_rows, run_rows = [], [], []
    meet_info = {}
    for fid, mi, mid, mdate, tname, rel, rev in meetings:
        if (fid, mi) not in chosen:  # another file holds the chosen copy of this meeting
            continue
        mdate_p = issues.call(P.parse_date_dmy, mdate, "meeting", mid, "meetingDate", fid)
        tkey = (clean_name(tname) or "").upper()
        track_id = track_map.get(tkey)
        if track_id is None:
            issues.rows.append(("meeting", mid, "trackName", tname, "unmapped track name: add it to ref/track_alias.csv", fid))
        meet_info[(fid, mi)] = (int(mid), mdate_p, track_id, rev)
        meet_rows.append((int(mid), mdate_p, track_id, tname, fid, rel, rev))

    for (fid, mi, ri, race_id, rtime, rdate, title, rnum, rtype, rhcap, rclass, rdist, rprize, rgoing,
         rfc, rtc) in races:
        if (fid, mi) not in meet_info:
            continue
        mid, mdate_p, track_id, rev = meet_info[(fid, mi)]
        key = race_id
        call = lambda fn, raw, field: issues.call(fn, raw, "race", key, field, fid)  # noqa: E731
        race_date = call(P.parse_date_dmy, rdate, "raceDate") or mdate_p
        off = call(P.parse_time, rtime, "raceTime")
        going = call(P.parse_going, rgoing, "raceGoing")
        prizes = call(P.parse_prizes, rprize, "racePrizes")
        fc = call(P.parse_bet, rfc, "raceForecast")
        tc = call(P.parse_bet, rtc, "raceTricast")
        cls = clean_name(rclass)
        race_kind = "trial" if cls and cls.upper().startswith("T") else "race"

        # ---- runs
        entries = [t for t in runs_by_race.get((fid, mi, ri), []) if t["dogId"] is not None]
        for t in entries:
            fp = (first_pub or {}).get((str(race_id), str(t["dogId"])))
            if fp:
                for f in FIRST_PUBLISHED_FIELDS:
                    v, src = fp[f]
                    if v is not None and v != t[f]:
                        t[f] = v
                        t["conn_fid"] = src
        parsed = []
        for t in entries:
            rk = f"{race_id}|{t['trapNumber']}|{t['dogId']}"
            c = lambda fn, raw, field: issues.call(fn, raw, "run", rk, field, fid)  # noqa: E731
            pos = c(P.to_int, t["resultPosition"], "resultPosition")
            btn = c(P.parse_btn, t["resultBtnDistance"], "resultBtnDistance")
            btn_len, btn_code = btn if btn else (None, None)
            if t["resultPosition"] is None:
                status = "non_runner"
            elif pos == 0:
                status = "no_race"
            elif btn_code == "DIS":
                status = "disqualified"
            elif btn_code == "DNF":
                status = "dnf"
            else:
                status = "ran"
            sp = c(P.parse_sp, t["SP"], "SP")
            season = c(P.parse_season, t["dogSeason"], "dogSeason")
            when = race_date or mdate_p
            owner_raw = t["ownerName"]
            og = reg.get("owner_group", owner_raw, when)
            if og is not None and og not in owner_members:
                owner_members[og] = [reg.get("owner_person", p, when) for p in P.split_owners(owner_raw)]
            parsed.append({
                "t": t, "pos": pos if pos and pos > 0 else None, "status": status,
                "btn_len": btn_len, "btn_code": btn_code, "sp": sp, "season": season,
                "trainer_id": reg.get("trainer", t["trainerName"], when),
                "owner_group_id": og,
                "sire_id": reg.get("parent", t["dogSire"], when),
                "dam_id": reg.get("parent", t["dogDam"], when),
                "run_time": c(P.to_float, t["resultRunTime"], "resultRunTime"),
                "adj_time": c(P.to_float, t["resultAdjustedTime"], "resultAdjustedTime"),
                "sectional": c(P.to_float, t["resultSectionalTime"], "resultSectionalTime"),
                "weight": c(lambda s: P.to_weight(s, config.WEIGHT_KG_MIN, config.WEIGHT_KG_MAX),
                             t["resultDogWeight"], "resultDogWeight"),
                "trap": c(P.to_int, t["trapNumber"], "trapNumber"),
                "mpos": c(P.to_int, t["resultMarketPos"], "resultMarketPos"),
                "mcnt": c(P.to_int, t["resultMarketCnt"], "resultMarketCnt"),
            })

        # The source sometimes lists the same dog in two traps: the real entry plus an
        # empty non-runner entry, or an exact copy (seen in trials). Keep the entry with a
        # result (else the first); mark the others 'duplicate_entry' and leave them out of
        # positions, declared counts and prize allocation.
        by_dog = defaultdict(list)
        for p in parsed:
            by_dog[p["t"]["dogId"]].append(p)
        for entries_for_dog in by_dog.values():
            if len(entries_for_dog) > 1:
                keep = next((p for p in entries_for_dog if p["pos"] is not None),
                            next((p for p in entries_for_dog if p["status"] != "non_runner"), entries_for_dog[0]))
                for p in entries_for_dog:
                    if p is not keep:
                        p["status"], p["pos"] = "duplicate_entry", None
        counted = [p for p in parsed if p["status"] != "duplicate_entry"]

        finishers = [p for p in counted if p["pos"] is not None]
        pos_counts = defaultdict(int)
        for p in finishers:
            pos_counts[p["pos"]] += 1
        # cumulative lengths behind the winner (beaten distances are incremental)
        cum = {}
        running = 0.0
        ok = True
        for p in sorted(finishers, key=lambda x: x["pos"]):
            if p["pos"] == 1:
                cum[id(p)] = 0.0
                continue
            if ok and p["btn_len"] is not None:
                running += p["btn_len"]
                cum[id(p)] = round(running, 4)
            else:
                ok = False
        # prize money
        amounts, total_calc, unalloc, check = P.allocate_prizes(
            prizes, [p["pos"] for p in finishers], len(counted))
        prize_of = {id(p): a for p, a in zip(finishers, amounts)}
        second = [p for p in finishers if p["pos"] == 2]
        win_margin = second[0]["btn_len"] if second else None
        win_margin_raw = second[0]["t"]["resultBtnDistance"] if second else None

        if any(p["status"] == "ran" for p in finishers):
            status = "resulted"
        elif finishers:  # e.g. every dog listed as DNF (race not completed)
            status = "void"
        elif any(p["status"] == "no_race" for p in counted):
            status = "void"
        else:
            status = "no_result"

        pl = prizes["places"] if prizes else {}
        race_rows.append((
            int(race_id), mid, race_date, track_id, race_kind, status,
            call(P.to_int, rnum, "raceNumber"), off, P.racetime_number(off),
            cls, call(P.to_float, rdist, "raceDistance"), rtype, call(P.to_bool, rhcap, "raceHandicap"), title,
            rgoing, going[0] if going else None, rprize,
            pl.get(1), pl.get(2), pl.get(3), pl.get(4), pl.get(5), pl.get(6),
            prizes["others"] if prizes else None, prizes["trainers"] if prizes else None,
            prizes["bgrf_added"] if prizes else None, prizes["total_stated"] if prizes else None,
            total_calc, unalloc, check,
            rfc, [x[0] for x in fc] if fc else None, [x[1] for x in fc] if fc else None,
            rtc, [x[0] for x in tc] if tc else None, [x[1] for x in tc] if tc else None,
            len(counted), len(finishers), win_margin, win_margin_raw, fid, rev))

        for p in parsed:
            t = p["t"]
            sp = p["sp"]
            se = p["season"]
            run_rows.append((
                int(race_id), mid, race_date, track_id, race_kind, p["trap"], t["trapHandicap"],
                int(t["dogId"]), reg.dog_uid(int(t["dogId"])),
                t["dogName"], clean_name(t["dogName"]), name_key(t["dogName"]),
                p["trainer_id"], t["trainerName"], p["owner_group_id"], t["ownerName"],
                p["sire_id"], t["dogSire"], p["dam_id"], t["dogDam"],
                t["dogBorn"], t["dogSex"], t["dogColour"], clean_name(t["dogOrigin"]),
                p["status"], p["pos"], (pos_counts[p["pos"]] > 1) if p["pos"] else None,
                t["SP"], sp[0] if sp else None, sp[1] if sp else None, sp[2] if sp else None,
                sp[3] if sp else None, (sp[3] in ("F", "JF", "CF")) if sp else None,
                p["mpos"], p["mcnt"],
                t["resultBtnDistance"], p["btn_len"], p["btn_code"], cum.get(id(p)),
                p["run_time"], p["adj_time"], p["sectional"], t["resultDogWeight"], p["weight"],
                t["resultComment"], t["dogSeason"], se[0] if se else None, se[1] if se else None,
                se[2] if se else None,
                prize_of.get(id(p), 0.0 if prizes and p["status"] in ("non_runner", "no_race", "duplicate_entry") else None),
                fid, t["dogName_latest"], t["trainerName_latest"], t["ownerName_latest"], t["dogSeason_latest"],
                t["conn_fid"]))

    return meet_rows, race_rows, run_rows


# ----------------------------------------------------------------------------- thedogs.co.uk race-day trainers

# Same result as normalize.name_key for names (accents stripped, upper case, letters/digits only)
SQL_NAME_KEY = "nullif(regexp_replace(upper(strip_accents(trim({0}))), '[^A-Z0-9]', '', 'g'), '')"


BF_POINT_NAMES = ["off", "sched"] + [f"m{t:03d}" for t in config.BF_POINTS if t]
# LiveData scheduled start (minute) vs GBGB off time (minute): true matches are equal (DATA_NOTES B6).
# A link is allowed within this many seconds; the nearest race wins.
BF_LINK_WINDOW_S = 120
# Coverage flags per exchange and market: (prefix, exchange, market)
BF_FLAG_MARKETS = [("bf_win", "BF", "WIN"), ("bf_place", "BF", "PLACE"), ("bf_exacta", "BF", "EXACTA"),
                   ("bd_win", "BD", "WIN"), ("bd_place", "BD", "PLACE")]
_PRICE_COLS = ", ".join(f"p.{s}{lv}{v}" for s in ("back", "lay") for lv in (0, 1, 2) for v in ("", "_vol"))
_EXACTA_COLS = ", ".join(f"e.{s}{lv}{v}" for s in ("back", "lay") for lv in (0, 1) for v in ("", "_vol"))


def _table_hash(con, table):
    """Order-independent fingerprint of a table's rows (None if the table does not exist)."""
    try:
        return con.execute(f"SELECT count(*), coalesce(sum(hash(t)), 0) FROM {table} t").fetchone()
    except Exception:  # noqa: BLE001 - missing table
        return None


def _attach_exchange(con, log=print, dates=None):
    """Link LiveData races (raw.ld_race) to GBGB races and build the exchange price tables
    (DATA_NOTES B5-B8): core.bf_race_link, core.bf_market, core.bf_price, core.bf_exacta and
    core.bf_race_cov (coverage flags).

    Link: LiveData track name mapped to the GBGB track (ref/ld_track_map.csv), same date,
    scheduled start within BF_LINK_WINDOW_S of the GBGB off time; the nearest race wins and a
    GBGB race claimed by two LiveData races goes to the nearer one (the other is unlinked).
    link_ok also needs every priced trap to be a declared GBGB trap. Runners are matched by
    trap; name_ok says whether the LiveData dog name agrees with GBGB (reserves can differ).

    dates=None relinks all history. With a list of dates (incremental builds) only those dates
    are relinked: a link only joins races on the same date, so the result is the same as a full
    relink. Links whose LiveData race has gone are dropped too. A change to the track map, or a
    missing table, falls back to a full relink.
    """
    tables = ("bf_race_link", "bf_market", "bf_price", "bf_exacta", "bf_race_cov")
    have = {r[0] for r in con.execute("""SELECT table_name FROM information_schema.tables
                                         WHERE table_schema = 'core' AND table_name LIKE 'bf_%'""").fetchall()}
    old_map = _table_hash(con, "ref.ld_track_map")
    map_path = config.REF_DIR / "ld_track_map.csv"
    if map_path.exists():
        con.execute("""CREATE OR REPLACE TABLE ref.ld_track_map AS SELECT * FROM read_csv(?, header=true,
                       columns={'ld_track_name': 'VARCHAR', 'track_id': 'INTEGER', 'track_name': 'VARCHAR',
                                'n_races': 'INTEGER', 'share': 'DOUBLE', 'notes': 'VARCHAR'})""", [str(map_path)])
    else:
        con.execute("""CREATE OR REPLACE TABLE ref.ld_track_map (ld_track_name VARCHAR, track_id INTEGER,
                       track_name VARCHAR, n_races INTEGER, share DOUBLE, notes VARCHAR)""")
    has_ld = con.execute("""SELECT count(*) FROM information_schema.tables
                            WHERE table_schema = 'raw' AND table_name = 'ld_race'""").fetchone()[0]
    if dates is not None:
        if not has_ld:  # no LiveData loaded: nothing to scope (the full path writes empty tables)
            dates = None
        elif not set(tables) <= have:
            log("  exchange prices: tables missing - full relink")
            dates = None
        elif _table_hash(con, "ref.ld_track_map") != old_map:
            log("  exchange prices: track map changed - full relink")
            dates = None
    scoped = dates is not None
    if scoped:
        con.execute("CREATE OR REPLACE TEMP TABLE _bf_dates AS SELECT DISTINCT unnest(?::DATE[]) AS d", [list(dates)])
        # clear: links of LiveData races on those dates, links to GBGB races on those dates, and
        # links whose LiveData race is no longer loaded
        con.execute("""CREATE OR REPLACE TEMP TABLE _bf_clear AS
            SELECT k.rel_path, k.race_dir, k.race_id FROM core.bf_race_link k
            LEFT JOIN raw.ld_race l USING (rel_path, race_dir)
            WHERE l.rel_path IS NULL OR l.sched_local::DATE IN (SELECT d FROM _bf_dates)
               OR k.race_id IN (SELECT race_id FROM core.race WHERE race_date IN (SELECT d FROM _bf_dates))""")
        con.execute("""CREATE OR REPLACE TEMP TABLE _bf_clear_races AS
            SELECT race_id FROM _bf_clear WHERE race_id IS NOT NULL
            UNION SELECT race_id FROM core.race WHERE race_date IN (SELECT d FROM _bf_dates)""")
        con.execute("BEGIN TRANSACTION")
        con.execute("DELETE FROM core.bf_race_link WHERE (rel_path, race_dir) IN (SELECT rel_path, race_dir FROM _bf_clear)")
        for t in tables[1:]:
            con.execute(f"DELETE FROM core.{t} WHERE race_id IN (SELECT race_id FROM _bf_clear_races)")
    else:
        con.execute("""CREATE OR REPLACE TABLE core.bf_race_link (rel_path VARCHAR, race_dir VARCHAR, race_id BIGINT,
            diff_s INTEGER, unlinked_reason VARCHAR, n_traps INTEGER, n_traps_not_declared INTEGER,
            n_name_mismatch INTEGER, link_ok BOOLEAN)""")
        con.execute("""CREATE OR REPLACE TABLE core.bf_market (race_id BIGINT, exchange VARCHAR, market VARCHAR,
            point VARCHAR, offset_s INTEGER, loop_secs INTEGER, loop_utc TIMESTAMP, valid BOOLEAN, in_play BOOLEAN,
            matched DOUBLE)""")
        con.execute(f"""CREATE OR REPLACE TABLE core.bf_price (race_id BIGINT, dog_id BIGINT, trap INTEGER,
            exchange VARCHAR, market VARCHAR, point VARCHAR, offset_s INTEGER, loop_secs INTEGER,
            {", ".join(f"{s}{lv}{v} DOUBLE" for s in ("back", "lay") for lv in (0, 1, 2) for v in ("", "_vol"))},
            name_ok BOOLEAN)""")
        con.execute(f"""CREATE OR REPLACE TABLE core.bf_exacta (race_id BIGINT, exchange VARCHAR, point VARCHAR,
            offset_s INTEGER, loop_secs INTEGER, trap1 INTEGER, trap2 INTEGER,
            {", ".join(f"{s}{lv}{v} DOUBLE" for s in ("back", "lay") for lv in (0, 1) for v in ("", "_vol"))})""")
    has_raw = con.execute("""SELECT count(*) FROM information_schema.tables
                             WHERE table_schema = 'raw' AND table_name = 'ld_race'""").fetchone()[0]
    if has_raw:
        w = BF_LINK_WINDOW_S
        ld = ("(SELECT * FROM raw.ld_race WHERE sched_local::DATE IN (SELECT d FROM _bf_dates))"
              if scoped else "raw.ld_race")
        gdate = "AND race_date IN (SELECT d FROM _bf_dates)" if scoped else ""
        in_scope = "AND (rel_path, race_dir) IN (SELECT rel_path, race_dir FROM ld)" if scoped else ""
        con.execute(f"""
            INSERT INTO core.bf_race_link
            WITH ld AS (SELECT * FROM {ld}),
            g AS (SELECT race_id, race_date, track_id, (race_date + off_time)::TIMESTAMP AS off_local
                       FROM core.race WHERE race_kind = 'race' AND off_time IS NOT NULL {gdate}),
            c AS (SELECT l.rel_path, l.race_dir, g.race_id,
                         date_diff('second', g.off_local, l.sched_local) AS diff_s
                  FROM ld l JOIN ref.ld_track_map m ON m.ld_track_name = l.track_name
                  JOIN g ON g.track_id = m.track_id AND g.race_date = l.sched_local::DATE
                  WHERE abs(date_diff('second', g.off_local, l.sched_local)) <= {w}),
            best AS (SELECT * FROM c
                     QUALIFY row_number() OVER (PARTITION BY rel_path, race_dir ORDER BY abs(diff_s), race_id) = 1),
            uniq AS (SELECT *, row_number() OVER (PARTITION BY race_id ORDER BY abs(diff_s), rel_path, race_dir) AS claim_rank
                     FROM best),
            traps AS (SELECT rel_path, race_dir, list(DISTINCT trap) AS ld_traps FROM raw.ld_price
                      WHERE exchange = 'BF' AND market = 'WIN' AND (back0 IS NOT NULL OR lay0 IS NOT NULL) {in_scope} GROUP BY ALL),
            ran AS (SELECT race_id, list(DISTINCT trap) AS gb_traps FROM core.run
                    WHERE status <> 'duplicate_entry' AND race_id IN (SELECT race_id FROM uniq) GROUP BY ALL),
            nm AS (SELECT u.rel_path, u.race_dir, count(*) AS n_mismatch
                   FROM uniq u JOIN raw.ld_runner lr USING (rel_path, race_dir)
                   JOIN core.run r ON r.race_id = u.race_id AND r.trap = lr.trap AND r.status <> 'duplicate_entry'
                   WHERE {SQL_NAME_KEY.format('lr.dog_name')} IS DISTINCT FROM r.dog_name_key
                     AND lr.dog_name IS NOT NULL GROUP BY ALL)
            SELECT l.rel_path, l.race_dir, CASE WHEN u.claim_rank = 1 THEN u.race_id END, u.diff_s,
                   CASE WHEN l.n_loops = 0 OR t.ld_traps IS NULL THEN 'no_prices'
                        WHEN l.track_name NOT IN (SELECT ld_track_name FROM ref.ld_track_map) THEN 'unmapped_track'
                        WHEN u.race_id IS NULL THEN 'no_gbgb_race_in_window'
                        WHEN u.claim_rank > 1 THEN 'gbgb_race_claimed_by_nearer' END,
                   len(t.ld_traps),
                   len(list_filter(t.ld_traps, lambda x: NOT list_contains(coalesce(r.gb_traps, []), x))),
                   coalesce(nm.n_mismatch, 0),
                   coalesce(u.claim_rank = 1, false) AND t.ld_traps IS NOT NULL
                     AND len(list_filter(t.ld_traps, lambda x: NOT list_contains(coalesce(r.gb_traps, []), x))) = 0
            FROM ld l
            LEFT JOIN uniq u USING (rel_path, race_dir)
            LEFT JOIN traps t USING (rel_path, race_dir)
            LEFT JOIN ran r ON r.race_id = u.race_id
            LEFT JOIN nm USING (rel_path, race_dir)""")
        # market / price / exacta rows only for the links written in this pass
        new_links = (" AND k.race_id IN (SELECT race_id FROM core.race WHERE race_date IN (SELECT d FROM _bf_dates))"
                     if scoped else "")
        con.execute(f"""
            INSERT INTO core.bf_market
            SELECT k.race_id, m.exchange, m.market, m.point, m.offset_s, m.loop_secs, m.loop_utc, m.valid, m.in_play, m.matched
            FROM raw.ld_market m JOIN core.bf_race_link k USING (rel_path, race_dir) WHERE k.link_ok{new_links}""")
        con.execute(f"""
            INSERT INTO core.bf_price
            SELECT k.race_id, r.dog_id, p.trap, p.exchange, p.market, p.point, m.offset_s, m.loop_secs, {_PRICE_COLS},
                   lr.dog_name IS NULL OR {SQL_NAME_KEY.format('lr.dog_name')} = r.dog_name_key
            FROM raw.ld_price p JOIN core.bf_race_link k USING (rel_path, race_dir)
            JOIN raw.ld_market m ON m.rel_path = p.rel_path AND m.race_dir = p.race_dir AND m.point = p.point
                 AND m.exchange = p.exchange AND m.market = p.market
            JOIN core.run r ON r.race_id = k.race_id AND r.trap = p.trap AND r.status IN ('ran', 'disqualified', 'dnf')
            LEFT JOIN raw.ld_runner lr ON lr.rel_path = p.rel_path AND lr.race_dir = p.race_dir AND lr.trap = p.trap
            WHERE k.link_ok{new_links}""")
        con.execute(f"""
            INSERT INTO core.bf_exacta
            SELECT k.race_id, e.exchange, e.point, m.offset_s, m.loop_secs, e.r1, e.r2, {_EXACTA_COLS}
            FROM raw.ld_exacta e JOIN core.bf_race_link k USING (rel_path, race_dir)
            JOIN raw.ld_market m ON m.rel_path = e.rel_path AND m.race_dir = e.race_dir AND m.point = e.point
                 AND m.exchange = e.exchange AND m.market = 'EXACTA'
            WHERE k.link_ok{new_links}""")
    # Coverage per exchange, market and point. WIN / PLACE: every runner that ran has a back price
    # (level 0) and, for Betfair, the market was valid (not suspended) at that loop. EXACTA: the
    # market was valid and at least one combination had a back price. "off" also needs the Betfair
    # win market to have been seen suspended after it (off_basis 'suspended').
    flags = []
    for prefix, ex, mk in BF_FLAG_MARKETS:
        for pt in BF_POINT_NAMES:
            cond = (f"ex = '{ex}' AND mk = '{mk}' AND point = '{pt}' AND "
                    + ("n_exacta > 0" if mk == "EXACTA" else "n_back = n_ran")
                    + (" AND valid" if ex == "BF" else "")
                    + (" AND o.off_basis = 'suspended'" if pt == "off" else ""))
            flags.append(f"coalesce(bool_or({cond}), false) AS {prefix}_{pt}")
    races = "race_id IN (SELECT race_id FROM core.race WHERE race_date IN (SELECT d FROM _bf_dates))"
    cov = f"AND {races}" if scoped else ""
    cov_k = f"AND k.{races}" if scoped else ""
    con.execute(f"""
        {"INSERT INTO core.bf_race_cov" if scoped else "CREATE OR REPLACE TABLE core.bf_race_cov AS"}
        WITH ran AS (SELECT race_id, count(*) AS n_ran FROM core.run WHERE status IN ('ran', 'disqualified', 'dnf') {cov} GROUP BY ALL),
        pr AS (SELECT race_id, exchange, market, point, count(back0) AS n_back FROM core.bf_price WHERE true {cov} GROUP BY ALL),
        ea AS (SELECT race_id, exchange, point, count(back0) AS n_exacta FROM core.bf_exacta WHERE true {cov} GROUP BY ALL),
        mk AS (SELECT m.race_id, m.exchange AS ex, m.market AS mk, m.point, coalesce(m.valid, false) AS valid,
                      coalesce(pr.n_back, 0) AS n_back, coalesce(ea.n_exacta, 0) AS n_exacta
               FROM core.bf_market m
               LEFT JOIN pr ON pr.race_id = m.race_id AND pr.exchange = m.exchange AND pr.market = m.market AND pr.point = m.point
               LEFT JOIN ea ON ea.race_id = m.race_id AND ea.exchange = m.exchange AND m.market = 'EXACTA' AND ea.point = m.point),
        o AS (SELECT k.race_id, l.off_basis, l.off_secs, l.off_loop_utc, l.has_betdaq, k.diff_s, k.n_name_mismatch
              FROM core.bf_race_link k JOIN raw.ld_race l USING (rel_path, race_dir) WHERE k.link_ok {cov_k})
        SELECT o.race_id, o.diff_s AS bf_link_diff_s, o.off_basis AS bf_off_basis, o.off_secs AS bf_off_secs,
               o.off_loop_utc AS bf_off_utc, o.has_betdaq AS bf_has_betdaq, o.n_name_mismatch AS bf_n_name_mismatch,
               ran.n_ran AS bf_n_ran,
               coalesce(max(n_back) FILTER (WHERE ex = 'BF' AND mk = 'WIN' AND point = 'off'), 0) AS bf_win_off_n_priced,
               coalesce(max(n_back) FILTER (WHERE ex = 'BF' AND mk = 'PLACE' AND point = 'off'), 0) AS bf_place_off_n_priced,
               {", ".join(flags)}
        FROM o JOIN ran USING (race_id) LEFT JOIN mk ON mk.race_id = o.race_id
        GROUP BY ALL""") if has_raw else con.execute(
        "CREATE OR REPLACE TABLE core.bf_race_cov AS SELECT NULL::BIGINT AS race_id, NULL::BIGINT AS bf_link_diff_s, "
        "NULL::VARCHAR AS bf_off_basis, NULL::INTEGER AS bf_off_secs, NULL::TIMESTAMP AS bf_off_utc, "
        "NULL::BOOLEAN AS bf_has_betdaq, NULL::INTEGER AS bf_n_name_mismatch, NULL::BIGINT AS bf_n_ran, "
        "0::BIGINT AS bf_win_off_n_priced, 0::BIGINT AS bf_place_off_n_priced, "
        + ", ".join(f"false AS {p}_{pt}" for p, _, _ in BF_FLAG_MARKETS for pt in BF_POINT_NAMES) + " WHERE false")
    if scoped:
        con.execute("COMMIT")
    n = con.execute("SELECT count(*), count(race_id), count(*) FILTER (WHERE link_ok) FROM core.bf_race_link").fetchone()
    scope = f"{len(dates)} dates relinked" if scoped else "all dates"
    log(f"  exchange prices ({scope}): {n[0]:,} LiveData races, {n[1]:,} linked to a GBGB race, {n[2]:,} link_ok")


def _attach_thedogs(con, reg, log=print):
    """Match raw.td_run (thedogs.co.uk pages) to core.run and give each match a trainer_id.

    Match on track + date + dog name key. When a name matches more than one run that day,
    the run in the same trap is used; matches that stay ambiguous are left out. Copies of
    the same page saved under two file names (e.g. HOVE / BRIGHTON & HOVE) are counted once.
    'Unknown' trainers (mostly trials) are left empty. Trainer names go through the same
    registry as GBGB names: identical name keys are one trainer; similar spellings are
    listed for review (resolve.thedogs_trainer_candidates).
    """
    con.execute("""CREATE TABLE IF NOT EXISTS core.run_thedogs (race_id BIGINT, dog_id BIGINT, race_date DATE,
        track_id INTEGER, td_trap INTEGER, td_time VARCHAR, td_fin VARCHAR, td_dog_name VARCHAR,
        td_trainer_raw VARCHAR, td_trainer_id INTEGER, same_trap BOOLEAN, rel_path VARCHAR)""")
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='raw' AND table_name='td_run'").fetchone()[0]:
        return
    labels = {k.upper(): v.upper() for k, v in config.THEDOGS_TRACK_LABELS.items()}
    tracks = con.execute("SELECT DISTINCT upper(trim(track)) FROM raw.td_run WHERE track IS NOT NULL").fetchall()
    amap = {r[0]: int(r[1]) for r in con.execute("SELECT upper(trim(source_name)), track_id FROM ref.track_alias").fetchall()}
    tmap = [(t, amap.get(labels.get(t, t))) for (t,) in tracks]
    unmapped = [t for t, i in tmap if i is None]
    if unmapped:
        log(f"  thedogs: track names not mapped (add to config.THEDOGS_TRACK_LABELS): {unmapped}")
    con.execute("CREATE OR REPLACE TEMP TABLE td_track (track VARCHAR, track_id INTEGER)")
    con.executemany("INSERT INTO td_track VALUES (?, ?)", tmap)
    dk = SQL_NAME_KEY.format("t.dog")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE td AS
        SELECT row_number() OVER () AS rid, * FROM (
            SELECT m.track_id, try_strptime(t.date_raw, '%d/%m/%y')::DATE AS race_date, {dk} AS dog_key,
                   try_cast(t.trap AS INTEGER) AS trap, t.time_raw, any_value(t.fin) AS fin, any_value(t.dog) AS dog,
                   nullif(nullif(trim(any_value(t.trainer)), ''), 'Unknown') AS trainer,
                   count(DISTINCT t.trainer) AS n_trainer_values, min(t.rel_path) AS rel_path
            FROM raw.td_run t JOIN td_track m ON m.track = upper(trim(t.track))
            WHERE m.track_id IS NOT NULL
            GROUP BY ALL)""")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE td_cand AS
        SELECT td.*, r.race_id, r.dog_id AS run_dog_id, (r.trap = td.trap) AS same_trap
        FROM td JOIN core.run r ON r.track_id = td.track_id AND r.race_date = td.race_date
                                AND r.dog_name_key = td.dog_key AND r.status <> 'duplicate_entry'""")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE td_match AS
        WITH best AS (  -- per thedogs row: the candidates in the same trap if any, else all
            SELECT * FROM td_cand
            QUALIFY coalesce(same_trap, false) = max(coalesce(same_trap, false)) OVER (PARTITION BY rid)),
        uniq AS (SELECT * FROM best QUALIFY count(*) OVER (PARTITION BY rid) = 1)
        SELECT * FROM uniq QUALIFY count(*) OVER (PARTITION BY race_id, run_dog_id) = 1""")
    # trainer ids through the registry (first date seen = earliest run under that spelling)
    for name, first in con.execute("SELECT trainer, min(race_date) FROM td_match WHERE trainer IS NOT NULL GROUP BY 1").fetchall():
        reg.get("trainer", name, first)
    reg.flush(con)
    ids = [(n, reg.get("trainer", n, None)) for (n,) in con.execute(
        "SELECT DISTINCT trainer FROM td_match WHERE trainer IS NOT NULL").fetchall()]
    con.execute("CREATE OR REPLACE TEMP TABLE td_tid (trainer VARCHAR, trainer_id INTEGER)")
    con.executemany("INSERT INTO td_tid VALUES (?, ?)", ids)
    con.execute("""
        CREATE OR REPLACE TABLE core.run_thedogs AS
        SELECT m.race_id, m.run_dog_id AS dog_id, m.race_date, m.track_id, m.trap AS td_trap, m.time_raw AS td_time,
               m.fin AS td_fin, m.dog AS td_dog_name, m.trainer AS td_trainer_raw, i.trainer_id AS td_trainer_id,
               m.same_trap, m.rel_path
        FROM td_match m LEFT JOIN td_tid i ON i.trainer = m.trainer""")
    n_td, n_cand, n_m = (con.execute("SELECT count(*) FROM td").fetchone()[0],
                         con.execute("SELECT count(DISTINCT rid) FROM td_cand").fetchone()[0],
                         con.execute("SELECT count(*) FROM core.run_thedogs").fetchone()[0])
    log(f"  thedogs: {n_td:,} runner rows, {n_cand:,} found in core, {n_m:,} matched one run")


# ----------------------------------------------------------------------------- downstream contract

def _data_notes_updated():
    """Latest date in the DATA_NOTES change log (None if the file is missing)."""
    import re
    try:
        text = config.DATA_NOTES_PATH.read_text(encoding="utf-8")
    except OSError:
        return None
    dates = re.findall(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|", text, re.M)
    return max(dates) if dates else None


def write_contract(con):
    """model.contract: one row describing the model.* interface for downstream projects.

    build_id counts core builds (core.build_log rows): a downstream project stores the
    build_id it computed from and can tell when the source has been rebuilt.
    """
    notes = _data_notes_updated()
    con.execute(f"""
        CREATE OR REPLACE VIEW model.contract AS
        SELECT '{config.MODEL_CONTRACT_VERSION}' AS contract_version,
               (SELECT count(*) FROM core.build_log) AS build_id,
               (SELECT max(built_at) FROM core.build_log) AS built_at,
               (SELECT max(race_date) FROM core.race) AS data_to,
               {f"DATE '{notes}'" if notes else "NULL::DATE"} AS data_notes_updated""")
    con.execute("COMMENT ON VIEW model.contract IS 'Interface version of model.* (minor = column added, major = column "
                "renamed/removed/changed meaning), source build id and data coverage. See DATA_NOTES: Interface for "
                "downstream projects.'")


# ----------------------------------------------------------------------------- entity tables

def _rebuild_entities(con, owner_members):
    con.execute("""
        CREATE OR REPLACE TABLE core.dog AS
        WITH r AS (SELECT * REPLACE (dog_uid AS dog_id), dog_id AS source_dog_id FROM core.run),
        latest AS (
            SELECT dog_id, arg_max(dog_name_clean, race_date) AS dog_name,
                   arg_max(dog_name_key, race_date) AS dog_name_key,
                   min(race_date) AS first_run_date, max(race_date) AS last_run_date,
                   count(*) FILTER (WHERE status = 'ran' AND race_kind = 'race') AS n_race_runs,
                   count(*) FILTER (WHERE status = 'ran' AND race_kind = 'trial') AS n_trial_runs,
                   list(DISTINCT source_dog_id ORDER BY source_dog_id) AS source_dog_ids
            FROM r GROUP BY dog_id),
        ped AS (  -- most recent non-null pedigree values
            SELECT dog_id,
                   arg_max(dog_sex, race_date) FILTER (WHERE dog_sex IS NOT NULL) AS sex,
                   arg_max(dog_colour, race_date) FILTER (WHERE dog_colour IS NOT NULL) AS colour,
                   arg_max(dog_origin, race_date) FILTER (WHERE dog_origin IS NOT NULL) AS origin,
                   arg_max(dog_born_raw, race_date) FILTER (WHERE dog_born_raw IS NOT NULL) AS born_raw,
                   arg_max(sire_id, race_date) FILTER (WHERE sire_id IS NOT NULL) AS sire_id,
                   arg_max(dam_id, race_date) FILTER (WHERE dam_id IS NOT NULL) AS dam_id,
                   count(DISTINCT sire_id) AS n_sire_values, count(DISTINCT dam_id) AS n_dam_values,
                   count(DISTINCT dog_born_raw) AS n_born_values
            FROM r GROUP BY dog_id)
        SELECT l.*, p.* EXCLUDE (dog_id),
               try_strptime('01-' || p.born_raw, '%d-%b-%Y')::DATE AS born_month
        FROM latest l JOIN ped p USING (dog_id)""")
    # dog_id here is the main dogId (core.run.dog_uid); source_dog_id is the id GBGB used
    con.execute("""
        CREATE OR REPLACE TABLE core.dog_name_history AS
        SELECT dog_uid AS dog_id, dog_id AS source_dog_id, dog_name_raw, dog_name_clean, dog_name_key,
               min(race_date) AS first_seen, max(race_date) AS last_seen, count(*) AS n_entries
        FROM core.run GROUP BY ALL""")

    def named(etype, id_col, raw_col, table, extra=""):
        # display_name = the most used spelling, cleaned of extra spaces
        con.execute(f"""
            CREATE OR REPLACE TABLE core.{table} AS
            WITH src AS (SELECT {id_col} AS id, {raw_col} AS raw, race_date FROM core.run {extra}),
            names AS (
                SELECT id, raw, count(*) AS n, min(race_date) AS first_seen,
                       max(race_date) AS last_seen
                FROM src WHERE id IS NOT NULL GROUP BY ALL),
            agg AS (
                SELECT id, trim(regexp_replace(arg_max(raw, n), '\\s+', ' ', 'g')) AS display_name,
                       list(raw ORDER BY n DESC) AS raw_spellings, min(first_seen) AS first_seen,
                       max(last_seen) AS last_seen, sum(n) AS n_entries
                FROM names GROUP BY id)
            SELECT e.entity_id AS {id_col}, e.name_key, a.* EXCLUDE (id)
            FROM res.entity e JOIN agg a ON a.id = e.entity_id
            WHERE e.entity_type = '{etype}'""")

    # trainers: GBGB names plus race-day names from thedogs.co.uk (a name only seen there still
    # needs a trainer row). n_entries counts runs under either source.
    named("trainer", "trainer_id", "trainer_name_raw", "trainer",
          "UNION ALL SELECT td_trainer_id, td_trainer_raw, race_date FROM core.run_thedogs")
    named("owner_group", "owner_group_id", "owner_name_raw", "owner_group")
    # parents: a name can be used as sire and/or dam
    con.execute("""
        CREATE OR REPLACE TABLE core.parent_dog AS
        WITH u AS (
            SELECT sire_id AS id, sire_name_raw AS raw, 'sire' AS role, dog_uid AS dog_id, race_date FROM core.run WHERE sire_id IS NOT NULL
            UNION ALL
            SELECT dam_id, dam_name_raw, 'dam', dog_uid, race_date FROM core.run WHERE dam_id IS NOT NULL),
        agg AS (
            SELECT id, count(DISTINCT dog_id) FILTER (WHERE role = 'sire') AS n_offspring_as_sire,
                   count(DISTINCT dog_id) FILTER (WHERE role = 'dam') AS n_offspring_as_dam,
                   list(DISTINCT raw) AS raw_spellings
            FROM u GROUP BY id),
        disp AS (SELECT id, trim(regexp_replace(arg_max(raw, n), '\\s+', ' ', 'g')) AS display_name
                 FROM (SELECT id, raw, count(*) AS n FROM u GROUP BY ALL) GROUP BY id)
        SELECT e.entity_id AS parent_id, e.name_key, d.display_name,
               CASE WHEN n_offspring_as_sire > 0 AND n_offspring_as_dam > 0 THEN 'both'
                    WHEN n_offspring_as_sire > 0 THEN 'sire' ELSE 'dam' END AS role,
               a.n_offspring_as_sire, a.n_offspring_as_dam, a.raw_spellings
        FROM res.entity e JOIN agg a ON a.id = e.entity_id JOIN disp d ON d.id = e.entity_id
        WHERE e.entity_type = 'parent'""")
    # link parents to a raced dog with the same name key (where one exists and is unique)
    con.execute("""
        CREATE OR REPLACE TABLE core.parent_dog AS
        SELECT p.*, d.dog_id AS linked_dog_id
        FROM core.parent_dog p
        LEFT JOIN (SELECT dog_name_key, any_value(dog_id) AS dog_id FROM core.dog GROUP BY 1 HAVING count(*) = 1) d
               ON d.dog_name_key = p.name_key""")

    # owners: groups and individual people
    con.execute("CREATE TABLE IF NOT EXISTS core.owner_group_member (owner_group_id INTEGER, member_no INTEGER, owner_person_id INTEGER)")
    if owner_members:
        rows = [(g, i + 1, pid) for g, people in owner_members.items() for i, pid in enumerate(people)]
        con.execute("DELETE FROM core.owner_group_member WHERE owner_group_id IN (SELECT unnest(?))",
                    [list(owner_members)])
        t = _arrow(rows, [("owner_group_id", pa.int32()), ("member_no", pa.int32()), ("owner_person_id", pa.int32())])
        con.execute("INSERT INTO core.owner_group_member SELECT * FROM t")
    con.execute("""
        CREATE OR REPLACE TABLE core.owner_person AS
        SELECT e.entity_id AS owner_person_id, e.name_key,
               count(DISTINCT m.owner_group_id) AS n_groups
        FROM res.entity e JOIN core.owner_group_member m ON m.owner_person_id = e.entity_id
        WHERE e.entity_type = 'owner_person' GROUP BY ALL""")


# ----------------------------------------------------------------------------- main entry

@contextmanager
def timed(step, log=print):
    """Log how long a step took: `[time] <step>: N.Ns` (also on failure)."""
    t0 = time.time()
    try:
        yield
    finally:
        log(f"[time] {step}: {time.time() - t0:,.1f}s")


def _exchange_dates(con, meeting_ids, since):
    """Dates to relink in an incremental build: dates of the meetings rebuilt now, and days with
    LiveData loaded since the last build (None = no earlier build: relink all)."""
    if since is None:
        return None
    dates = {r[0] for r in con.execute(
        "SELECT DISTINCT meeting_date FROM core.meeting WHERE meeting_id IN (SELECT unnest(?))", [meeting_ids]).fetchall()}
    if con.execute("""SELECT count(*) FROM information_schema.tables
                      WHERE table_schema = 'raw' AND table_name = 'ld_file'""").fetchone()[0]:
        dates |= {r[0] for r in con.execute("""SELECT DISTINCT r.sched_local::DATE FROM raw.ld_race r
                                               JOIN raw.ld_file f USING (rel_path) WHERE f.loaded_at > ?""",
                                            [since]).fetchall()}
    return sorted(d for d in dates if d is not None)


def build(mode="full", con=None, batch_meetings=3000, log=print, after_file_id=None):
    """Build the core layer. incremental: meetings whose chosen file is newer than the last
    build; after_file_id rebuilds from that file id instead (used after automatic merges)."""
    own = con is None
    con = con or db.connect()
    lap = [time.time()]

    def lapped(step):  # time since the previous lap
        now = time.time()
        log(f"[time] build {step}: {now - lap[0]:,.1f}s")
        lap[0] = now

    db.ensure_schema(con)
    if mode == "full":  # recreate so schema changes take effect
        for t in CORE_TABLES_BY_MEETING + ["core.parse_issue"]:
            con.execute(f"DROP TABLE IF EXISTS {t}")
    db.run_sql_file(con, "core_schema.sql")
    load_ref(con)
    track_map = {r[0].strip().upper(): int(r[1]) for r in con.execute(
        "SELECT source_name, track_id FROM ref.track_alias").fetchall()}

    # One source per meeting. The same meeting is occasionally saved in two files (a
    # second scrape under a new track name or day folder). The most recently scraped
    # copy wins, consistent with treating later scrapes as corrections.
    con.execute("""
        CREATE OR REPLACE TABLE core.meeting_source AS
        SELECT TRY_CAST(m.meetingId AS BIGINT) AS meeting_id, m.file_id, m.meeting_idx, f.rel_path, f.mtime, f.sha256,
               row_number() OVER (PARTITION BY m.meetingId ORDER BY f.mtime DESC, f.file_id DESC) = 1 AS chosen,
               count(*) OVER (PARTITION BY m.meetingId) AS n_copies,
               count(DISTINCT f.sha256) OVER (PARTITION BY m.meetingId) AS n_distinct_contents
        FROM raw.meeting m JOIN raw.source_file f USING (file_id)
        WHERE f.is_current AND f.parse_error IS NULL""")
    con.execute("""
        CREATE OR REPLACE VIEW core.meeting_source_conflict AS
        SELECT * FROM core.meeting_source WHERE n_copies > 1 ORDER BY meeting_id, chosen DESC""")
    chosen = set(con.execute("SELECT file_id, meeting_idx FROM core.meeting_source WHERE chosen").fetchall())

    if mode == "full":
        files = con.execute("""SELECT DISTINCT s.file_id, f.folder_day FROM core.meeting_source s
                               JOIN raw.source_file f USING (file_id) WHERE s.chosen
                               ORDER BY f.folder_day, s.file_id""").fetchall()
        for t in CORE_TABLES_BY_MEETING + ["core.parse_issue"]:
            con.execute(f"DELETE FROM {t}")
        con.execute("DROP TABLE IF EXISTS core.owner_group_member")
    else:
        last, last_built = con.execute("SELECT coalesce(max(max_file_id), 0), max(built_at) FROM core.build_log").fetchone()
        if after_file_id is not None:
            last = after_file_id
        files = con.execute("""SELECT DISTINCT s.file_id, f.folder_day FROM core.meeting_source s
                               JOIN raw.source_file f USING (file_id) WHERE s.chosen AND s.file_id > ?
                               ORDER BY f.folder_day, s.file_id""", [last]).fetchall()
    file_ids = [f[0] for f in files]
    log(f"core build ({mode}): {len(file_ids):,} files")

    reg = Registry(con)
    first_pub = _first_published(con)
    log(f"  first-published lookup: {len(first_pub):,} runs in meetings stored more than once")
    lapped("prepare (ref, meeting sources, first-published)")
    owner_members = {}
    rebuilt = []  # meeting ids rebuilt in an incremental build
    totals = [0, 0, 0, 0]
    for start in range(0, len(file_ids), batch_meetings):
        batch = file_ids[start:start + batch_meetings]
        issues = Issues()
        meet_rows, race_rows, run_rows = _build_batch(con, batch, reg, track_map, issues, owner_members, chosen, first_pub)
        con.execute("BEGIN TRANSACTION")
        try:
            if mode != "full":
                mids = [m[0] for m in meet_rows]
                rebuilt += mids
                for t in CORE_TABLES_BY_MEETING:
                    con.execute(f"DELETE FROM {t} WHERE meeting_id IN (SELECT unnest(?))", [mids])
                con.execute("""DELETE FROM core.parse_issue WHERE file_id IN
                               (SELECT f.file_id FROM raw.source_file f WHERE f.rel_path IN
                                (SELECT rel_path FROM raw.source_file WHERE file_id IN (SELECT unnest(?))))""", [batch])
            for name, rows, schema in (("core.meeting", meet_rows, MEETING_SCHEMA),
                                       ("core.race", race_rows, RACE_SCHEMA),
                                       ("core.run", run_rows, RUN_SCHEMA)):
                if rows:
                    t = _arrow(rows, schema)
                    con.execute(f"INSERT INTO {name} SELECT * FROM t")
            if issues.rows:
                con.executemany("INSERT INTO core.parse_issue VALUES (?,?,?,?,?,?)", issues.rows)
            reg.flush(con)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        totals[0] += len(meet_rows); totals[1] += len(race_rows); totals[2] += len(run_rows); totals[3] += len(issues.rows)
        log(f"  {min(start + batch_meetings, len(file_ids)):,}/{len(file_ids):,} files -> "
            f"{totals[1]:,} races, {totals[2]:,} runs, {totals[3]:,} parse issues")

    lapped("meetings")
    _attach_thedogs(con, reg, log)
    lapped("thedogs match")
    _attach_exchange(con, log, dates=None if mode == "full" else _exchange_dates(con, rebuilt, last_built))
    lapped("exchange prices")
    _rebuild_entities(con, owner_members)
    lapped("entities (dogs, trainers, owners, parents)")
    db.run_sql_file(con, "model_views.sql")  # model.* views: the layer modellers query
    max_fid = max(file_ids) if file_ids else con.execute(
        "SELECT coalesce(max(max_file_id),0) FROM core.build_log").fetchone()[0]
    con.execute("INSERT INTO core.build_log VALUES (?,?,?,?,?,?,?)",
                [dt.datetime.now(), mode, *totals, max_fid])
    write_contract(con)
    lapped("model views, build log, contract")
    if own:
        con.close()
    return totals
