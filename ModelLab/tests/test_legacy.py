"""The single-variable screen of bench/legacy.py on synthetic races."""
import numpy as np

from modellab import clogit
from modellab.bench.legacy import single_gains
from test_clogit import synth


def test_single_gain_matches_full_fit_on_zero_baseline():
    """With a zero baseline index, each 1-D fit is the clogit on that column alone."""
    X, won, starts, sizes = synth(5000)
    win = clogit.winners_of(won, starts)
    zero = np.zeros(len(won))
    a, ll = single_gains(zero, X, starts, win, zero, X, starts, win)
    for j in range(X.shape[1]):
        f = clogit.fit(X[:, [j]], won, starts)
        assert np.isclose(a[j], f.coef[0], atol=1e-8)
        assert np.allclose(ll[:, j], clogit.race_loglik(X[:, j] * f.coef[0], win, starts))


def test_single_gain_with_offset():
    """With the true index of two columns as the offset, the third column's 1-D fit is its joint coefficient
    given the other two fixed: close to the truth."""
    X, won, starts, sizes = synth(20000)
    win = clogit.winners_of(won, starts)
    eta = X[:, :2] @ np.array([0.8, -0.5])
    a, _ = single_gains(eta, X[:, 2:], starts, win, eta, X[:, 2:], starts, win)
    assert abs(a[0] - 0.3) < 0.05
