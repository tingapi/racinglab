"""E9 Bayesian speed rating: the filter by hand, earlier days only, race probabilities against Monte Carlo, and the
as-at harness on both synthetic sources."""
import numpy as np
import pytest

from varlab import asat, canonical, comments, geometry, measures, speed_par
from varlab.features import e9
from conftest import TROTS, build_gbgb

P = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 1.0, "k_trl": 2.0, "nu0": 1e12}


def _d(dog, day, x, trial=None):
    return {"dog": np.asarray(dog, np.int64), "day": np.asarray(day, np.int64), "x": np.asarray(x, np.float64),
            "trial": np.zeros(len(x), bool) if trial is None else np.asarray(trial, bool)}


def test_filter_by_hand():
    r = e9.run(_d([1, 1, 1], [0, 10, 10], [100.0, 101.0, np.nan]), P)
    assert r["mu"][0] == pytest.approx(99.0) and r["sd_post"][0] == pytest.approx(2.0)
    assert r["mu"][1] == pytest.approx(99.8) and r["sd_post"][1] ** 2 == pytest.approx(0.9)   # V 5, K 0.8, +0.01 x 10
    assert r["mu"][2] == r["mu"][1] and r["n_runs"][2] == 1                                   # same day: earlier days
    assert r["sd_pred"][1] ** 2 == pytest.approx(1.9)


def test_trial_noise_and_consistency():
    r = e9.run(_d([1, 1], [0, 5], [100.0, np.nan], trial=[True, False]), P)
    assert r["mu"][1] == pytest.approx(99.0 + 4.0 / 6.0)                                     # trial noise x 2
    r = e9.run(_d([1, 1], [0, 5], [103.0, np.nan]), dict(P, nu0=2.0))                         # a = b = 1
    assert r["sd_noise"][1] ** 2 == pytest.approx((1 + 0.5 * 16 / 5) / 1.5)


def test_rows_never_see_their_day_or_later():
    rng = np.random.default_rng(1)
    dog = np.sort(rng.integers(0, 20, 400))
    day = np.concatenate([np.sort(rng.integers(0, 300, (dog == g).sum())) for g in np.unique(dog)])
    x = 100 + rng.normal(0, 1.5, 400)
    x[rng.random(400) < 0.1] = np.nan
    p = dict(P, nu0=10.0)
    full, trunc = e9.run(_d(dog, day, x), p), e9.run(_d(dog, day, np.where(day >= 150, np.nan, x)), p)
    m = day <= 150
    for k in ("mu", "sd_post", "sd_noise", "n_runs"):
        np.testing.assert_allclose(full[k][m], trunc[k][m])


def test_probabilities_against_monte_carlo():
    rng = np.random.default_rng(2)
    sizes = [6, 5, 8, 2, 1]
    race = np.repeat(np.arange(len(sizes)), sizes)
    mu, s = 100 + rng.normal(0, 1.5, len(race)), rng.uniform(0.8, 2.5, len(race))
    p = e9.probabilities(race, mu, s)
    for r, k in enumerate(sizes):
        m = race == r
        assert p["bys__p_win"][m].sum() == pytest.approx(1, abs=1e-4)
        assert p["bys__p_top3"][m].sum() == pytest.approx(min(3, k), abs=1e-4)
    for r in range(3):
        m = np.flatnonzero(race == r)
        X = mu[m] + s[m] * rng.standard_normal((400_000, len(m)))
        np.testing.assert_allclose(p["bys__p_win"][m], np.bincount(X.argmax(1), minlength=len(m)) / 400_000,
                                   atol=4e-3)
    two = race == 3
    assert p["bys__p_beat_mean"][two].sum() == pytest.approx(1.0)
    assert np.isnan(p["bys__p_beat_mean"][race == 4]).all() and p["bys__p_win"][race == 4] == pytest.approx(1.0)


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
    ids, f, _ = e9.compute(synthetic, e9.TBL, "canon.event", "meas.feat", [2, 3, 4, 5])
    assert len(ids["race_id"]) and np.isfinite(f["bys__mu"]).all()
    assert asat.check(synthetic, e9.harness_fn(e9.TBL, caps), "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


def test_as_at_on_synthetic_trots(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    assert asat.check(trots, e9.harness_fn(e9.TBL, caps), "canon.event", [902, 903, 904], runs="meas.feat") == []
