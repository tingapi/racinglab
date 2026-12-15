"""E10 Bayesian early-pace rating: neighbour probabilities against Monte Carlo, the trial shift and trap allowance in
the filter, the allowance from earlier days only, the as-at harness on the synthetic GBGB source, and nothing built
for a source without sectionals."""
import duckdb
import numpy as np
import pytest
from varlab import asat, canonical, comments, geometry, measures, speed_par
from varlab.features import e10

from conftest import TROTS, build_gbgb

P = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 1.0, "k_trl": 2.0, "nu0": 1e12, "d_trl": -0.5}


def test_neighbours_against_monte_carlo():
    rng = np.random.default_rng(3)
    mu, s = np.array([100.0, 99.0, 101.0, 100.5]), np.array([1.0, 1.5, 0.8, 1.2])
    trap = np.array([3.0, 1.0, 6.0, 4.0])                       # 3's neighbours: 1 inside, 4 outside
    pr = e10.probabilities(np.zeros(4, np.int64), mu, s, trap)
    x = rng.normal(mu, s, size=(400_000, 4))
    assert pr["bep__p_beat_in"][0] == pytest.approx((x[:, 0] > x[:, 1]).mean(), abs=3e-3)
    assert pr["bep__p_beat_out"][0] == pytest.approx((x[:, 0] > x[:, 3]).mean(), abs=3e-3)
    assert pr["bep__p_clear"][0] == pytest.approx(((x[:, 0] > x[:, 1]) & (x[:, 0] > x[:, 3])).mean(), abs=3e-3)
    assert pr["bep__p_lead"][0] == pytest.approx((x.argmax(1) == 0).mean(), abs=3e-3)
    assert pr["bep__p_beat_in"][1] == 1.0 and pr["bep__gap_in"][1] == 0.0          # trap 1: nobody inside
    assert pr["bep__p_clear"][1] == pytest.approx(pr["bep__p_beat_out"][1])
    assert pr["bep__p_beat_out"][2] == 1.0 and pr["bep__gap_in"][2] == pytest.approx(0.5)
    assert pr["bep__p_lead"].sum() == pytest.approx(1.0, abs=1e-4)


def test_trial_shift_and_allowance():
    d = {"dog": np.array([1, 1], np.int64), "day": np.array([0, 5], np.int64), "x": np.array([100.0, np.nan]),
         "trial": np.array([True, False]), "off": np.array([0.3, -0.2])}
    r = e10.run(d, P)
    m = 99.0 + 4.0 / 6.0 * (100.0 - 0.3 - 0.5 - 99.0)          # figure less its allowance plus the trial shift
    assert r["mu"][1] == pytest.approx(m - 0.2)                 # race day: plus its own trap's allowance
    assert r["mu"][0] == pytest.approx(99.0 + 0.3)


def _offs(rows):
    con = duckdb.connect()
    con.execute("""CREATE TABLE runs (race_id INT, venue_id INT, distance_m INT, start_pos INT, race_date DATE,
                   race_kind VARCHAR, early_rank INT, early_speed_par DOUBLE, hand_timed BOOLEAN, handslip BOOLEAN)""")
    con.executemany("INSERT INTO runs VALUES (?, 1, 480, ?, ?, 'race', 1, ?, FALSE, FALSE)", rows)
    con.execute("CREATE TABLE ev AS SELECT 1 AS venue_id, 480 AS distance_m, t AS start_pos, DATE '2020-01-10' AS "
                "race_date FROM range(1, 3) r(t)")
    return {(r[0], str(r[1])): r[2] for r in con.execute(
        f"SELECT start_pos, race_date, off FROM ({e10.offsets_sql('runs', 'ev')})").fetchall()}


def test_trap_allowance_from_earlier_days_only():
    rows = [(1, 1, "2020-01-01", 101.0), (1, 2, "2020-01-01", 99.0),       # trap 1 +1, trap 2 -1
            (2, 1, "2020-01-10", 90.0), (2, 2, "2020-01-10", 110.0)]       # the day itself never counts
    o = _offs(rows)
    assert o[(1, "2020-01-10")] == pytest.approx(1 / (1 + e10.K0))
    assert o[(2, "2020-01-10")] == pytest.approx(-1 / (1 + e10.K0))
    assert o[(1, "2020-01-01")] == 0.0
    old = rows + [(3, 1, "2018-12-01", 120.0), (3, 2, "2018-12-01", 80.0)]   # more than 365 days before
    assert _offs(old)[(1, "2020-01-10")] == pytest.approx(1 / (1 + e10.K0))


def _prepare(con):
    measures.build(con, log=lambda *a: None)
    geometry.build(con, log=lambda *a: None)
    speed_par.build(con, log=lambda *a: None)
    comments.build(con, log=lambda *a: None)
    comments.combine(con, log=lambda *a: None)


def test_as_at_on_synthetic_gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    caps = frozenset(canonical.supplied(synthetic))
    ids, f, _ = e10.compute(synthetic, e10.TBL, "canon.event", "meas.feat", [2, 3, 4, 5], caps)
    assert len(ids["race_id"]) and np.isfinite(f["bep__mu"]).all() and set(f) == set(e10.FEATURES)
    assert asat.check(synthetic, e10.harness_fn(e10.TBL, caps), "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


def test_nothing_without_sectionals(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    assert "sectionals" not in caps and e10.catalog(e10.TBL, caps) == []
    ids, f, skipped = e10.compute(trots, e10.TBL, "canon.event", "meas.feat", [902, 903], caps)
    assert not ids and skipped == [("bep__*", {"sectionals"})]


def test_t_runs():
    rng = np.random.default_rng(0)
    d = {"dog": np.repeat(np.arange(5), 30).astype(np.int64), "day": np.tile(np.arange(30) * 7, 5).astype(np.int64),
         "x": 100 + rng.normal(0, 1, 150), "trial": np.zeros(150, bool), "off": np.zeros(150)}
    p = dict(P, nu0=10.0)
    from varlab.features import e9
    np.testing.assert_allclose(e10.run(d, dict(p, nut=0.0))["mu"], e9.run(d, p)["mu"])        # nut 0: normal
    np.testing.assert_allclose(e10.run(d, dict(p, nut=1e7))["mu"], e9.run(d, p)["mu"], atol=1e-4)
    o = {"dog": np.ones(3, np.int64), "day": np.array([0, 7, 14], np.int64), "x": np.array([100.0, 90.0, np.nan]),
         "trial": np.zeros(3, bool), "off": np.zeros(3)}
    assert abs(e10.run(o, dict(p, nut=4.0))["mu"][2] - 100) < abs(e10.run(o, dict(p, nut=0.0))["mu"][2] - 100)
