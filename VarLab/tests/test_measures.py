"""Run-measures layer: hand-worked values, within-race property, a second source, and the harness with runs."""
import datetime as dt

import duckdb
import pytest

from varlab import asat, canonical, config, measures
from conftest import D, TROTS, build_gbgb

COLS = ("source VARCHAR, race_id BIGINT, runner_id BIGINT, race_date DATE, event_seq BIGINT, race_kind VARCHAR, "
        "venue_id BIGINT, distance_m DOUBLE, grade_raw VARCHAR, start_pos INTEGER, race_status VARCHAR, "
        "entry_status VARCHAR, finish_pos INTEGER, finish_time_s DOUBLE, early_time_s DOUBLE")


def _events(rows):
    con = duckdb.connect()
    con.execute(f"CREATE TABLE ev ({COLS})")
    con.executemany("INSERT INTO ev VALUES ('s', ?, ?, ?, ?, 'race', 1, 480.0, 'A1', ?, ?, ?, ?, ?, ?)", rows)
    return con


# race, runner, day, seq, trap, race_status, entry_status, pos, time, early
HAND = [
    # race 1: five finishers and a dnf; median finish 28.2, median early 4.5
    (1, 11, D, 1, 1, "resulted", "ran", 1, 28.0, 4.4),
    (1, 12, D, 1, 2, "resulted", "ran", 2, 28.1, 4.6),
    (1, 13, D, 1, 3, "resulted", "ran", 3, 28.2, 4.5),
    (1, 14, D, 1, 4, "resulted", "ran", 4, 28.3, 4.3),
    (1, 15, D, 1, 5, "resulted", "ran", 5, 30.0, 40.0),   # slow (capped high); early >= finish -> missing
    (1, 16, D, 1, 6, "resulted", "dnf", None, None, 4.8),
    # race 2: dead heat for first, a non-runner
    (2, 11, D, 2, 1, "resulted", "ran", 1, 28.5, None),
    (2, 12, D, 2, 2, "resulted", "ran", 1, 28.5, None),
    (2, 13, D, 2, 3, "resulted", "ran", 3, 28.9, None),
    (2, 14, D, 2, 4, "resulted", "ran", 4, 29.0, None),
    (2, 17, D, 2, 5, "resulted", "non_runner", None, None, None),
    # race 3: a walkover; race 4: void
    (3, 11, D, 3, 1, "resulted", "ran", 1, 29.0, None),
    (4, 12, D, 4, 1, "void", "void", None, None, None),
    # race 5: published positions skip 2 (three finishers placed 1, 3, 4)
    (5, 11, D, 5, 1, "resulted", "ran", 1, 28.0, None),
    (5, 12, D, 5, 2, "resulted", "ran", 3, 28.1, None),
    (5, 13, D, 5, 3, "resulted", "ran", 4, 28.2, None),
]


@pytest.fixture
def hand():
    con = _events(HAND)
    measures.build(con, events="ev", table="meas.run", log=lambda *a: None)
    yield {(r[0], r[1]): r[2:] for r in con.execute(
        """SELECT race_id, runner_id, nfp, cap_time_s, time_capped, speed_mps, behind_s, cap_early_s, early_rank,
                  pos_gain, late_s FROM meas.run""").fetchall()}
    con.close()


def test_rows_are_runs_that_took_part_in_resulted_races(hand):
    assert sorted(hand) == [(1, r) for r in range(11, 17)] + [(2, r) for r in (11, 12, 13, 14)] + [(3, 11)] \
        + [(5, r) for r in (11, 12, 13)]


def test_nfp(hand):
    assert hand[1, 11][0] == pytest.approx(0.5) and hand[1, 15][0] == pytest.approx(0.5 - 4 / 5)
    assert hand[1, 16][0] == -0.5                                        # dnf
    assert hand[2, 11][0] == hand[2, 12][0] == pytest.approx(0.5 - 0.5 / 3)  # dead heat: place 1.5 of 4
    assert hand[2, 13][0] == pytest.approx(0.5 - 2 / 3)
    assert hand[3, 11][0] is None                                        # one runner


def test_place_shares_dead_heats():
    con = _events(HAND)
    measures.build(con, events="ev", table="meas.run", log=lambda *a: None)
    rows = dict(((r[0], r[1]), r[2]) for r in con.execute("SELECT race_id, runner_id, place FROM meas.run").fetchall())
    assert rows[2, 11] == rows[2, 12] == 1.5 and rows[2, 13] == 3 and rows[1, 16] is None
    assert [rows[5, r] for r in (11, 12, 13)] == [1, 2, 3]      # skipped published position


def test_capped_time_speed_behind(hand):
    med = 28.2
    assert hand[1, 15][1:3] == (pytest.approx(1.015 * med), "high")
    assert hand[1, 16][1:3] == (pytest.approx(1.015 * med), "missing")  # dnf, no time
    assert hand[1, 11][1:3] == (28.0, None)
    assert hand[1, 11][3] == pytest.approx(480 / 28.0)
    assert hand[1, 11][4] == 0 and hand[1, 13][4] == pytest.approx(0.2)


def test_early_late_and_places_gained(hand):
    med_e = 4.45                                  # median of the finishers' valid early times 4.3, 4.4, 4.5, 4.6
    assert hand[1, 15][5] == pytest.approx(1.025 * med_e)    # invalid early (>= finish) -> treated as missing
    assert hand[1, 14][5] == pytest.approx(4.3)               # within [0.9, 1.025] x median
    assert hand[1, 16][5] == pytest.approx(1.025 * med_e)    # dnf early 4.8 is capped
    # early order: 14 (4.3), 11 (4.4), 13 (4.5), 12 (4.6), 16 (4.8); 15 has none
    assert [hand[1, r][6] for r in (14, 11, 13, 12, 16, 15)] == [1, 2, 3, 4, 5, None]
    assert hand[1, 14][7] == 1 - 4 and hand[1, 11][7] == 2 - 1 and hand[1, 16][7] is None
    assert hand[1, 11][8] == pytest.approx(28.0 - 4.4)
    assert hand[2, 11][5] is None and hand[2, 11][8] is None  # race without early times


def test_measures_depend_only_on_their_own_race(synthetic):
    """The property the harness relies on: measures of a race built from a subset equal those from everything."""
    build_gbgb(synthetic)
    measures.build(synthetic, log=lambda *a: None)
    synthetic.execute("CREATE TEMP TABLE sub AS SELECT * FROM canon.event WHERE race_id IN (2, 5)")
    measures.build(synthetic, events="sub", table="meas.sub", log=lambda *a: None)
    diff = synthetic.execute("""SELECT count(*) FROM (
        (SELECT * EXCLUDE (event_seq) FROM meas.run WHERE race_id IN (2, 5) EXCEPT ALL SELECT * EXCLUDE (event_seq) FROM meas.sub)
        UNION ALL (SELECT * EXCLUDE (event_seq) FROM meas.sub EXCEPT ALL
                   SELECT * EXCLUDE (event_seq) FROM meas.run WHERE race_id IN (2, 5)))""").fetchone()[0]
    assert diff == 0


def test_builds_on_the_second_source(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    measures.build(trots, log=lambda *a: None)
    rows = dict(((r[0], r[1]), r[2:]) for r in trots.execute(
        "SELECT race_id, runner_id, nfp, entry_status, cap_early_s FROM meas.run").fetchall())
    assert rows[903, 13] == (-0.5, "dnf", None)    # no sectionals in trots: early measures NULL
    assert rows[904, 11][0] == 0.5


def past_nfp(con, inp, race_ids):
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(m.race_id), avg(m.nfp)
        FROM {inp.events} t LEFT JOIN {inp.runs} m ON m.runner_id = t.runner_id AND m.race_date < t.race_date
        WHERE t.race_id IN ({ids}) GROUP BY ALL""").fetchall()


def leaky_nfp(con, inp, race_ids):
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, avg(m.nfp)
        FROM {inp.events} t LEFT JOIN {inp.runs} m ON m.runner_id = t.runner_id AND m.event_seq <= t.event_seq
        WHERE t.race_id IN ({ids}) GROUP BY ALL""").fetchall()


def test_harness_with_runs(synthetic):
    build_gbgb(synthetic)
    measures.build(synthetic, log=lambda *a: None)
    assert asat.check(synthetic, past_nfp, "canon.event", [2, 3, 4, 5], runs="meas.run") == []
    assert asat.check(synthetic, leaky_nfp, "canon.event", [2, 3, 4, 5], runs="meas.run") != []


def test_live_measures_match_canon():
    """Integration: meas.run has one row per took-part entry of a resulted race in canon.event (build-measures)."""
    if not config.VARLAB_DB.exists():
        pytest.skip("not built")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        if con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'meas' AND table_name = 'run'"
                       ).fetchone()[0] == 0:
            pytest.skip("meas.run not built yet (build-measures)")
        n = con.execute("""SELECT (SELECT count(*) FROM meas.run),
                                  (SELECT count(*) FROM canon.event WHERE race_status = 'resulted'
                                       AND entry_status IN ('ran', 'dnf', 'disqualified'))""").fetchone()
        assert n[0] == n[1]
        bad = con.execute("""SELECT count(*) FILTER (WHERE nfp < -0.5 OR nfp > 0.5),
                                    count(*) FILTER (WHERE time_rel < 0.9 - 1e-9 OR time_rel > 1.015 + 1e-9),
                                    count(*) FILTER (WHERE early_rel < 0.9 - 1e-9 OR early_rel > 1.025 + 1e-9)
                             FROM meas.run""").fetchone()
        assert bad == (0, 0, 0)
    finally:
        con.close()
