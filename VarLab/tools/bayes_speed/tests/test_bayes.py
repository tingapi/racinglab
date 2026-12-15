"""Tests of the Bayesian speed rating (tools/bayes_speed): the filter by hand, the as-at property, race
probabilities against Monte Carlo. Run: python -m pytest tools/bayes_speed/tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kalman as K  # noqa: E402
import race_prob as RP  # noqa: E402

P = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 1.0, "k_trl": 2.0, "nu0": K.POOLED_NU0}


def _d(dog, day, x, trial=None):
    d = {"dog": np.asarray(dog, np.int64), "day": np.asarray(day, np.int64), "x": np.asarray(x, np.float64),
         "trial": np.zeros(len(x), bool) if trial is None else np.asarray(trial, bool)}
    return K.with_kappa(d, P["k_trl"])


def test_filter_by_hand():
    d = _d([1, 1, 1], [0, 10, 10], [100.0, 101.0, np.nan])
    r = K.run(d, P)
    assert r["mu"][0] == pytest.approx(99.0) and r["sd_post"][0] == pytest.approx(2.0)
    # after day 0: V = 5, K = 0.8, m = 99.8, P = 0.8; day 10 adds 0.01 x 10
    assert r["mu"][1] == pytest.approx(99.8) and r["sd_post"][1] ** 2 == pytest.approx(0.9)
    assert r["mu"][2] == r["mu"][1] and r["n_runs"][2] == 1          # same day: earlier days only
    assert r["sd_pred"][1] ** 2 == pytest.approx(0.9 + 1.0)


def test_trial_noise_and_dog_noise():
    d = _d([1, 1], [0, 5], [100.0, np.nan], trial=[True, False])
    r = K.run(d, P)
    V = 4.0 + 2.0                                                    # trial noise k_trl x s2
    assert r["mu"][1] == pytest.approx(99.0 + 4.0 / V * 1.0)
    p = dict(P, nu0=2.0)                                            # a = b = 1, phi = 1
    d = _d([1, 1], [0, 5], [103.0, np.nan])
    r = K.run(d, p)
    V, e = 5.0, 4.0
    assert r["sd_noise"][1] ** 2 == pytest.approx((1 + 0.5 * e * e / V) / 1.5)


def test_as_at_rows_never_see_their_day_or_later():
    rng = np.random.default_rng(1)
    n = 400
    dog = np.sort(rng.integers(0, 20, n))
    day = np.concatenate([np.sort(rng.integers(0, 300, (dog == g).sum())) for g in np.unique(dog)])
    x = 100 + rng.normal(0, 1.5, n)
    x[rng.random(n) < 0.1] = np.nan
    full = K.run(_d(dog, day, x), dict(P, nu0=10.0))
    cut = 150
    xc = np.where(day >= cut, np.nan, x)                             # later days and the cut day: unseen
    trunc = K.run(_d(dog, day, xc), dict(P, nu0=10.0))
    m = day <= cut
    for k in ("mu", "sd_post", "sd_noise", "n_runs"):
        np.testing.assert_allclose(full[k][m], trunc[k][m])


def test_probabilities_sum_and_monte_carlo():
    rng = np.random.default_rng(2)
    sizes = [6, 6, 5, 8, 2]
    race = np.repeat(np.arange(len(sizes)), sizes)
    mu = 100 + rng.normal(0, 1.5, len(race))
    s = rng.uniform(0.8, 2.5, len(race))
    p = RP.probabilities(race, mu, s)
    for r, k in zip(range(len(sizes)), sizes):
        m = race == r
        assert p["p_win"][m].sum() == pytest.approx(1, abs=1e-4)
        assert p["p_top2"][m].sum() == pytest.approx(min(2, k), abs=1e-4)
        assert p["p_top3"][m].sum() == pytest.approx(min(3, k), abs=1e-4)
    sims = 400_000
    for r in range(len(sizes)):
        m = np.flatnonzero(race == r)
        X = mu[m] + s[m] * rng.standard_normal((sims, len(m)))
        order = np.argsort(-X, 1)
        place = np.empty_like(order)
        place[np.arange(sims)[:, None], order] = np.arange(len(m))
        np.testing.assert_allclose(p["p_win"][m], (place == 0).mean(0), atol=4e-3)
        np.testing.assert_allclose(p["p_top2"][m], (place <= 1).mean(0), atol=4e-3)
        np.testing.assert_allclose(p["p_top3"][m], (place <= 2).mean(0), atol=4e-3)
    two = race == 4
    assert p["p_beat_mean"][two].sum() == pytest.approx(1.0)
    assert p["p_win"][two] == pytest.approx(p["p_beat_mean"][two], abs=1e-4)
