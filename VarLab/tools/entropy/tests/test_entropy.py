"""E15 prototype (tools/entropy): entropy, Herfindahl, ratio to max on hand-made fields (uniform, a favourite, a
missing price, a lone dog), market vs E9, and the as-at harness on the synthetic GBGB source."""
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "tests"))
import entropy as E  # noqa: E402
from conftest import build_gbgb, synthetic  # noqa: E402,F401
from varlab import asat, comments, geometry, measures, speed_par  # noqa: E402
from varlab.features import build  # noqa: E402


def _d(race, ps, pe, pm):
    n = len(race)
    return {"source": np.array(["s"] * n, object), "race_id": np.array(race), "runner_id": np.arange(n) + 1,
            "p_s": np.array(ps, float), "p_e": np.array(pe, float), "p_m": np.array(pm, float)}


def test_uniform_favourite_and_missing():
    # race 1: four equal dogs (E9 unnormalised: x2); race 2: a favourite, one unpriced runner
    d = _d([1, 1, 1, 1, 2, 2, 2], [.5, .5, .5, .5, .6, .3, .1], [.25] * 4 + [.2, .2, .6],
           [.25] * 4 + [.5, .5, np.nan])
    _, f = E.features(d)
    g = lambda n: f[f"ent__{n}"]  # noqa: E731
    assert g("s_h")[0] == pytest.approx(np.log(4)) and g("s_hn")[0] == pytest.approx(1.0)
    assert g("s_hhi")[0] == pytest.approx(0.25) and g("s_margin")[0] == pytest.approx(0)
    assert (g("s_top")[:4] == 1).all() and g("s_ratio")[0] == pytest.approx(1)
    h = -(.6 * np.log(.6) + .3 * np.log(.3) + .1 * np.log(.1))
    assert g("s_h")[4] == pytest.approx(h) and g("s_hn")[5] == pytest.approx(h / np.log(3))
    assert g("s_hhi")[6] == pytest.approx(.36 + .09 + .01) and g("s_margin")[4] == pytest.approx(.3)
    assert g("s_ratio")[5] == pytest.approx(.5) and g("s_lratio")[6] == pytest.approx(np.log(1 / 6))
    assert g("s_top")[4] == 1 and g("s_top")[5] == 0
    assert g("s_lp_hn")[5] == pytest.approx(np.log(.3) * h / np.log(3))
    assert g("e_top")[6] == 1 and g("e_pmax")[4] == pytest.approx(.6)
    # market: two priced runners at evens; the unpriced one has no dog values but the race values
    assert g("m_h")[6] == pytest.approx(np.log(2)) and np.isnan(g("m_ratio")[6])
    # market vs E9 on the priced pair: E9 renormalised to 2/3, 1/3
    q = np.array([2 / 3, 1 / 3])
    assert g("ms_dh")[4] == pytest.approx(np.log(2) + (q * np.log(q)).sum())
    assert g("ms_kl")[5] == pytest.approx((.5 * np.log(.5 / q)).sum())
    assert g("ms_kl")[0] == pytest.approx(0) and g("ms_dhhi")[0] == pytest.approx(0)


def test_lone_dog_and_no_source():
    d = _d([7, 8, 8], [1.0, .5, .5], [1.0, np.nan, np.nan], [np.nan] * 3)
    _, f = E.features(d)
    assert f["ent__s_h"][0] == 0 and np.isnan(f["ent__s_hn"][0]) and np.isnan(f["ent__s_margin"][0])
    assert f["ent__s_top"][0] == 1 and f["ent__s_hhi"][0] == 1
    assert np.isnan(f["ent__e_h"][1]) and np.isnan(f["ent__e_ratio"][2])
    assert np.isnan(f["ent__m_h"]).all() and np.isnan(f["ent__ms_kl"]).all()
    assert len(E.FEATURES) == len(set(E.FEATURES)) == 34


def harness_fn(con, inp, race_ids):
    d = E.load(con, inp.events, race_ids, sources={"m": None})
    ids, f = E.features(d)
    return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
             *[None if np.isnan(f[k][i]) else round(float(f[k][i]), 9) for k in E.FEATURES])
            for i in range(len(ids["race_id"]))]


def test_as_at_on_synthetic_gbgb(synthetic):  # noqa: F811
    build_gbgb(synthetic)
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(synthetic, log=lambda *a: None)
    build.build(synthetic, tables=["bayes_speed", "bayes_early"], log=lambda *a: None)
    rows = harness_fn(synthetic, asat.full_inputs(synthetic, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert len(rows) and len(rows[0]) == 2 + len(E.FEATURES)
    assert any(r[2] is not None for r in rows)
    assert asat.check(synthetic, harness_fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
