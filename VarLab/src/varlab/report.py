"""Quick signal screen for feature tables (docs/PILOT.md: a short report per step). Selection years only.

Per feature: a one-feature conditional logit for the winner, fitted by Newton's method, over races in the
selection years with one winner among the runners. The feature is standardised on those rows and missing values
are set to 0 (the mean), so coverage matters as well. Reported: coverage, the coefficient (per sd), and the
log-likelihood gain per race against a uniform model (nats). This is a screen, not ModelLab's assessment.
"""
import numpy as np

from . import store


def _races(con, tbl, names):
    sel = f"e.race_date BETWEEN DATE '{store.SELECTION[0]}' AND DATE '{store.SELECTION[1]}'"
    cols = ", ".join(f'f."{n}"' for n in names)
    d = con.execute(f"""
        WITH r AS (SELECT race_id FROM canon.event e WHERE {sel} AND race_kind = 'race' AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2)
        SELECT e.race_id, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won, {cols}
        FROM canon.event e JOIN r USING (race_id) JOIN {store.SCHEMA}.{tbl} f USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified')
        ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    return d


def clogit_1d(x, won, starts, iters=25):
    """Fit b in P(i wins) = exp(b x_i) / sum_race exp(b x_j). Returns (b, LL gain per race vs b = 0)."""
    n_r = len(starts)
    sizes = np.diff(np.append(starts, len(x)))
    ll0 = -np.log(sizes).sum()
    b = 0.0
    xw = np.add.reduceat(x * won, starts)
    for _ in range(iters):
        e = np.exp(b * x - np.repeat(np.maximum.reduceat(b * x, starts), sizes))
        s0 = np.add.reduceat(e, starts)
        s1 = np.add.reduceat(e * x, starts)
        s2 = np.add.reduceat(e * x * x, starts)
        mu = s1 / s0
        g = (xw - mu).sum()
        h = -(s2 / s0 - mu * mu).sum()
        if h >= 0:
            break
        step = g / h
        b -= step
        if abs(step) < 1e-7:
            break
    bx = b * x
    mx = np.maximum.reduceat(bx, starts)
    ll = (np.add.reduceat(bx * won, starts) - mx - np.log(np.add.reduceat(np.exp(bx - np.repeat(mx, sizes)), starts))).sum()
    return b, (ll - ll0) / n_r


def screen(con, tbl, names=None):
    """Rows (name, coverage, coef per sd, LL gain per race) for a feature table, sorted by gain."""
    if names is None:
        names = [r[0] for r in con.execute(f"SELECT name FROM {store.SCHEMA}.catalog WHERE tbl = ?", [tbl]).fetchall()]
    d = _races(con, tbl, names)
    rid = np.asarray(d["race_id"])
    won = np.asarray(d["won"], np.float64)
    starts = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    out = []
    for n in names:
        v = d[n]
        v = v.filled(np.nan) if np.ma.isMaskedArray(v) else np.asarray(v, np.float64)
        v = v.astype(np.float64)
        ok = ~np.isnan(v)
        cov = ok.mean()
        if cov == 0 or np.nanstd(v) == 0:
            out.append((n, cov, 0.0, 0.0))
            continue
        x = np.where(ok, (v - np.nanmean(v)) / np.nanstd(v), 0.0)
        b, gain = clogit_1d(x, won, starts)
        out.append((n, cov, b, gain))
    return sorted(out, key=lambda r: -r[3])


def _ll(X, b, won, starts, sizes):
    eta = X @ b
    mx = np.maximum.reduceat(eta, starts)
    return (np.add.reduceat(eta * won, starts) - mx
            - np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes)), starts))).sum()


def clogit(X, won, starts, iters=50, ridge=1e-6):
    """Conditional logit with several features (columns of X, standardised by the caller). Returns (b, LL gain per
    race vs uniform). Newton's method with step halving; a tiny ridge (ridge x races) keeps nearly collinear
    columns solvable; columns with no within-race variation are dropped (their b is 0)."""
    n, k = X.shape
    sizes = np.diff(np.append(starts, n))
    race = np.repeat(np.arange(len(starts)), sizes)
    rm = np.add.reduceat(X, starts) / sizes[:, None]
    keep = ((X - rm[race]) ** 2).sum(0) > 1e-9 * n
    Xk = X[:, keep]
    lam = ridge * len(starts)
    b = np.zeros(Xk.shape[1])
    ll = _ll(Xk, b, won, starts, sizes)
    for _ in range(iters):
        eta = Xk @ b
        e = np.exp(eta - np.repeat(np.maximum.reduceat(eta, starts), sizes))
        p = e / np.repeat(np.add.reduceat(e, starts), sizes)
        mu = np.add.reduceat(p[:, None] * Xk, starts)
        g = (np.add.reduceat(won[:, None] * Xk, starts) - mu).sum(0) - lam * b
        xc = Xk - mu[race]
        h = -(p[:, None] * xc).T @ xc - lam * np.eye(Xk.shape[1])
        step = np.linalg.solve(h, g)
        t = 1.0
        for _ in range(30):                           # halve until the penalised LL does not fall
            nb = b - t * step
            nll = _ll(Xk, nb, won, starts, sizes)
            if nll - 0.5 * lam * nb @ nb >= ll - 0.5 * lam * b @ b - 1e-9:
                break
            t /= 2
        b, ll = nb, nll
        if np.abs(t * step).max() < 1e-7:
            break
    full = np.zeros(k)
    full[keep] = b
    return full, (ll + np.log(sizes).sum()) / len(starts)


SP = "@sp"   # pseudo-feature: log of the SP-implied probability (a benchmark only: SP is set at the off)
FIG_BASE = ("rnr_any__fig_any__mean__hl30d", "rnr__fig__mean__hl4r", "rnr__fig_clean__mean__hl4r")


def screen_set(con, cols, tbl_of, sp_races=True):
    """Joint conditional logit of the features `cols` (names, or SP) on the selection years: (b, LL gain).
    sp_races: only races where every runner has an SP, so that results with and without SP compare."""
    feats = [c for c in cols if c != SP]
    tbls = sorted(set(tbl_of[c] for c in feats))
    sel = f"e.race_date BETWEEN DATE '{store.SELECTION[0]}' AND DATE '{store.SELECTION[1]}'"
    joins = " ".join(f"JOIN {store.SCHEMA}.{t} USING (race_id, runner_id)" for t in tbls)
    d = con.execute(f"""
        WITH r AS (SELECT race_id FROM canon.event e WHERE {sel} AND race_kind = 'race' AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                      {"AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND sp_decimal IS NULL) = 0" if sp_races else ""})
        SELECT e.race_id, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won,
               {', '.join(('ln(1 / e.sp_decimal) AS "@sp"' if c == SP else f'"{c}"') for c in cols)}
        FROM canon.event e JOIN r USING (race_id) {joins}
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    rid = np.asarray(d["race_id"])
    starts = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    X = []
    for c in cols:
        v = d[c].filled(np.nan) if np.ma.isMaskedArray(d[c]) else np.asarray(d[c], np.float64)
        v = v.astype(np.float64)
        X.append(np.where(np.isnan(v), 0.0, (v - np.nanmean(v)) / np.nanstd(v)))
    return clogit(np.column_stack(X), np.asarray(d["won"], np.float64), starts)


def three_way(con, new, tbl_of, base=FIG_BASE):
    """Gains (nats / race) of the features `new`: alone, added to the figure base, added to SP; and the base / SP
    references on the same races."""
    out = {}
    out["alone"] = screen_set(con, list(new), tbl_of)[1]
    out["base"] = screen_set(con, list(base), tbl_of)[1]
    out["base+new"] = screen_set(con, list(base) + list(new), tbl_of)[1]
    out["sp"] = screen_set(con, [SP], tbl_of)[1]
    out["sp+base"] = screen_set(con, [SP] + list(base), tbl_of)[1]
    out["sp+base+new"] = screen_set(con, [SP] + list(base) + list(new), tbl_of)[1]
    return out
