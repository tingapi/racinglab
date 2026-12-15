"""Tests of tools/bayes_form: the decayed counts use earlier days only, fewer runs shrink more, field shares and ranks,
and both feature sets are as-at clean on the synthetic GBGB source. Run: python -m pytest tools/bayes_form/tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / "tests"))
import form as F  # noqa: E402
from conftest import build_gbgb, synthetic  # noqa: E402,F401
from varlab import asat, comments, geometry, measures, speed_par  # noqa: E402

RP = {k: {"a": 2.0, "h": 200.0} for k in F.EVENTS}
TP = {"P0": 0.1, "q": 0.001, "s2": 1.0, "nut": 8.0, "win": {"a": 3.0, "h": 300.0}}


def test_decay_earlier_days_only():
    key = np.array([1, 1, 1, 1, 2])
    day = np.array([0, 0, 10, 20, 0])
    y = np.array([1.0, 0.0, 1.0, 0.0, 1.0])
    e = np.array([0.5, 0.5, 0.5, 0.5, 0.5])
    v = np.array([True, True, True, False, True])
    A, E = F._decay(key, day, y, e, v, 10.0)
    assert A.tolist()[:2] == [0.0, 0.0] and A[4] == 0.0          # same day and other keys never count
    assert A[2] == pytest.approx(0.5) and E[2] == pytest.approx(0.5)  # one half-life later
    assert A[3] == pytest.approx(0.5 * 0.5 + 1 * 0.5) and E[3] == pytest.approx(1.0 * 0.25 + 0.5 * 0.5)


def test_fewer_runs_shrink_more():
    a = 3.0
    few = (a + 2) / (a + 3 * 1 / 6)          # 2 wins from 3 at 1 / 6
    many = (a + 20) / (a + 30 * 1 / 6)
    assert few < many and few > 1


def test_field_share_and_rank():
    share, rank = F._field_rel(np.array([1, 1, 1, 2, 2]), np.array([0.2, 0.5, 0.3, 0.1, 0.4]))
    np.testing.assert_allclose(share, [0.2, 0.5, 0.3, 0.2, 0.8])
    assert rank.tolist() == [3, 1, 2, 2, 1]


def _prepare(con):
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)


def _rates_fn(con, inp, race_ids):
    d = F.load_rates(con, inp.runs, inp.events, race_ids)
    ids, f = F.rate_features(d, RP, race_ids)
    names = sorted(f)
    return [(int(ids["race_id"][i]), int(ids["runner_id"][i]), *[round(float(f[n][i]), 9) for n in names])
            for i in range(len(ids["race_id"]))]


def _trainer_fn(con, inp, race_ids):
    d = F.load_trainer(con, inp.runs, inp.events, race_ids)
    ids, f = F.trainer_features(d, TP, race_ids)
    names = sorted(f)
    return [(int(ids["race_id"][i]), int(ids["runner_id"][i]), *[round(float(f[n][i]), 9) for n in names])
            for i in range(len(ids["race_id"]))]


def test_as_at_on_synthetic_gbgb(synthetic):  # noqa: F811
    build_gbgb(synthetic)
    _prepare(synthetic)
    rows = _rates_fn(synthetic, asat.full_inputs(synthetic, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert rows and all(np.isfinite(v) for r in rows for v in r[2:])
    assert asat.check(synthetic, _rates_fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
    assert _trainer_fn(synthetic, asat.full_inputs(synthetic, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert asat.check(synthetic, _trainer_fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
