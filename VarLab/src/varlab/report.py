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


def clogit(X, won, starts, iters=30):
    """Conditional logit with several features (columns of X, standardised by the caller). Returns (b, LL gain per
    race vs uniform). Newton's method with the within-race weighted covariance as the Hessian."""
    n, k = X.shape
    sizes = np.diff(np.append(starts, n))
    race = np.repeat(np.arange(len(starts)), sizes)
    b = np.zeros(k)
    for _ in range(iters):
        eta = X @ b
        e = np.exp(eta - np.repeat(np.maximum.reduceat(eta, starts), sizes))
        p = e / np.repeat(np.add.reduceat(e, starts), sizes)
        mu = np.add.reduceat(p[:, None] * X, starts)                  # race x k
        g = (np.add.reduceat(won[:, None] * X, starts) - mu).sum(0)
        xc = X - mu[race]
        h = -(p[:, None] * xc).T @ xc
        step = np.linalg.solve(h, g)
        b -= step
        if np.abs(step).max() < 1e-7:
            break
    eta = X @ b
    mx = np.maximum.reduceat(eta, starts)
    ll = (np.add.reduceat(eta * won, starts) - mx
          - np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes)), starts))).sum()
    return b, (ll + np.log(sizes).sum()) / len(starts)


def screen_set(con, cols, tbl_of):
    """Joint conditional logit of the features `cols` ({name: table}) on the selection years: (b, LL gain)."""
    tbls = sorted(set(tbl_of[c] for c in cols))
    sel = f"e.race_date BETWEEN DATE '{store.SELECTION[0]}' AND DATE '{store.SELECTION[1]}'"
    joins = " ".join(f"JOIN {store.SCHEMA}.{t} USING (race_id, runner_id)" for t in tbls)
    d = con.execute(f"""
        WITH r AS (SELECT race_id FROM canon.event e WHERE {sel} AND race_kind = 'race' AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2)
        SELECT e.race_id, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won,
               {', '.join(f'"{c}"' for c in cols)}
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
