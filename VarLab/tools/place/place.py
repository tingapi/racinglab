"""E17 prototype: place strength (tools/place). Multi-success conditional logits for finishing in the top 3 and
the bottom 2, a win-only control, and a two-stage Thurstonian model with a per-dog sigma.

Outcomes (per race, the runners who took part): finishers ranked by finish position; dnf and disqualified after every
finisher, tied among themselves. A tie block holding ordinal positions lo..hi shares them: a runner's top-3 share is
y = |[lo, hi] intersect [1, 3]| / (hi - lo + 1), and its bottom-2 share the same with [n - 1, n]. So the shares in a
race add to k, and the fractional likelihood sum(y eta) - ln e_k equals the average log-likelihood over every way of
breaking the ties (e_k does not depend on the set).

Multi-success conditional logit (k successes per race):
  P(S) = exp(sum over S of eta) / e_k(w),  w_i = exp(eta_i),  e_k the elementary symmetric polynomial
  pi_i = P(i in the set) = w_i e_{k-1}(w without i) / e_k(w);   d ll / d eta_i = y_i - pi_i
k = 1 is the ordinary conditional logit. Races are padded to K columns (NaN = no runner).

Thurstonian (two-stage): perf_i = mu_i + sigma_i e_i, e_i ~ N(0, 1) independent;
  mu_i = a1 top3_eta_i + a2 bot2_eta_i,   ln sigma_i = g . z_i  (z standardised, so mean ln sigma is about 0)
  P(i in the top k) = E_z[P(at most k - 1 rivals beat mu_i + sigma_i z)], the count of rivals that beat it is
  Poisson-binomial with P(j beats) = Phi((mu_j - x) / sigma_j); bottom k likewise with rivals below. Gauss-Hermite
  over z. Fitted by the composite (per-runner Bernoulli) log-likelihood of win, top 3 and bottom 2."""
import math

import numpy as np
from numba import njit

K_TOP, K_BOT = 3, 2
NODES = 24


# ---------------------------------------------------------------- outcomes

def shares(race, key, k_top=K_TOP, k_bot=K_BOT):
    """race: race ids (rows of a race adjacent); key: finishing key (finish position; non-finishers larger than any,
    equal among themselves). Returns (win, top, bot) shares per row (rows of races too small for k get NaN)."""
    race = np.asarray(race)
    key = np.asarray(key, np.float64)
    if len(race) == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    o = np.lexsort((key, race))
    r, kk = race[o], key[o]
    st = np.flatnonzero(np.r_[True, r[1:] != r[:-1]])
    n = np.diff(np.append(st, len(r)))
    nr = np.repeat(n, n)
    pos = np.arange(len(r)) - np.repeat(st, n) + 1                    # ordinal position 1..n
    blk = np.flatnonzero(np.r_[True, (r[1:] != r[:-1]) | (kk[1:] != kk[:-1])])
    bl = np.diff(np.append(blk, len(r)))
    lo = np.repeat(pos[blk], bl).astype(np.float64)
    hi = lo + np.repeat(bl, bl) - 1
    span = hi - lo + 1

    def share(a, b):
        return np.clip(np.minimum(hi, b) - np.maximum(lo, a) + 1, 0, None) / span

    win, top, bot = share(1, 1), share(1, k_top), share(nr - k_bot + 1, nr)
    top = np.where(nr > k_top, top, np.nan)
    bot = np.where(nr > k_bot, bot, np.nan)
    out = [np.empty(len(r)) for _ in range(3)]
    for a, v in zip(out, (win, top, bot)):
        a[o] = v
    return tuple(out)


# ---------------------------------------------------------------- padding

def pad_index(race):
    """Rows sorted by race -> (row -> r, row -> slot, R, K)."""
    race = np.asarray(race)
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    r = np.repeat(np.arange(len(st)), sz)
    return r, np.arange(len(race)) - st[r], len(st), int(sz.max())


def to_pad(v, r, s, R, K, fill=np.nan):
    a = np.full((R, K), fill)
    a[r, s] = v
    return a


# ---------------------------------------------------------------- multi-success conditional logit

def esp(W, k):
    """Elementary symmetric polynomials e_0..e_k of each row of W (R, K) (zeros for empty slots)."""
    E = np.zeros((W.shape[0], k + 1))
    E[:, 0] = 1.0
    for j in range(W.shape[1]):
        w = W[:, j]
        for m in range(k, 0, -1):
            E[:, m] += w * E[:, m - 1]
    return E


def set_probs(eta_pad, k):
    """pi (R, K): P(each runner is among the k successes) and ln e_k per race. eta_pad NaN = no runner."""
    ok = np.isfinite(eta_pad)
    m = np.nanmax(eta_pad, 1, keepdims=True)
    W = np.where(ok, np.exp(np.where(ok, eta_pad - m, 0.0)), 0.0)
    E = esp(W, k)
    # e_{k-1} without i = sum_{j=0}^{k-1} (-w_i)^j e_{k-1-j}
    Em = np.zeros_like(W)
    for j in range(k):
        Em += (-W) ** j * E[:, [k - 1 - j]]
    with np.errstate(invalid="ignore", divide="ignore"):
        pi = W * Em / E[:, [k]]
    return np.where(ok, pi, np.nan), np.log(E[:, k]) + k * m[:, 0]


def loglik(beta, Z, y_pad, r, s, R, K, k, ridge=0.0):
    """Fractional multi-success log-likelihood (sum over races) and its gradient; rows of Z are runners (sorted by
    race), y_pad the shares padded, races whose shares are NaN skipped."""
    eta = Z @ beta
    E = to_pad(eta, r, s, R, K)
    pi, lek = set_probs(E, k)
    use = np.isfinite(y_pad).any(1) & np.isfinite(lek)
    yv = np.nan_to_num(y_pad)
    ll = float((np.nansum(yv * E, 1) - lek)[use].sum())
    d = np.where(use[:, None], yv - np.nan_to_num(pi), 0.0)[r, s]
    g = Z.T @ d
    return ll - 0.5 * ridge * beta @ beta, g - ridge * beta


def fit(Z, y, race, k, ridge=1.0, maxiter=400, log=print):
    """L-BFGS on the fractional multi-success likelihood. Z standardised (no intercept: it cancels within a race)."""
    from scipy.optimize import minimize
    r, s, R, K = pad_index(race)
    yp = to_pad(y, r, s, R, K)
    n_r = int(np.isfinite(yp).any(1).sum())

    def f(b):
        ll, g = loglik(b, Z, yp, r, s, R, K, k, ridge)
        return -ll / n_r, -g / n_r

    res = minimize(f, np.zeros(Z.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": maxiter})
    # against picking k at random: ln C(n, k)
    n = np.isfinite(to_pad(np.ones(len(race)), r, s, R, K)).sum(1)
    use = np.isfinite(yp).any(1)
    base = float(np.mean([math.lgamma(m + 1) - math.lgamma(k + 1) - math.lgamma(m - k + 1) for m in n[use]]))
    log(f"  k={k}: {res.nit} iterations, {n_r:,} races, ll {-res.fun:.5f} per race (random {-base:.5f}, gain "
        f"{-res.fun + base:.5f}){'' if res.success else ' NOT CONVERGED: ' + str(res.message)}")
    return res.x, {"ll": -float(res.fun), "random": -base, "gain": -float(res.fun) + base, "races": n_r,
                   "iterations": int(res.nit), "converged": bool(res.success)}


def predict(eta, race, k):
    """P(in the k successes) per row over the rows of each race (the declared field)."""
    r, s, R, K = pad_index(race)
    pi, _ = set_probs(to_pad(eta, r, s, R, K), k)
    return pi[r, s]


# ---------------------------------------------------------------- Thurstonian

@njit(cache=True)
def _thu(starts, mu, sg, t, w, k_top, k_bot):
    """P(win), P(top k_top), P(bottom k_bot) per row. Gauss-Hermite nodes t, weights w (sum 1, for N(0, 1))."""
    n = len(mu)
    pw, pt, pb = np.zeros(n), np.zeros(n), np.zeros(n)
    kmax = max(k_top, k_bot)
    above = np.zeros(kmax + 1)
    below = np.zeros(kmax + 1)
    for r in range(len(starts)):
        lo = starts[r]
        hi = starts[r + 1] if r + 1 < len(starts) else n
        m = hi - lo
        for i in range(lo, hi):
            acc_w, acc_t, acc_b = 0.0, 0.0, 0.0
            for q in range(len(t)):
                x = mu[i] + sg[i] * t[q]
                for c in range(kmax + 1):
                    above[c] = 0.0
                    below[c] = 0.0
                above[0] = 1.0
                below[0] = 1.0
                for j in range(lo, hi):
                    if j == i:
                        continue
                    p = 0.5 * math.erfc(-(mu[j] - x) / (sg[j] * math.sqrt(2.0)))      # P(j ahead of x)
                    for c in range(kmax, 0, -1):
                        above[c] = above[c] * (1 - p) + above[c - 1] * p
                        below[c] = below[c] * p + below[c - 1] * (1 - p)
                    above[0] *= 1 - p
                    below[0] *= p
                a_top = 0.0
                for c in range(min(k_top, m)):
                    a_top += above[c]
                a_bot = 0.0
                for c in range(min(k_bot, m)):
                    a_bot += below[c]
                acc_w += w[q] * above[0]
                acc_t += w[q] * a_top
                acc_b += w[q] * a_bot
            pw[i], pt[i], pb[i] = acc_w, acc_t, acc_b
    return pw, pt, pb


def gh():
    t, w = np.polynomial.hermite.hermgauss(NODES)
    return t * math.sqrt(2.0), w / math.sqrt(math.pi)


def thurstone(race, mu, sigma, k_top=K_TOP, k_bot=K_BOT):
    race = np.asarray(race)
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]).astype(np.int64)
    t, w = gh()
    out = _thu(st, np.asarray(mu, np.float64), np.asarray(sigma, np.float64), t, w, k_top, k_bot)
    n = np.repeat(np.diff(np.append(st, len(race))), np.diff(np.append(st, len(race))))
    res = []
    for p, k in zip(out, (1, k_top, k_bot)):     # remove the quadrature error: the race's shares add to min(k, n)
        tot = np.repeat(np.add.reduceat(p, st), np.diff(np.append(st, len(race))))
        res.append(p * np.minimum(k, n) / tot)
    return tuple(res)


def thu_params(v, A, Zs):
    """v = (a1, a2, g...) -> mu, sigma. A: (n, 2) [top3_eta, bot2_eta]; Zs: (n, m) standardised sigma inputs."""
    return A @ v[:2], np.exp(np.clip(Zs @ v[2:], -3, 3))


def thu_ll(v, race, A, Zs, yw, yt, yb):
    """Mean composite log-likelihood per runner (win, top 3, bottom 2; NaN shares skipped)."""
    mu, sg = thu_params(v, A, Zs)
    pw, pt, pb = thurstone(race, mu, sg)
    tot, n = 0.0, 0
    for p, y in ((pw, yw), (pt, yt), (pb, yb)):
        ok = np.isfinite(y)
        p = np.clip(p[ok], 1e-9, 1 - 1e-9)
        tot += float((y[ok] * np.log(p) + (1 - y[ok]) * np.log1p(-p)).sum())
        n += int(ok.sum())
    return tot / n


def thu_fit(race, A, Zs, yw, yt, yb, log=print):
    from scipy.optimize import minimize
    v0 = np.r_[1.0, -1.0, np.zeros(Zs.shape[1])]
    f = lambda v: -thu_ll(v, race, A, Zs, yw, yt, yb)  # noqa: E731
    # sigma fixed at 1 first (a only), then everything
    r1 = minimize(lambda a: f(np.r_[a, np.zeros(Zs.shape[1])]), v0[:2], method="Nelder-Mead",
                  options={"xatol": 1e-4, "fatol": 1e-7, "maxiter": 400})
    log(f"  sigma = 1: a {r1.x.round(4).tolist()}, mean composite ll {-r1.fun:.6f}")
    res = minimize(f, np.r_[r1.x, np.zeros(Zs.shape[1])], method="L-BFGS-B",
                   options={"maxiter": 200, "eps": 1e-4})
    log(f"  free sigma: {res.nit} iterations, mean composite ll {-res.fun:.6f}; v {res.x.round(4).tolist()}")
    return res.x, {"ll_sigma1": -float(r1.fun), "a_sigma1": r1.x.tolist(), "ll": -float(res.fun),
                   "iterations": int(res.nit), "converged": bool(res.success)}
