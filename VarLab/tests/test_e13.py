"""E13 change of circumstance: decayed sums use earlier days only, the dog kernel (distance and weight from earlier
days; bad weights ignored), a grade with no history takes the prior, and the as-at harness on the synthetic GBGB
source (today's weight never changes a feature)."""
import numpy as np
import pytest
from varlab import asat, canonical, comments, geometry, measures, speed_par
from varlab.features import build, e13

from conftest import build_gbgb


def test_decayed_query_earlier_days_only():
    hkey = np.array([1, 1, 1, 2], np.int64)
    hday = np.array([0, 10, 20, 0], np.int64)
    hval = np.array([1.0, 2.0, 4.0, 8.0])
    qkey = np.array([1, 1, 1, 2, 3], np.int64)
    qday = np.array([0, 10, 30, 5, 50], np.int64)
    S, W = e13.decayed_query(hkey, hday, hval, qkey, qday, np.log(2) / 10)
    assert S[0] == 0 and W[0] == 0                                    # nothing before day 0
    assert S[1] == pytest.approx(0.5) and W[1] == pytest.approx(0.5)  # day 0 only, one half-life back; day 10 excluded
    assert S[2] == pytest.approx(1 * 0.125 + 2 * 0.25 + 4 * 0.5)
    assert S[3] == pytest.approx(8 * 0.5 ** 0.5) and S[4] == 0       # other keys never mix


def _rows(rows):
    cols = ["race_id", "runner_id", "day", "target", "is_race", "venue_id", "distance_m", "grade_raw", "weight_kg",
            "spn", "mu"]
    d = {c: np.array([r[i] for r in rows], dtype=object if c == "grade_raw" else None) for i, c in enumerate(cols)}
    d["source"] = np.array(["s"] * len(rows), object)
    return d


def _dog():
    # one dog: races on days 0, 10, 20 (480, 480, 270 m), a trial on day 25, a race on the target day 30 (must not
    # count), the target on day 30 at 480 m. Weights 30.0, 30.5, 31.0, 31.4 (trial); 0 on day 20 would be missing
    rows = [(1, 9, 0, False, True, 1, 480.0, "A3", 30.0, 100.0, np.nan),
            (2, 9, 10, False, True, 1, 480.0, "A3", 30.5, 101.0, np.nan),
            (3, 9, 20, False, True, 2, 270.0, "D2", 31.0, 99.0, np.nan),
            (4, 9, 25, False, False, 2, 270.0, "", 31.4, np.nan, np.nan),
            (6, 9, 30, True, True, 1, 480.0, "A2", np.nan, np.nan, 101.0),
            (5, 9, 30, False, True, 1, 480.0, "A2", 32.0, 100.0, np.nan)]
    races = {"race_id": np.array([1, 2, 3]), "venue_id": np.array([1, 1, 2]),
             "grade_raw": np.array(["A3", "A3", "D2"], object), "day": np.array([0, 10, 20]),
             "mu": np.array([100.0, 100.5, 99.0]), "n": np.array([6, 6, 6])}
    return rows, races


def test_dog_kernel():
    rows, races = _dog()
    ids, f = e13.features(_rows(rows), races, {}, {})
    assert ids["race_id"].tolist() == [6] and set(f) == set(e13.FEATURES)
    g = {k: v[0] for k, v in f.items()}
    assert g["cc__dst_ratio"] == pytest.approx(480 / 270 - 1) and g["cc__dst_band_step"] == 1
    assert g["cc__n_at_band"] == 2 and g["cc__first_band"] == 0
    assert g["cc__band_sp_gap"] == pytest.approx(2 / 5 * (100.5 - 100.0))
    assert g["cc__wt_step"] == pytest.approx(0.4)                    # trial weight 31.4 after 31.0; day 30 not used
    assert g["cc__wt_sd"] == pytest.approx(np.std([30.0, 30.5, 31.0, 31.4], ddof=1))
    assert g["cc__grd_num_step"] == 0                                # last race at another track and letter
    assert g["cc__grd_level_n"] == 0                                 # no earlier A2 race at track 1
    assert np.isfinite(g["cc__grd_level"]) and g["cc__rating_vs_grade"] == pytest.approx(101.0 - g["cc__grd_level"])
    assert g["cc__track_level"] == pytest.approx(
        (100.0 * 0.5 ** (30 / 365) + 100.5 * 0.5 ** (20 / 365)) / (0.5 ** (30 / 365) + 0.5 ** (20 / 365))
        - e13.SLOPE_DEFAULT * 3)


def test_bad_weights_and_no_history():
    rows, races = _dog()
    rows = [r[:8] + ((np.nan if r[0] == 3 else r[8]),) + r[9:] for r in rows]   # a 0 / typo weight is loaded as NULL
    ids, f = e13.features(_rows(rows), races, {}, {})
    assert f["cc__wt_step"][0] == pytest.approx(31.4 - 30.5)
    # a debut: no history, the grade level is the prior (par 100 with nothing known)
    ids, f = e13.features(_rows([rows[4]]), {k: v[:0] for k, v in races.items()}, {}, {})
    assert f["cc__grd_level"][0] == pytest.approx(100.0) and np.isnan(f["cc__dst_ratio"][0])
    assert np.isnan(f["cc__wt_dev"][0]) and np.isnan(f["cc__grd_step"][0])


def _prepare(con):
    build_gbgb(con)
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)
    con.execute("UPDATE canon.event SET grade_raw = 'A' || (race_id % 3 + 1), weight_kg = 30 + runner_id / 10")
    build.build(con, tables=["bayes_speed"], log=lambda *a: None)


def test_as_at_on_synthetic_gbgb(synthetic):
    _prepare(synthetic)
    caps = frozenset(canonical.supplied(synthetic))
    assert "weights" in caps
    races = [2, 3, 4, 5]
    ids, f, skipped = e13.compute(synthetic, e13.TBL, "canon.event", "meas.feat", races, caps)
    assert len(ids["race_id"]) and set(f) == set(e13.FEATURES) and not skipped
    assert np.isfinite(f["cc__wt_dev"]).any() and np.isfinite(f["cc__grd_level"]).all()
    fn = e13.harness_fn(e13.TBL, caps)
    assert asat.check(synthetic, fn, "canon.event", races, runs="meas.feat") == []
    # today's weight is a result: changing it on the target races changes nothing
    full = asat.full_inputs(synthetic, "canon.event", "meas.feat")
    before = sorted(fn(synthetic, full, [5]), key=repr)
    synthetic.execute("UPDATE canon.event SET weight_kg = weight_kg + 5 WHERE race_id = 5")
    assert before and sorted(fn(synthetic, full, [5]), key=repr) == before


def test_skips_without_weights_or_e9(synthetic):
    _prepare(synthetic)
    caps = frozenset(canonical.supplied(synthetic)) - {"weights"}
    ids, f, skipped = e13.compute(synthetic, e13.TBL, "canon.event", "meas.feat", [2], caps)
    assert set(f) == set(e13.FEATURES) - set(e13.WEIGHT) and skipped == [("cc__wt_*", {"weights"})]
    assert {c["name"] for c in e13.catalog(e13.TBL, caps)} == set(e13.FEATURES) - set(e13.WEIGHT)
    synthetic.execute("DROP TABLE feat.bayes_speed")
    ids, f, skipped = e13.compute(synthetic, e13.TBL, "canon.event", "meas.feat", [2], caps)
    assert not ids and skipped[0][0] == "cc__*"
