import duckdb
import pytest

from varlab import base, config


def _events(con):
    base.build(con, log=lambda *a: None)
    return con.execute("""SELECT race_id, event_seq, event_ts_estimated, src_build_id
                          FROM base.event GROUP BY ALL ORDER BY event_seq""").fetchall()


def test_one_row_per_runner(synthetic):
    base.build(synthetic, log=lambda *a: None)
    assert synthetic.execute("SELECT count(*) FROM base.event").fetchone()[0] == 10


def test_ordering_trial_first_untimed_last(synthetic):
    ev = _events(synthetic)
    # trial (00:00) < 19:00 < 19:15 < untimed race (23:00 + race_no) < next day
    assert [r[0] for r in ev] == [1, 2, 3, 4, 5]
    assert [r[1] for r in ev] == [1, 2, 3, 4, 5]
    assert [r[2] for r in ev] == [False, False, False, True, False]
    assert {r[3] for r in ev} == {7}  # source build id carried on every row


def test_runners_of_a_race_share_event_seq(synthetic):
    base.build(synthetic, log=lambda *a: None)
    assert synthetic.execute(
        "SELECT max(n) FROM (SELECT race_id, count(DISTINCT event_seq) n FROM base.event GROUP BY 1)").fetchone()[0] == 1


def test_truncated_keeps_full_event_seq(synthetic):
    base.build(synthetic, log=lambda *a: None)
    cut = synthetic.execute("SELECT min(event_ts) FROM base.event WHERE race_id = 4").fetchone()[0]
    base.build(synthetic, table="base.event_before", before_ts=cut, log=lambda *a: None)
    rows = synthetic.execute("SELECT DISTINCT race_id, event_seq FROM base.event_before ORDER BY 1").fetchall()
    assert rows == [(1, 1), (2, 2), (3, 3)]


def test_live_base_matches_model_run():
    """Integration: outputs/varlab.duckdb base.event has one row per model.run row (run build-base first)."""
    if not (config.VARLAB_DB.exists() and config.SRC_DB.exists()):
        pytest.skip("build-base not run yet")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    except duckdb.Error as e:
        con.close()  # a leaked read-only handle makes later read-write connects in this process fail
        pytest.skip(str(e))
    try:
        built_from = con.execute("SELECT max(src_build_id) FROM base.event").fetchone()[0]
        now = con.execute("SELECT build_id FROM src.model.contract").fetchone()[0]
        if built_from != now:
            pytest.skip(f"base.event built from source build {built_from}, source is now {now}: rebuild")
        diff = con.execute("""SELECT count(*) FROM (
            (SELECT race_id, dog_id FROM base.event EXCEPT ALL SELECT race_id, dog_id FROM src.model.run)
            UNION ALL
            (SELECT race_id, dog_id FROM src.model.run EXCEPT ALL SELECT race_id, dog_id FROM base.event))""").fetchone()[0]
        assert diff == 0
    finally:
        con.close()
