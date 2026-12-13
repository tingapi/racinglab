"""E6 market features: hand values on the synthetic market, the decision-lead rule, the trots source (no exchange)
and the as-at harness (synthetic and live)."""
import duckdb
import numpy as np
import pytest

from varlab import asat, canonical, config, measures
from varlab.features import build, e6
from conftest import TROTS, build_gbgb


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    measures.build(synthetic, log=lambda *a: None)
    return synthetic


def _caps(con):
    return frozenset(canonical.supplied(con))


def _by_runner(ids, f, race):
    return {int(r): {k: v[i] for k, v in f.items()} for i, (rr, r) in enumerate(zip(ids["race_id"], ids["runner_id"]))
            if rr == race}


@pytest.mark.parametrize("tbl", e6.tables())
def test_as_at_on_synthetic_gbgb(gbgb, tbl):
    fn = e6.harness_fn(tbl, _caps(gbgb))
    assert asat.check(gbgb, fn, "canon.event", [2, 3, 4, 5], lead_s=60, runs="meas.run") == []


def test_reading_after_the_lead_is_caught(gbgb, monkeypatch):
    monkeypatch.setattr(e6, "LEAD", 15)        # built as if for lead 15, checked at lead 60:
    monkeypatch.setattr(e6, "POINT", "m015")   # race 5 has an m015 price (a sentinel 99.0)
    fn = e6.harness_fn(e6.CUR_TBL, _caps(gbgb))
    assert asat.check(gbgb, fn, "canon.event", [5], lead_s=60, runs="meas.run") != []


def test_current_race_by_hand(gbgb):
    ids, f, _ = e6.compute(gbgb, e6.CUR_TBL, "canon.event", "meas.run", [5], _caps(gbgb))
    r = _by_runner(ids, f, 5)
    q1, q3 = 2 / (4.0 + 4.1), 2 / (2.0 + 2.1)                # m060 mids (lay = back + 0.1)
    assert r[1]["mkt__p_mid"] == pytest.approx(q1 / (q1 + q3))
    assert r[3]["mkt__p_mid"] == pytest.approx(q3 / (q1 + q3))
    assert r[3]["mkt__rank"] == 1 and r[1]["mkt__rank"] == 2
    assert r[1]["mkt__book"] == pytest.approx(q1 + q3)
    assert r[1]["mkt__drift_m120"] == pytest.approx(np.log(q1 / (q1 + q3)))   # only dog 1 priced at m120: p = 1
    assert np.isnan(r[3]["mkt__drift_m120"])
    assert r[1]["mkt__spread"] == pytest.approx(np.log(4.1 / 4.0))
    assert np.isnan(r[1]["mkt__p_place"]) and np.isnan(r[1]["mkt__exa_p_win"])   # no place / exacta prices


def test_past_market_by_hand(gbgb):
    # race 2 (day D): dog 3 is the only runner priced at m060 (p = 1) and finished third: res_win = -1
    ids, f, _ = e6.compute(gbgb, e6.VSM_TBL, "canon.event", "meas.run", [5], _caps(gbgb))
    r = _by_runner(ids, f, 5)
    k = e6.SHRINK_K
    assert r[3]["vsm__rnr__res_win__all"] == pytest.approx(-1 / (1 + k))
    assert r[3]["vsm__rnr__lnpn__last"] == pytest.approx(0.0)
    assert r[3]["vsm__rnr__n__all"] == pytest.approx(1.0)
    assert r[1]["vsm__rnr__n__all"] == 0 and np.isnan(r[1]["vsm__rnr__lnpn__last"])   # dog 1: no m060 price on day D
    ids, f, _ = e6.compute(gbgb, e6.VSM_TBL, "canon.event", "meas.run", [2], _caps(gbgb))
    assert all(v == 0 for v in f["vsm__rnr__n__all"])         # its own day is never history


def test_trots_has_no_market(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    caps = _caps(trots)
    for tbl in e6.tables():
        ids, f, skipped = e6.compute(trots, tbl, "canon.event", "meas.run", None, caps)
        assert not ids and skipped and e6.catalog(tbl, caps) == []


def test_build_writes_tables(gbgb):
    done = build.build(gbgb, tables=e6.tables(), runs="meas.run", log=lambda *a: None)
    assert done == e6.tables()
    n = gbgb.execute("SELECT count(*) FROM feat.catalog WHERE tbl IN ('mkt_m060', 'vsm')").fetchone()[0]
    assert n == len(e6.CUR_FEATURES) + len(e6.vsm_names())


@pytest.mark.parametrize("tbl", e6.tables())
def test_as_at_on_live(tbl):
    """Integration: one real race on a selection-year day at lead 60."""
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
        rid = con.execute("""SELECT e.race_id FROM canon.event e JOIN canon.market_m060 m USING (race_id, runner_id)
                             WHERE e.race_date = DATE '2018-06-14' AND m.bf_win_back0 IS NOT NULL
                             ORDER BY e.event_seq DESC LIMIT 1""").fetchone()[0]
        fn = e6.harness_fn(tbl, _caps(con))
        assert asat.check(con, fn, "canon.event", [rid], lead_s=60, runs="meas.feat") == []
    finally:
        con.close()
