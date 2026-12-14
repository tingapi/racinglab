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


def _shape_loop(rid, trap, g):
    """The original per-race loop (replaced 2026-12-14 by e4._shape_values); kept as the reference."""
    n = len(rid)
    starts = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    sizes = np.diff(np.append(starts, n))
    race = np.repeat(np.arange(len(starts)), sizes)

    def rank01(v):
        out = np.full(n, np.nan)
        for s, m in zip(starts, sizes):
            x = v[s:s + m]
            ok = ~np.isnan(x)
            if ok.sum() < 2:
                continue
            r = np.argsort(np.argsort(np.where(ok, -x, np.inf), kind="stable"), kind="stable").astype(float)
            out[s:s + m] = np.where(ok, r / (ok.sum() - 1), np.nan)
        return out

    def field_stat(v, fn):
        out = np.full(len(starts), np.nan)
        for i, (s, m) in enumerate(zip(starts, sizes)):
            x = v[s:s + m]
            x = x[~np.isnan(x)]
            if len(x):
                out[i] = fn(x)
        return out

    def best_other(v):
        out = np.full(n, np.nan)
        for s, m in zip(starts, sizes):
            x = v[s:s + m]
            for j in range(m):
                o = np.delete(x, j)
                o = o[~np.isnan(o)]
                if len(o):
                    out[s + j] = o.max()
        return out

    ep, lp = g["ep"], g["lp"]
    f = {"shp__ep_rank": rank01(ep)}
    mu, sd = field_stat(ep, np.mean)[race], field_stat(ep, np.std)[race]
    f["shp__ep_z"] = np.where(sd > 0, (ep - mu) / np.where(sd > 0, sd, 1), np.nan)
    f["shp__ep_gap_best_other"] = ep - best_other(ep)
    f["shp__led_rank"] = rank01(g["led"])
    f["shp__speed_par_rank"] = rank01(g["speed_par"])
    f["shp__speed_par_gap_best_other"] = g["speed_par"] - best_other(g["speed_par"])
    nfi, nfo = np.full(n, np.nan), np.full(n, np.nan)
    in_lp, out_lp, in_ep, out_ep, in_slow = (np.full(n, np.nan) for _ in range(5))
    risk, race_risk, draw = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    for s, m in zip(starts, sizes):
        tr, e_, l_, sl = trap[s:s + m], ep[s:s + m], lp[s:s + m], g["slow"][s:s + m]
        ok_t = ~np.isnan(tr)
        if not ok_t.any():
            continue
        tmax = np.nanmax(tr)
        pair_risk = {}
        order = np.argsort(np.where(ok_t, tr, np.inf), kind="stable")
        occ = [j for j in order if ok_t[j]]
        for a, b in zip(occ[:-1], occ[1:]):
            gap = max(tr[b] - tr[a], 1.0)
            close = np.exp(-abs(e_[a] - e_[b]) / e4.EP_SCALE) if not np.isnan(e_[a] - e_[b]) else np.nan
            pair_risk[(a, b)] = max(0.0, l_[a] - l_[b]) * close / gap if not np.isnan(l_[a] - l_[b]) else np.nan
        vals = list(pair_risk.values())
        tot = np.nansum(vals) if vals and not all(np.isnan(vals)) else np.nan
        for idx, j in enumerate(occ):
            k = s + j
            inside = occ[idx - 1] if idx > 0 else None
            outside = occ[idx + 1] if idx + 1 < len(occ) else None
            if not np.isnan(e_[j]):
                nfi[k] = sum(1 for o in occ if tr[o] < tr[j] and not np.isnan(e_[o]) and e_[o] > e_[j])
                nfo[k] = sum(1 for o in occ if tr[o] > tr[j] and not np.isnan(e_[o]) and e_[o] > e_[j])
            if inside is not None:
                in_lp[k], in_ep[k], in_slow[k] = l_[inside], e_[inside] - e_[j], sl[inside]
            if outside is not None:
                out_lp[k], out_ep[k] = l_[outside], e_[outside] - e_[j]
            parts = [pair_risk[p] for p in ((inside, j), (j, outside)) if p in pair_risk]
            parts = [x for x in parts if not np.isnan(x)]
            risk[k] = sum(parts) if parts else (0.0 if len(occ) == 1 else np.nan)
            race_risk[k] = tot
            if tmax > 1 and not np.isnan(l_[j]):
                draw[k] = l_[j] - 2.0 * (tr[j] - 1) / (tmax - 1)
    f.update({"shp__n_faster_inside": nfi, "shp__n_faster_outside": nfo, "shp__in_nb_lp": in_lp,
              "shp__out_nb_lp": out_lp, "shp__in_nb_ep_diff": in_ep, "shp__out_nb_ep_diff": out_ep,
              "shp__in_nb_slow": in_slow, "shp__crowd_risk": risk, "shp__race_crowd": race_risk,
              "shp__style_vs_draw": draw, "shp__risk_x_traffic_loss": risk * g["gapq"],
              "shp__risk_x_early_trouble": risk * g["tre"]})
    return f


def _random_fields(seed, races=400):
    """Random fields: 1-8 runners, traps 1-8 sorted with gaps, some unknown (NaN, last as in SQL), coarse values so
    ties happen, and NaN inputs; one race with no known trap and some solo races."""
    rng = np.random.default_rng(seed)
    rid, trap = [], []
    for r in range(races):
        m = int(rng.integers(1, 9))
        t = np.sort(rng.choice(np.arange(1, 9), m, replace=False)).astype(float)
        t[rng.random(m) < 0.08] = np.nan
        t = np.r_[t[~np.isnan(t)], t[np.isnan(t)]] if r else np.full(m, np.nan)
        rid += [1000 + 7 * r] * m
        trap += list(t)
    n = len(rid)
    g = {}
    for k, scale in (("ep", 1.0), ("lp", 0.5), ("led", 0.1), ("slow", 0.1), ("tre", 0.1), ("gapq", 0.5),
                     ("speed_par", 1.0)):
        v = np.round(rng.normal(0, 2, n) / scale) * scale
        v[rng.random(n) < 0.15] = np.nan
        g[k] = v
    return np.array(rid), np.array(trap), g


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_shape_vectorised_matches_loop(seed):
    rid, trap, g = _random_fields(seed)
    race = np.cumsum(np.r_[False, rid[1:] != rid[:-1]])
    new, old = e4._shape_values(race, trap, g), _shape_loop(rid, trap, g)
    assert set(new) == set(old)
    for k in old:
        np.testing.assert_allclose(new[k], old[k], rtol=1e-12, atol=1e-12, equal_nan=True, err_msg=k)
