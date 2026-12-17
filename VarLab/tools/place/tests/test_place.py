"""E17 prototype (tools/place): outcome shares (dead heats, non-finishers), the multi-success conditional logit
against brute-force set enumeration and finite differences, k = 1 against report.clogit, and the Thurstonian
probabilities against a Monte Carlo."""
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "src"))
import place as PL  # noqa: E402
from varlab import report  # noqa: E402

NF = 99.0   # non-finisher key


def test_shares_dead_heats_and_non_finishers():
    # race 1: 6 runners, dead heat for 3rd (two at 3), one dnf and one disqualified (tied last)
    # race 2: 3 runners (too small for top 3)
    race = [1] * 6 + [2] * 3
    key = [1, 2, 3, 3, NF, NF, 1, 2, 3]
    w, t, b = PL.shares(race, key)
    assert list(w[:6]) == [1, 0, 0, 0, 0, 0]
    assert list(t[:6]) == [1, 1, 0.5, 0.5, 0, 0] and t[:6].sum() == 3
    assert list(b[:6]) == [0, 0, 0, 0, 1, 1]
    assert np.isnan(t[6:]).all() and list(b[6:]) == [0, 1, 1]
    # dead heat for 5th with one non-finisher: places 5, 5, then the dnf at 7? no: 5 runners, two tie at 4
    w, t, b = PL.shares([3] * 5, [1, 2, 3, 4, 4])
    assert list(b) == [0, 0, 0, 1, 1]
    w, t, b = PL.shares([4] * 5, [1, 2, 2, 4, 5])
    assert list(t) == [1, 1, 1, 0, 0] and list(w) == [1, 0, 0, 0, 0]
    w, t, b = PL.shares([5] * 5, [1, 1, 3, 4, 5])
    assert list(w) == [0.5, 0.5, 0, 0, 0]


def _brute(eta, y, k):
    """Exact average log-likelihood over the ways of breaking ties, by enumerating sets."""
    n = len(eta)
    sets = list(itertools.combinations(range(n), k))
    lz = np.log(sum(np.exp(sum(eta[list(S)])) for S in sets))
    pi = np.array([sum(np.exp(sum(eta[list(S)]) - lz) for S in sets if i in S) for i in range(n)])
    return float(np.dot(y, eta) - lz), pi


def test_multi_success_against_brute_force():
    rng = np.random.default_rng(1)
    race = np.repeat([0, 1, 2], [6, 5, 4])
    Z = rng.normal(size=(15, 3))
    beta = np.array([0.7, -0.4, 0.2])
    _, t, _ = PL.shares(race, [1, 2, 3, 3, 5, NF, 1, 2, 3, 4, 5, 2, 1, 4, 3])
    r, s, R, K = PL.pad_index(race)
    ll, g = PL.loglik(beta, Z, PL.to_pad(t, r, s, R, K), r, s, R, K, 3)
    eta = Z @ beta
    ref, pis = 0.0, []
    for q in range(3):
        m = race == q
        a, pi = _brute(eta[m], t[m], 3)
        ref += a
        pis.append(pi)
    assert ll == pytest.approx(ref)
    np.testing.assert_allclose(PL.predict(eta, race, 3), np.concatenate(pis), rtol=1e-10)
    h = 1e-6
    num = [(PL.loglik(beta + h * np.eye(3)[j], Z, PL.to_pad(t, r, s, R, K), r, s, R, K, 3)[0] - ll) / h
           for j in range(3)]
    np.testing.assert_allclose(g, num, rtol=1e-4, atol=1e-5)
    assert PL.predict(eta, race, 3)[race == 0].sum() == pytest.approx(3)


def test_k1_is_the_conditional_logit():
    rng = np.random.default_rng(2)
    race = np.repeat(np.arange(400), 6)
    Z = rng.normal(size=(2400, 2))
    won = np.zeros(2400)
    won[np.arange(400) * 6 + rng.integers(0, 6, 400)] = 1
    b, _ = PL.fit(Z, won, race, 1, ridge=0.0, log=lambda *a: None)
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    b2, _ = report.clogit(Z, won, st, ridge=0.0)
    np.testing.assert_allclose(b, b2, atol=2e-4)


def test_thurstone_against_monte_carlo():
    race = np.zeros(6, int)
    mu = np.array([1.0, 0.5, 0.2, 0.0, -0.3, -0.8])
    sg = np.array([1.0, 1.5, 0.7, 1.0, 1.2, 0.9])
    pw, pt, pb = PL.thurstone(race, mu, sg)
    rng = np.random.default_rng(3)
    perf = mu + sg * rng.normal(size=(400_000, 6))
    rank = (-perf).argsort(1).argsort(1)              # 0 = best
    np.testing.assert_allclose(pw, (rank == 0).mean(0), atol=3e-3)
    np.testing.assert_allclose(pt, (rank <= 2).mean(0), atol=3e-3)
    np.testing.assert_allclose(pb, (rank >= 4).mean(0), atol=3e-3)
    assert pw.sum() == pytest.approx(1, abs=1e-6) and pt.sum() == pytest.approx(3, abs=1e-5)
    assert pb.sum() == pytest.approx(2, abs=1e-5)
