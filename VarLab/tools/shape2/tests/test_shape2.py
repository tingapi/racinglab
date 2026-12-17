"""E14 prototype (tools/shape2): the crossing rule, the crowding chance against the normal-difference formula, nearest
gaps (ties, a missing rating, a lone dog), chunking, and the as-at harness on the synthetic GBGB source."""
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import norm

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "tests"))
import shape2 as S2  # noqa: E402
from conftest import build_gbgb, synthetic  # noqa: E402,F401
from varlab import asat, comments, geometry, measures, speed_par  # noqa: E402
from varlab.features import build  # noqa: E402


def _field(race, trap, mu, sd, pr, pw, tr=None):
    n = len(race)
    return {"source": np.array(["s"] * n, object), "race_id": np.array(race), "runner_id": np.arange(n) + 1,
            "trap": np.array(trap, float), "mu": np.array(mu, float), "sd": np.array(sd, float),
            "pr": np.array(pr, float), "pw": np.array(pw, float), "tr": np.ones(n) if tr is None else np.array(tr)}


def test_crossing_and_crowding():
    # race 1: traps 1, 2, 4; trap 1 runs wide, trap 2 hugs the rails; trap 4 has no early rating
    d = _field([1, 1, 1], [1, 2, 4], [100.0, 100.5, np.nan], [1.0, 1.0, 1.0], [0.1, 0.8, 0.2], [0.7, 0.1, 0.5])
    _, f = S2.features(d, delta=1.0, k=1.0)
    g = lambda n: f[f"sh2__{n}"]  # noqa: E731
    assert g("conf_in")[1] == pytest.approx(0.7 * 0.8)               # inside neighbour wide x me on the rails
    assert g("conf_out")[0] == pytest.approx(0.7 * 0.8)              # me wide x outside neighbour on the rails
    assert g("line_exp")[0] == pytest.approx(0.6) and g("line_vs_draw")[0] == pytest.approx(0.6 + 1.0)
    s = np.sqrt(2.0)
    p = norm.cdf((1.0 + 0.5) / s) - norm.cdf((-1.0 + 0.5) / s)       # P(|e1 - e2| < 1), gap -0.5
    assert g("crowd")[0] == pytest.approx(p) and g("crowd_nb")[1] == pytest.approx(p)
    assert g("race_crowd")[0] == pytest.approx(p) and g("interf")[0] == pytest.approx(p * 0.7 * 0.8)
    assert g("gap_faster")[0] == pytest.approx(0.5) and np.isnan(g("gap_slower")[0])
    assert g("gap_near")[1] == pytest.approx(0.5) and np.isnan(g("crowd")[2])   # no rating: unknown
    assert g("n_near_top")[0] == 1


def test_lone_dog_ties_and_chunks():
    d = _field([1, 2, 2, 3, 3, 3], [3, 1, 6, 1, 2, 3], [100, 99, 99, 101, 100, 99], [1] * 6, [0.1] * 6, [0.1] * 6)
    _, f = S2.features(d, 0.5, 1.0)
    assert f["sh2__crowd"][0] == 0 and np.isnan(f["sh2__gap_near"][0]) and f["sh2__conf_in"][0] == 0
    assert f["sh2__gap_near"][1] == 0 and f["sh2__gap_slower"][1] == 0 and np.isnan(f["sh2__gap_faster"][1])
    assert np.isnan(f["sh2__gap_near2"][1])                           # traps 1 and 6: no rival within 2 traps
    _, f1 = S2.features(d, 0.5, 1.0, chunk=1)                         # one race per chunk: same values
    for n in S2.FEATURES:
        np.testing.assert_allclose(f[n], f1[n], equal_nan=True)


def _prepare(con):
    build_gbgb(con)
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)
    build.build(con, tables=["bayes_early", "bayes_rates"], log=lambda *a: None)


def harness_fn(con, inp, race_ids):
    d = S2.load(con, inp.events, race_ids)
    ids, f = S2.features(d, 1.0, 1.0)
    return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
             *[None if np.isnan(f[k][i]) else round(float(f[k][i]), 9) for k in S2.FEATURES])
            for i in range(len(ids["race_id"]))]


def test_as_at_on_synthetic_gbgb(synthetic):  # noqa: F811
    _prepare(synthetic)
    rows = harness_fn(synthetic, asat.full_inputs(synthetic, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert len(rows) and len(rows[0]) == 2 + len(S2.FEATURES)
    assert asat.check(synthetic, harness_fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
