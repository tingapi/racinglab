"""Tests of the refinements (tools/bayes_refine): the t filter reduces to E9's as nut grows, a surprising run moves
the rating less under t, the per-dog prior is used at the dog's first row, and the sire / trainer debut means use
earlier days only. Run: python -m pytest tools/bayes_refine/tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import refine as R  # noqa: E402
from varlab.features import e9  # noqa: E402

P = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 1.0, "k_trl": 2.0, "nu0": 10.0}


def _d(dog, day, x):
    n = len(x)
    return {"dog": np.asarray(dog, np.int64), "day": np.asarray(day, np.int64), "x": np.asarray(x, np.float64),
            "trial": np.zeros(n, bool), "off": np.zeros(n)}


def test_t_reduces_to_normal_and_downweights_outliers():
    rng = np.random.default_rng(0)
    dog = np.repeat(np.arange(5), 30)
    day = np.tile(np.arange(30) * 7, 5)
    d = _d(dog, day, 100 + rng.normal(0, 1, 150))
    m0 = np.full(150, 99.0)
    g = R.run(d, P, m0, 0.0, "speed")
    np.testing.assert_allclose(g["mu"], e9.run(d, P)["mu"])
    np.testing.assert_allclose(R.run(d, P, m0, 1e7, "speed")["mu"], g["mu"], atol=1e-4)
    o = _d([1, 1, 1], [0, 7, 14], [100.0, 90.0, np.nan])
    assert abs(R.run(o, P, np.full(3, 99.0), 4.0, "speed")["mu"][2] - 100) < \
        abs(R.run(o, P, np.full(3, 99.0), 0.0, "speed")["mu"][2] - 100)


def test_prior_used_at_first_row():
    d = _d([1, 1, 2], [0, 5, 0], [np.nan, np.nan, np.nan])
    r = R.run(d, P, np.array([101.0, 0.0, 97.0]), 0.0, "speed")
    assert r["mu"].tolist() == [101.0, 101.0, 97.0]


def test_asat_mean_earlier_days_only():
    key_d, day_d, val_d = np.array([1, 1, 1, 2]), np.array([10, 20, 30, 5]), np.array([1.0, 2.0, 4.0, 8.0])
    s, n = R._asat_mean(np.array([1, 1, 1, 2, 3]), np.array([20, 21, 10, 6, 50]), key_d, day_d, val_d)
    assert s.tolist() == [1.0, 3.0, 0.0, 8.0, 0.0] and n.tolist() == [1, 2, 0, 1, 0]
