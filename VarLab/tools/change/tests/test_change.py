"""E13 prototype (tools/change): decayed grade-level sums use earlier days only, the dog kernel (trap move, trainer
spell, weight trend, same-day runs never count), and the as-at harness on the synthetic GBGB source."""
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "tests"))
import change as CH  # noqa: E402
from conftest import build_gbgb, synthetic  # noqa: E402,F401
from varlab import asat, comments, geometry, measures, speed_par  # noqa: E402


def test_decayed_query_earlier_days_only():
    hkey = np.array([1, 1, 1, 2], np.int64)
    hday = np.array([0, 10, 20, 0], np.int64)
    hval = np.array([1.0, 2.0, 4.0, 8.0])
    qkey = np.array([1, 1, 1, 2, 3], np.int64)
    qday = np.array([0, 10, 30, 5, 50], np.int64)
    S, W = CH.decayed_query(hkey, hday, hval, qkey, qday, np.log(2) / 10)
    assert S[0] == 0 and W[0] == 0                                  # nothing before day 0
    assert S[1] == pytest.approx(0.5) and W[1] == pytest.approx(0.5)  # day 0 only, one half-life back; day 10 excluded
    assert S[2] == pytest.approx(1 * 0.125 + 2 * 0.25 + 4 * 0.5)
    assert S[3] == pytest.approx(8 * 0.5 ** 0.5) and S[4] == 0       # other keys never mix


def _rows(rows):
    cols = ["race_id", "runner_id", "day", "target", "is_race", "venue_id", "distance_m", "grade_raw", "start_pos",
            "trainer_id", "weight_kg", "spn", "lap_m", "hare", "mu"]
    return {c: np.array([r[i] for r in rows], dtype=object if c in ("grade_raw", "hare") else None)
            for i, c in enumerate(cols)}


def test_dog_kernel():
    # one dog: races on days 0, 10, 20 (trap 1, 1, 3; trainer 5, 5, 7), a trial on day 25, a race the target day 30
    # (must not count), target on day 30 from trap 6 with trainer 7
    rows = [(1, 9, 0, False, True, 1, 480.0, "A3", 1, 5, 30.0, 100.0, 400.0, "outside", np.nan),
            (2, 9, 10, False, True, 1, 480.0, "A3", 1, 5, 30.5, 101.0, 400.0, "outside", np.nan),
            (3, 9, 20, False, True, 2, 270.0, "D2", 3, 7, 31.0, 99.0, 380.0, "inside", np.nan),
            (4, 9, 25, False, False, 2, 270.0, "", 2, 7, 31.4, np.nan, 380.0, "inside", np.nan),
            (6, 9, 30, True, True, 1, 480.0, "A2", 6, 7, np.nan, np.nan, np.nan, None, 101.0),
            (5, 9, 30, False, True, 1, 480.0, "A2", 6, 7, 32.0, 100.0, 400.0, "outside", np.nan)]
    d = _rows(rows)
    races = {"race_id": np.array([1, 2, 3]), "venue_id": np.array([1, 1, 2]),
             "grade_raw": np.array(["A3", "A3", "D2"], object), "day": np.array([0, 10, 20]),
             "mu": np.array([100.0, 100.5, 99.0]), "n": np.array([6, 6, 6])}
    venue = {"venue_id": np.array([1]), "day": np.array([30]), "lap_m": np.array([400.0]),
             "hare": np.array(["outside"], object)}
    ids, f = CH.features(d, races, venue, {}, {})
    assert ids["race_id"].tolist() == [6]
    g = {k: v[0] for k, v in f.items()}
    assert g["cc__trp_move"] == 3 and g["cc__zone_change"] == 1 and g["cc__first_trp"] == 1
    assert g["cc__dst_ratio"] == pytest.approx(480 / 270 - 1) and g["cc__dst_band_step"] == 1
    assert g["cc__trn_runs_with"] == 1 and g["cc__trn_days_with"] == 10 and g["cc__new_trn_first3"] == 1
    assert g["cc__trn_changes_365d"] == 1
    assert g["cc__wt_step"] == pytest.approx(0.4)                    # trial weight 31.4 after 31.0; day 30 not used
    assert g["cc__lap_change"] == pytest.approx(20) and g["cc__hare_change"] == 1
    assert g["cc__grd_num_step"] == 0                                # last race at another track and letter
    assert np.isfinite(g["cc__grd_level"]) and g["cc__rating_vs_grade"] == pytest.approx(101.0 - g["cc__grd_level"])


def _prepare(con):
    build_gbgb(con)
    for m in (measures.build, geometry.build, speed_par.build, comments.build, comments.combine):
        m(con, log=lambda *a: None)
    con.execute("UPDATE canon.event SET grade_raw = 'A' || (race_id % 3 + 1), weight_kg = 30 + runner_id / 10")
    con.execute("CREATE TABLE fs AS SELECT source, race_id, runner_id, 100 + runner_id / 7 AS bys__mu "
                "FROM canon.event")


def harness_fn(con, inp, race_ids):
    d, races, venue = CH.load(con, inp.events, inp.runs, race_ids, speed="fs")
    ids, f = CH.features(d, races, venue, {}, {})
    return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
             *[None if np.isnan(f[k][i]) else round(float(f[k][i]), 9) for k in CH.FEATURES])
            for i in range(len(ids["race_id"]))]


def test_as_at_on_synthetic_gbgb(synthetic):  # noqa: F811
    _prepare(synthetic)
    rows = harness_fn(synthetic, asat.full_inputs(synthetic, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert len(rows) and len(rows[0]) == 2 + len(CH.FEATURES)
    assert asat.check(synthetic, harness_fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []
