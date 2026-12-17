"""E14 prototype: race shape v2 (sh2__*), for every declared race entry (tools/shape2).

Inputs are the stored as-at features of today's declared runners, combined within the race (as feat.shp, E4): E10's
early-pace rating (bep__mu, bep__sd_pred; higher = faster away), E11's shrunk line chances (br__line_rails__p,
br__line_wide__p) and early-trouble rate (br__tr_early__ae), and the declared trap. Field = every declared entry (entry
status is a result). Nothing else of today's race is read.

Parts (PARTS):
  line   expected line (P wide - P rails) and against the draw (the trap's place in the field, -1 inside .. +1
         outside); crossing with the nearest occupied trap inside (it goes wide while I hold the rails) and outside
         (I go wide while it holds the rails), and over the field weighted by 1 / trap gap^k
  crowd  P(|early_i - early_j| < delta) from the two predictive spreads, summed over the field weighted by 1 / trap
         gap^k, over the two trap neighbours, and over the race; the number of dogs within delta of the fastest
  gap    early-pace gap to the nearest dog, the nearest faster, the nearest slower, and the nearest within 2 traps
  inter  expected interference: sum over rivals of weight x P(close early) x P(lines cross); crowding and
         interference x my early-trouble rate
delta and k are fitted on 2015-2016 so the crowding index best predicts the comments' early trouble (tr_early).
"""
import numpy as np
from scipy.special import ndtr

PARTS = {
    "line": ["line_exp", "line_vs_draw", "conf_in", "conf_out", "conf_field"],
    "crowd": ["crowd", "crowd_nb", "race_crowd", "n_near_top"],
    "gap": ["gap_near", "gap_faster", "gap_slower", "gap_near2"],
    "inter": ["interf", "interf_x_tr", "crowd_x_tr"],
}
FEATURES = [f"sh2__{f}" for v in PARTS.values() for f in v]
DELTAS = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
KS = (0.0, 1.0, 2.0)


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids)})"


def load(con, events="canon.event", race_ids=None, early="feat.bayes_early", rates="feat.bayes_rates", where=""):
    """Declared race entries with the inputs, sorted by race, trap, runner."""
    q = con.execute(f"""
        SELECT e.source, e.race_id, e.runner_id, e.race_date, e.start_pos::DOUBLE AS trap,
               x.bep__mu AS mu, x.bep__sd_pred AS sd, r.br__line_rails__p AS pr, r.br__line_wide__p AS pw,
               r.br__tr_early__ae AS tr
        FROM {events} e LEFT JOIN {early} x USING (race_id, runner_id) LEFT JOIN {rates} r USING (race_id, runner_id)
        WHERE e.race_kind = 'race'{_ids_sql(race_ids)}{where}
        ORDER BY e.race_id, e.start_pos NULLS LAST, e.runner_id""").fetchnumpy()
    return {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.data) if np.ma.isMaskedArray(v) else np.asarray(v)
            for k, v in q.items()}


def pad(race, *cols):
    """Rows sorted by race -> (R, K) arrays (NaN padded), and the (row -> r, k) index."""
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    r = np.repeat(np.arange(len(st)), sz)
    k = np.arange(len(race)) - st[r]
    K = int(sz.max()) if len(sz) else 1
    out = []
    for c in cols:
        a = np.full((len(st), K), np.nan)
        a[r, k] = c
        out.append(a)
    return r, k, out


def crowd_matrix(M, S, delta):
    """P(|e_i - e_j| < delta) for every pair, e ~ N(M, S^2) independently; 0 on the diagonal and for missing."""
    D = M[:, :, None] - M[:, None, :]
    s = np.sqrt(S[:, :, None] ** 2 + S[:, None, :] ** 2)
    with np.errstate(invalid="ignore"):
        c = ndtr((delta - D) / s) - ndtr((-delta - D) / s)
    c = np.nan_to_num(c)
    c[:, np.arange(M.shape[1]), np.arange(M.shape[1])] = 0.0
    return c


def trap_weight(T, k):
    G = np.abs(T[:, :, None] - T[:, None, :])
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.where(np.isfinite(G) & (G > 0), G ** -k, 0.0)
    return w, G


def features(d, delta, k, chunk=100_000):
    """sh2__* for every row of d (sorted by race). Returns ids and a dict of float arrays (row order of d)."""
    race = np.asarray(d["race_id"])
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    cuts = list(st[::chunk]) + [len(race)]
    parts = [_block({c: d[c][a:b] for c in ("race_id", "mu", "sd", "trap", "pr", "pw", "tr")}, delta, k)
             for a, b in zip(cuts[:-1], cuts[1:])]
    out = {n: np.concatenate([p[n] for p in parts]) if parts else np.zeros(0) for n in FEATURES}
    ids = {"source": d["source"], "race_id": np.asarray(d["race_id"], np.int64),
           "runner_id": np.asarray(d["runner_id"], np.int64)}
    return ids, out


def _block(d, delta, k):
    r, kk, (M, S, T, PR, PW, TR) = pad(d["race_id"], d["mu"], d["sd"], d["trap"], d["pr"], d["pw"], d["tr"])
    R, K = M.shape
    has = np.isfinite(M)
    tv = np.isfinite(T)
    # the trap's place in the field: -1 innermost .. +1 outermost (0 if alone)
    rank = np.where(tv, (tv[:, None, :] & (T[:, None, :] < T[:, :, None])).sum(2), np.nan)
    nt = tv.sum(1, keepdims=True)
    pos = np.where(nt > 1, 2.0 * rank / np.maximum(nt - 1, 1) - 1.0, 0.0)
    PR0, PW0 = np.nan_to_num(PR), np.nan_to_num(PW)
    L = PW - PR
    c = crowd_matrix(M, S, delta)
    w, G = trap_weight(T, k)
    inside = T[:, None, :] < T[:, :, None]                           # j drawn inside i
    outside = T[:, None, :] > T[:, :, None]
    cross = np.where(inside, PW0[:, None, :] * PR0[:, :, None], np.where(outside, PW0[:, :, None] * PR0[:, None, :], 0))
    # nearest occupied trap inside / outside
    Ti = np.where(inside, T[:, None, :], -np.inf)
    a = Ti.argmax(2)
    has_a = np.isfinite(Ti.max(2))
    To = np.where(outside, T[:, None, :], np.inf)
    b = To.argmin(2)
    has_b = np.isfinite(To.min(2))
    ii = np.arange(R)[:, None]
    f = {}
    f["line_exp"] = L
    f["line_vs_draw"] = L - pos
    f["conf_in"] = np.where(has_a, PW0[ii, a] * PR0, 0.0)
    f["conf_out"] = np.where(has_b, PW0 * PR0[ii, b], 0.0)
    f["conf_field"] = (w * cross).sum(2)
    f["crowd"] = (w * c).sum(2)
    ca = np.take_along_axis(c, a[:, :, None], 2)[:, :, 0]
    cb = np.take_along_axis(c, b[:, :, None], 2)[:, :, 0]
    f["crowd_nb"] = np.where(has_a, ca, 0.0) + np.where(has_b, cb, 0.0)
    f["race_crowd"] = np.repeat(0.5 * (w * c).sum((1, 2))[:, None], K, 1)
    top = np.nanmax(np.where(has, M, -np.inf), 1, keepdims=True)
    f["n_near_top"] = np.repeat(((top - M < delta) & has).sum(1, keepdims=True) - 1.0, K, 1)
    D = M[:, None, :] - M[:, :, None]                                  # rival j less me
    eye = np.eye(K, dtype=bool)[None]
    ok = has[:, None, :] & has[:, :, None] & ~eye
    big = np.inf

    def mn(x, m):
        v = np.where(m, x, big).min(2)
        return np.where(np.isfinite(v), v, np.nan)
    f["gap_near"] = mn(np.abs(D), ok)
    f["gap_faster"] = mn(D, ok & (D > 0))
    f["gap_slower"] = mn(-D, ok & (D <= 0))
    f["gap_near2"] = mn(np.abs(D), ok & (G <= 2))
    f["interf"] = (w * c * cross).sum(2)
    f["interf_x_tr"] = f["interf"] * TR
    f["crowd_x_tr"] = f["crowd"] * TR
    out = {}
    for n in [x for v in PARTS.values() for x in v]:
        x = np.asarray(f[n], np.float64)[r, kk]
        x[~has[r, kk]] = np.nan                                         # no early rating: unknown
        out[f"sh2__{n}"] = x
    return out


# ------------------------------------------------------------------ fit

def _logit_ll(X, y, iters=25):
    """Mean log-likelihood of a logistic regression (Newton)."""
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ b))
        g = X.T @ (y - p)
        H = (X * (p * (1 - p))[:, None]).T @ X + 1e-9 * np.eye(X.shape[1])
        step = np.linalg.solve(H, g)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    p = np.clip(1 / (1 + np.exp(-X @ b)), 1e-12, 1 - 1e-12)
    return float(np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), b


def trap_design(trap, *cols):
    traps = [1, 2, 3, 4, 5, 6]
    X = [np.ones(len(trap))] + [(trap == t).astype(float) for t in traps[1:]] + list(cols)
    return np.column_stack(X)


def fit(d, y, mask, log=print):
    """delta, k maximising the early-trouble log-likelihood of trap + crowding index (rows with mask, y known)."""
    m = mask & np.isfinite(y) & np.isfinite(d["mu"])
    trap = np.nan_to_num(d["trap"][m])
    base, _ = _logit_ll(trap_design(trap), y[m])
    best = None
    grid = []
    for delta in DELTAS:
        for k in KS:
            _, f = features(d, delta, k)
            x = f["sh2__crowd"][m]
            ll, b = _logit_ll(trap_design(trap, x), y[m])
            grid.append({"delta": delta, "k": k, "ll": ll, "slope": float(b[-1])})
            log(f"  delta {delta:4.2f} k {k:.0f}: loglik {ll:.6f} (traps only {base:.6f}) slope {b[-1]:+.4f}")
            if best is None or ll > best["ll"]:
                best = grid[-1]
    return {"delta": best["delta"], "k": best["k"], "ll": best["ll"], "ll_traps": base, "grid": grid,
            "rows": int(m.sum())}
