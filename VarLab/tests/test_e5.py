"""E5 ratings: Glicko by hand, Massey and least squares on constructed data, the weekly rule, and the harness."""
import datetime as dt

import duckdb
import numpy as np
import pytest

from varlab import asat, canonical, comments, speed_par, geometry, measures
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
