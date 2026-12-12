"""The signal screen's one-feature conditional logit recovers a known coefficient."""
import numpy as np
import pytest

from varlab.report import clogit_1d


def test_clogit_recovers_coefficient():
    rng = np.random.default_rng(7)
    n_r, size, b_true = 20000, 6, 0.8
    x = rng.standard_normal((n_r, size))
    p = np.exp(b_true * x)
    p /= p.sum(1, keepdims=True)
    u = rng.random((n_r, 1))
    winner = (p.cumsum(1) < u).sum(1)
    won = np.zeros((n_r, size))
    won[np.arange(n_r), winner] = 1
    b, gain = clogit_1d(x.ravel(), won.ravel(), np.arange(0, n_r * size, size))
    assert b == pytest.approx(b_true, abs=0.03)
    assert gain > 0
    b0, g0 = clogit_1d(rng.standard_normal(n_r * size), won.ravel(), np.arange(0, n_r * size, size))
    assert abs(b0) < 0.05 and g0 < 1e-3


def test_clogit_recovers_two_coefficients():
    from varlab.report import clogit
    rng = np.random.default_rng(11)
    n_r, size = 15000, 6
    X = rng.standard_normal((n_r * size, 2))
    eta = (X @ np.array([0.7, -0.4])).reshape(n_r, size)
    p = np.exp(eta) / np.exp(eta).sum(1, keepdims=True)
    winner = (p.cumsum(1) < rng.random((n_r, 1))).sum(1)
    won = np.zeros((n_r, size))
    won[np.arange(n_r), winner] = 1
    b, gain = clogit(X, won.ravel(), np.arange(0, n_r * size, size))
    assert b == pytest.approx([0.7, -0.4], abs=0.04) and gain > 0
