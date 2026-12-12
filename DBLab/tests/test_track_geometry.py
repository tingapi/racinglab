"""ref/track_geometry.csv, track_distance.csv and track_hare.csv: typed load and validation (DATA_NOTES G1-G3)."""
import shutil

import duckdb
import pytest

from gbgb import build_core, config

REAL_REF = config.REF_DIR
G_HEAD = ("track_id,valid_from,valid_to,circumference_m,home_straight_m,back_straight_m,bend_radius_m,bend_severity,"
          "banking,surface,run_to_first_bend_m,source_url,retrieved_on,confidence,notes\n")
D_HEAD = ("track_id,distance_m,valid_from,valid_to,n_bends,run_to_first_bend_m,start_to_first_crossing_m,"
          "source_url,retrieved_on,confidence,notes\n")
H_HEAD = "track_id,valid_from,valid_to,hare_side,hare_make,source_url,retrieved_on,confidence,notes\n"


def _con(tmp_path, monkeypatch, geometry, distance, hare=None):
    shutil.copy(REAL_REF / "track.csv", tmp_path / "track.csv")
    (tmp_path / "track_geometry.csv").write_text(G_HEAD + geometry, encoding="utf-8")
    (tmp_path / "track_distance.csv").write_text(D_HEAD + distance, encoding="utf-8")
    (tmp_path / "track_hare.csv").write_text(H_HEAD + (OK_H if hare is None else hare), encoding="utf-8")
    monkeypatch.setattr(config, "REF_DIR", tmp_path)
    con = duckdb.connect()
    con.execute("CREATE SCHEMA ref")
    con.execute("CREATE TABLE ref.track AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                [str(tmp_path / "track.csv")])
    return con


OK_G = "19,2014-01-06,,350,,,,,,,67,https://example.org/romford,2026-12-12,medium,\n"
OK_D = "19,400,2014-01-06,,4,,50,https://example.org/romford,2026-12-12,medium,\n"
OK_H = "19,2014-01-06,,outside,swaffham,https://example.org/romford,2026-12-12,medium,\n"


def test_real_files_load():
    con = duckdb.connect()
    con.execute("CREATE SCHEMA ref")
    con.execute("CREATE TABLE ref.track AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                [str(REAL_REF / "track.csv")])
    build_core.load_track_geometry(con)
    assert con.execute("SELECT count(*) FROM ref.track_geometry").fetchone()[0] > 0
    types = dict(con.execute("SELECT column_name, data_type FROM information_schema.columns "
                             "WHERE table_name = 'track_geometry'").fetchall())
    assert types["valid_from"] == "DATE" and types["circumference_m"] == "DOUBLE"
    assert "hare" not in types
    sides = dict(con.execute("SELECT hare_side, count(*) FROM ref.track_hare GROUP BY 1").fetchall())
    assert sum(sides.values()) == 29 and set(sides) <= {"outside", "inside"}


def test_valid_rows_load(tmp_path, monkeypatch):
    con = _con(tmp_path, monkeypatch, OK_G, OK_D)
    build_core.load_track_geometry(con)
    assert con.execute("SELECT circumference_m FROM ref.track_geometry").fetchone() == (350.0,)
    assert con.execute("SELECT hare_side, hare_make FROM ref.track_hare").fetchone() == ("outside", "swaffham")


@pytest.mark.parametrize("geometry, msg", [
    (OK_G.replace("19,", "99,", 1), "unknown track_id"),
    (OK_G.replace(",350,", ",3500,"), "circumference_m"),
    (OK_G.replace("medium", "sure"), "confidence"),
    (OK_G.replace("2014-01-06,,", "2014-01-06,2013-01-01,"), "valid_to before valid_from"),
    (OK_G + OK_G.replace("2014-01-06,,", "2020-01-01,,"), "overlapping"),
])
def test_bad_geometry_fails(tmp_path, monkeypatch, geometry, msg):
    con = _con(tmp_path, monkeypatch, geometry, OK_D)
    with pytest.raises(ValueError, match=msg):
        build_core.load_track_geometry(con)


def test_bad_distance_fails(tmp_path, monkeypatch):
    con = _con(tmp_path, monkeypatch, OK_G, OK_D.replace(",50,", ",450,"))  # longer than the race
    with pytest.raises(ValueError, match="start_to_first_crossing_m"):
        build_core.load_track_geometry(con)


def test_periods_that_meet_do_not_overlap(tmp_path, monkeypatch):
    g = (OK_G.replace("2014-01-06,,", "2014-01-06,2019-12-31,")
         + OK_G.replace("2014-01-06,,", "2020-01-01,,"))
    build_core.load_track_geometry(_con(tmp_path, monkeypatch, g, OK_D))


@pytest.mark.parametrize("hare, msg", [
    (OK_H.replace("outside", "left"), "hare_side"),
    (OK_H.replace(",outside,", ",,"), "hare_side"),
    (OK_H.replace("swaffham", "trackless"), "hare_make"),
    (OK_H.replace("https://example.org/romford", ""), "source_url"),
    (OK_H + OK_H.replace("2014-01-06,,", "2020-01-01,,"), "overlapping"),
])
def test_bad_hare_fails(tmp_path, monkeypatch, hare, msg):
    con = _con(tmp_path, monkeypatch, OK_G, OK_D, hare)
    with pytest.raises(ValueError, match=msg):
        build_core.load_track_geometry(con)


def test_hare_make_may_be_unknown(tmp_path, monkeypatch):
    con = _con(tmp_path, monkeypatch, OK_G, OK_D, OK_H.replace("swaffham", ""))
    build_core.load_track_geometry(con)
    assert con.execute("SELECT hare_make FROM ref.track_hare").fetchone() == (None,)
