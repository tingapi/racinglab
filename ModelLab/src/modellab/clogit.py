"""Conditional logit for one winner per race: P(i wins r) = exp(x_i . b) / sum_{j in r} exp(x_j . b).

Rows are grouped by race: `starts` are the first row of each race (rows of a race contiguous), `won` is 1 for the
single winner of each race. The caller prepares X (standardised, no NaN). Fitted by Newton's method with step
halving and a small ridge; columns with no within-race variation are dropped (coefficient 0), since a race constant
cancels in the softmax.
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class Fit:
    coef: np.ndarray        # (k,), 0 for dropped columns
    kept: np.ndarray        # (k,) bool
    iterations: int
    loglik: float           # training log-likelihood (unpenalised) at coef
    converged: bool


def races(starts, n):
    """(sizes, race index per row) from the race start rows."""
    starts = np.asarray(starts)
    sizes = np.diff(np.append(starts, n))
    return sizes, np.repeat(np.arange(len(starts)), sizes)


def starts_of(race_id):
    """Start rows of each race in a race-sorted id array; refuses ids that are not contiguous."""
    race_id = np.asarray(race_id)
    starts = np.flatnonzero(np.r_[True, race_id[1:] != race_id[:-1]])
    if len(np.unique(race_id)) != len(starts):
        raise ValueError("rows of a race are not contiguous")
    return starts


def winners_of(won, starts):
    """Row of the single winner in each race; refuses races with no winner or more than one."""
    won = np.asarray(won)
    per = np.add.reduceat(won.astype(np.int64), starts)
    if (per != 1).any():
        raise ValueError(f"{int((per != 1).sum())} races do not have exactly one winner")
    return np.flatnonzero(won)


def race_loglik(eta, winners, starts):
    """log P(winner) per race for the linear index eta."""
    n = len(eta)
    sizes, _ = races(starts, n)
    mx = np.maximum.reduceat(eta, starts)
    lse = mx + np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes)), starts))
    return eta[winners] - lse


def fit(X, won, starts, ridge=1e-6, max_iter=50, tol=1e-7, max_halvings=30, accept_tol=1e-9, var_tol=1e-9):
    """Maximise LL(b) - lam/2 |b|^2, lam = ridge x races, from b = 0.

    Each iteration: gradient g = sum_r (x_winner - m_r) - lam b, Hessian H = -sum_rows p (x - m_r)(x - m_r)' - lam I,
    step s = solve(H, g); try b - t s from t = 1, halving t until the objective does not fall by more than accept_tol
    (at most max_halvings tries, then the last try is taken); stop when max |t s| < tol.
    A column is dropped when sum_rows (x - race mean)^2 <= var_tol x rows."""
    X = np.asarray(X, dtype=np.float64)
    n, k = X.shape
    sizes, race = races(starts, n)
    winners = winners_of(won, starts)
    rm = np.add.reduceat(X, starts) / sizes[:, None]
    keep = ((X - rm[race]) ** 2).sum(0) > var_tol * n
    full = np.zeros(k)
    if not keep.any():
        return Fit(full, keep, 0, float(race_loglik(np.zeros(n), winners, starts).sum()), True)
    Xk = np.ascontiguousarray(X[:, keep])
    lam = ridge * len(starts)
    xw = Xk[winners].sum(0)

    def objective(b):
        ll = race_loglik(Xk @ b, winners, starts).sum()
        return ll - 0.5 * lam * (b @ b), ll

    b = np.zeros(Xk.shape[1])
    obj, ll = objective(b)
    it, converged = 0, False
    for it in range(1, max_iter + 1):
        eta = Xk @ b
        e = np.exp(eta - np.repeat(np.maximum.reduceat(eta, starts), sizes))
        p = e / np.repeat(np.add.reduceat(e, starts), sizes)
        m = np.add.reduceat(p[:, None] * Xk, starts)
        g = xw - m.sum(0) - lam * b
        xc = Xk - m[race]
        H = -(xc * p[:, None]).T @ xc - lam * np.eye(Xk.shape[1])
        s = np.linalg.solve(H, g)
        t = 1.0
        for h in range(max_halvings):
            nb = b - t * s
            nobj, nll = objective(nb)
            if nobj >= obj - accept_tol or h == max_halvings - 1:
                break
            t /= 2
        b, obj, ll = nb, nobj, nll
        if np.abs(t * s).max() < tol:
            converged = True
            break
    full[keep] = b
    return Fit(full, keep, it, float(ll), converged)
