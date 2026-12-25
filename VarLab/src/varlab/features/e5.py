"""E5 ratings (docs/PILOT.md step 5): sequential Glicko ratings, and weekly Massey and run-rating least squares.

As-at: Glicko ratings for a target on day D are the state at the start of D (every earlier day applied, nothing of
day D). Massey and least squares are re-solved once a week (the human, 2026-12-12): the solve for the week starting
Monday M uses runs of days before M only, and serves every race of that week.

  elo     Glicko-1 per runner from finishing order (NFP): every pair in a race is a game, weighted 1 / (n - 1);
          ratings move after each day; RD grows while a runner does not run (c, capped at RD0). Two variants:
          races only, and races + trials (trials weight TRIAL_W).
  massey  (M + ridge) r = p over pairs met in the window: M_ii = sum of meeting weights, M_ij = -weight,
          p_i = sum weight x (NFP_i - NFP_j); a second solve on speed_par differences. Weights: half-life MASSEY_HL
          days, window WINDOW days.
  lsq     run ratings (the human's design): rnr + trap-on-the-day + sire + dam = target, one row per run, solved
          by damped least squares: the normal equations (A'A + damp^2 I) x = A'b by Jacobi-preconditioned
          conjugate gradients to LSQ_RTOL (exact; until 2026-12-14 lsqr stopped at 200 iterations, about 0.8% off);
          targets: seconds behind the winner (capped, lower better: reported negated so higher = better) and the
          speed vs par. Today's trap effect is the window mean of the track x trap's day effects (today's own
          needs today's results).
  prk     PageRank and Keener ratings on who beat whom over the same pairs, window and half-life as Massey: a pair
          met with weight w gives the winner w (a dead heat w / 2 each). PageRank: each runner passes its rating to
          those who beat it, in proportion to the weight (damping PR_ALPHA; a runner never beaten passes it to
          all). Keener: the Perron vector of a_ij = h((S_ij + 1) / (S_ij + S_ji + 2)) / games_i, S_ij = decayed
          wins of i over j, h(x) = 0.5 + 0.5 sign(x - 0.5) sqrt(|2x - 1|), with a small teleport (KEENER_EPS) so
          that it is unique. Both reported per game, games = decayed meetings: PageRank against what its games
          would give with coin-flip results, log(rating / ((1 - PR_ALPHA) / runners + PR_ALPHA x games / all
          games)); Keener log(rating x runners) - log(games / mean games). Raw, both mostly count meetings (PageRank's within-race correlation with log
          meetings is 0.72, its signal 0.0007 against 0.031 per game), and Keener's Perron vector concentrates on
          a few runners (1% hold 63% of the mass) on this uneven schedule (2026-12-14).

Weekly solves are independent of each other, so a long build runs the weeks in worker processes (WORKERS); a
short run (the as-at harness) runs them in this process. The results are the same either way.

  massey_s  daily Massey at short half-lives (ModelLab's legacy ports round 2, block 3; store 0.7, 2026-12-24): for
          each race day D, (M + MASSEY_S_RIDGE) r = p over pairs of runners that took part in races of days
          [D - window, D) (no weekly rule: every earlier day, nothing of D), weights 0.5^((D - day) / hl), on NFP
          differences and on behind_lnc differences (E20's capped metres behind, ln(1 + m) minus the race mean).
          Solved over the runners met in the window only (the rest are uncoupled and stay 0), centred over them;
          NULL for a runner not met. Higher = worse NFP / further behind, as massey. Day blocks run in worker
          processes, each block cold-started and warm-started day to day within it (same values to the CG
          tolerance). Settings as tested in tools/legacy_ports2 (not tuned).
"""
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from numba import njit
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.linalg import cg

from . import e1, e20

DAY0 = e1.DAY0
ELO_TBL, MASSEY_TBL, LSQ_TBL, PRK_TBL, MASSEY_S_TBL = "elo", "massey", "lsq", "prk", "massey_s"
MASSEY_S = {"hl7d": (56, 7.0), "hl90d": (450, 90.0)}          # decay -> (window days, half-life days)
MASSEY_S_RIDGE, MASSEY_S_RTOL, MASSEY_S_ITERS = 1e-3, 1e-6, 300
MASSEY_S_BLOCK = 28                                           # race days per worker task
MASSEY_S_MEAS = ("nfp", "bhd")
R0, RD0, RD_MIN = 1500.0, 350.0, 30.0
C_PER_DAY = float(np.sqrt((RD0 ** 2 - 50.0 ** 2) / 730.0))   # RD back to RD0 after about two years off
TRIAL_W = 0.5
WINDOW, MASSEY_HL, LSQ_HL = 730, 365.0, 365.0
MASSEY_RIDGE, LSQ_DAMP = 1.0, 1.0
LSQ_RTOL = 1e-7
PR_ALPHA, KEENER_EPS, PRK_TOL, PRK_ITERS = 0.85, 1e-4, 1e-10, 1000
WORKERS = min(16, max(1, (os.cpu_count() or 2) // 2))
PAR_MIN_WEEKS = 26                                            # fewer weeks: run in this process
MONDAY0 = 2                                                   # day 2 after 2000-01-01 is Monday 2000-01-03


def _week_start(day):
    return ((np.asarray(day) - MONDAY0) // 7) * 7 + MONDAY0


def _ids_sql(race_ids, col="race_id"):
    if race_ids is None:
        return ""
    return f" AND {col} IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


def _targets(con, events, race_ids, extra=""):
    d = con.execute(f"""SELECT source, race_id, runner_id, (race_date - {DAY0})::INTEGER AS day{extra}
                        FROM {events} WHERE race_kind = 'race'{_ids_sql(race_ids)} ORDER BY race_id, runner_id"""
                    ).fetchnumpy()
    return d


def _np(v, fill=np.nan):
    return v.filled(fill) if np.ma.isMaskedArray(v) else np.asarray(v)


# ---------------------------------------------------------------- Glicko (elo)

@njit(cache=True)
def _glicko(h_day, h_race, h_idx, h_score, h_w, t_day, t_idx, n_players, r0, rd0, rd_min, c, out_r, out_rd, out_n):
    """History sorted by (day, race); targets sorted by day. Targets of day t read the state before day t."""
    q = np.log(10.0) / 400.0
    r = np.full(n_players, r0)
    rd = np.full(n_players, rd0)
    last = np.full(n_players, -1)
    games = np.zeros(n_players)
    nh, nt = h_day.shape[0], t_day.shape[0]
    ti = 0
    hi = 0
    while ti < nt or hi < nh:
        day = t_day[ti] if ti < nt else 1 << 40
        if hi < nh and h_day[hi] < day:
            day = h_day[hi]
        while ti < nt and t_day[ti] == day:          # targets first: the state before the day
            p = t_idx[ti]
            out_r[ti] = r[p]
            if last[p] >= 0:
                v = rd[p] * rd[p] + c * c * (day - last[p])
                out_rd[ti] = min(np.sqrt(v), rd0)
            else:
                out_rd[ti] = rd0
            out_n[ti] = games[p]
            ti += 1
        while hi < nh and h_day[hi] == day:          # then the day's races, one race at a time
            s = hi
            while hi < nh and h_day[hi] == day and h_race[hi] == h_race[s]:
                hi += 1
            n = hi - s
            if n < 2:
                continue
            # pre-race state for the race's players (RD inflated for time off)
            rr = np.empty(n)
            rdd = np.empty(n)
            for a in range(n):
                p = h_idx[s + a]
                rr[a] = r[p]
                if last[p] >= 0:
                    rdd[a] = min(np.sqrt(rd[p] * rd[p] + c * c * (day - last[p])), rd0)
                else:
                    rdd[a] = rd0
            for a in range(n):
                sa = h_score[s + a]
                if np.isnan(sa) or h_w[s + a] <= 0:
                    continue
                w = h_w[s + a] / (n - 1)
                dinv = 0.0
                tot = 0.0
                for b in range(n):
                    if b == a or np.isnan(h_score[s + b]):
                        continue
                    g = 1.0 / np.sqrt(1.0 + 3.0 * q * q * rdd[b] * rdd[b] / (np.pi * np.pi))
                    e = 1.0 / (1.0 + 10.0 ** (-g * (rr[a] - rr[b]) / 400.0))
                    sc = 1.0 if sa > h_score[s + b] else (0.5 if sa == h_score[s + b] else 0.0)
                    dinv += w * q * q * g * g * e * (1.0 - e)
                    tot += w * g * (sc - e)
                p = h_idx[s + a]
                den = 1.0 / (rdd[a] * rdd[a]) + dinv
                r[p] = rr[a] + q / den * tot
                rd[p] = max(np.sqrt(1.0 / den), rd_min)
                last[p] = day
                games[p] += h_w[s + a]


def compute_elo(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    t = _targets(con, events, race_ids)
    if len(t["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    tmax = int(np.max(t["day"]))
    h = con.execute(f"""SELECT (race_date - {DAY0})::INTEGER AS day, race_id, runner_id, nfp,
                               CASE WHEN race_kind = 'race' THEN 1.0 ELSE {TRIAL_W} END AS w_all,
                               CASE WHEN race_kind = 'race' THEN 1.0 ELSE 0.0 END AS w_race
                        FROM {runs} WHERE nfp IS NOT NULL AND (race_date - {DAY0}) < {tmax}
                        ORDER BY day, race_id, runner_id""").fetchnumpy()
    players, inv = np.unique(np.concatenate([np.asarray(h["runner_id"]), np.asarray(t["runner_id"])]),
                             return_inverse=True)
    nh = len(h["day"])
    h_idx, t_idx = inv[:nh].astype(np.int64), inv[nh:].astype(np.int64)
    order = np.argsort(np.asarray(t["day"]), kind="stable")
    feats = {}
    for name, wcol in (("races", "w_race"), ("all", "w_all")):
        out_r, out_rd, out_n = (np.empty(len(order)) for _ in range(3))
        _glicko(np.asarray(h["day"], np.int64), np.asarray(h["race_id"], np.int64), h_idx,
                _np(h["nfp"]).astype(np.float64), _np(h[wcol]).astype(np.float64),
                np.asarray(t["day"], np.int64)[order], t_idx[order], len(players), R0, RD0, RD_MIN, C_PER_DAY,
                out_r, out_rd, out_n)
        back = np.empty_like(order)
        back[order] = np.arange(len(order))
        feats[f"elo__r__{name}"] = out_r[back]
        feats[f"elo__rd__{name}"] = out_rd[back]
        feats[f"elo__games__{name}"] = out_n[back]
        feats[f"elo__r_minus_2rd__{name}"] = out_r[back] - 2 * out_rd[back]
    ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if on_chunk:
        on_chunk(ids, feats)
        return None, None, []
    return ids, feats, []


ELO_FEATURES = {f"elo__{m}__{v}": f"Glicko {m} ({'races only' if v == 'races' else 'races + trials at half weight'})"
                for v in ("races", "all") for m in ("r", "rd", "games", "r_minus_2rd")}


# ---------------------------------------------------------------- weekly solves (Massey, least squares)

def _weeks(t_day):
    ws = _week_start(t_day)
    return np.unique(ws), ws


_STATE = {}


def _init(state):
    _STATE.clear()
    _STATE.update(state)


def _run_weeks(fn, state, weeks, log=None, label=""):
    """[fn(wk) for wk in weeks], fn reading the shared `state` (_STATE); in worker processes for long runs."""
    if len(weeks) < PAR_MIN_WEEKS or WORKERS <= 1:
        _init(state)
        return [fn(int(wk)) for wk in weeks]
    out = []
    with ProcessPoolExecutor(max_workers=WORKERS, initializer=_init, initargs=(state,)) as ex:
        for k, r in enumerate(ex.map(fn, [int(w) for w in weeks], chunksize=4)):
            out.append(r)
            if log and k % 52 == 51:
                log(f"  {label} {k + 1} / {len(weeks)} weeks")
    return out


def compute_massey(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, log=None):
    t = _targets(con, events, race_ids)
    if len(t["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    weeks, t_ws = _weeks(np.asarray(t["day"]))
    lo = int(weeks.min()) - WINDOW
    p = _pairs(con, runs, lo, int(weeks.max()))
    players, inv = np.unique(np.concatenate([np.asarray(p["i"]), np.asarray(p["j"]), np.asarray(t["runner_id"])]),
                             return_inverse=True)
    n_p, n = len(p["i"]), len(players)
    pi, pj, tj = inv[:n_p], inv[n_p:2 * n_p], inv[2 * n_p:]
    pday = np.asarray(p["day"], np.int64)
    d_nfp = _np(p["d_nfp"]).astype(np.float64)
    d_speed_par = _np(p["d_speed_par"]).astype(np.float64)
    out = {k: np.full(len(tj), np.nan) for k in ("massey__nfp", "massey__speed_par", "massey__meetings")}
    x_nfp, x_speed_par = np.zeros(n), np.zeros(n)
    for wk in weeks:
        a, b = np.searchsorted(pday, wk - WINDOW), np.searchsorted(pday, wk)
        sel = slice(a, b)
        tw = t_ws == wk
        if b <= a:
            out["massey__meetings"][tw] = 0.0
            continue
        w = 2.0 ** (-(wk - pday[sel]) / MASSEY_HL)
        ii, jj = pi[sel], pj[sel]
        deg = np.bincount(ii, w, n) + np.bincount(jj, w, n)
        off = coo_matrix((np.concatenate([-w, -w]), (np.concatenate([ii, jj]), np.concatenate([jj, ii]))),
                         shape=(n, n)).tocsr()
        M = off + diags(deg + MASSEY_RIDGE)
        for key, dv, x0 in (("massey__nfp", d_nfp, x_nfp), ("massey__speed_par", d_speed_par, x_speed_par)):
            ok = ~np.isnan(dv[sel])
            wd = np.where(ok, w * np.nan_to_num(dv[sel]), 0.0)
            rhs = np.bincount(ii, wd, n) - np.bincount(jj, wd, n)
            x, _ = cg(M, rhs, x0=x0, rtol=1e-6, maxiter=500)
            x0[:] = x
            out[key][tw] = x[tj[tw]]
        out["massey__meetings"][tw] = deg[tj[tw]]
        if log and wk % 364 == MONDAY0 % 364:
            log(f"  massey week {wk}")
    ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


MASSEY_FEATURES = {
    "massey__nfp": "Massey rating on NFP differences over pairs met (weekly, 2-year window, half-life 365 d)",
    "massey__speed_par": "Massey rating on speed_par differences (same system)",
    "massey__meetings": "decayed meetings behind the Massey rating",
}


def _solve_damped(A, b, damp, rtol=LSQ_RTOL):
    """argmin ||A x - b||^2 + damp^2 ||x||^2 via (A'A + damp^2 I) x = A'b, Jacobi-preconditioned CG from 0."""
    N = (A.T @ A).tocsr()
    N = N + diags(np.full(N.shape[0], damp * damp))
    g = A.T @ b
    x, _ = cg(N, g, M=diags(1.0 / N.diagonal()), rtol=rtol, maxiter=20000)
    return x


def _lsq_week(wk):
    S = _STATE
    hday, hp, trapday, vt_t = S["hday"], S["hp"], S["trapday"], S["vt_t"]
    (n_r, r_h, r_t, _), (n_s, s_h, s_t_idx, s_unk), (n_d, d_h, d_t_idx, d_unk) = (
        S["ent"][c] for c in ("runner_id", "sire_id", "dam_id"))
    a, b = np.searchsorted(hday, wk - WINDOW), np.searchsorted(hday, wk)
    tw = np.flatnonzero(S["t_ws"] == wk)
    if b <= a:
        return tw, {}
    sel = slice(a, b)
    td_u, td_inv = np.unique(trapday[sel], return_inverse=True)
    n_td = len(td_u)
    rows = b - a
    w = np.sqrt(2.0 ** (-(wk - hday[sel]) / LSQ_HL))
    cols = [r_h[sel], n_r + td_inv, n_r + n_td + s_h[sel], n_r + n_td + n_s + d_h[sel]]
    valid = [np.ones(rows, bool), (hp[sel] >= 0), np.ones(rows, bool), np.ones(rows, bool)]
    if s_unk:
        valid[2] = s_h[sel] != 0                         # index 0 is the 'unknown' (-1) entity
    if d_unk:
        valid[3] = d_h[sel] != 0
    rr = np.concatenate([np.arange(rows)[v] for v in valid])
    cc = np.concatenate([c[v] for c, v in zip(cols, valid)])
    vv = np.concatenate([w[v] for v in valid])
    A = csr_matrix((vv, (rr, cc)), shape=(rows, n_r + n_td + n_s + n_d))
    td_vt = td_u // 100000                               # track x trap of each trap-day column
    uvt, vt_inv = np.unique(td_vt, return_inverse=True)
    pos = np.searchsorted(uvt, vt_t[tw])
    pos_c = np.minimum(pos, len(uvt) - 1)
    hit = (pos < len(uvt)) & (uvt[pos_c] == vt_t[tw])
    out = {}
    for y in ("bhd", "speed_par"):
        yv = S["y"][y][sel]
        ok = ~np.isnan(yv)
        mu = np.average(yv[ok], weights=w[ok] ** 2) if ok.any() else 0.0
        rhs = np.where(ok, (yv - mu) * w, 0.0)
        Ay = A if ok.all() else csr_matrix(A.multiply(ok[:, None]))
        x = _solve_damped(Ay, rhs, LSQ_DAMP)
        rnr, td = x[:n_r], x[n_r:n_r + n_td]
        sire, dam = x[n_r + n_td:n_r + n_td + n_s], x[n_r + n_td + n_s:]
        trap_mean = np.bincount(vt_inv, td, len(uvt)) / np.maximum(np.bincount(vt_inv, minlength=len(uvt)), 1)
        trap_t = np.where(hit, trap_mean[pos_c], 0.0)
        r_v = rnr[r_t[tw]]
        si, di = s_t_idx[tw], d_t_idx[tw]
        s_v = np.where((si != 0) | (not s_unk), sire[si], 0.0)
        d_v = np.where((di != 0) | (not d_unk), dam[di], 0.0)
        out.update({f"lsq__{y}__rnr": r_v, f"lsq__{y}__sire": s_v, f"lsq__{y}__dam": d_v,
                    f"lsq__{y}__trap": trap_t, f"lsq__{y}__total": r_v + s_v + d_v + trap_t})
    return tw, out


def compute_lsq(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, log=None):
    t = _targets(con, events, race_ids, extra=", venue_id, start_pos, sire_id, dam_id")
    if len(t["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    weeks, t_ws = _weeks(np.asarray(t["day"]))
    lo = int(weeks.min()) - WINDOW
    h = con.execute(f"""
        SELECT m.runner_id, (m.race_date - {DAY0})::INTEGER AS day, m.venue_id, m.start_pos, e.sire_id, e.dam_id,
               -m.behind_s AS y_bhd, m.speed_par AS y_speed_par
        FROM {runs} m JOIN {events} e USING (race_id, runner_id)
        WHERE m.race_kind = 'race' AND (m.race_date - {DAY0}) >= {lo} AND (m.race_date - {DAY0}) < {int(weeks.max())}
        ORDER BY day, m.race_id, m.runner_id""").fetchnumpy()
    hday = np.asarray(h["day"], np.int64)
    ent = {}
    for col in ("runner_id", "sire_id", "dam_id"):
        both = np.concatenate([_np(h[col], -1).astype(np.int64), _np(t[col], -1).astype(np.int64)])
        u, inv = np.unique(both, return_inverse=True)
        ent[col] = (u, inv[:len(hday)], inv[len(hday):], u[0] == -1)
    tv, tp = _np(t["venue_id"], -1).astype(np.int64), _np(t["start_pos"], -1).astype(np.int64)
    hv, hp = _np(h["venue_id"], -1).astype(np.int64), _np(h["start_pos"], -1).astype(np.int64)
    trapday = (hv * 100 + hp) * 100000 + hday            # track x trap x day
    vt_h, vt_t = hv * 100 + hp, tv * 100 + tp            # track x trap
    names = [f"lsq__{y}__{part}" for y in ("bhd", "speed_par") for part in ("rnr", "sire", "dam", "trap", "total")]
    out = {k: np.full(len(tv), np.nan) for k in names}
    state = dict(hday=hday, hp=hp, trapday=trapday, vt_t=vt_t, t_ws=t_ws,
                 ent={c: (len(ent[c][0]), ent[c][1], ent[c][2], ent[c][3]) for c in ent},
                 y={y: _np(h[f"y_{y}"]).astype(np.float64) for y in ("bhd", "speed_par")})
    for tw, vals in _run_weeks(_lsq_week, state, weeks, log, "lsq"):
        for k, v in vals.items():
            out[k][tw] = v
    ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


def _pairs(con, runs, lo, hi):
    """Pairs met in races of days [lo, hi): (i, j, day, d_nfp, d_speed_par), i < j, ordered by day."""
    return con.execute(f"""
        WITH r AS (SELECT race_id, runner_id, race_date, nfp, speed_par FROM {runs}
                   WHERE race_kind = 'race' AND nfp IS NOT NULL AND (race_date - {DAY0}) >= {lo}
                     AND (race_date - {DAY0}) < {hi})
        SELECT a.runner_id AS i, b.runner_id AS j, (a.race_date - {DAY0})::INTEGER AS day,
               a.nfp - b.nfp AS d_nfp, a.speed_par - b.speed_par AS d_speed_par
        FROM r a JOIN r b ON a.race_id = b.race_id AND a.runner_id < b.runner_id
        ORDER BY day, a.race_id, i, j""").fetchnumpy()   # a fixed order: the sums and the solves then repeat exactly


def _keener_h(x):
    return 0.5 + 0.5 * np.sign(x - 0.5) * np.sqrt(np.abs(2 * x - 1))


def pagerank(W, alpha=PR_ALPHA, tol=PRK_TOL, iters=PRK_ITERS):
    """Stationary vector of: follow W's rows (a loser's weight to its winners), else jump uniformly. W: n x n."""
    n = W.shape[0]
    out = np.asarray(W.sum(1)).ravel()
    P = diags(np.where(out > 0, 1.0 / np.where(out > 0, out, 1), 0.0)) @ W
    PT = P.T.tocsr()
    dangling = out == 0
    x = np.full(n, 1.0 / n)
    for _ in range(iters):
        nx = alpha * (PT @ x + x[dangling].sum() / n) + (1 - alpha) / n
        if np.abs(nx - x).sum() < tol:
            return nx
        x = nx
    return x


def keener(S, eps=KEENER_EPS, tol=PRK_TOL, iters=PRK_ITERS):
    """Perron vector of the Keener matrix from decayed wins S (S_ij: i over j), with teleport eps; sums to 1."""
    n = S.shape[0]
    St = S.T.tocsr()
    met = (S + St).tocoo()                                  # pattern of pairs met (either way)
    i, j = met.row, met.col
    sij = np.asarray(S[i, j]).ravel()
    sji = np.asarray(St[i, j]).ravel()
    a = _keener_h((sij + 1.0) / (sij + sji + 2.0))
    games = np.bincount(i, sij + sji, n)
    a = a / np.where(games[i] > 0, games[i], 1.0)
    A = csr_matrix((a, (i, j)), shape=(n, n))
    x = np.full(n, 1.0 / n)
    for _ in range(iters):
        nx = A @ x + eps * x.sum() / n
        nx /= nx.sum()
        if np.abs(nx - x).sum() < tol:
            return nx
        x = nx
    return x


def _prk_week(wk):
    S = _STATE
    pday, pi, pj, d, tj, t_ws, n = S["pday"], S["pi"], S["pj"], S["d"], S["tj"], S["t_ws"], S["n"]
    a, b = np.searchsorted(pday, wk - WINDOW), np.searchsorted(pday, wk)
    tw = np.flatnonzero(t_ws == wk)
    if b <= a:
        return tw, {}
    sel = slice(a, b)
    w = 2.0 ** (-(wk - pday[sel]) / MASSEY_HL)
    ii, jj, dd = pi[sel], pj[sel], d[sel]
    wi = np.where(dd > 0, w, np.where(dd == 0, 0.5 * w, 0.0))     # i's wins over j
    wj = w - wi
    act = np.unique(np.concatenate([ii, jj]))                     # runners in the window
    loc = np.full(n, -1)
    loc[act] = np.arange(len(act))
    li, lj, m = loc[ii], loc[jj], len(act)
    S_ = coo_matrix((np.concatenate([wi, wj]), (np.concatenate([li, lj]), np.concatenate([lj, li]))),
                    shape=(m, m)).tocsr()                          # S_[x, y]: x's wins over y
    pr = pagerank(S_.T.tocsr())                                    # losers pass to winners
    ke = keener(S_)
    games = np.bincount(li, w, m) + np.bincount(lj, w, m)          # decayed meetings
    expect_pr = (1 - PR_ALPHA) / m + PR_ALPHA * games / games.sum()   # PageRank with coin-flip results
    tl = loc[tj[tw]]
    ok = tl >= 0
    tc = np.maximum(tl, 0)
    pr_pg = np.log(np.maximum(pr[tc], 1e-300) / expect_pr[tc])
    ke_pg = np.log(np.maximum(ke[tc], 1e-300) * m) - np.log(games[tc] / games.mean())
    return tw, {"prk__pagerank_pg": np.where(ok, pr_pg, np.nan), "prk__keener_pg": np.where(ok, ke_pg, np.nan)}


def compute_prk(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, log=None):
    t = _targets(con, events, race_ids)
    if len(t["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    weeks, t_ws = _weeks(np.asarray(t["day"]))
    p = _pairs(con, runs, int(weeks.min()) - WINDOW, int(weeks.max()))
    players, inv = np.unique(np.concatenate([np.asarray(p["i"]), np.asarray(p["j"]), np.asarray(t["runner_id"])]),
                             return_inverse=True)
    n_p = len(p["i"])
    state = dict(pday=np.asarray(p["day"], np.int64), pi=inv[:n_p], pj=inv[n_p:2 * n_p], tj=inv[2 * n_p:],
                 d=_np(p["d_nfp"]).astype(np.float64), t_ws=t_ws, n=len(players))
    out = {k: np.full(len(t["race_id"]), np.nan) for k in PRK_FEATURES}
    for tw, vals in _run_weeks(_prk_week, state, weeks, log, "prk"):
        for k, v in vals.items():
            out[k][tw] = v
    ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


PRK_FEATURES = {
    "prk__pagerank_pg": "PageRank on who beat whom (weekly, 2-year window, half-life 365 d), per game: "
                        "log(rating x runners) - log(games / mean games)",
    "prk__keener_pg": "Keener rating (Perron vector of smoothed win shares per game, same pairs), per game, as above",
}


# ---------------------------------------------------------------- daily short-decay Massey (massey_s)

MASSEY_S_FEATURES = {
    **{f"massey_s__{m}__{dc}": f"daily Massey rating on {'NFP' if m == 'nfp' else 'behind_lnc (capped metres behind)'}"
                               f" differences over pairs met, half-life {hl:g} d, window {win} d (higher = worse)"
       for dc, (win, hl) in MASSEY_S.items() for m in MASSEY_S_MEAS},
    **{f"massey_s__meetings__{dc}": f"decayed meetings behind the daily Massey ratings, half-life {hl:g} d"
       for dc, (win, hl) in MASSEY_S.items()},
}


def _massey_s_block(task):
    """One block of race days: task = (days, t_day, t_pl, n, pday, pi, pj, {meas: d}); pairs sorted by day and
    covering [days[0] - longest window, days[-1]). Returns {feature: values} aligned with t_day / t_pl."""
    days, t_day, t_pl, n, pday, pi, pj, dv = task
    out = {k: np.full(len(t_day), np.nan) for k in MASSEY_S_FEATURES}
    x0 = {(dc, m): np.zeros(n) for dc in MASSEY_S for m in dv}
    for d in days:
        td = np.flatnonzero(t_day == d)
        tp = t_pl[td]
        for dc, (win, hl) in MASSEY_S.items():
            a, b = np.searchsorted(pday, d - win), np.searchsorted(pday, d)
            if b <= a:
                out[f"massey_s__meetings__{dc}"][td] = 0.0
                continue
            w = 0.5 ** ((d - pday[a:b]) / hl)
            ii, jj = pi[a:b], pj[a:b]
            deg = np.bincount(ii, w, n) + np.bincount(jj, w, n)
            act = np.flatnonzero(deg > 0)                             # runners met in the window
            loc = np.full(n, -1)
            loc[act] = np.arange(len(act))
            li, lj, k = loc[ii], loc[jj], len(act)
            dg = deg[act] + MASSEY_S_RIDGE
            M = coo_matrix((np.concatenate([-w, -w]), (np.concatenate([li, lj]), np.concatenate([lj, li]))),
                           shape=(k, k)).tocsr() + diags(dg)
            P = diags(1.0 / dg)                                       # Jacobi preconditioner
            tl = loc[tp]
            met = tl >= 0
            for m, v in dv.items():
                vs = v[a:b]
                wd = np.where(np.isnan(vs), 0.0, w * np.nan_to_num(vs))
                rhs = np.bincount(li, wd, k) - np.bincount(lj, wd, k)
                xs = x0[(dc, m)]
                x, _ = cg(M, rhs, x0=xs[act], rtol=MASSEY_S_RTOL, maxiter=MASSEY_S_ITERS, M=P)
                xs[:] = 0.0
                xs[act] = x
                xc = x - x.mean()
                out[f"massey_s__{m}__{dc}"][td] = np.where(met, xc[np.maximum(tl, 0)], np.nan)
            out[f"massey_s__meetings__{dc}"][td] = deg[tp]
    return out


def _short_pairs(con, runs, lo, hi):
    """Pairs met in races of days [lo, hi), runners that took part: (i, j, day, d_nfp, d_bhd), i < j, by day."""
    return con.execute(f"""
        WITH r AS (SELECT race_id, runner_id, race_date, nfp, behind_lnc FROM {e20.runs_sql(runs)}
                   WHERE race_kind = 'race' AND nfp IS NOT NULL AND (race_date - {DAY0}) >= {lo}
                     AND (race_date - {DAY0}) < {hi})
        SELECT a.runner_id AS i, b.runner_id AS j, (a.race_date - {DAY0})::INTEGER AS day,
               a.nfp - b.nfp AS d_nfp, a.behind_lnc - b.behind_lnc AS d_bhd
        FROM r a JOIN r b ON a.race_id = b.race_id AND a.runner_id < b.runner_id
        ORDER BY day, a.race_id, i, j""").fetchnumpy()   # a fixed order: the sums and the solves then repeat exactly


def compute_massey_s(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, log=None):
    t = _targets(con, events, race_ids)
    if len(t["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    t_day = np.asarray(t["day"], np.int64)
    days = np.unique(t_day)
    wmax = max(win for win, _ in MASSEY_S.values())
    p = _short_pairs(con, runs, int(days.min()) - wmax, int(days.max()))
    players, inv = np.unique(np.concatenate([np.asarray(p["i"]), np.asarray(p["j"]), np.asarray(t["runner_id"])]),
                             return_inverse=True)
    n_p, n = len(p["i"]), len(players)
    pi, pj, t_pl = inv[:n_p].astype(np.int32), inv[n_p:2 * n_p].astype(np.int32), inv[2 * n_p:]
    pday = np.asarray(p["day"], np.int64)
    dv = {"nfp": _np(p["d_nfp"]).astype(np.float64), "bhd": _np(p["d_bhd"]).astype(np.float64)}
    blocks = [days[k:k + MASSEY_S_BLOCK] for k in range(0, len(days), MASSEY_S_BLOCK)]

    def tasks():
        for bd in blocks:
            a, b = np.searchsorted(pday, bd[0] - wmax), np.searchsorted(pday, bd[-1])
            sel = (t_day >= bd[0]) & (t_day <= bd[-1])
            yield bd, t_day[sel], t_pl[sel], n, pday[a:b], pi[a:b], pj[a:b], {m: v[a:b] for m, v in dv.items()}

    def results():
        if len(blocks) < 4 or WORKERS <= 1:
            yield from map(_massey_s_block, tasks())
            return
        with ProcessPoolExecutor(max_workers=WORKERS) as ex:   # at most 2 x WORKERS blocks in flight
            pending = []
            for task in tasks():
                pending.append(ex.submit(_massey_s_block, task))
                if len(pending) >= 2 * WORKERS:
                    yield pending.pop(0).result()
            for f in pending:
                yield f.result()

    out = {k: np.full(len(t_day), np.nan) for k in MASSEY_S_FEATURES}
    for k, (bd, r) in enumerate(zip(blocks, results())):
        sel = (t_day >= bd[0]) & (t_day <= bd[-1])
        for f, v in r.items():
            out[f][sel] = v
        if log and k % 13 == 12:
            log(f"  massey_s block {k + 1} / {len(blocks)}")
    ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


LSQ_FEATURES = {f"lsq__{y}__{part}": f"run-rating least squares on {'seconds behind the winner (negated)' if y == 'bhd' else 'the speed vs par'}: {part}"
                for y in ("bhd", "speed_par") for part in ("rnr", "sire", "dam", "trap", "total")}


# ---------------------------------------------------------------- entry points

def tables():
    return [ELO_TBL, MASSEY_TBL, LSQ_TBL, PRK_TBL, MASSEY_S_TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    fn = {ELO_TBL: compute_elo, MASSEY_TBL: compute_massey, LSQ_TBL: compute_lsq, PRK_TBL: compute_prk,
          MASSEY_S_TBL: compute_massey_s}[tbl]
    return fn(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    feats = {ELO_TBL: ELO_FEATURES, MASSEY_TBL: MASSEY_FEATURES, LSQ_TBL: LSQ_FEATURES, PRK_TBL: PRK_FEATURES,
             MASSEY_S_TBL: MASSEY_S_FEATURES}[tbl]
    need = {LSQ_TBL: ("start", "conn.sire", "conn.dam")}.get(tbl, ())
    return [dict(name=n, family="ratings", key="rnr", agg="solve", description=d, capabilities=need)
            for n, d in feats.items()]


def harness_fn(tbl, caps):
    def fn(con, inp, race_ids):
        ids, feats, _ = compute(con, tbl, inp.events, inp.runs, race_ids, caps)
        if not ids:
            return []
        names = sorted(feats)
        cols = [np.asarray(feats[n], np.float32).tolist() for n in names]
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if v != v else v for v in (c[i] for c in cols)]) for i in range(len(ids["race_id"]))]
    return fn
