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
          by damped least squares (scipy lsqr); targets: seconds behind the winner (capped, lower better: reported
          negated so higher = better) and the speed vs par. Today's trap effect is the window mean of the
          track x trap's day effects (today's own needs today's results).
"""
import numpy as np
from numba import njit
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.linalg import cg, lsqr

from . import e1

DAY0 = e1.DAY0
ELO_TBL, MASSEY_TBL, LSQ_TBL = "elo", "massey", "lsq"
R0, RD0, RD_MIN = 1500.0, 350.0, 30.0
C_PER_DAY = float(np.sqrt((RD0 ** 2 - 50.0 ** 2) / 730.0))   # RD back to RD0 after about two years off
TRIAL_W = 0.5
WINDOW, MASSEY_HL, LSQ_HL = 730, 365.0, 365.0
MASSEY_RIDGE, LSQ_DAMP = 1.0, 1.0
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


def compute_massey(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, log=None):
    t = _targets(con, events, race_ids)
    if len(t["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    weeks, t_ws = _weeks(np.asarray(t["day"]))
    lo = int(weeks.min()) - WINDOW
    p = con.execute(f"""
        WITH r AS (SELECT race_id, runner_id, race_date, nfp, speed_par FROM {runs}
                   WHERE race_kind = 'race' AND nfp IS NOT NULL AND (race_date - {DAY0}) >= {lo}
                     AND (race_date - {DAY0}) < {int(weeks.max())})
        SELECT a.runner_id AS i, b.runner_id AS j, (a.race_date - {DAY0})::INTEGER AS day,
               a.nfp - b.nfp AS d_nfp, a.speed_par - b.speed_par AS d_speed_par
        FROM r a JOIN r b ON a.race_id = b.race_id AND a.runner_id < b.runner_id
        ORDER BY day""").fetchnumpy()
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
    x0s = {}
    n_r, n_s, n_d = (len(ent[c][0]) for c in ("runner_id", "sire_id", "dam_id"))
    for wk in weeks:
        a, b = np.searchsorted(hday, wk - WINDOW), np.searchsorted(hday, wk)
        tw = np.flatnonzero(t_ws == wk)
        if b <= a:
            continue
        sel = slice(a, b)
        td_u, td_inv = np.unique(trapday[sel], return_inverse=True)
        n_td = len(td_u)
        rows = b - a
        w = np.sqrt(2.0 ** (-(wk - hday[sel]) / LSQ_HL))
        cols = [ent["runner_id"][1][sel], n_r + td_inv, n_r + n_td + ent["sire_id"][1][sel],
                n_r + n_td + n_s + ent["dam_id"][1][sel]]
        valid = [np.ones(rows, bool), (hp[sel] >= 0), np.ones(rows, bool), np.ones(rows, bool)]
        if ent["sire_id"][3]:
            valid[2] = ent["sire_id"][1][sel] != 0      # index 0 is the 'unknown' (-1) entity
        if ent["dam_id"][3]:
            valid[3] = ent["dam_id"][1][sel] != 0
        rr = np.concatenate([np.arange(rows)[v] for v in valid])
        cc = np.concatenate([c[v] for c, v in zip(cols, valid)])
        vv = np.concatenate([w[v] for v in valid])
        A = csr_matrix((vv, (rr, cc)), shape=(rows, n_r + n_td + n_s + n_d))
        td_vt = td_u // 100000                               # track x trap of each trap-day column
        uvt, vt_inv = np.unique(td_vt, return_inverse=True)
        pos = np.searchsorted(uvt, vt_t[tw])
        pos_c = np.minimum(pos, len(uvt) - 1)
        hit = (pos < len(uvt)) & (uvt[pos_c] == vt_t[tw])
        for y in ("bhd", "speed_par"):
            yv = _np(h[f"y_{y}"]).astype(np.float64)[sel]
            ok = ~np.isnan(yv)
            mu = np.average(yv[ok], weights=w[ok] ** 2) if ok.any() else 0.0
            rhs = np.where(ok, (yv - mu) * w, 0.0)
            Ay = A if ok.all() else csr_matrix(A.multiply(ok[:, None]))
            prev = x0s.get(y)                                # warm start: runner / sire / dam from last week
            x0 = None if prev is None else np.concatenate([prev[0], np.zeros(n_td), prev[1], prev[2]])
            x = lsqr(Ay, rhs, damp=LSQ_DAMP, x0=x0, atol=1e-6, btol=1e-6, iter_lim=200)[0]
            rnr, td = x[:n_r], x[n_r:n_r + n_td]
            sire, dam = x[n_r + n_td:n_r + n_td + n_s], x[n_r + n_td + n_s:]
            x0s[y] = (rnr, sire, dam)
            trap_mean = np.bincount(vt_inv, td, len(uvt)) / np.maximum(np.bincount(vt_inv, minlength=len(uvt)), 1)
            trap_t = np.where(hit, trap_mean[pos_c], 0.0)
            r_t = rnr[ent["runner_id"][2][tw]]
            si, di = ent["sire_id"][2][tw], ent["dam_id"][2][tw]
            s_t = np.where((si != 0) | (not ent["sire_id"][3]), sire[si], 0.0)
            d_t = np.where((di != 0) | (not ent["dam_id"][3]), dam[di], 0.0)
            out[f"lsq__{y}__rnr"][tw] = r_t
            out[f"lsq__{y}__sire"][tw] = s_t
            out[f"lsq__{y}__dam"][tw] = d_t
            out[f"lsq__{y}__trap"][tw] = trap_t
            out[f"lsq__{y}__total"][tw] = r_t + s_t + d_t + trap_t
        if log and wk % 364 == MONDAY0 % 364:
            log(f"  lsq week {wk}")
    ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


LSQ_FEATURES = {f"lsq__{y}__{part}": f"run-rating least squares on {'seconds behind the winner (negated)' if y == 'bhd' else 'the speed vs par'}: {part}"
                for y in ("bhd", "speed_par") for part in ("rnr", "sire", "dam", "trap", "total")}


# ---------------------------------------------------------------- entry points

def tables():
    return [ELO_TBL, MASSEY_TBL, LSQ_TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    fn = {ELO_TBL: compute_elo, MASSEY_TBL: compute_massey, LSQ_TBL: compute_lsq}[tbl]
    return fn(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    feats = {ELO_TBL: ELO_FEATURES, MASSEY_TBL: MASSEY_FEATURES, LSQ_TBL: LSQ_FEATURES}[tbl]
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
