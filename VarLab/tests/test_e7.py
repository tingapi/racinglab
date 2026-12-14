"""E7 within-race transforms: hand values, the field rule, both synthetic sources and the as-at harness (every
input recomputed from the truncated inputs)."""
import duckdb
import numpy as np
import pytest

from varlab import asat, canonical, comments, config, speed_par, geometry, measures
from varlab.features import build, e7
from conftest import TROTS, build_gbgb


def _prepare(con):
    measures.build(con, log=lambda *a: None)
    geometry.build(con, log=lambda *a: None)
    speed_par.build(con, log=lambda *a: None)
    comments.build(con, log=lambda *a: None)
    comments.combine(con, log=lambda *a: None)
    build.build(con, log=lambda *a: None)


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    return synthetic


def test_transform_by_hand():
    rid = np.array([1, 1, 1, 2, 3, 3, 3])
    X = np.array([[1.0], [2.0], [np.nan], [5.0], [3.0], [3.0], [1.0]])
    rank, dm, z = (a[:, 0] for a in e7.transform(rid, X))
    np.testing.assert_allclose(rank, [0.0, 1.0, np.nan, 0.5, 0.75, 0.75, 0.0])
    np.testing.assert_allclose(dm, [-0.5, 0.5, np.nan, 0.0, 2 / 3, 2 / 3, -4 / 3])
    sd = np.sqrt(0.5)                                    # race 1: values 1, 2 (sample sd)
    np.testing.assert_allclose(z[:3], [-0.5 / sd, 0.5 / sd, np.nan])
    assert np.isnan(z[3])                                # one known value
    np.testing.assert_allclose(z[4:], np.array([2 / 3, 2 / 3, -4 / 3]) / np.std([3, 3, 1], ddof=1))


def test_build_and_catalog(gbgb):
    caps = frozenset(canonical.supplied(gbgb))
    n = gbgb.execute("SELECT count(*) FROM feat.catalog WHERE tbl = 'trf'").fetchone()[0]
    assert n == 3 * len(e7.available(caps)) == len(e7.names(caps)) and n > 0
    rows = gbgb.execute("SELECT count(*) FROM feat.trf").fetchone()[0]
    assert rows == gbgb.execute("SELECT count(*) FROM canon.event WHERE race_kind = 'race'").fetchone()[0]


def test_as_at_on_synthetic_gbgb(gbgb):
    fn = e7.harness_fn("trf", frozenset(canonical.supplied(gbgb)))
    assert asat.check(gbgb, fn, "canon.event", [2, 3, 4, 5], lead_s=60, runs="meas.feat") == []


def test_field_from_results_is_caught(gbgb, monkeypatch):
    monkeypatch.setattr(e7, "FIELD_WHERE", "race_kind = 'race' AND entry_status = 'ran'")
    fn = e7.harness_fn("trf", frozenset(canonical.supplied(gbgb)))
    assert asat.check(gbgb, fn, "canon.event", [2, 5], lead_s=60, runs="meas.feat") != []


def test_as_at_on_synthetic_trots(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    assert 0 < len(e7.available(caps)) < len(e7.core_set.CORE)     # pedigree / market inputs skipped
    assert asat.check(trots, e7.harness_fn("trf", caps), "canon.event", [902, 903, 904], runs="meas.feat") == []


def test_as_at_on_live():
    """Integration: one real race at lead 60, every core input recomputed (slow: weekly solves included)."""
    if not (config.VARLAB_DB.exists() and config.SRC_DB.exists()):
        pytest.skip("not built")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    except duckdb.Error as e:
        con.close()
        pytest.skip(str(e))
    try:
        if con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'feat' AND table_name = 'trf'"
                       ).fetchone()[0] == 0:
            pytest.skip("feat.trf not built")
        rid = con.execute("""SELECT race_id FROM canon.event WHERE race_date = DATE '2018-06-14' AND race_kind = 'race'
                             ORDER BY event_seq DESC LIMIT 1""").fetchone()[0]
        fn = e7.harness_fn("trf", frozenset(canonical.supplied(con)))
        assert asat.check(con, fn, "canon.event", [rid], lead_s=60, runs="meas.feat") == []
        # and the stored table agrees with the recomputed transforms
        ids, f, _ = e7.compute(con, "trf", "canon.event", "meas.feat", [rid], frozenset(canonical.supplied(con)))
        n = sorted(f)[0]
        stored = dict(con.execute(f'SELECT runner_id, "{n}" FROM feat.trf WHERE race_id = ?', [rid]).fetchall())
        for r, v in zip(ids["runner_id"], f[n]):
            assert (stored[int(r)] is None and np.isnan(v)) or stored[int(r)] == pytest.approx(v, rel=1e-5)
    finally:
        con.close()
