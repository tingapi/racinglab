"""The as-at harness must pass an as-at variable and catch a leaky one."""
import duckdb
import pytest

from varlab import asat, base, config


def prior_runs(con, hist, race_ids):
    """As-at: number of earlier runs (and wins) for each runner of the target races."""
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"""
        SELECT t.race_id, t.dog_id, count(h.race_id), count(h.race_id) FILTER (WHERE h.position = 1)
        FROM {hist} t LEFT JOIN {hist} h ON h.dog_id = t.dog_id AND h.event_seq < t.event_seq
        WHERE t.race_id IN ({ids}) GROUP BY ALL""").fetchall()


def leaky_all_runs(con, hist, race_ids):
    """Leaky: counts every run of the dog, including the target race and later races."""
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"""
        SELECT t.race_id, t.dog_id, count(h.race_id)
        FROM {hist} t LEFT JOIN {hist} h ON h.dog_id = t.dog_id
        WHERE t.race_id IN ({ids}) GROUP BY ALL""").fetchall()


def leaky_own_result(con, hist, race_ids):
    """Leaky: uses the target race's own finishing position."""
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"SELECT race_id, dog_id, position FROM {hist} WHERE race_id IN ({ids})").fetchall()


def test_harness_on_synthetic(synthetic):
    base.build(synthetic, log=lambda *a: None)
    targets = [2, 3, 4, 5]
    assert asat.check(synthetic, prior_runs, "base.event", targets) == []
    assert asat.check(synthetic, leaky_all_runs, "base.event", targets) != []
    assert asat.check(synthetic, leaky_own_result, "base.event", targets) != []
    # values are right too: dog 1 at race 4 had a trial win and a 2nd before it
    assert (4, 1, 2, 1) in prior_runs(synthetic, "base.event", [4])


def test_truncated_history_blanks_target_results(synthetic):
    base.build(synthetic, log=lambda *a: None)
    h = asat.truncated_history(synthetic, "base.event", 3)
    rows = synthetic.execute(f"SELECT race_id, position, sp_decimal, run_time FROM {h} ORDER BY event_seq").fetchall()
    assert {r[0] for r in rows} == {1, 2, 3}
    assert [r[1:] for r in rows if r[0] == 3] == [(None, None, None)]


@pytest.mark.parametrize("day", ["2016-03-12", "2025-06-14"])
def test_harness_on_live_base(day):
    """Integration: two real days (one race each) from outputs/varlab.duckdb (run build-base first)."""
    if not config.VARLAB_DB.exists():
        pytest.skip("build-base not run yet")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        rid = con.execute(f"""SELECT race_id FROM base.event WHERE race_date = DATE '{day}' AND race_kind = 'race'
                              AND race_status = 'resulted' AND position IS NOT NULL
                              ORDER BY event_seq DESC, race_id LIMIT 1""").fetchone()[0]
        assert asat.check(con, prior_runs, "base.event", [rid]) == []
        assert asat.check(con, leaky_own_result, "base.event", [rid]) != []
    finally:
        con.close()
