"""Scoped exchange relinking (incremental builds) must give the same tables as a full relink."""
import datetime as dt

import duckdb
import pytest

from gbgb import build_core, config, load_livedata

D1, D2 = dt.date(2026, 12, 1), dt.date(2026, 12, 2)
TABLES = ("bf_race_link", "bf_market", "bf_price", "bf_exacta", "bf_race_cov")


def _db(tmp_path, monkeypatch):
    (tmp_path / "ld_track_map.csv").write_text(
        "ld_track_name,track_id,track_name,n_races,share,notes\nROMFORD,1,Romford,10,1.0,\n", encoding="utf-8")
    monkeypatch.setattr(config, "REF_DIR", tmp_path)
    con = duckdb.connect()
    con.execute("CREATE SCHEMA core; CREATE SCHEMA ref;")
    con.execute(load_livedata.SCHEMA)
    con.execute("""CREATE TABLE core.race (race_id BIGINT, race_date DATE, track_id INTEGER, off_time TIME,
                   race_kind VARCHAR)""")
    con.execute("""CREATE TABLE core.run (race_id BIGINT, dog_id BIGINT, trap INTEGER, status VARCHAR,
                   dog_name_key VARCHAR)""")
    races = [(101, D1, "19:00"), (102, D1, "19:20"), (201, D2, "19:00"), (202, D2, "19:20")]
    for rid, d, t in races:
        con.execute("INSERT INTO core.race VALUES (?, ?, 1, ?::TIME, 'race')", [rid, d, t])
        for trap in (1, 2):
            con.execute("INSERT INTO core.run VALUES (?, ?, ?, 'ran', ?)", [rid, rid * 10 + trap, trap, f"DOG{rid}{trap}"])
    for rid, d, t in races:
        _ld_race(con, f"{d}.zip", f"r{rid}", d, t, rid)
    return con


def _ld_race(con, rel, race_dir, d, hhmm, rid, traps=(1, 2)):
    sched = dt.datetime.combine(d, dt.time.fromisoformat(hhmm))
    con.execute("INSERT INTO raw.ld_race (rel_path, race_dir, file_day, track_name, sched_local, n_loops) "
                "VALUES (?, ?, ?, 'ROMFORD', ?, 5)", [rel, race_dir, d, sched])
    for point, offset in (("off", 0), ("m060", -60)):
        for ex, mk in (("BF", "WIN"), ("BF", "PLACE")):
            con.execute("INSERT INTO raw.ld_market (rel_path, race_dir, point, offset_s, loop_secs, exchange, market, "
                        "valid) VALUES (?, ?, ?, ?, 0, ?, ?, true)", [rel, race_dir, point, offset, ex, mk])
            for trap in traps:
                con.execute("INSERT INTO raw.ld_price (rel_path, race_dir, point, exchange, market, trap, back0, lay0) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [rel, race_dir, point, ex, mk, trap, 2.0 + trap, 2.1 + trap])
        con.execute("INSERT INTO raw.ld_market (rel_path, race_dir, point, offset_s, loop_secs, exchange, market, valid) "
                    "VALUES (?, ?, ?, ?, 0, 'BF', 'EXACTA', true)", [rel, race_dir, point, offset])
        con.execute("INSERT INTO raw.ld_exacta (rel_path, race_dir, point, exchange, r1, r2, back0) "
                    "VALUES (?, ?, ?, 'BF', 1, 2, 9.0)", [rel, race_dir, point])
    for trap in traps:
        con.execute("INSERT INTO raw.ld_runner VALUES (?, ?, ?, NULL, ?)", [rel, race_dir, trap, f"Dog{rid}{trap}"])


def _snapshot(con):
    out = {}
    for t in TABLES:
        out[t] = sorted(map(repr, con.execute(f"SELECT * FROM core.{t}").fetchall()))
    return out


def _change_data(con):
    # D2: race 202's LiveData copy moves to 19:21 and a second copy of race 201 appears (it loses
    # the claim); D1: race 102's LiveData day is gone (only its link should disappear)
    con.execute("UPDATE raw.ld_race SET sched_local = sched_local + INTERVAL 1 MINUTE WHERE race_dir = 'r202'")
    _ld_race(con, f"{D2}-b.zip", "r201b", D2, "19:01", 201)
    for t in ("raw.ld_race", "raw.ld_runner", "raw.ld_market", "raw.ld_price", "raw.ld_exacta"):
        con.execute(f"DELETE FROM {t} WHERE race_dir = 'r102'")


def test_scoped_relink_equals_full(tmp_path, monkeypatch):
    con = _db(tmp_path, monkeypatch)
    build_core._attach_exchange(con, log=lambda *_: None)
    assert con.execute("SELECT count(*) FROM core.bf_race_link WHERE link_ok").fetchone()[0] == 4
    _change_data(con)
    build_core._attach_exchange(con, log=lambda *_: None, dates=[D2])
    scoped = _snapshot(con)
    build_core._attach_exchange(con, log=lambda *_: None)
    assert scoped == _snapshot(con)
    reasons = dict(con.execute("SELECT race_dir, unlinked_reason FROM core.bf_race_link").fetchall())
    assert "r102" not in reasons and reasons["r201b"] == "gbgb_race_claimed_by_nearer"


def test_scoped_untouched_dates_kept(tmp_path, monkeypatch):
    con = _db(tmp_path, monkeypatch)
    build_core._attach_exchange(con, log=lambda *_: None)
    before = con.execute("SELECT count(*) FROM core.bf_price WHERE race_id IN (101, 102)").fetchone()[0]
    build_core._attach_exchange(con, log=lambda *_: None, dates=[D2])
    assert con.execute("SELECT count(*) FROM core.bf_price WHERE race_id IN (101, 102)").fetchone()[0] == before > 0


@pytest.mark.parametrize("change", ["map", "missing"])
def test_scoped_falls_back_to_full(tmp_path, monkeypatch, change):
    con = _db(tmp_path, monkeypatch)
    build_core._attach_exchange(con, log=lambda *_: None)
    if change == "map":  # track map now maps nothing: every link must go, on all dates
        (tmp_path / "ld_track_map.csv").write_text(
            "ld_track_name,track_id,track_name,n_races,share,notes\nOTHER,9,Other,1,1.0,\n", encoding="utf-8")
    else:
        con.execute("DROP TABLE core.bf_exacta")
    msgs = []
    build_core._attach_exchange(con, log=msgs.append, dates=[D2])
    assert any("full relink" in m for m in msgs)
    n_ok = con.execute("SELECT count(*) FROM core.bf_race_link WHERE link_ok").fetchone()[0]
    assert n_ok == (0 if change == "map" else 4)


def test_scoped_without_livedata_tables(tmp_path, monkeypatch):
    con = _db(tmp_path, monkeypatch)
    build_core._attach_exchange(con, log=lambda *_: None)
    for t in ("ld_race", "ld_runner", "ld_market", "ld_price", "ld_exacta", "ld_file"):
        con.execute(f"DROP TABLE raw.{t}")
    build_core._attach_exchange(con, log=lambda *_: None, dates=[D2])  # must not fail
    assert con.execute("SELECT count(*) FROM core.bf_race_link").fetchone()[0] == 0
