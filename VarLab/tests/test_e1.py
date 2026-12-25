"""E1 aggregate engine: kernels, hand-worked values, the as-at harness on both synthetic sources, the catalog."""
import duckdb
import numpy as np
import pytest

from varlab import asat, canonical, comments, config, speed_par, geometry, measures
from varlab.engine import kernels as K
from varlab.features import build, e1
from conftest import TROTS, build_gbgb

INF = np.inf


def _decayed(h_key, h_day, h_val, t_key, t_day, hl_days=(INF,), hl_runs=(0.0,), prior=0.0, k=0.0):
    h_key, h_day, t_key, t_day = (np.asarray(x, np.int64) for x in (h_key, h_day, t_key, t_day))
    hv = np.asarray(h_val, np.float64).reshape(len(h_day), -1)
    nt, nd, m = len(t_day), len(hl_days), hv.shape[1]
    ev = K.stream(h_key, h_day, np.arange(len(h_day)), t_key, t_day)
    out = [np.empty((nt, nd, m), np.float32) for _ in range(3)]
    K.decayed(*ev, hv, np.asarray(hl_days, float), np.asarray(hl_runs, float),
              np.full((nt, nd, m), prior, np.float32), k, *out)
    return out


def test_day_rule_same_day_history_is_not_seen():
    mean, w, _ = _decayed([1, 1, 1], [10, 11, 12], [1.0, 2.0, 4.0], [1, 1], [11, 13])
    assert w[0, 0, 0] == 1 and mean[0, 0, 0] == 1.0      # day 11 sees day 10 only
    assert w[1, 0, 0] == 3 and mean[1, 0, 0] == pytest.approx(7 / 3)


def test_half_life_days_runs_and_shrinkage():
    mean, w, sd = _decayed([1, 1], [0, 30], [1.0, 0.0], [1], [60], hl_days=(30.0, INF, INF), hl_runs=(0, 0, 1.0))
    assert w[0, 0, 0] == pytest.approx(0.25 + 0.5)                 # 60 and 30 days old, half-life 30
    assert mean[0, 0, 0] == pytest.approx(0.25 / 0.75)
    assert w[0, 2, 0] == pytest.approx(0.5 + 1) and mean[0, 2, 0] == pytest.approx(0.5 / 1.5)  # half-life 1 run
    assert sd[0, 1, 0] == pytest.approx(0.5)
    m2, _, _ = _decayed([1, 1], [0, 30], [1.0, 0.0], [1, 2], [60, 60], prior=0.2, k=3.0)
    assert m2[0, 0, 0] == pytest.approx((1 + 0.6) / 5) and m2[1, 0, 0] == pytest.approx(0.2)  # unknown key -> prior


def test_targets_do_not_change_each_other():
    """Bit-identical values with and without other targets (the harness compares exact floats)."""
    rng = np.random.default_rng(1)
    hk, hd, hv = rng.integers(0, 5, 400), np.sort(rng.integers(0, 900, 400)), rng.random(400)
    tk, td = rng.integers(0, 5, 200), rng.integers(0, 1000, 200)
    full = _decayed(hk, hd, hv, tk, td, hl_days=(30.0, INF), hl_runs=(0, 4.0), prior=0.1, k=3)
    for i in (0, 17, 199):
        one = _decayed(hk, hd, hv, tk[i:i + 1], td[i:i + 1], hl_days=(30.0, INF), hl_runs=(0, 4.0), prior=0.1, k=3)
        for a, b in zip(full, one):
            np.testing.assert_array_equal(a[i], b[0])


def test_last_k_and_count_since():
    hk, hd = np.array([1, 1, 1, 1]), np.array([1, 2, 3, 5])
    ev = K.stream(hk, hd, np.arange(4), np.array([1, 1, 2]), np.array([3, 9, 9]))
    out = np.empty((3, 2), np.int64)
    K.last_k(ev[0], ev[2], ev[3], 2, out)
    assert out.tolist() == [[1, 0], [3, 2], [-1, -1]]
    cnt = np.empty(3, np.int64)
    K.count_since(ev[0], ev[2], ev[3], np.array([1, 0, 1, 0], bool), np.array([0, 1, 0, 1], bool), cnt)
    assert cnt.tolist() == [1, 1, 0]   # day 3: trial at day 2 since the race at day 1; day 9: trial at 5


def _prepare(con):
    measures.build(con, log=lambda *a: None)
    geometry.build(con, log=lambda *a: None)
    speed_par.build(con, log=lambda *a: None)
    comments.build(con, log=lambda *a: None)
    comments.combine(con, log=lambda *a: None)


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    return synthetic


def test_hand_values_on_synthetic(gbgb):
    build.build(gbgb, log=lambda *a: None)
    h = {r[:2]: r[2:] for r in gbgb.execute("""SELECT race_id, runner_id, rnr__nfp__mean__all, rnr__run__n__all,
            rnr__win__mean__hl30d FROM feat.hist_rnr""").fetchall()}
    # dog 1 at race 5 (day D+1): races 2 (2nd of 3, nfp 0) and 4 (won, of 2, nfp 0.5) on day D
    assert h[5, 1][0] == pytest.approx((0 + 0.5) / (2 + 3)) and h[5, 1][1] == 2
    w = 2 * 2 ** (-1 / 30)
    assert h[5, 1][2] == pytest.approx((w / 2 + 3 * 0.171) / (w + 3), rel=1e-6)
    assert h[4, 1][0] == 0.0 and h[4, 1][1] == 0                    # race 4 is on day D: nothing earlier
    s = {r[:2]: r[2:] for r in gbgb.execute("""SELECT race_id, runner_id, lst1__nfp, ds__race, ds__trial,
            trl__since_race, chg__debut, chg__first_trk FROM feat.seq_rnr""").fetchall()}
    assert s[5, 1] == (0.5, 1.0, 1.0, 0.0, 0.0, 0.0)               # last race = race 4 (later that day)
    assert s[2, 1][:2] == (None, None) and s[2, 1][4] == 1.0         # day D: a debut, trial not yet known


TARGETS = [2, 3, 4, 5]


@pytest.mark.parametrize("tbl", e1.tables())
def test_as_at_on_synthetic_gbgb(gbgb, tbl):
    caps = frozenset(canonical.supplied(gbgb))
    fn = e1.harness_fn(tbl, caps)
    assert asat.check(gbgb, fn, "canon.event", TARGETS, runs="meas.feat") == []
    if tbl != "ctx_geo":  # the synthetic source has no geometry: its geo features are NULL
        assert any(any(v is not None for v in r[2:])
                   for r in fn(gbgb, asat.full_inputs(gbgb, "canon.event", "meas.feat"), [5]))  # race 5 has values


@pytest.mark.parametrize("tbl", e1.tables())
def test_as_at_on_synthetic_trots(trots, tbl):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    fn = e1.harness_fn(tbl, frozenset(canonical.supplied(trots)))
    assert asat.check(trots, fn, "canon.event", [902, 903, 904], runs="meas.feat") == []


def test_leaky_stream_is_caught(gbgb, monkeypatch):
    """If targets came after the same day's history (the old 'went off before' rule), the harness must fail."""
    orig = K.stream

    def leaky(h_key, h_day, h_seq, t_key, t_day):
        k, d, kind, idx = orig(h_key, h_day, h_seq, t_key, t_day)
        o = np.lexsort((1 - kind, d, k))   # history before targets on the same day
        return k[o], d[o], kind[o], idx[o]
    monkeypatch.setattr(K, "stream", leaky)
    fn = e1.harness_fn("hist_rnr", frozenset(canonical.supplied(gbgb)))
    assert asat.check(gbgb, fn, "canon.event", [3, 5], runs="meas.feat") != []


def test_trots_skips_sectional_features_and_reports_them(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    build.build(trots, log=lambda *a: None)
    cat = {r[0] for r in trots.execute("SELECT name FROM feat.catalog").fetchall()}
    assert "rnr__early_rel__mean__all" not in cat and "lst1__early_rel" not in cat
    assert "rnr_trp__nfp__mean__all" in cat and "trn__win__mean__hl30d" in cat      # trots has start + trainer
    assert not any(n.startswith("conn") for n in cat) and "chg__ds_season" not in cat
    sk = trots.execute("SELECT name, missing FROM feat.skipped").fetchall()
    assert ("*__early_rel__*", "sectionals") in sk and ("lst1__early_rel", "sectionals") in sk
    assert ("chg__ds_season", "season") in sk


def test_catalog_matches_tables(gbgb):
    build.build(gbgb, log=lambda *a: None)
    cat = gbgb.execute("SELECT tbl, name FROM feat.catalog").fetchall()
    assert len({n for _, n in cat}) == len(cat)
    for tbl in e1.tables():
        cols = {r[0] for r in gbgb.execute(f"DESCRIBE feat.{tbl}").fetchall()} - {"source", "race_id", "runner_id"}
        assert cols == {n for t, n in cat if t == tbl}, tbl
    n = gbgb.execute("SELECT count(*) FROM feat.catalog").fetchone()[0]
    assert n == 1894                                  # 1581 + E11 56 + E12 7 + E13 27 + E20 71 + vsm move 5 + 60 s sets 36 + round 2 48 + massey_s 6 + E21 weight 57


@pytest.mark.parametrize("tbl", ["hist_rnr", "seq_rnr", "conn_trn"])
def test_as_at_on_live(tbl):
    """Integration: one real race on a selection-year day (needs canon.event and meas.run built)."""
    if not (config.VARLAB_DB.exists() and config.SRC_DB.exists()):
        pytest.skip("not built")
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
        if con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'meas' AND table_name = 'run'"
                       ).fetchone()[0] == 0:
            pytest.skip("meas.run not built")
        rid = con.execute("""SELECT race_id FROM canon.event WHERE race_date = DATE '2018-06-14' AND race_kind = 'race'
                             ORDER BY event_seq DESC LIMIT 1""").fetchone()[0]
        fn = e1.harness_fn(tbl, frozenset(canonical.supplied(con)))
        assert asat.check(con, fn, "canon.event", [rid], runs="meas.feat") == []
    finally:
        con.close()
