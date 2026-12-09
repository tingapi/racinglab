"""Test helpers: a tiny synthetic DBLab-like source database with the model.* columns VarLab reads."""
import datetime as dt

import duckdb
import pytest

from varlab import contract, source

D = dt.date(2025, 6, 1)


def make_source(path, version="1.0", drop=None, races=None, runs=None):
    """Create a source DB at `path` with model.run / model.race / model.dog / model.contract tables.

    drop: (view, column) to leave out, to simulate an interface change.
    races: list of dicts (race columns); runs: list of dicts (run columns). Missing columns are NULL.
    """
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA model")
    for view, cols in contract.EXPECTED.items():
        defs = ", ".join(f'"{c}" {t}' for c, t in cols.items() if (view, c) != drop)
        con.execute(f"CREATE TABLE model.{view} ({defs})")
    con.execute(f"""CREATE TABLE model.contract AS SELECT '{version}' AS contract_version, 7::BIGINT AS build_id,
                    TIMESTAMP '2025-06-02 06:00' AS built_at, DATE '2025-06-01' AS data_to,
                    DATE '2025-06-01' AS data_notes_updated""")
    for view, rows in (("race", races or []), ("run", runs or [])):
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


@pytest.fixture
def synthetic(tmp_path):
    """Source with: a trial at 00:00, two timed races (19:00, 19:15), and an untimed race the same day,
    plus a timed race the next day. Dogs 1-3 run several times."""
    races = [race(1, "trial"), race(2, off="19:00", no=1), race(3, off="19:15", no=2),
             race(4, no=1, track=2), race(5, off="19:00", day=D + dt.timedelta(days=1))]
    runs = [run(1, 1, 1, 1, "trial"), run(1, 2, 2, 2, "trial"),
            run(2, 1, 1, 2), run(2, 2, 2, 1), run(2, 3, 3, 3),
            run(3, 3, 1, 1),
            run(4, 1, 1, 1, track=2), run(4, 2, 2, 2, track=2),
            run(5, 1, 1, 3, day=D + dt.timedelta(days=1)), run(5, 3, 2, 1, day=D + dt.timedelta(days=1))]
    src = make_source(tmp_path / "src.duckdb", races=races, runs=runs)
    con = source.connect(varlab_db=tmp_path / "vl.duckdb", src_db=src, retries=0)
    yield con
    con.close()
