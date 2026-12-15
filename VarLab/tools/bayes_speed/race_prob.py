"""Race probabilities from independent normal runs X_i ~ N(mu_i, s_i^2) (higher = faster): the probability that
runner i beats each rival, all of them (win), or all but one or two (top 2, top 3), by Gauss-Hermite quadrature
over i's run with a Poisson-binomial count of the rivals faster than it. No fitting."""
import math

import numpy as np
from numba import njit

NODES = 40


@njit(cache=True)
def _race(starts, mu, s, t, w):
    n = len(mu)
    pwin = np.zeros(n)
    p2 = np.zeros(n)
    p3 = np.zeros(n)
    pb_mean = np.zeros(n)
    pb_min = np.ones(n)
    rank = np.zeros(n)
    gap = np.zeros(n)
    r2 = math.sqrt(2.0)
    for r in range(len(starts)):
        lo = starts[r]
        hi = starts[r + 1] if r + 1 < len(starts) else n
        for i in range(lo, hi):
            best = -1e300
            rk = 1.0
            sm = 0.0
            for j in range(lo, hi):
                if j == i:
                    continue
                pb = 0.5 * math.erfc(-(mu[i] - mu[j]) / math.sqrt(2.0 * (s[i] ** 2 + s[j] ** 2)))
                sm += pb
                pb_min[i] = min(pb_min[i], pb)
                if mu[j] > best:
                    best = mu[j]
                if mu[j] > mu[i]:
                    rk += 1.0
            if hi - lo > 1:
                pb_mean[i] = sm / (hi - lo - 1)
                gap[i] = mu[i] - best
            rank[i] = rk
            for k in range(len(t)):
                x = mu[i] + r2 * s[i] * t[k]
                c0, c1, c2 = 1.0, 0.0, 0.0          # P(0, 1, 2 rivals faster than x)
                for j in range(lo, hi):
                    if j == i:
                        continue
                    pj = 0.5 * math.erfc((x - mu[j]) / (r2 * s[j]))        # P(X_j > x)
                    c2 = c2 * (1 - pj) + c1 * pj
                    c1 = c1 * (1 - pj) + c0 * pj
                    c0 = c0 * (1 - pj)
                pwin[i] += w[k] * c0
                p2[i] += w[k] * (c0 + c1)
                p3[i] += w[k] * (c0 + c1 + c2)
    return pwin, p2, p3, pb_mean, pb_min, rank, gap


def probabilities(race, mu, s):
    """race: race ids, rows of one race adjacent. Returns a dict of per-row arrays."""
    t, w = np.polynomial.hermite.hermgauss(NODES)
    starts = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]).astype(np.int64)
    pw, p2, p3, pbm, pbn, rk, gap = _race(starts, np.asarray(mu, np.float64), np.asarray(s, np.float64), t,
                                          w / math.sqrt(math.pi))
    return {"p_win": pw, "log_p_win": np.log(np.maximum(pw, 1e-12)), "p_top2": p2, "p_top3": p3,
            "p_beat_mean": pbm, "p_beat_min": pbn, "mu_rank": rk, "mu_gap": gap}
