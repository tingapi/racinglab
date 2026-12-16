"""Tests of tools/bayes_joint: with no correlations the joint filter is E9 and E10 side by side; a hand-worked joint
update; the simulated race against E9's Gauss-Hermite with the interaction off; the crowding rule; as-at on the
synthetic GBGB source. Run: python -m pytest tools/bayes_joint/tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / "tests"))
import joint as J  # noqa: E402
from conftest import build_gbgb, synthetic  # noqa: E402,F401
from varlab import asat, comments, geometry, measures, speed_par  # noqa: E402
from varlab.features import e9, e10  # noqa: E402


def _rows(seed=0, n=40):
    rng = np.random.default_rng(seed)
    dog = np.repeat(np.arange(4), n // 4).astype(np.int64)
    day = np.tile(np.cumsum(rng.integers(3, 20, n // 4)), 4).astype(np.int64)
    x9 = 100 + rng.normal(0, 1, n)
    x10 = 100 + rng.normal(0, 1.5, n)
    x9[rng.random(n) < 0.2] = np.nan
    x10[rng.random(n) < 0.3] = np.nan
    tr = rng.random(n) < 0.2
    return {"dog": dog, "day": day, "x9": x9, "x10": x10, "off": rng.normal(0, 0.2, n), "trial9": tr, "trial10": tr,
            "target": np.zeros(n, bool), "trap": np.zeros(n)}


def test_no_correlation_is_e9_and_e10():
    d = _rows()
    r = J.run(d, (0.0, 0.0, 0.0))
    r9 = e9.run({"dog": d["dog"], "day": d["day"], "x": d["x9"], "trial": d["trial9"]}, e9.PARAMS)
    r10 = e10.run({"dog": d["dog"], "day": d["day"], "x": d["x10"], "trial": d["trial10"], "off": d["off"]},
                  e10.PARAMS)
    np.testing.assert_allclose(r["mu_s"], r9["mu"], rtol=1e-12)
    np.testing.assert_allclose(r["sd_s"], r9["sd_pred"], rtol=1e-12)
    np.testing.assert_allclose(r["mu_e"], r10["mu"], rtol=1e-12)
    np.testing.assert_allclose(r["sd_e"], r10["sd_pred"], rtol=1e-12)
    assert (r["corr"] == 0).all()


def test_joint_update_by_hand():
    """One run with both figures, normal runs, no dog noise learning (nu0 huge): the textbook 2-D Kalman update."""
    P = np.array([[2.0, 0.6], [0.6, 3.0]])
    R = np.array([[1.0, 0.3], [0.3, 0.5]])
    m0 = np.array([99.0, 98.0])
    x = np.array([101.0, 97.0])
    K = P @ np.linalg.inv(P + R)
    m = m0 + K @ (x - m0)
    Pn = P - K @ P
    r0, rn = 0.6 / np.sqrt(6.0), 0.3 / np.sqrt(0.5)
    o = J._filter2(np.array([1, 1]), np.array([0, 1]), np.array([x[0], np.nan]), np.array([x[1], np.nan]),
                   np.ones(2), np.ones(2), np.zeros(2, np.bool_), m0[0], m0[1], 2.0, 3.0, 0.0, 0.0, 1.0, 0.5,
                   1e12, 1e12, 0.0, r0, 0.0, rn)
    assert o[0][1] == pytest.approx(m[0]) and o[1][1] == pytest.approx(m[1])
    assert o[2][1] == pytest.approx(Pn[0, 0]) and o[3][1] == pytest.approx(Pn[1, 1])
    assert o[4][1] == pytest.approx(Pn[0, 1])


def test_simulation_matches_gauss_hermite_without_interaction():
    race = np.zeros(5, np.int64) + 7
    r = {"mu_e": np.array([100, 99, 101, 100, 98.0]), "sd_e": np.ones(5), "mu_s": np.array([100, 101, 99.5, 100, 98.0]),
         "sd_s": np.array([1.0, 1.2, 0.9, 1.1, 1.0]), "corr": np.full(5, 0.4)}
    o = J.simulate(race, r, np.arange(1, 6.0), {"delta": 0.0, "pen": 0.0, "pc": 0.0}, draws=200_000)
    gh = e9.probabilities(race, r["mu_s"], e9.sd_out(r["sd_s"]))["bys__p_win"]
    np.testing.assert_allclose(o["p_win"], gh, atol=4e-3)
    assert o["p_win"].sum() == pytest.approx(1.0) and o["p_lead"].sum() == pytest.approx(1.0)
    assert o["p_top3"].sum() == pytest.approx(3.0) and (o["p_crowded"] == 0).all()
    np.testing.assert_allclose(o["p_win"], o["p_win_clean"])


def test_crowding():
    """Three dogs level early in traps 1-3 and one clear in trap 6: the middle dog is crowded most, the clear dog never;
    the penalty moves wins to the clear dog."""
    race = np.zeros(4, np.int64)
    r = {"mu_e": np.array([100, 100, 100, 106.0]), "sd_e": np.full(4, 0.5), "mu_s": np.full(4, 100.0),
         "sd_s": np.full(4, 1.0), "corr": np.zeros(4)}
    trap = np.array([1.0, 2.0, 3.0, 6.0])
    o = J.simulate(race, r, trap, {"delta": 1.0, "pen": 3.0, "pc": 1.0}, draws=20_000)
    assert o["p_crowded"][3] == 0 and o["p_crowded"][1] > o["p_crowded"][0] > 0
    assert o["p_win"][3] > 0.4 and o["p_win_clean"][3] == pytest.approx(0.25, abs=0.02)


def _prepare(con):
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)


def test_as_at_on_synthetic_gbgb(synthetic):  # noqa: F811
    build_gbgb(synthetic)
    _prepare(synthetic)

    def fn(con, inp, race_ids):
        d = J.load(con, inp.runs, inp.events, race_ids)
        r = J.run(d, (0.3, 0.3, 0.2))
        i = J.targets(d)
        i = i[np.isin(d["race_id"][i], race_ids)]
        sub = {k: v[i] for k, v in r.items() if isinstance(v, np.ndarray)}
        o = J.simulate(d["race_id"][i], sub, d["trap"][i], {"delta": 1.0, "pen": 2.0, "pc": 1.0}, draws=200)
        return [(int(d["race_id"][i][k]), int(d["runner_id"][i][k]), round(float(sub["mu_e"][k]), 9),
                 round(float(sub["mu_s"][k]), 9), round(float(sub["corr"][k]), 9), float(o["p_win"][k]),
                 float(o["p_crowded"][k])) for k in range(len(i))]

    inp = asat.full_inputs(synthetic, "canon.event", "meas.feat")
    rows = fn(synthetic, inp, [2, 3, 4, 5])
    assert rows and all(np.isfinite(v) for r in rows for v in r[2:])
    assert asat.check(synthetic, fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
