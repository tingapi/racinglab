"""Collateral form (CF): a dynamic Gaussian paired-comparison model on the cleaned speed figure, solved jointly over
every dog in a window, so that a dog's rating moves when the dogs it has met (or theirs) run again.

Model (race r on day t, clean runners i):
    y_ir = a_i(t) + b_r + e_ir,    e ~ N(0, s2)
    a_i(t2) - a_i(t1) ~ N(0, q (t2 - t1)) between a dog's run days;  a_i(first in window) ~ N(0, P0)
    b_r ~ N(B_MEAN, B_VAR)  (a free race effect: going, wind, par error; only within-race margins inform a)
y is E9's input: coalesce(speed_par_net, speed_par) on clean runs (varlab.features.e9._x_sql), races only.

The posterior mean of (a, b) given the window's runs is one sparse SPD system A z = c, solved by Jacobi-preconditioned
conjugate gradients (warm-started from the previous solve). It depends only on q / s2 and P0 / s2. A dog's value on
day D is its last state before D in the solve on runs of days [D - WINDOW, D - 1]. Its sd: the Kalman variance of
its own chain at the last state (opponents and race effects held fixed), plus q x days since; it depends only on the
dog's run days, not on y.
"""
import numpy as np
from numba import njit
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import LinearOperator, cg

WINDOW = 730
B_MEAN, B_VAR = 99.2, 100.0       # race-effect prior: about E9's m0, so weak that it only fixes empty races


class Data:
    """All clean race runs, sorted by dog, day, race: arrays dog, day, race (0..n_races-1), y, state (0..n_states-1,
    one per dog x run day), plus per state: s_dog, s_day; per race: r_day; per obs: n_opp (clean rivals - 1)."""

    def __init__(self, dog, day, race_id, y):
        o = np.lexsort((race_id, day, dog))
        self.dog, self.day, self.y = dog[o].astype(np.int64), day[o].astype(np.int64), y[o].astype(np.float64)
        self.race_ids, self.race = np.unique(race_id[o], return_inverse=True)
        new = np.r_[True, (self.dog[1:] != self.dog[:-1]) | (self.day[1:] != self.day[:-1])]
        self.state = np.cumsum(new) - 1
        self.s_dog, self.s_day = self.dog[new], self.day[new]
        self.n_states, self.n_races = int(self.state[-1]) + 1, len(self.race_ids)
        self.r_day = np.zeros(self.n_races, np.int64)
        self.r_day[self.race] = self.day
        cnt = np.bincount(self.race, minlength=self.n_races)
        self.n_opp = (cnt[self.race] - 1).astype(np.int64)
        # links between consecutive states of a dog
        same = self.s_dog[1:] == self.s_dog[:-1]
        self.l_from = np.nonzero(same)[0]
        self.l_to = self.l_from + 1
        self.l_dt = (self.s_day[self.l_to] - self.s_day[self.l_from]).astype(np.float64)
        first = np.r_[True, ~same]
        self.s_first_dog = first                       # first state of the dog in all the data
        # per dog: the block of its states [dog_lo, dog_hi)
        self.dogs, self.dog_lo = np.unique(self.s_dog, return_index=True)
        self.dog_hi = np.r_[self.dog_lo[1:], self.n_states]
        self.a = np.zeros(self.n_states)               # the latest solve's state means (warm start)
        self.b = np.full(self.n_races, B_MEAN)


def window(D, lo_day, hi_day):
    """Index sets for runs of days [lo_day, hi_day)."""
    sm = (D.s_day >= lo_day) & (D.s_day < hi_day)
    om = (D.day >= lo_day) & (D.day < hi_day)
    rm = (D.r_day >= lo_day) & (D.r_day < hi_day)
    lm = sm[D.l_from] & sm[D.l_to]
    return np.nonzero(sm)[0], np.nonzero(om)[0], np.nonzero(rm)[0], np.nonzero(lm)[0]


def solve(D, lo_day, hi_day, q_r, p0_r, rtol=1e-8, maxiter=2000):
    """Posterior mean of the window's states and race effects (s2 = 1: only the ratios matter); writes D.a, D.b.
    Returns (iterations, states in the window)."""
    si, oi, ri, li = window(D, lo_day, hi_day)
    ns, nr = len(si), len(ri)
    if ns == 0:
        return 0, si
    smap = np.full(D.n_states, -1, np.int64)
    smap[si] = np.arange(ns)
    rmap = np.full(D.n_races, -1, np.int64)
    rmap[ri] = ns + np.arange(nr)
    s_o, r_o, y = smap[D.state[oi]], rmap[D.race[oi]], D.y[oi]
    lf, lt, w = smap[D.l_from[li]], smap[D.l_to[li]], 1.0 / (q_r * D.l_dt[li])
    # the first state of each dog in the window carries the prior
    has_prev = np.zeros(ns, bool)
    has_prev[lt] = True
    pr = np.nonzero(~has_prev)[0]
    n = ns + nr
    rows = np.concatenate([s_o, r_o, s_o, r_o, lf, lt, lf, lt, pr, ns + np.arange(nr)])
    cols = np.concatenate([s_o, r_o, r_o, s_o, lf, lt, lt, lf, pr, ns + np.arange(nr)])
    vals = np.concatenate([np.ones(len(oi)), np.ones(len(oi)), np.ones(len(oi)), np.ones(len(oi)),
                           w, w, -w, -w, np.full(len(pr), 1.0 / p0_r), np.full(nr, 1.0 / B_VAR)])
    A = coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsr()
    c = np.bincount(s_o, y, n) + np.bincount(r_o, y, n)
    c[ns:] += B_MEAN / B_VAR
    dinv = 1.0 / A.diagonal()
    M = LinearOperator((n, n), matvec=lambda v: dinv * v, dtype=np.float64)
    x0 = np.concatenate([D.a[si], D.b[ri]])
    it = [0]
    x, info = cg(A, c, x0=x0, rtol=rtol, maxiter=maxiter, M=M, callback=lambda _: it.__setitem__(0, it[0] + 1))
    if info > 0:
        raise RuntimeError(f"CG did not converge in {maxiter} iterations")
    D.a[si], D.b[ri] = x[:ns], x[ns:]
    return it[0], si


@njit(cache=True)
def _sd_pass(lo, hi, s_day, s_nobs, lo_day, q_r, p0_r):
    """Kalman variance (s2 = 1) at the dog's last state among states [lo, hi) with day >= lo_day; -1 if none."""
    P, last = -1.0, -1
    for k in range(lo, hi):
        if s_day[k] < lo_day:
            continue
        if last < 0:
            P = p0_r
        else:
            P += q_r * (s_day[k] - s_day[last])
        for _ in range(s_nobs[k]):
            P = P / (P + 1.0)
        last = k
    return P, last


@njit(cache=True)
def _targets(dogs_t, day_t, dogs, dog_lo, dog_hi, s_day, s_nobs, s_opp, window, q_r, p0_r):
    """Per target (dog, day): last state index (-1 = none), variance of the last state (s2 = 1), runs and rival-runs
    in the window."""
    n = len(dogs_t)
    last, var, nrun, nopp = np.full(n, -1), np.full(n, np.nan), np.zeros(n), np.zeros(n)
    for i in range(n):
        j = np.searchsorted(dogs, dogs_t[i])
        if j >= len(dogs) or dogs[j] != dogs_t[i]:
            continue
        lo, hi = dog_lo[j], dog_hi[j]
        hi = lo + np.searchsorted(s_day[lo:hi], day_t[i])          # states before the day only
        P, k = _sd_pass(lo, hi, s_day, s_nobs, day_t[i] - window, q_r, p0_r)
        if k < 0:
            continue
        last[i], var[i] = k, P
        for m in range(lo, hi):
            if s_day[m] >= day_t[i] - window:
                nrun[i] += s_nobs[m]
                nopp[i] += s_opp[m]
    return last, var, nrun, nopp


def state_counts(D):
    """Per state: observations and clean rivals met (for the sd pass and the support columns)."""
    return np.bincount(D.state, minlength=D.n_states), np.bincount(D.state, D.n_opp, D.n_states)


def targets(D, counts, dogs_t, day, q_r, p0_r, s2):
    """CF values for target dogs racing on `day`, from D.a (the solve on days [day - WINDOW, day - 1]).
    Returns mu, sd (predictive, of the ability), n_runs, n_meet, days (NaN where the dog has no run in the window)."""
    s_nobs, s_opp = counts
    last, var, nrun, nopp = _targets(np.asarray(dogs_t, np.int64), np.full(len(dogs_t), day, np.int64), D.dogs,
                                     D.dog_lo, D.dog_hi, D.s_day, s_nobs.astype(np.int64), s_opp, WINDOW, q_r, p0_r)
    has = last >= 0
    mu = np.where(has, D.a[np.maximum(last, 0)], 0.0)
    days = np.where(has, day - D.s_day[np.maximum(last, 0)], np.nan)
    v = np.where(has, var + q_r * np.nan_to_num(days), p0_r) * s2
    return mu, np.sqrt(v), nrun, nopp, days


def p_best(race, mu, sd, s2, draws=2000, seed=0):
    """P(fastest in the race): mu_i + sqrt(sd_i^2 + s2) z, Monte Carlo per race (rows grouped by race)."""
    rng = np.random.default_rng(seed)
    out = np.zeros(len(mu))
    starts = np.r_[0, np.nonzero(race[1:] != race[:-1])[0] + 1, len(race)]
    for a, b in zip(starts[:-1], starts[1:]):
        z = mu[a:b, None] + np.sqrt(sd[a:b, None] ** 2 + s2) * rng.standard_normal((b - a, draws))
        out[a:b] = np.bincount(z.argmax(0), minlength=b - a) / draws
    return out
