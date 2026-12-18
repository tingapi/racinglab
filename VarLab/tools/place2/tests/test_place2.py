"""E17b (tools/place2): P(2nd) against brute-force enumeration of orders, Harville by hand, the stage-2 rows, and
stack2's offset fit recovering known coefficients."""
import itertools
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
import place2 as P2  # noqa: E402


def _brute_second(e1, e2):
    """P(i 2nd) by enumerating the winner j: P1(j) from e1, then stage 2 from e2 without j."""
    n = len(e1)
    p1 = np.exp(e1) / np.exp(e1).sum()
    out = np.zeros(n)
    for j, i in itertools.permutations(range(n), 2):
        out[i] += p1[j] * np.exp(e2[i]) / (np.exp(e2).sum() - np.exp(e2[j]))
    return p1, out


def test_p_second_against_enumeration():
    rng = np.random.default_rng(3)
    race = np.repeat([0, 1, 2], [6, 4, 2])
    e1, e2 = rng.normal(size=12), rng.normal(size=12)
    p1 = P2.softmax(e1, race)
    got = P2.p_second(p1, e2, race)
    for q in range(3):
        m = race == q
        rp1, ref = _brute_second(e1[m], e2[m])
        assert np.allclose(p1[m], rp1) and np.allclose(got[m], ref)
        assert np.isclose(got[m].sum(), 1.0)          # one dog is 2nd


def test_harville_by_hand():
    # three dogs with exp-strengths 2, 1, 1 (P(win) 0.5, 0.25, 0.25), Harville for 2nd
    w = np.log(np.array([2.0, 1.0, 1.0]))
    p1 = np.array([0.5, 0.25, 0.25])
    got = P2.p_second(p1, w, np.zeros(3, int))
    pa = 0.25 * 2 / 3 + 0.25 * 2 / 3                 # A 2nd: B or C won, then 2 / (2 + 1)
    pb = 0.5 * 1 / 2 + 0.25 * 1 / 3                  # B 2nd: A won (1 / 2) or C won (1 / 3)
    assert np.allclose(got, [pa, pb, pb])


def test_stage2_rows():
    race = np.repeat([0, 1, 2, 3], [4, 4, 4, 2])
    key = np.array([2, 1, 3, 999, 1, 1, 3, 4, 1, 2, 2, 4, 1, 2], float)   # race 1 dead heat 1st, race 2 for 2nd
    ok, field, y = P2.stage2_rows(race, key, np.ones(14, bool), np.ones(14, bool))
    assert list(ok) == [True] * 4 + [False] * 8 + [False] * 2               # race 3 has 2 runners
    assert list(field[:4]) == [True, False, True, True] and list(y[:4]) == [1, 0, 0, 0]


def test_offset_fit_recovers_coefficients():
    import importlib.util
    sp = importlib.util.spec_from_file_location("stack2_build", ROOT / "tools" / "stack2" / "build.py")
    S2B = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(S2B)
    rng = np.random.default_rng(1)
    race = np.repeat(np.arange(800), 6)
    Z, off = rng.normal(size=(4800, 3)), rng.normal(size=4800)
    bt = np.array([0.4, -0.3, 0.1])
    p = P2.softmax(off + Z @ bt, race)
    y = np.zeros(4800)
    for r in range(800):
        y[r * 6 + rng.choice(6, p=p[r * 6:(r + 1) * 6])] = 1
    b = S2B.fit_offset(Z, off, y, race, 1e-5)
    assert np.allclose(b, bt, atol=0.12)
