"""numba kernels for the aggregate engine (E1). Pure functions on numpy arrays.

All kernels take one merged event stream, sorted by (key, day, kind, seq), where kind 0 = target and 1 = history.
Targets of a day therefore come before that day's history: a target sees only earlier days (the as-at day rule) by
construction. Targets never change the state (decay is applied on read), so a target's value does not depend on
which other targets are in the stream: the as-at harness relies on this.

Decays: `hl_days[j]` > 0 is a half-life in days (np.inf = no decay); `hl_runs[j]` > 0 is a half-life in runs of the
key (decay applied once per history run added), in which case hl_days[j] must be np.inf.
"""
import numpy as np
from numba import njit


@njit(cache=True)
def decayed(ev_key, ev_day, ev_kind, ev_idx, hvals, hl_days, hl_runs, prior, k, out_mean, out_w, out_sd):
    """Decayed weighted mean (shrunk to `prior` with pseudo-count k), effective count and weighted sd.

    hvals: (n_hist, m) float64, NaN = missing (skipped per measure).
    prior: (n_tgt, n_dec, m) float32. out_mean / out_sd: (n_tgt, n_dec, m) float32; out_w: (n_tgt, n_dec, m).
    """
    n_dec = hl_days.shape[0]
    m = hvals.shape[1]
    W = np.zeros((n_dec, m))
    X = np.zeros((n_dec, m))
    X2 = np.zeros((n_dec, m))
    t0 = 0
    cur = -1
    started = False
    for e in range(ev_key.shape[0]):
        key = ev_key[e]
        t = ev_day[e]
        if (not started) or key != cur:
            W[:, :] = 0.0
            X[:, :] = 0.0
            X2[:, :] = 0.0
            t0 = t
            cur = key
            started = True
        i = ev_idx[e]
        if ev_kind[e] == 0:  # target: read, decayed to day t, without changing the state
            for j in range(n_dec):
                f = 1.0
                if hl_days[j] < np.inf:
                    f = 2.0 ** (-(t - t0) / hl_days[j])
                for c in range(m):
                    w = W[j, c] * f
                    x = X[j, c] * f
                    out_w[i, j, c] = w
                    out_mean[i, j, c] = (x + k * prior[i, j, c]) / (w + k) if w + k > 0.0 else np.nan
                    if w >= 2.0:
                        mu = x / w
                        v = X2[j, c] * f / w - mu * mu
                        out_sd[i, j, c] = np.sqrt(v) if v > 0.0 else 0.0
                    else:
                        out_sd[i, j, c] = np.nan
        else:  # history: decay the state to day t, then add
            for j in range(n_dec):
                if hl_days[j] < np.inf:
                    f = 2.0 ** (-(t - t0) / hl_days[j])
                elif hl_runs[j] > 0:
                    f = 2.0 ** (-1.0 / hl_runs[j])
                else:
                    f = 1.0
                for c in range(m):
                    W[j, c] *= f
                    X[j, c] *= f
                    X2[j, c] *= f
                    v = hvals[i, c]
                    if not np.isnan(v):
                        W[j, c] += 1.0
                        X[j, c] += v
                        X2[j, c] += v * v
            t0 = t


@njit(cache=True)
def last_k(ev_key, ev_kind, ev_idx, K, out):
    """out[target, r] = history index of the key's r-th most recent earlier run (r = 0 the last), -1 if none."""
    ring = np.full(K, -1, np.int64)
    cur = -1
    started = False
    for e in range(ev_key.shape[0]):
        key = ev_key[e]
        if (not started) or key != cur:
            ring[:] = -1
            cur = key
            started = True
        if ev_kind[e] == 0:
            out[ev_idx[e], :] = ring
        else:
            for r in range(K - 1, 0, -1):
                ring[r] = ring[r - 1]
            ring[0] = ev_idx[e]


@njit(cache=True)
def count_since(ev_key, ev_kind, ev_idx, h_reset, h_count, out):
    """out[target] = number of history rows with h_count since the key's last row with h_reset (all if none)."""
    cur = -1
    started = False
    n = 0
    for e in range(ev_key.shape[0]):
        key = ev_key[e]
        if (not started) or key != cur:
            n = 0
            cur = key
            started = True
        i = ev_idx[e]
        if ev_kind[e] == 0:
            out[i] = n
        else:
            if h_reset[i]:
                n = 0
            if h_count[i]:
                n += 1


def stream(h_key, h_day, h_seq, t_key, t_day):
    """Merge history and targets into one stream sorted by (key, day, kind, seq). Rows with key -1 are dropped from
    history (unknown key); targets with key -1 stay but meet no history (their own key -1 is never in history).
    Returns ev_key, ev_day, ev_kind, ev_idx."""
    keep = h_key != -1
    hi = np.nonzero(keep)[0]
    ti = np.arange(t_key.shape[0])
    ev_key = np.concatenate([t_key, h_key[hi]])
    ev_day = np.concatenate([t_day, h_day[hi]]).astype(np.int64)
    ev_kind = np.concatenate([np.zeros(ti.shape[0], np.int8), np.ones(hi.shape[0], np.int8)])
    ev_idx = np.concatenate([ti, hi]).astype(np.int64)
    ev_seq = np.concatenate([np.zeros(ti.shape[0], np.int64), h_seq[hi].astype(np.int64)])
    order = np.lexsort((ev_idx, ev_seq, ev_kind, ev_day, ev_key))
    return ev_key[order], ev_day[order], ev_kind[order], ev_idx[order]
