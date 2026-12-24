"""E5 ratings: Glicko by hand, Massey and least squares on constructed data, the weekly rule, and the harness."""
import datetime as dt

import duckdb
import numpy as np
import pytest

from varlab import asat, canonical, comments, config, speed_par, geometry, measures
from varlab.features import build, e5
from conftest import TROTS, build_gbgb


def _glicko(h, t):
    """h: (day, race, player, score, weight); t: (day, player). Returns r, rd, n per target."""
    h = np.array(h, float)
    t = np.array(t, float)
    out = [np.empty(len(t)) for _ in range(3)]
    e5._glicko(h[:, 0].astype(np.int64), h[:, 1].astype(np.int64), h[:, 2].astype(np.int64), h[:, 3], h[:, 4],
               t[:, 0].astype(np.int64), t[:, 1].astype(np.int64), 3, e5.R0, e5.RD0, e5.RD_MIN, e5.C_PER_DAY, *out)
    return out


def test_glicko_by_hand():
    # day 10: player 0 beats player 1 (two new players: Glicko-1 with RD 350 both)
    r, rd, n = _glicko([(10, 1, 0, 0.5, 1.0), (10, 1, 1, -0.5, 1.0)], [(10, 0), (11, 0), (11, 1), (11, 2)])
    assert r[0] == e5.R0 and rd[0] == e5.RD0 and n[0] == 0          # same day: the state before the race
    q = np.log(10) / 400
    g = 1 / np.sqrt(1 + 3 * q * q * 350 ** 2 / np.pi ** 2)
    den = 1 / 350 ** 2 + q * q * g * g * 0.25
    assert r[1] == pytest.approx(1500 + q / den * g * 0.5) and r[2] == pytest.approx(1500 - q / den * g * 0.5)
    assert rd[1] == pytest.approx(np.sqrt(np.sqrt(1 / den) ** 2 + e5.C_PER_DAY ** 2 * 1))   # one day off
    assert n[1] == 1 and r[3] == e5.R0                                                       # player 2 never ran


def test_glicko_rd_grows_while_idle_and_caps():
    _, rd, _ = _glicko([(0, 1, 0, 0.5, 1.0), (0, 1, 1, -0.5, 1.0)], [(1, 0), (100, 0), (5000, 0)])
    assert rd[0] < rd[1] < rd[2] == e5.RD0


def _feat_con(rows):
    """A meas.feat-like `runs` and a canon.event-like `ev` from (race, runner, day, nfp, speed_par, behind, trap)."""
    con = duckdb.connect()
    con.execute("""CREATE TABLE ev (source VARCHAR, race_id BIGINT, runner_id BIGINT, race_date DATE, race_kind VARCHAR,
                   venue_id BIGINT, start_pos INTEGER, sire_id BIGINT, dam_id BIGINT)""")
    con.execute("""CREATE TABLE runs (race_id BIGINT, runner_id BIGINT, race_date DATE, race_kind VARCHAR, nfp DOUBLE,
                   speed_par DOUBLE, behind_s DOUBLE, venue_id BIGINT, start_pos INTEGER)""")
    d0 = dt.date(2024, 1, 1)   # a Monday
    for race, rnr, day, nfp, speed_par, bhd, trap in rows:
        dd = d0 + dt.timedelta(days=day)
        con.execute("INSERT INTO ev VALUES ('s', ?, ?, ?, 'race', 1, ?, 7, ?)", [race, rnr, dd, trap, 10 + rnr])
        if nfp is not None:
            con.execute("INSERT INTO runs VALUES (?, ?, ?, 'race', ?, ?, ?, 1, ?)", [race, rnr, dd, nfp, speed_par, bhd, trap])
    return con


def test_massey_orders_runners_and_ignores_its_own_week():
    # weeks 0-2: A (1) beats B (2) by 0.5 NFP; B beats C (3) by 0.5. Target race 99 on day 23 (Tuesday, week 3).
    rows = []
    for k in range(6):
        day = 3 * k
        rows += [(10 + k, 1, day, 0.5, 101, 0.0, 1), (10 + k, 2, day, -0.5, 100, 0.2, 2),
                 (30 + k, 2, day + 1, 0.5, 100, 0.0, 1), (30 + k, 3, day + 1, -0.5, 99, 0.2, 2)]
    rows += [(98, 3, 22, 0.5, 105, 0.0, 1), (98, 1, 22, -0.5, 95, 0.5, 2)]   # Monday of week 3: not seen
    rows += [(99, 1, 23, None, None, None, 1), (99, 2, 23, None, None, None, 2), (99, 3, 23, None, None, None, 3)]
    con = _feat_con(rows)
    ids, f, _ = e5.compute_massey(con, "ev", "runs", [99])
    r = dict(zip(ids["runner_id"].tolist(), f["massey__nfp"].tolist()))
    assert r[1] > r[2] > r[3]
    con.execute("DELETE FROM runs WHERE race_id = 98")
    _, f2, _ = e5.compute_massey(con, "ev", "runs", [99])
    np.testing.assert_allclose(f["massey__nfp"], f2["massey__nfp"])           # same-week Monday race not used


def test_lsq_recovers_runner_order():
    rng = np.random.default_rng(3)
    ability = {1: 0.0, 2: 0.3, 3: 0.6, 4: 0.9}                               # seconds slower
    rows, rid = [], 0
    for day in range(0, 60, 2):
        rid += 1
        dogs = rng.permutation(list(ability))[:3]
        for trap, dg in enumerate(dogs, 1):
            rows.append((rid, int(dg), day, 0.0, 100 - 3 * ability[dg], ability[dg] + rng.normal(0, 0.05), trap))
    rows += [(999, d, 70, None, None, None, d) for d in ability]
    con = _feat_con(rows)
    ids, f, _ = e5.compute_lsq(con, "ev", "runs", [999])
    r = dict(zip(ids["runner_id"].tolist(), f["lsq__bhd__rnr"].tolist()))
    assert r[1] > r[2] > r[3] > r[4]                                          # higher = better (negated behind)
    rf = dict(zip(ids["runner_id"].tolist(), f["lsq__speed_par__rnr"].tolist()))
    assert rf[1] > rf[2] > rf[3] > rf[4]


def test_lsq_solver_matches_lsqr():
    from scipy.sparse import random as sprandom
    from scipy.sparse.linalg import lsqr
    A = sprandom(400, 60, density=0.05, random_state=1, format="csr")
    y = np.random.default_rng(1).normal(size=400)
    x = e5._solve_damped(A, y, 1.0, rtol=1e-12)
    np.testing.assert_allclose(x, lsqr(A, y, damp=1.0, atol=1e-14, btol=1e-14, iter_lim=10000)[0], atol=1e-8)


def _chain_rows():
    # weeks 0-2: A (1) beats B (2); B beats C (3). Target race 99 on day 23 (Tuesday, week 3).
    rows = []
    for k in range(6):
        day = 3 * k
        rows += [(10 + k, 1, day, 0.5, 101, 0.0, 1), (10 + k, 2, day, -0.5, 100, 0.2, 2),
                 (30 + k, 2, day + 1, 0.5, 100, 0.0, 1), (30 + k, 3, day + 1, -0.5, 99, 0.2, 2)]
    rows += [(98, 3, 22, 0.5, 105, 0.0, 1), (98, 1, 22, -0.5, 95, 0.5, 2)]   # Monday of week 3: not seen
    rows += [(99, 1, 23, None, None, None, 1), (99, 2, 23, None, None, None, 2), (99, 3, 23, None, None, None, 3),
             (99, 4, 23, None, None, None, 4)]                                # runner 4: no pairs in the window
    return rows


def test_pagerank_and_keener_order_runners_and_ignore_their_own_week():
    con = _feat_con(_chain_rows())
    ids, f, _ = e5.compute_prk(con, "ev", "runs", [99])
    for k in ("prk__pagerank_pg", "prk__keener_pg"):
        r = dict(zip(ids["runner_id"].tolist(), f[k].tolist()))
        assert r[1] > r[2] > r[3] and np.isnan(r[4]), k
    con.execute("DELETE FROM runs WHERE race_id = 98")
    _, f2, _ = e5.compute_prk(con, "ev", "runs", [99])
    for k in f:
        np.testing.assert_allclose(f[k], f2[k])


def test_pagerank_and_keener_by_hand():
    from scipy.sparse import csr_matrix
    # a cycle (0 beats 1, 1 beats 2, 2 beats 0, equal weight): everyone equal
    S = csr_matrix(np.array([[0, 1.0, 0], [0, 0, 1.0], [1.0, 0, 0]]))
    np.testing.assert_allclose(e5.pagerank(S.T.tocsr()), [1 / 3] * 3)
    np.testing.assert_allclose(e5.keener(S), [1 / 3] * 3)
    # 0 beat 1 twice: PageRank with one edge 1 -> 0 and 0 dangling
    S = csr_matrix(np.array([[0, 2.0], [0, 0]]))
    pr = e5.pagerank(S.T.tocsr())
    a = e5.PR_ALPHA                       # x0 = a x0 / 2 + a x1 + (1 - a) / 2 and x1 = a x0 / 2 + (1 - a) / 2
    assert pr[0] > pr[1] and abs(pr.sum() - 1) < 1e-9
    assert pr[1] == pytest.approx(a * pr[0] / 2 + (1 - a) / 2)
    assert e5._keener_h(np.array([0.5, 0.75, 0.25])) == pytest.approx([0.5, 0.5 + 0.5 * np.sqrt(0.5),
                                                                       0.5 - 0.5 * np.sqrt(0.5)])


def test_parallel_weeks_equal_serial(monkeypatch):
    rows = _chain_rows()
    rows += [(200 + k, d, 30 + 7 * k, 0.5 - (d - 1) * 0.5, 100 - d, 0.1 * d, d) for k in range(8) for d in (1, 2, 3)]
    rows += [(300 + k, d, 31 + 7 * k, None, None, None, d) for k in range(8) for d in (1, 2, 3)]
    con = _feat_con(rows)
    targets = [99] + [300 + k for k in range(8)]
    serial = {t: e5.compute(con, t, "ev", "runs", targets)[1] for t in ("lsq", "prk")}
    monkeypatch.setattr(e5, "PAR_MIN_WEEKS", 1)
    monkeypatch.setattr(e5, "WORKERS", 2)
    for t in ("lsq", "prk"):
        par = e5.compute(con, t, "ev", "runs", targets)[1]
        for k in serial[t]:
            np.testing.assert_allclose(par[k], serial[t][k], equal_nan=True)


def _short_con(rows):
    """canon.event-like `ev` and a meas.feat-like `runs` with E20's inputs, from (race, runner, day, nfp, time_s);
    nfp None = a target entry (no result)."""
    con = duckdb.connect()
    con.execute("""CREATE TABLE ev (source VARCHAR, race_id BIGINT, runner_id BIGINT, race_date DATE, race_kind VARCHAR)""")
    con.execute("""CREATE TABLE runs (race_id BIGINT, runner_id BIGINT, race_date DATE, race_kind VARCHAR, nfp DOUBLE,
                   distance_m DOUBLE, cap_time_s DOUBLE, cap_early_s DOUBLE, late_s DOUBLE)""")
    d0 = dt.date(2024, 1, 1)
    for race, rnr, day, nfp, ts in rows:
        dd = d0 + dt.timedelta(days=day)
        con.execute("INSERT INTO ev VALUES ('s', ?, ?, ?, 'race')", [race, rnr, dd])
        if nfp is not None:
            con.execute("INSERT INTO runs VALUES (?, ?, ?, 'race', ?, 480, ?, 5.0, ?)", [race, rnr, dd, nfp, ts, ts - 5.0])
    return con


def _short(con, targets):
    ids, f, _ = e5.compute_massey_s(con, "ev", "runs", targets)
    return {(int(r), int(u)): {k: float(v[i]) for k, v in f.items()} for i, (r, u) in
            enumerate(zip(ids["race_id"], ids["runner_id"]))}


def test_massey_short_two_dogs_by_hand():
    # day 0: dog 1 wins, dog 2 second, 0.3 s behind; target race 9 on day 1 with dogs 1, 2 and 3 (never met)
    con = _short_con([(1, 1, 0, 1, 30.0), (1, 2, 0, 2, 30.3), (9, 1, 1, None, None), (9, 2, 1, None, None),
                      (9, 3, 1, None, None)])
    f = _short(con, [9])
    bl = np.log(1 + 480 * (1 - 30.0 / 30.3))
    for dc, (_, hl) in e5.MASSEY_S.items():
        w = 0.5 ** (1 / hl)
        x1 = w * -1.0 / (2 * w + e5.MASSEY_S_RIDGE)            # pair (1, 2): d_nfp = 1 - 2, x2 = -x1
        assert f[(9, 1)][f"massey_s__nfp__{dc}"] == pytest.approx(x1, rel=1e-5)
        assert f[(9, 2)][f"massey_s__nfp__{dc}"] == pytest.approx(-x1, rel=1e-5)
        assert f[(9, 1)][f"massey_s__bhd__{dc}"] == pytest.approx(w * -bl / (2 * w + e5.MASSEY_S_RIDGE), rel=1e-5)
        assert f[(9, 1)][f"massey_s__meetings__{dc}"] == pytest.approx(w)
        assert np.isnan(f[(9, 3)][f"massey_s__nfp__{dc}"]) and f[(9, 3)][f"massey_s__meetings__{dc}"] == 0


def test_massey_short_moves_a_dog_that_has_not_run():
    # day 0: dog 1 beats dog 2; day 5: dog 2 beats dog 3 by far. Dog 1 does not run again; target on day 7.
    rows = [(1, 1, 0, 1, 30.0), (1, 2, 0, 2, 30.2), (2, 2, 5, 1, 30.0), (2, 3, 5, 6, 31.5),
            (9, 1, 7, None, None), (9, 4, 7, None, None)]
    with_b = _short(_short_con(rows), [9])
    without_b = _short(_short_con([r for r in rows if r[0] != 2]), [9])
    for dc in e5.MASSEY_S:
        for m in e5.MASSEY_S_MEAS:
            a, b = with_b[(9, 1)][f"massey_s__{m}__{dc}"], without_b[(9, 1)][f"massey_s__{m}__{dc}"]
            assert a < b - 1e-3                                  # dog 1 beat a dog that beat dog 3: rated better


def test_massey_short_ignores_its_own_day():
    rows = [(1, 1, 0, 1, 30.0), (1, 2, 0, 2, 30.2), (9, 1, 7, None, None), (9, 2, 7, None, None)]
    same_day = [(8, 2, 7, 1, 29.0), (8, 1, 7, 2, 30.0)]          # another race on the target's day
    a, b = _short(_short_con(rows), [9]), _short(_short_con(rows + same_day), [9])
    for k in a[(9, 1)]:
        assert a[(9, 1)][k] == b[(9, 1)][k]


def test_massey_short_blocks_equal_one_run(monkeypatch):
    rng = np.random.default_rng(3)
    rows, race = [], 0
    for day in range(0, 120, 2):
        for _ in range(2):
            race += 1
            dogs = rng.choice(20, 5, replace=False) + 1
            ts = 30 + rng.random(5)
            rows += [(race, int(d), day, int(k + 1), float(t)) for k, (d, t) in enumerate(zip(dogs[np.argsort(ts)], np.sort(ts)))]
    rows += [(1000 + day, d, day + 1, None, None) for day in range(10, 120, 6) for d in (1, 2, 3)]
    con = _short_con(rows)
    targets = [1000 + day for day in range(10, 120, 6)]
    monkeypatch.setattr(e5, "MASSEY_S_BLOCK", 10 ** 6)
    one = e5.compute_massey_s(con, "ev", "runs", targets)[1]
    monkeypatch.setattr(e5, "MASSEY_S_BLOCK", 3)
    monkeypatch.setattr(e5, "WORKERS", 2)                       # 7 blocks: the worker pool
    par = e5.compute_massey_s(con, "ev", "runs", targets)[1]
    for k in one:
        np.testing.assert_allclose(par[k], one[k], atol=1e-5, equal_nan=True)
        assert np.isfinite(one[k]).mean() > 0.9


def _prepare(con):
    measures.build(con, log=lambda *a: None)
    geometry.build(con, log=lambda *a: None)
    speed_par.build(con, log=lambda *a: None)
    comments.build(con, log=lambda *a: None)
    comments.combine(con, log=lambda *a: None)


@pytest.mark.parametrize("tbl", e5.tables())
def test_as_at_on_synthetic_gbgb(synthetic, tbl):
    build_gbgb(synthetic)
    _prepare(synthetic)
    caps = frozenset(canonical.supplied(synthetic))
    assert asat.check(synthetic, e5.harness_fn(tbl, caps), "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


@pytest.mark.parametrize("tbl", e5.tables())
def test_as_at_on_synthetic_trots(trots, tbl):
    canonical.build(trots, TROTS, log=lambda *a: None)
    _prepare(trots)
    caps = frozenset(canonical.supplied(trots))
    assert asat.check(trots, e5.harness_fn(tbl, caps), "canon.event", [902, 903, 904], runs="meas.feat") == []


def test_massey_short_as_at_on_live():
    """Integration: one real race on a selection-year day (needs the store built)."""
    if not (config.VARLAB_DB.exists() and config.SRC_DB.exists()):
        pytest.skip("not built")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    except duckdb.Error as e:
        con.close()
        pytest.skip(str(e))
    try:
        rid = con.execute("""SELECT race_id FROM canon.event WHERE race_date = DATE '2018-06-14' AND race_kind = 'race'
                             ORDER BY event_seq DESC LIMIT 1""").fetchone()[0]
        fn = e5.harness_fn(e5.MASSEY_S_TBL, frozenset(canonical.supplied(con)))
        rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), [rid])
        assert rows and any(any(v is not None for v in r[2:]) for r in rows)
        assert asat.check(con, fn, "canon.event", [rid], runs="meas.feat") == []
    finally:
        con.close()
