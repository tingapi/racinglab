"""Conditional logit, scoring and folds on synthetic races."""
import numpy as np
import pytest

from modellab import clogit, folds, scoring


def synth(n_races=4000, k=3, seed=0, b=(0.8, -0.5, 0.3)):
    rng = np.random.default_rng(seed)
    sizes = rng.integers(2, 7, n_races)
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    n = sizes.sum()
    X = rng.normal(size=(n, k))
    eta = X @ np.asarray(b)
    race = np.repeat(np.arange(n_races), sizes)
    u = eta + rng.gumbel(size=n)                     # Gumbel noise: the argmax is a conditional-logit draw
    won = np.zeros(n, dtype=int)
    order = np.lexsort((-u, race))
    won[order[starts]] = 1
    return X, won, starts, sizes


def test_recovers_coefficients():
    X, won, starts, _ = synth(20000)
    f = clogit.fit(X, won, starts)
    assert f.converged and f.iterations < 15
    assert np.allclose(f.coef, [0.8, -0.5, 0.3], atol=0.05)


def test_stationary_point():
    """At the fit, the penalised gradient is ~0 and nearby points are not better."""
    X, won, starts, sizes = synth()
    f = clogit.fit(X, won, starts)
    lam = 1e-6 * len(starts)
    winners = clogit.winners_of(won, starts)

    def obj(b):
        return clogit.race_loglik(X @ b, winners, starts).sum() - 0.5 * lam * b @ b
    eps = 1e-5
    g = [(obj(f.coef + eps * e) - obj(f.coef - eps * e)) / (2 * eps) for e in np.eye(3)]
    assert np.abs(g).max() < 1e-3
    assert np.isclose(f.loglik, clogit.race_loglik(X @ f.coef, winners, starts).sum())


def test_two_runner_races_are_logistic():
    """With two runners per race the clogit is a logistic regression on the difference (winner minus loser)."""
    X, won, starts, _ = synth(3000)
    two = np.arange(3000) * 2
    rng = np.random.default_rng(1)
    X2 = rng.normal(size=(6000, 2))
    d = X2[0::2] - X2[1::2]
    first_wins = rng.random(3000) < 1 / (1 + np.exp(-(d @ [1.0, -0.4])))
    won2 = np.zeros(6000, dtype=int)
    won2[two + np.where(first_wins, 0, 1)] = 1
    f = clogit.fit(X2, won2, two)
    y = first_wins.astype(float)
    b = np.zeros(2)
    for _ in range(30):                              # plain logistic Newton, no intercept
        p = 1 / (1 + np.exp(-(d @ b)))
        b += np.linalg.solve((d * (p * (1 - p))[:, None]).T @ d + 1e-6 * 3000 * np.eye(2),
                             d.T @ (y - p) - 1e-6 * 3000 * b)
    assert np.allclose(f.coef, b, atol=1e-8)


def test_race_constant_dropped():
    X, won, starts, sizes = synth()
    rc = np.repeat(np.random.default_rng(2).normal(size=len(starts)), sizes)
    f = clogit.fit(np.c_[X, rc], won, starts)
    assert list(f.kept) == [True, True, True, False] and f.coef[3] == 0
    assert np.allclose(f.coef[:3], clogit.fit(X, won, starts).coef)


def test_uniform_score_zero():
    X, won, starts, sizes = synth()
    ll = clogit.race_loglik(np.zeros(len(won)), clogit.winners_of(won, starts), starts)
    assert np.allclose(scoring.gain(ll, sizes), 0)


def test_winner_checks():
    with pytest.raises(ValueError, match="exactly one winner"):
        clogit.winners_of(np.array([1, 1, 0, 0]), np.array([0, 2]))
    with pytest.raises(ValueError, match="contiguous"):
        clogit.starts_of(np.array([1, 1, 2, 1]))
    assert list(clogit.starts_of(np.array([5, 5, 7, 9, 9]))) == [0, 2, 3]


def test_compare():
    r = scoring.compare(np.array([0.2, 0.3, 0.05, 0.1]), np.array([0.1, 0.1, 0.1, 0.1]), years=[1, 1, 2, 2])
    assert np.isclose(r["diff"], 0.0625) and r["better_years"] == 1 and r["years"] == 2
    assert r["lo"] < 0.0625 < r["hi"]


def test_folds():
    assert folds.walk_forward([2017, 2018, 2019], 2018) == {2018: (2017,), 2019: (2017, 2018)}
    with pytest.raises(ValueError, match="walk-forward only"):
        folds.check({2017: (2018, 2019)})
    assert folds.check({2017: (2018, 2019)}, benchmark_only=True)
    with pytest.raises(ValueError, match="own test year"):
        folds.check({2017: (2017,)}, benchmark_only=True)
