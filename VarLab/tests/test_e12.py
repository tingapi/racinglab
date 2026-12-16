"""E12 trainer form: the as-at harness on the synthetic GBGB source, a filter with no surprises keeps the prior, and
nothing is built for a source without trainers."""
import numpy as np
from varlab import asat, canonical, comments, geometry, measures, speed_par
from varlab.features import e12

from conftest import build_gbgb


def _prepare(con):
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)


def test_prior_without_surprises():
    d = {"key": np.array([1, 1, 2], np.int64), "day": np.array([0, 5, 0], np.int64),
         "zv": np.array([np.nan, np.nan, 1.0])}
    r = e12.run(d, e12.PARAMS)
    assert r["form"][1] == 0.0 and r["runs"][1] == 0
    assert r["form_sd"][1] ** 2 > e12.PARAMS["P0"]                     # drift widens the prior over 5 days


def test_as_at_on_synthetic_gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    caps = frozenset(canonical.supplied(synthetic))
    assert "conn.trainer" in caps
    ids, f, _ = e12.compute(synthetic, e12.TBL, "canon.event", "meas.feat", [2, 3, 4, 5], caps)
    assert len(ids["race_id"]) and set(f) == set(e12.FEATURES)
    assert all(np.isfinite(v).all() for v in f.values())
    assert asat.check(synthetic, e12.harness_fn(e12.TBL, caps), "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


def test_nothing_without_trainers():
    caps = frozenset({"core"})
    assert e12.catalog(e12.TBL, caps) == []
    ids, f, skipped = e12.compute(None, e12.TBL, "canon.event", "meas.feat", [1], caps)
    assert not ids and skipped == [("btf__*", {"conn.trainer"})]
