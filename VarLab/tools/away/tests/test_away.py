"""E16 prototype (tools/away): the early day allowance (others only, shrunk), the change term (none: E10's filter
exactly; a track change widens sd and weighs the run less), the first-bend features, and the as-at harness on the
synthetic GBGB source."""
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "tests"))
import away_par as A  # noqa: E402
from conftest import build_gbgb, synthetic  # noqa: E402,F401
from varlab import asat, comments, geometry, measures, speed_par  # noqa: E402
from varlab.features import e10  # noqa: E402

P = {**e10.PARAMS, "c_trk": 0.0, "c_dst": 0.0}


def test_allowance_others_only():
    # dogs 1-3 each ran 100 on days 0 and 1 at venue 7 (rated 100 from day 2: 1.5 runs needed); on day 2 they run
    # 99, 99, 98 (a slow day)
    dog = np.repeat([1, 2, 3], 3)
    day = np.tile([0, 1, 2], 3)
    venue = np.full(9, 7)
    e = np.array([100, 100, 99, 100, 100, 99, 100, 100, 98.0])
    a, v2 = A._allow(dog, day, venue, np.ones(9, bool), e)
    x = 100 / np.array([99, 99, 98.0]) - 1                         # each run's implied allowance
    assert a[2] == pytest.approx((x[1] + x[2]) / (2 + A.K_E))      # dog 1: the other two only
    assert a[8] == pytest.approx((x[0] + x[1]) / (2 + A.K_E))
    assert a[0] == 0 and a[4] == 0 and v2[0] == 100                 # days 0-1: nobody rated yet
    assert v2[2] == pytest.approx(99 * (1 + a[2])) and a[2] > 0


def _rows(geo, trk, x):
    n = len(x)
    return dict(dog=np.ones(n, np.int64), day=np.arange(n, dtype=np.int64), x=np.array(x, float),
                kappa=np.ones(n), fit=np.ones(n, np.bool_), geo=np.array(geo, np.int64), trk=np.array(trk, np.int64))


def _f(r, p):
    return A._filter(r["dog"], r["day"], r["x"], r["kappa"], r["fit"], r["geo"], r["trk"], p["m0"], p["P0"], p["q"],
                     p["s2"], p["nu0"], p["nut"], p["c_trk"], p["c_dst"])


def test_change_term():
    r = _rows([1, 1, 1, 2, 2, 3], [1, 1, 1, 2, 2, 2], [101, 102, 101, 98, 99, 100])
    m0, P0, phi0, n0, kind0, ll0, _ = _f(r, P)
    ref = e10._filter(r["dog"], r["day"], r["x"], r["kappa"], r["fit"], P["m0"], P["P0"], P["q"], P["s2"],
                      P["nu0"], P["nut"])
    np.testing.assert_allclose(m0, ref[0]) and np.testing.assert_allclose(P0, ref[1])
    assert ll0 == pytest.approx(ref[4])
    assert list(kind0) == [0, 0, 0, 1, 0, 2]                         # track change at row 3, distance at row 5
    p = {**P, "c_trk": 2.0, "c_dst": 0.5}
    m1, P1, *_ = _f(r, p)
    assert P1[3] == pytest.approx(P0[3] + 2.0) and P1[2] == pytest.approx(P0[2])
    assert P1[5] > P0[5]
    assert m1[4] < m0[4]                                             # the run elsewhere (98) counts for more
    rs = _rows([1] * 6, [1] * 6, [101, 102, 101, 98, 99, 100])       # no change: the term does nothing
    np.testing.assert_allclose(_f(rs, p)[0], _f(rs, P)[0])


def test_bend_features():
    d = {"race_id": np.array([1, 1, 2, 2]), "runner_id": np.array([1, 2, 3, 4]), "target": np.ones(4, bool),
         "source": np.array(["s"] * 4, object), "trap": np.array([1, 2, 1, 2.0])}
    r = {"mu": np.array([101, 100, 101, 100.0]), "sd_post": np.ones(4), "sd_noise": np.ones(4),
         "sd_pred": np.ones(4) * 1.4, "n_runs": np.ones(4) * 5, "new_trk": np.zeros(4), "new_dst": np.zeros(4)}
    _, f = A.features(d, r, 1.0, np.array([100, 100, np.nan, np.nan]))
    assert f["bea__gap_bend_m"][0] == pytest.approx(1.0) and f["bea__gap_out_m"][0] == pytest.approx(1.0)
    assert f["bea__gap_in_m"][1] == pytest.approx(-1.0)
    assert f["bea__p_lead_short"][0] == pytest.approx(f["bea__p_lead"][0] * 0.8)
    assert np.isnan(f["bea__gap_bend_m"][2]) and np.isfinite(f["bea__p_lead"][2])
    assert len(A.FEATURES) == len(set(A.FEATURES)) == 23


def harness_fn(con, inp, race_ids):
    runs2 = A.runs_v2(con, inp.runs)
    d = A.load(con, runs2, inp.events, race_ids)
    r = A.run(d, {**e10.PARAMS, "c_trk": 1.0, "c_dst": 0.5})
    i = e10._targets(d)
    ids, f = A.features(d, r, 1.0, np.full(len(i), 80.0))
    return [(int(ids["race_id"][k]), int(ids["runner_id"][k]),
             *[None if not np.isfinite(f[c][k]) else round(float(f[c][k]), 9) for c in A.FEATURES])
            for k in range(len(ids["race_id"]))]


def test_as_at_on_synthetic_gbgb(synthetic):  # noqa: F811
    build_gbgb(synthetic)
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(synthetic, log=lambda *a: None)
    rows = harness_fn(synthetic, asat.full_inputs(synthetic, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert len(rows) and len(rows[0]) == 2 + len(A.FEATURES)
    assert asat.check(synthetic, harness_fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
