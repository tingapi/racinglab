"""A Bayesian speed rating per dog: a local-level Kalman filter on clean speed_par runs, with a dog-specific noise
scale learned from the dog's own prediction residuals (normal-inverse-gamma style update).

Model, for one dog, day by day:
  ability    a_t = a_{t-1} + drift,   drift variance q per day between runs
  run        x   = a_t + e,           e ~ N(0, phi * s2 * kappa)   kappa = 1 for a race, k_trl for a trial
  new dog    a ~ N(m0, P0); phi starts at 1 with weight nu0 pseudo-runs (nu0 = inf: one pooled noise for all)
Trials are adjusted with E1's offset by field size (features.e1.TRIAL_SPEED_PAR_OFFSET). Non-clean runs carry no
information (x = NaN). Each row gets the state BEFORE its day (earlier days only, the as-at rule), so a row's value
never depends on its own run or on any run of the same day.

Hyperparameters (m0, P0, q, s2, k_trl, nu0) are fitted once by maximising the one-step-ahead predictive likelihood
of clean runs in FIT_FROM..FIT_TO (2015-2016; 2014 is burn-in, the data start in January 2014)."""
import math

import numpy as np
from numba import njit

FIT_FROM, FIT_TO = "2015-01-01", "2016-12-31"
NAMES = ("m0", "P0", "q", "s2", "k_trl", "nu0")
START = {"m0": 99.5, "P0": 4.0, "q": 0.005, "s2": 2.0, "k_trl": 2.0, "nu0": 10.0}
POOLED_NU0 = 1e12


@njit(cache=True)
def _filter(dog, day, x, kappa, fit, m0, P0, q, s2, nu0):
    n = len(x)
    out_m = np.empty(n)
    out_P = np.empty(n)
    out_phi = np.empty(n)
    out_n = np.zeros(n)
    ll = 0.0
    nfit = 0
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
                out_m[k] = m
                out_P[k] = P
                out_phi[k] = phi
                out_n[k] = cnt
            for k in range(i, j):
                if not math.isfinite(x[k]):
                    continue
                R = phi * s2 * kappa[k]
                V = P + R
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
    """d: dict of arrays dog, day (int days), x (adjusted figure, NaN = no information), kappa; sorted by dog, day.
    p: hyperparameters (NAMES). Returns mu, sd_post, sd_noise (race), sd_pred (race), n_runs, loglik, n_fit."""
    f = np.zeros(len(d["x"]), np.bool_) if fit is None else fit
    m, P, phi, n, ll, nf = _filter(d["dog"], d["day"], d["x"], d["kappa"], f, p["m0"], p["P0"], p["q"], p["s2"],
                                   p["nu0"])
    noise = phi * p["s2"]
    return {"mu": m, "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise), "n_runs": n,
            "ll": ll, "n_fit": nf}


def load(con, runs="meas.speed_par", targets=None, trial_offset=None):
    """Rows for the filter, sorted by dog and day: every run of `runs` (clean ones carry x), plus, when `targets` is
    given (a canon.event-like table or query), its race entries as target rows with no observation (target = True).
    A target row gets the dog's state from earlier days only, whatever its status; this is how the declared field
    (never entry_status) gets a rating, non-runners included."""
    if trial_offset is None:
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
        from varlab.features.e1 import TRIAL_SPEED_PAR_OFFSET as trial_offset
    off = " ".join(f"WHEN {k} THEN {v}" for k, v in trial_offset.items())
    tgt = "" if targets is None else f"""
        UNION ALL
        SELECT race_id, runner_id, race_date, event_seq, race_kind, NULL::DOUBLE, FALSE, TRUE
        FROM {targets} WHERE race_kind = 'race'"""
    d = con.execute(f"""
        SELECT race_id, runner_id, race_date, event_seq, race_kind, (race_date - DATE '2000-01-01') AS day, x, trial,
               target
        FROM (SELECT race_id, runner_id, race_date, event_seq, race_kind,
                     CASE WHEN NOT coalesce(clean_run, FALSE) OR speed_par IS NULL THEN NULL
                          WHEN race_kind = 'race' THEN speed_par
                          ELSE speed_par + CASE least(n_took_part, 3) {off} ELSE 0 END END AS x,
                     (race_kind <> 'race') AS trial, FALSE AS target
              FROM {runs}{tgt}) t (race_id, runner_id, race_date, event_seq, race_kind, x, trial, target)
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    out = {k: (v.filled(np.nan) if np.ma.isMaskedArray(v) and v.dtype.kind == "f" else
               (v.filled(0) if np.ma.isMaskedArray(v) else v)) for k, v in d.items()}
    out["dog"] = np.asarray(out["runner_id"], np.int64)
    out["day"] = np.asarray(out["day"], np.int64)
    out["x"] = np.asarray(out["x"], np.float64)
    out["trial"] = np.asarray(out["trial"], bool)
    out["target"] = np.asarray(out["target"], bool)
    return out


def with_kappa(d, k_trl):
    d["kappa"] = np.where(d["trial"], k_trl, 1.0)
    return d


def fit(d, pooled=False, log=print):
    """Empirical Bayes: maximise the predictive log-likelihood of clean runs in the fit window."""
    from scipy.optimize import minimize
    dates = d["race_date"].astype("datetime64[D]")
    mask = (dates >= np.datetime64(FIT_FROM)) & (dates <= np.datetime64(FIT_TO))
    free = [k for k in NAMES if not (pooled and k == "nu0")]

    def unpack(v):
        p = {k: (v[i] if k == "m0" else math.exp(v[i])) for i, k in enumerate(free)}
        if pooled:
            p["nu0"] = POOLED_NU0
        return p

    def nll(v):
        p = unpack(v)
        with_kappa(d, p["k_trl"])
        r = run(d, p, mask)
        return -r["ll"] / r["n_fit"]

    v0 = np.array([START[k] if k == "m0" else math.log(START[k]) for k in free])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 2000, "xatol": 1e-4, "fatol": 1e-7})
    p = unpack(res.x)
    with_kappa(d, p["k_trl"])
    r = run(d, p, mask)
    log(f"  {'pooled' if pooled else 'dog noise'}: {res.nit} iterations, mean loglik {-res.fun:.5f} over "
        f"{r['n_fit']:,} runs; " + ", ".join(f"{k} {v:.4g}" for k, v in p.items()))
    return p, {"loglik": -res.fun, "n_fit": int(r["n_fit"]), "iterations": int(res.nit),
               "converged": bool(res.success)}
