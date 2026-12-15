"""E9 Bayesian speed rating (docs/BAYES_SPEED.html; prototype in tools/bayes_speed): for every runner, an expected
speed_par and the uncertainty about it, and the race probabilities they imply.

Model, per dog, day by day over its clean runs (speed_par version 2, clean_run; trials with E1's field-size offset):
  ability  a_t = a_{t-1} + drift              drift variance Q per day between runs
  run      x   = a_t + e,  e ~ N(0, phi s2 k)  k = 1 for a race, K_TRL for a trial
  new dog  a ~ N(M0, P0); phi (the dog's consistency) starts at 1 with the weight of NU0 runs and is learned from
           the dog's own prediction errors (a += 1/2, b += phi e^2 / 2V, phi = b / a)
Non-clean runs carry no information. A target runner on day D gets the state from runs of earlier days only (the
as-at rule); the target rows are today's declared entries (never entry_status, a result).

Race probabilities: the runners' next runs taken as independent N(mu_i, sd_pred_i^2) (higher = faster):
P(i beats j) = Phi((mu_i - mu_j) / sqrt(sd_i^2 + sd_j^2)); P(win), P(top 2), P(top 3) by a Gauss-Hermite integral
over i's run (NODES nodes) with a Poisson-binomial count of the rivals faster than it. They are overconfident as
probabilities (a race is not independent normal runs); models recalibrate them.

The six settings (PARAMS) are fitted by fit() once, on the predictive likelihood of clean runs in FIT (2014 is
burn-in), and kept here as constants, like E1's priors, so that every build and the as-at harness use the same ones.
"""
import math

import numpy as np
from numba import njit

from . import e1

TBL = "bayes_speed"
FIT = ("2015-01-01", "2016-12-31")
NODES = 40
# fitted by fit() on the 2015-2016 clean runs of the GBGB store, speed_par version 2 (2026-12-15)
PARAMS = {"m0": 98.9235, "P0": 2.93240, "q": 0.00866786, "s2": 0.873713, "k_trl": 2.08747, "nu0": 27.3187}
_START = {"m0": 99.5, "P0": 4.0, "q": 0.005, "s2": 2.0, "k_trl": 2.0, "nu0": 10.0}

FEATURES = {
    "bys__mu": "expected speed_par: the filter's mean before the race day",
    "bys__sd_post": "posterior s.d. of the dog's ability (how sure the rating is)",
    "bys__sd_noise": "the dog's run-to-run noise s.d. in a race (its consistency), learned from its residuals",
    "bys__sd_pred": "predictive s.d. of the next race run: sqrt(sd_post^2 + sd_noise^2)",
    "bys__n_runs": "clean runs (races and trials) behind the rating",
    "bys__p_win": "P(fastest of the declared field), independent normal runs",
    "bys__log_p_win": "log of bys__p_win",
    "bys__p_top2": "P(in the first two), as above",
    "bys__p_top3": "P(in the first three), as above",
    "bys__p_beat_mean": "mean over rivals of P(faster than the rival)",
    "bys__p_beat_min": "lowest P(faster than a rival): against the strongest",
    "bys__mu_rank": "rank of bys__mu in the field, 1 = highest",
    "bys__mu_gap": "bys__mu minus the best rival's",
}


# ---------------------------------------------------------------- the filter

@njit(cache=True)
def _filter(dog, day, x, kappa, fit, m0, P0, q, s2, nu0):
    """Rows sorted by (dog, day). Each row gets the state before its day; then the day's clean runs update it."""
    n = len(x)
    out_m, out_P, out_phi, out_n = np.empty(n), np.empty(n), np.empty(n), np.zeros(n)
    ll, nfit = 0.0, 0
    i = 0
    while i < n:
        g = dog[i]
        m, P, a, b = m0, P0, nu0 / 2.0, nu0 / 2.0
        last = day[i]
        cnt = 0.0
        while i < n and dog[i] == g:
            j = i
            while j < n and dog[j] == g and day[j] == day[i]:
                j += 1
            P += q * (day[i] - last)
            last = day[i]
            phi = b / a
            for k in range(i, j):
                out_m[k], out_P[k], out_phi[k], out_n[k] = m, P, phi, cnt
            for k in range(i, j):
                if not math.isfinite(x[k]):
                    continue
                V = P + phi * s2 * kappa[k]
                e = x[k] - m
                if fit[k]:
                    ll += -0.5 * (math.log(2.0 * math.pi * V) + e * e / V)
                    nfit += 1
                K = P / V
                m += K * e
                P = (1.0 - K) * P
                a += 0.5
                b += 0.5 * phi * e * e / V
                phi = b / a
                cnt += 1.0
            i = j
    return out_m, out_P, out_phi, out_n, ll, nfit


def run(d, p, fit=None):
    """d: arrays dog, day, x (NaN = no information), trial; sorted by dog, day. Returns the state per row."""
    kappa = np.where(d["trial"], p["k_trl"], 1.0)
    f = np.zeros(len(d["x"]), np.bool_) if fit is None else fit
    m, P, phi, n, ll, nf = _filter(d["dog"], d["day"], d["x"], kappa, f, p["m0"], p["P0"], p["q"], p["s2"], p["nu0"])
    noise = phi * p["s2"]
    return {"mu": m, "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise), "n_runs": n,
            "ll": ll, "n_fit": nf}


def _x_sql():
    off = " ".join(f"WHEN {k} THEN {v}" for k, v in e1.TRIAL_SPEED_PAR_OFFSET.items())
    return (f"CASE WHEN NOT coalesce(clean_run, FALSE) OR speed_par IS NULL THEN NULL WHEN race_kind = 'race' "
            f"THEN speed_par ELSE speed_par + CASE least(n_took_part, 3) {off} ELSE 0 END END")


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


def load(con, runs, events=None, race_ids=None):
    """Filter rows sorted by dog and day: the runs of `runs` (clean ones carry x) and, when `events` is given, its
    race entries (race_ids, or all) as target rows with no observation. With race_ids, only those dogs' runs."""
    dogs = "" if race_ids is None else (f" WHERE runner_id IN (SELECT runner_id FROM {events} WHERE race_kind = "
                                        f"'race'{_ids_sql(race_ids)})")
    tgt = "" if events is None else f"""
        UNION ALL
        SELECT source, race_id, runner_id, race_date, event_seq, NULL::DOUBLE, FALSE, TRUE
        FROM {events} WHERE race_kind = 'race'{_ids_sql(race_ids)}"""
    d = con.execute(f"""
        SELECT source, race_id, runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_date, x, trial, target
        FROM (SELECT source, race_id, runner_id, race_date, event_seq, {_x_sql()} AS x,
                     (race_kind <> 'race') AS trial, FALSE AS target
              FROM {runs}{dogs}{tgt}) t (source, race_id, runner_id, race_date, event_seq, x, trial, target)
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    out = {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
           for k, v in d.items()}
    out["dog"] = np.asarray(out["runner_id"], np.int64)
    out["day"] = np.asarray(out["day"], np.int64)
    out["x"] = np.asarray(out["x"], np.float64)
    out["trial"] = np.asarray(out["trial"], bool)
    out["target"] = np.asarray(out["target"], bool)
    return out


def fit(con, runs="meas.feat", log=print):
    """Empirical Bayes: the PARAMS maximising the predictive log-likelihood of FIT's clean runs. Returns
    (params, info); paste params into PARAMS when the speed figure changes."""
    from scipy.optimize import minimize
    d = load(con, runs)
    dates = d["race_date"].astype("datetime64[D]")
    mask = (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))
    names = list(_START)
    unpack = lambda v: {k: (v[i] if k == "m0" else math.exp(v[i])) for i, k in enumerate(names)}  # noqa: E731

    def nll(v):
        r = run(d, unpack(v), mask)
        return -r["ll"] / max(r["n_fit"], 1)

    v0 = np.array([_START[k] if k == "m0" else math.log(_START[k]) for k in names])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 2000, "xatol": 1e-4, "fatol": 1e-7})
    p = unpack(res.x)
    log(f"bayes_speed fit: {res.nit} iterations, mean loglik {-res.fun:.5f}; "
        + ", ".join(f"{k} {v:.6g}" for k, v in p.items()))
    return p, {"loglik": -res.fun, "iterations": int(res.nit), "converged": bool(res.success)}


# ---------------------------------------------------------------- race probabilities

@njit(cache=True)
def _race(starts, mu, s, t, w):
    n = len(mu)
    pwin, p2, p3 = np.zeros(n), np.zeros(n), np.zeros(n)
    pb_mean, pb_min = np.full(n, np.nan), np.full(n, np.nan)
    rank, gap = np.zeros(n), np.full(n, np.nan)
    r2 = math.sqrt(2.0)
    for r in range(len(starts)):
        lo = starts[r]
        hi = starts[r + 1] if r + 1 < len(starts) else n
        for i in range(lo, hi):
            best, rk, sm, mn = -1e300, 1.0, 0.0, 1.0
            for j in range(lo, hi):
                if j == i:
                    continue
                pb = 0.5 * math.erfc(-(mu[i] - mu[j]) / math.sqrt(2.0 * (s[i] ** 2 + s[j] ** 2)))
                sm += pb
                mn = min(mn, pb)
                best = max(best, mu[j])
                if mu[j] > mu[i]:
                    rk += 1.0
            if hi - lo > 1:
                pb_mean[i], pb_min[i], gap[i] = sm / (hi - lo - 1), mn, mu[i] - best
            rank[i] = rk
            for k in range(len(t)):
                x = mu[i] + r2 * s[i] * t[k]
                c0, c1, c2 = 1.0, 0.0, 0.0                    # P(0, 1, 2 rivals faster than x)
                for j in range(lo, hi):
                    if j == i:
                        continue
                    pj = 0.5 * math.erfc((x - mu[j]) / (r2 * s[j]))
                    c2 = c2 * (1 - pj) + c1 * pj
                    c1 = c1 * (1 - pj) + c0 * pj
                    c0 = c0 * (1 - pj)
                pwin[i] += w[k] * c0
                p2[i] += w[k] * (c0 + c1)
                p3[i] += w[k] * (c0 + c1 + c2)
    return pwin, p2, p3, pb_mean, pb_min, rank, gap


def probabilities(race, mu, s):
    """race: race ids, rows of one race adjacent. Returns per-row arrays keyed by feature name."""
    t, w = np.polynomial.hermite.hermgauss(NODES)
    starts = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]).astype(np.int64)
    pw, p2, p3, pbm, pbn, rk, gap = _race(starts, np.asarray(mu, np.float64), np.asarray(s, np.float64), t,
                                          w / math.sqrt(math.pi))
    return {"bys__p_win": pw, "bys__log_p_win": np.log(np.maximum(pw, 1e-12)), "bys__p_top2": p2, "bys__p_top3": p3,
            "bys__p_beat_mean": pbm, "bys__p_beat_min": pbn, "bys__mu_rank": rk, "bys__mu_gap": gap}


# ---------------------------------------------------------------- entry points

def compute_bayes(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, params=None):
    d = load(con, runs, events, race_ids)
    i = np.flatnonzero(d["target"])
    if len(i) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    r = run(d, params or PARAMS)
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    out = {f"bys__{k}": r[k][i] for k in ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs")}
    out.update(probabilities(d["race_id"][i], out["bys__mu"], out["bys__sd_pred"]))
    ids = {"source": d["source"][i], "race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


def tables():
    return [TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    return compute_bayes(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    return [dict(name=n, family="speed", key="rnr", agg="filter", description=d, capabilities=())
            for n, d in FEATURES.items()]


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
