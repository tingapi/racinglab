"""E8 chosen crosses: the plan follows cross_set, connections leave the dog's own runs out, the as-at harness."""
import duckdb
import pytest

from varlab import asat, canonical, comments, config, geometry, measures, speed_par
from varlab.features import build, cross_set, e8
from varlab.features import lattice as L
from conftest import TROTS, build_gbgb

ALL_CAPS = frozenset({"start", "sectionals", "comments", "conn.trainer", "conn.owner", "conn.sire", "conn.dam"})


def _prepare(con):
    measures.build(con, log=lambda *a: None)
    geometry.build(con, log=lambda *a: None)
    speed_par.build(con, log=lambda *a: None)
    comments.build(con, log=lambda *a: None)
    comments.combine(con, log=lambda *a: None)
    build.build(con, tables=e8.tables(), log=lambda *a: None)


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    return synthetic


def test_plan_follows_cross_set():
    out, order, decays, meas, specs, _ = e8.plan("xs_rnr", ALL_CAPS)
    assert [n.name for n in out] == [n for n in cross_set.NODES if n.startswith("rnr")]
    names = {s[0] for s in specs}
    assert not names & e8._e1_names()                       # nothing E1 already builds
    assert "rnr_dst__run__n__all" in names and all(n.shrink_parent() in order for n in out if n.depth > 1)
    out, _, decays, _, specs, _ = e8.plan("xs_trn", ALL_CAPS)
    assert {n.name for n in out} == {"trn", "trn_trk"} and not any(d.endswith("r") for d in decays)
    assert all(s[0].startswith("oth_") for s in specs)
    assert "oth_trn_trk__speed_par__off__hl120d" in {s[0] for s in specs}
    out, _, _, _, specs, _ = e8.plan("xs_ctx", ALL_CAPS)
    assert len(out) == 15
    _, _, _, _, specs, skipped = e8.plan("xs_own", ALL_CAPS - {"conn.owner"})
    assert specs == [] and skipped


def test_connections_leave_the_dog_out(gbgb):
    # race 5 (day 2): trainer 1's earlier race runs are races 2 (dogs 1, 2, 3) and 4 (dogs 1, 2); the walkover race 3
    # is out of history (screen Q6). Dog 1 sees the other dogs' 3, dog 3 the other dogs' 4
    rows = gbgb.execute("""SELECT runner_id, "oth_trn__run__n__all" FROM feat.xs_trn WHERE race_id = 5
                           ORDER BY runner_id""").fetchall()
    assert [r[1] for r in rows] == [3.0, 4.0]


def test_catalog_matches_tables(gbgb):
    cat = gbgb.execute("SELECT tbl, name FROM feat.catalog WHERE tbl LIKE 'xs_%'").fetchall()
    for tbl in e8.tables():
        cols = {r[0] for r in gbgb.execute(f"DESCRIBE feat.{tbl}").fetchall()} - {"source", "race_id", "runner_id"}
        assert cols == {n for t, n in cat if t == tbl}, tbl


@pytest.mark.parametrize("tbl", list(e8.TABLES))
def test_as_at_on_synthetic_gbgb(gbgb, tbl):
    fn = e8.harness_fn(tbl, frozenset(canonical.supplied(gbgb)))
    assert asat.check(gbgb, fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


def test_own_runs_left_in_is_caught_as_a_change(gbgb, monkeypatch):
    """Sanity check of the test above: with the dog's own runs counted, the values differ."""
    caps = frozenset(canonical.supplied(gbgb))
    ids, f, _ = e8.compute(gbgb, "xs_trn", "canon.event", "meas.feat", [5], caps)
    orig = L.compute_nodes
    monkeypatch.setattr(L, "compute_nodes", lambda *a, **k: orig(*a, **{**k, "exclude_self": False}))
    _, g, _ = e8.compute(gbgb, "xs_trn", "canon.event", "meas.feat", [5], caps)
    assert list(f["oth_trn__run__n__all"]) == [3.0, 4.0] and list(g["oth_trn__run__n__all"]) == [5.0, 5.0]


def test_as_at_on_synthetic_trots(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    for tbl in e8.tables():
        assert asat.check(trots, e8.harness_fn(tbl, caps), "canon.event", [902, 903, 904], runs="meas.feat") == []


@pytest.mark.parametrize("tbl", ["xs_rnr", "xs_dam"])
def test_as_at_on_live(tbl):
    """Integration: one real race on a selection-year day."""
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
        rid = con.execute("""SELECT min(race_id) FROM canon.event WHERE race_date = DATE '2018-06-14'
                             AND race_kind = 'race'""").fetchone()[0]
        caps = frozenset(canonical.supplied(con))
        assert asat.check(con, e8.harness_fn(tbl, caps), "canon.event", [rid], runs="meas.feat") == []
    finally:
        con.close()
