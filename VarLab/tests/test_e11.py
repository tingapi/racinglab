"""E11 shrunk event rates: the decayed counts use earlier days only, fewer runs shrink more, field shares and ranks, the
as-at harness on the synthetic GBGB source, and a source without sectionals or comments builds only what it can."""
import numpy as np
import pytest
from varlab import asat, canonical, comments, geometry, measures, speed_par
from varlab.features import e11

from conftest import TROTS, build_gbgb


def test_decay_earlier_days_only():
    key = np.array([1, 1, 1, 1, 2])
    day = np.array([0, 0, 10, 20, 0])
    y = np.array([1.0, 0.0, 1.0, 0.0, 1.0])
    e = np.full(5, 0.5)
    v = np.array([True, True, True, False, True])
    A, E = e11.decay(key, day, y, e, v, 10.0)
    assert A.tolist()[:2] == [0.0, 0.0] and A[4] == 0.0          # same day and other keys never count
    assert A[2] == pytest.approx(0.5) and E[2] == pytest.approx(0.5)  # one half-life later
    assert A[3] == pytest.approx(0.5 * 0.5 + 1 * 0.5) and E[3] == pytest.approx(1.0 * 0.25 + 0.5 * 0.5)


def test_fewer_runs_shrink_more():
    a = e11.PARAMS["win"][0]
    few, many = (a + 2) / (a + 3 / 6), (a + 20) / (a + 30 / 6)    # 2 from 3 and 20 from 30 at 1 / 6
    assert 1 < few < many


def test_field_share_and_rank():
    share, rank = e11.field_rel(np.array([1, 1, 1, 2, 2]), np.array([0.2, 0.5, 0.3, 0.1, 0.4]))
    np.testing.assert_allclose(share, [0.2, 0.5, 0.3, 0.2, 0.8])
    assert rank.tolist() == [3, 1, 2, 2, 1]


def _prepare(con):
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)


def test_as_at_on_synthetic_gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    caps = frozenset(canonical.supplied(synthetic))
    ids, f, skipped = e11.compute(synthetic, e11.TBL, "canon.event", "meas.feat", [2, 3, 4, 5], caps)
    assert len(ids["race_id"]) and set(f) == set(e11.FEATURES) and not skipped
    assert all(np.isfinite(v).all() for v in f.values())
    assert asat.check(synthetic, e11.harness_fn(e11.TBL, caps), "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


def test_only_what_the_source_supplies(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    want = e11.events_for(caps)
    assert "win" in want and "sectionals" not in caps and "led_early" not in want
    names = {e["name"] for e in e11.catalog(e11.TBL, caps)}
    ids, f, skipped = e11.compute(trots, e11.TBL, "canon.event", "meas.feat", [902, 903], caps)
    assert set(f) == names and all(n.split("__")[1] in want for n in names)
    assert ("br__led_early__*", {"sectionals"}) in skipped
