"""E4: race shape, head to head, match-up: hand values, crowding, and the as-at harness on both synthetic sources."""
import numpy as np
import pytest

from varlab import asat, canonical, comments, speed_par, geometry, measures
from varlab.features import build, e4
from conftest import TROTS, build_gbgb


def _prepare(con):
    measures.build(con, log=lambda *a: None)
    geometry.build(con, log=lambda *a: None)
    speed_par.build(con, log=lambda *a: None)
    comments.build(con, log=lambda *a: None)
    comments.combine(con, log=lambda *a: None)
    build.build(con, tables=[t for t in build.e1.tables()], log=lambda *a: None)


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    return synthetic


@pytest.mark.parametrize("tbl", e4.tables())
def test_as_at_on_synthetic_gbgb(gbgb, tbl):
    caps = frozenset(canonical.supplied(gbgb))
    assert asat.check(gbgb, e4.harness_fn(tbl, caps), "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


@pytest.mark.parametrize("tbl", e4.tables())
def test_as_at_on_synthetic_trots(trots, tbl):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    assert asat.check(trots, e4.harness_fn(tbl, caps), "canon.event", [902, 903, 904], runs="meas.feat") == []


def test_head_to_head_by_hand(gbgb):
    """Race 5 (day D+1): dogs 1 and 3. Day D: they met in race 2 (dog 1 2nd, dog 3 3rd of 3)."""
    ids, f, _ = e4.compute(gbgb, "h2h", "canon.event", "meas.feat", [5], frozenset(canonical.supplied(gbgb)))
    row = {int(r): i for i, r in enumerate(ids["runner_id"])}
    i1, i3 = row[1], row[3]
    assert f["h2h__meetings__all"][i1] == 1 and f["h2h__opp_met__all"][i1] == 1
    assert f["h2h__beat_share__all"][i1] == 1.0 and f["h2h__beat_share__all"][i3] == 0.0
    assert f["h2h__nfp_diff__all"][i1] == pytest.approx(0.0 - (-0.5))
    ids, f, _ = e4.compute(gbgb, "h2h", "canon.event", "meas.feat", [2], frozenset(canonical.supplied(gbgb)))
    assert np.all(f["h2h__meetings__all"] == 0) and np.all(np.isnan(f["h2h__beat_share__all"]))  # nothing before D


def test_match_up_counts_past_opponents(gbgb):
    ids, f, _ = e4.compute(gbgb, "mup", "canon.event", "meas.feat", [5], frozenset(canonical.supplied(gbgb)))
    row = {int(r): i for i, r in enumerate(ids["runner_id"])}
    # dog 1 on day D: race 2 (opponents 2, 3) and race 4 (opponent 2): 3 opponents; dog 3: race 2 only (race 3 solo)
    assert f["mup__opponents__n__all"][row[1]] == 3 and f["mup__opponents__n__all"][row[3]] == 2


def test_crowd_risk_by_hand(monkeypatch):
    """Three runners in traps 1, 2, 4: a wide runner (line 2) drawn inside a railer (line 0) with equal early pace
    is a crossing; the railer outside a wider runner is not; trap 3 empty halves the 2-4 pair's risk."""
    d = {"source": np.array(["s"] * 3, object), "race_id": np.array([1, 1, 1]), "runner_id": np.array([1, 2, 3]),
         "start_pos": np.array([1.0, 2.0, 4.0]), "ep": np.array([100.0, 100.0, 100.0]),
         "lp": np.array([2.0, 0.0, 1.0]), "led": np.array([0.1, 0.2, 0.3]), "slow": np.array([0.1, 0.5, 0.2]),
         "tre": np.array([0.4, 0.4, 0.4]), "gapq": np.array([1.0, 0.5, 0.0]), "speed_par": np.array([101.0, 99.0, 100.0])}
    monkeypatch.setattr(e4, "_field", lambda con, events, race_ids, caps: (d, set(e4.SHAPE_IN)))
    caps = frozenset({"start", "sectionals", "comments"})
    ids, f, _ = e4.compute_shape(None, "ev", "runs", None, caps)
    assert f["shp__crowd_risk"].tolist() == pytest.approx([2.0, 2.0, 0.0])   # pair 1-2 crosses (2 > 0); 2-4 doesn't
    assert f["shp__race_crowd"][0] == pytest.approx(2.0)
    assert f["shp__in_nb_lp"][2] == 0.0 and np.isnan(f["shp__in_nb_lp"][0])
    assert f["shp__style_vs_draw"].tolist() == pytest.approx([2.0 - 0.0, 0.0 - 2 / 3, 1.0 - 2.0])
    assert f["shp__speed_par_rank"].tolist() == pytest.approx([0.0, 1.0, 0.5])
    assert f["shp__risk_x_traffic_loss"].tolist() == pytest.approx([2.0, 1.0, 0.0])


def test_leaky_shape_is_caught(gbgb, monkeypatch):
    """A race-shape input read from today's own result (finish position) must fail the harness."""
    orig = e4._field

    def leaky(con, events, race_ids, caps):
        d, have = orig(con, events, race_ids, caps)
        pos = con.execute(f"SELECT finish_pos FROM {events} WHERE race_kind = 'race'"
                          f"{e4._ids_sql(race_ids)} ORDER BY race_id, start_pos, runner_id").fetchnumpy()["finish_pos"]
        pos = pos.astype(float)
        d["speed_par"] = -np.asarray(pos.filled(np.nan) if np.ma.isMaskedArray(pos) else pos, float)
        return d, have | {"speed_par"}
    monkeypatch.setattr(e4, "_field", leaky)
    caps = frozenset(canonical.supplied(gbgb))
    assert asat.check(gbgb, e4.harness_fn("shp", caps), "canon.event", [2, 5], runs="meas.feat") != []
