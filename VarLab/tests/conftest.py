"""Test helpers: a tiny synthetic DBLab-like source database with the model.* columns VarLab reads."""
import datetime as dt

import duckdb
import pytest

from varlab import config, contract, source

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
