"""Published geometry (DBLab DATA_NOTES G1-G3): the hare side comes from model.track_hare, which covers every track,
including those without a track_geometry row."""
import duckdb

from conftest import build_gbgb, make_source, race, run
from varlab import geometry, source


def test_hare_from_track_hare(tmp_path):
    races = [race(1, track=1), race(2, track=2, no=2)]
    runs = [run(1, 1, 1, 1, track=1), run(1, 2, 2, 2, track=1), run(2, 3, 1, 1, track=2), run(2, 4, 2, 2, track=2)]
    src = make_source(tmp_path / "src.duckdb", races=races, runs=runs)
    c = duckdb.connect(str(src))
    c.execute("""CREATE TABLE model.track_geometry (track_id INTEGER, valid_from DATE, valid_to DATE,
                 circumference_m DOUBLE, run_to_first_bend_m DOUBLE)""")
    c.execute("""CREATE TABLE model.track_distance (track_id INTEGER, distance_m INTEGER, valid_from DATE,
                 valid_to DATE, n_bends INTEGER, run_to_first_bend_m DOUBLE)""")
    c.execute("""CREATE TABLE model.track_hare (track_id INTEGER, valid_from DATE, valid_to DATE, hare_side VARCHAR)""")
    c.execute("INSERT INTO model.track_geometry VALUES (1, DATE '2000-01-01', NULL, 400, 90)")   # track 2: no row
    c.execute("INSERT INTO model.track_hare VALUES (1, DATE '2000-01-01', NULL, 'outside'), "
              "(2, DATE '2000-01-01', NULL, 'inside')")
    c.close()
    con = source.connect(varlab_db=tmp_path / "vl.duckdb", src_db=src, retries=0)
    build_gbgb(con)
    assert geometry.has_published(con)
    got = dict(con.execute(f"SELECT race_id, hare FROM ({geometry._race_periods_sql('canon.event', True)})"
                           ).fetchall())
    lap = dict(con.execute(f"SELECT race_id, lap_pub FROM ({geometry._race_periods_sql('canon.event', True)})"
                           ).fetchall())
    con.close()
    assert got == {1: "outside", 2: "inside"}
    assert lap == {1: 400.0, 2: None}
