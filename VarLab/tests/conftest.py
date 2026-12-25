"""Test helpers: a tiny synthetic DBLab-like source (model.* columns VarLab reads) and a synthetic trots-like second
source with its own schema and adapter, so no feature quietly depends on greyhound columns."""
import datetime as dt

import duckdb
import pytest

from varlab import canonical, config, contract, quality, source, sources

D = dt.date(2025, 6, 1)


def make_source(path, version="2.0", drop=None, races=None, runs=None, tables=None):
    """Create a source DB at `path` with a table for every model.* view in contract.EXPECTED, plus model.contract.

    drop: (view, column) to leave out, to simulate an interface change.
    races: list of dicts (race columns); runs: list of dicts (run columns). Missing columns are NULL.
    tables: {view: list of dicts} for any other view (e.g. bf_price, bf_market, race_bf).
    """
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA model")
    for view, cols in contract.EXPECTED.items():
        defs = ", ".join(f'"{c}" {t}' for c, t in cols.items() if (view, c) != drop)
        con.execute(f"CREATE TABLE model.{view} ({defs})")
    con.execute(f"""CREATE TABLE model.contract AS SELECT '{version}' AS contract_version, 7::BIGINT AS build_id,
                    TIMESTAMP '2025-06-02 06:00' AS built_at, DATE '2025-06-01' AS data_to,
                    DATE '2025-06-01' AS data_notes_updated""")
    for view, rows in [("race", races or []), ("run", runs or [])] + list((tables or {}).items()):
        for r in rows:
            cols = list(r)
            con.execute(f"INSERT INTO model.{view} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                        [r[c] for c in cols])
    dogs = {r["dog_id"]: r for r in runs or []}
    for d, r in dogs.items():
        con.execute("INSERT INTO model.dog VALUES (?, ?, ?, NULL)", [d, r.get("sire_id"), r.get("dam_id")])
    con.close()
    return path


def race(rid, kind="race", off=None, no=1, track=1, day=D):
    """A race row. off = 'HH:MM' UK local (June -> BST, UTC = local - 1h)."""
    r = {"race_id": rid, "meeting_id": 100 + track, "race_date": day, "track_id": track, "race_kind": kind,
         "status": "resulted", "race_no": no, "distance_m": 480.0}
    if off:
        h, m = map(int, off.split(":"))
        local = dt.datetime.combine(day, dt.time(h, m))
        r.update(off_time=dt.time(h, m), off_datetime_local=local, off_datetime_utc=local - dt.timedelta(hours=1),
                 is_bst=True)
    return r


def run(rid, dog, trap, pos, kind="race", track=1, day=D, trainer=1):
    return {"race_id": rid, "meeting_id": 100 + track, "race_date": day, "track_id": track, "race_kind": kind,
            "trap": trap, "dog_id": dog, "source_dog_id": dog, "trainer_id": trainer, "trainer_source": "gbgb",
            "sire_id": 1, "dam_id": 2, "status": "ran", "position": pos, "sp_decimal": 3.0, "run_time": 28.5}


def price(rid, dog, trap, point, back0, day=D, exchange="BF", market="WIN", loop_secs=None):
    """A model.bf_price row. Non-'off' points: offset_s = -seconds, loop at the point unless loop_secs given."""
    secs = config.BF_POINTS.get(point)
    return {"race_id": rid, "race_date": day, "track_id": 1, "dog_id": dog, "trap": trap, "exchange": exchange,
            "market": market, "point": point, "offset_s": None if secs is None else -secs,
            "loop_secs": loop_secs if loop_secs is not None else (secs if secs is not None else -20),
            "back0": back0, "lay0": back0 + 0.1, "back0_vol": 10.0, "market_valid": True, "name_ok": True}


def mkt(rid, point, matched, day=D, exchange="BF", market="WIN"):
    """A model.bf_market row."""
    secs = config.BF_POINTS.get(point)
    return {"race_id": rid, "race_date": day, "track_id": 1, "exchange": exchange, "market": market,
            "point": point, "offset_s": None if secs is None else -secs,
            "loop_secs": secs if secs is not None else -20, "valid": True, "in_play": False, "matched": matched}


# Exchange data in the synthetic source: race 2 (day D, 19:00) and race 5 (day D+1). Race 5 has a price at every
# kind of point; the m015 price (99.0) and matched total (999.0) are sentinels a feature at lead 60 must not see.
D1 = D + dt.timedelta(days=1)
SYNTHETIC_MARKET = {
    "bf_price": [price(2, 1, 1, "off", 2.5), price(2, 3, 3, "off", 6.0), price(2, 3, 3, "m060", 6.5),
                 price(5, 1, 1, "m120", 5.0, D1), price(5, 1, 1, "m060", 4.0, D1), price(5, 1, 1, "m015", 99.0, D1),
                 price(5, 1, 1, "sched", 3.5, D1), price(5, 1, 1, "off", 3.0, D1),
                 price(5, 3, 2, "m060", 2.0, D1), price(5, 3, 2, "m015", 99.0, D1)],
    "bf_market": [mkt(2, "off", 500.0), mkt(5, "m060", 100.0, D1), mkt(5, "m015", 999.0, D1)],
    "race_bf": [{"race_id": 2, "race_date": D, "track_id": 1, "has_bf": True, "bf_off_basis": "suspended"},
                {"race_id": 5, "race_date": D1, "track_id": 1, "has_bf": True, "bf_off_basis": "suspended"}],
}


@pytest.fixture
def synthetic(tmp_path):
    """Source with: a trial at 00:00, two timed races (19:00, 19:15), and an untimed race the same day,
    plus a timed race the next day. Dogs 1-3 run several times. Exchange data: SYNTHETIC_MARKET."""
    races = [race(1, "trial"), race(2, off="19:00", no=1), race(3, off="19:15", no=2),
             race(4, no=1, track=2), race(5, off="19:00", day=D + dt.timedelta(days=1))]
    runs = [run(1, 1, 1, 1, "trial"), run(1, 2, 2, 2, "trial"),
            run(2, 1, 1, 2), run(2, 2, 2, 1), run(2, 3, 3, 3),
            run(3, 3, 1, 1),
            run(4, 1, 1, 1, track=2), run(4, 2, 2, 2, track=2),
            run(5, 1, 1, 3, day=D + dt.timedelta(days=1)), run(5, 3, 2, 1, day=D + dt.timedelta(days=1))]
    src = make_source(tmp_path / "src.duckdb", races=races, runs=runs, tables=SYNTHETIC_MARKET)
    con = source.connect(varlab_db=tmp_path / "vl.duckdb", src_db=src, retries=0)
    yield con
    con.close()


def build_gbgb(con, table="canon.event", before_ts=None, screen=True):
    """canon.event from the synthetic DBLab source (contract check skipped: tests check it separately), screened as
    the pipeline does (varlab.quality: Q0 leaves the field, the dogs that took part)."""
    out = canonical.build(con, sources.get("dblab_gbgb"), table=table, before_ts=before_ts, check=False,
                          log=lambda *a: None)
    if screen and table == "canon.event":
        quality.screen(con, table, log=lambda *a: None)
    return out


# ---- synthetic second source: trots-like, its own schema (src.trot.*) ----
# Barrier rows and posts instead of traps, a driver, distance handicaps, no comments, sectionals, weights or SP.
TROTS_SCHEMA = """
CREATE SCHEMA trot;
CREATE TABLE trot.meeting (meet_id INTEGER, meet_date DATE, venue_code INTEGER);
CREATE TABLE trot.race (race_key VARCHAR, race_num BIGINT, meet_id INTEGER, race_no INTEGER, start_utc TIMESTAMP,
                        start_local TIMESTAMP, dist_m INTEGER, cls VARCHAR, qualifier BOOLEAN, abandoned BOOLEAN);
CREATE TABLE trot.starter (race_key VARCHAR, horse BIGINT, barrier_row INTEGER, post INTEGER, hcp_m INTEGER,
                           driver INTEGER, trainer INTEGER, sire INTEGER, dam INTEGER, sex VARCHAR, foaled DATE,
                           scratched BOOLEAN, place INTEGER, galloped BOOLEAN, time_s DOUBLE, margin_l DOUBLE,
                           build INTEGER);
"""

TROTS_SQL = """
SELECT 'synthetic_trots' AS source, {build_id}::BIGINT AS src_build_id,
       coalesce(r.start_utc, m.meet_date::TIMESTAMP) AS event_ts, FALSE AS event_ts_estimated,
       m.meet_id::BIGINT AS meeting_id, r.race_num AS race_id, m.meet_date AS race_date, r.race_no,
       r.start_utc AS off_utc, r.start_local AS off_local, m.venue_code::BIGINT AS venue_id,
       CASE WHEN r.qualifier THEN 'trial' ELSE 'race' END AS race_kind,
       CASE WHEN r.abandoned THEN 'void' ELSE 'resulted' END AS race_status,
       r.dist_m::DOUBLE AS distance_m, r.cls AS grade_raw, 'flat' AS obstacle,
       bool_or(s.hcp_m > 0) OVER (PARTITION BY r.race_key) AS handicap,
       NULL::VARCHAR AS going_raw, NULL::DOUBLE AS going_value,
       count(*) OVER (PARTITION BY r.race_key)::INTEGER AS n_declared,
       count(*) FILTER (WHERE NOT s.scratched) OVER (PARTITION BY r.race_key)::INTEGER AS n_ran,
       NULL::DOUBLE AS prize_1st, NULL::DOUBLE AS prize_total,
       s.horse AS runner_id,
       CASE WHEN s.scratched THEN 'non_runner' WHEN r.abandoned THEN 'void'
            WHEN s.place IS NULL THEN 'dnf' ELSE 'ran' END AS entry_status,
       s.place AS finish_pos, FALSE AS dead_heat, NULL::DOUBLE AS lengths_behind_prev,
       s.margin_l AS lengths_behind_winner, NULL::DOUBLE AS win_margin_lengths, s.time_s AS finish_time_s,
       NULL::DOUBLE AS prize_won,
       s.post AS start_pos, s.barrier_row AS start_row, s.hcp_m::VARCHAR AS start_handicap_raw,
       NULL::DOUBLE AS early_time_s, NULL::VARCHAR AS comment_raw, NULL::DOUBLE AS weight_kg,
       s.sex, NULL::VARCHAR AS colour, date_trunc('month', s.foaled)::DATE AS born_month, NULL::VARCHAR AS origin,
       NULL::VARCHAR AS season_status, NULL::DATE AS season_date,
       s.trainer::BIGINT AS trainer_id, NULL::BIGINT AS owner_id, NULL::BIGINT AS breeder_id,
       NULL::BIGINT AS jockey_id, s.driver::BIGINT AS driver_id, s.sire::BIGINT AS sire_id, s.dam::BIGINT AS dam_id,
       NULL::DOUBLE AS sp_decimal, NULL::BOOLEAN AS sp_fav, NULL::INTEGER AS sp_rank, NULL::INTEGER AS sp_n,
       s.galloped AS x_galloped
FROM src.trot.starter s JOIN src.trot.race r USING (race_key) JOIN src.trot.meeting m USING (meet_id)
"""

TROTS = canonical.Adapter(
    name="synthetic_trots",
    sql=TROTS_SQL,
    capabilities={"start": "post + barrier row; distance handicap in metres", "runner_state": "sex, foaled",
                  "conn.trainer": "", "conn.driver": "", "conn.sire": "", "conn.dam": ""},
    build_id=lambda con: con.execute("SELECT max(build) FROM src.trot.starter").fetchone()[0],
)
sources.register(TROTS)


def _utc(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return dt.datetime.combine(day, dt.time(h, m))


@pytest.fixture
def trots(tmp_path):
    """Trots source: day D a qualifier (no start time) and two races; day D+1 one race. Horses 11-14."""
    path = tmp_path / "trots.duckdb"
    con = duckdb.connect(str(path))
    con.execute(TROTS_SCHEMA)
    con.execute("INSERT INTO trot.meeting VALUES (1, ?, 7), (2, ?, 7)", [D, D + dt.timedelta(days=1)])
    d1 = D + dt.timedelta(days=1)
    con.executemany("INSERT INTO trot.race VALUES (?, ?, ?, ?, ?, ?, 2100, 'C1', ?, FALSE)", [
        ("Q1", 901, 1, 1, None, None, True),
        ("R1", 902, 1, 2, _utc(D, "18:00"), _utc(D, "19:00"), False),
        ("R2", 903, 1, 3, _utc(D, "18:30"), _utc(D, "19:30"), False),
        ("R3", 904, 2, 1, _utc(d1, "18:00"), _utc(d1, "19:00"), False)])
    starters = [  # race, horse, row, post, hcp, driver, place, time
        ("Q1", 11, 1, 1, 0, 51, 1, 150.0), ("Q1", 12, 1, 2, 0, 52, 2, 151.0),
        ("R1", 11, 1, 1, 0, 51, 2, 149.0), ("R1", 12, 1, 2, 0, 52, 1, 148.5), ("R1", 13, 2, 1, 20, 53, 3, 150.5),
        ("R2", 14, 1, 1, 0, 51, 1, 149.5), ("R2", 13, 1, 2, 0, 53, None, None),
        ("R3", 11, 1, 1, 0, 51, 1, 148.0), ("R3", 12, 2, 1, 20, 52, 2, 148.2), ("R3", 14, 1, 3, 0, 53, 3, 149.0)]
    con.executemany("INSERT INTO trot.starter VALUES (?, ?, ?, ?, ?, ?, 1, 3, 4, 'g', DATE '2019-10-15', FALSE, "
                    "?, FALSE, ?, NULL, 5)", starters)
    con.close()
    vl = source.connect(varlab_db=tmp_path / "vl_trots.duckdb", src_db=path, retries=0)
    yield vl
    vl.close()
