"""Refinements of the Bayesian ratings (E9 speed, E10 early pace), prototype (the human, 2026-12-15):

Heavy tails (t): a run is Student-t around the dog's ability, not normal. Robust Kalman step: the run's noise is
  scaled by (nut + e^2 / V) / (nut + 1), so a surprising run moves the rating less; the consistency update uses the
  weight w = (nut + 1) / (nut + e^2 / V); the fit maximises the t predictive density (scale V, nut fitted).
Informed prior (p): a new dog starts at m0_dog = c + X beta, not one m0. X, all known at the dog's first event in the
  data: age in months at that event (and its square), sex, first event a trial, its track, and the shrunk mean debut
  figure (less PARAMS m0) of the sire's other offspring and of the first trainer's other dogs, over dogs whose debut
  figure came on an earlier day. beta by least squares of the dog's debut figure (its first valid figure, in the
  filter's terms) on X over dogs with a first event in FIT; then c, P0 and the other settings are refitted.

Variants: sp = E9 (net figure) + prior; et = E10 + t; ep = E10 + prior; etp = E10 + t + prior."""
import math
import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab.features import e1, e9, e10  # noqa: E402

FIT = e9.FIT
KS = 20.0                       # shrinkage (dogs) of the sire and trainer debut means
VARIANTS = {"sp": ("speed", False, True), "st": ("speed", True, False), "et": ("early", True, False),
            "ep": ("early", False, True),
            "etp": ("early", True, True)}


@njit(cache=True)
def _filter(dog, day, x, kappa, fit, m0, P0, q, s2, nu0, nut):
    """e9._filter with a per-dog prior mean (m0 at the dog's first row) and, for nut > 0, t noise."""
    n = len(x)
    out_m, out_P, out_phi, out_n = np.empty(n), np.empty(n), np.empty(n), np.zeros(n)
    ll, nfit = 0.0, 0
    c0 = 0.0
    if nut > 0:
        c0 = math.lgamma((nut + 1) / 2) - math.lgamma(nut / 2) - 0.5 * math.log(nut * math.pi)
    i = 0
    while i < n:
        g = dog[i]
        m, P, a, b = m0[i], P0, nu0 / 2.0, nu0 / 2.0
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
                R = phi * s2 * kappa[k]
                V = P + R
                e = x[k] - m
                z = e * e / V
                if nut > 0:
                    if fit[k]:
                        ll += c0 - 0.5 * math.log(V) - (nut + 1) / 2 * math.log1p(z / nut)
                        nfit += 1
                    w = (nut + 1) / (nut + z)
                    R = R / w
                    V = P + R
                else:
                    if fit[k]:
                        ll += -0.5 * (math.log(2.0 * math.pi * V) + z)
                        nfit += 1
                    w = 1.0
                K = P / V
                m += K * e
                P = (1.0 - K) * P
                a += 0.5
                b += 0.5 * phi * w * z
                phi = b / a
                cnt += 1.0
            i = j
    return out_m, out_P, out_phi, out_n, ll, nfit


def load(con, kind, runs="meas.feat", events="canon.event"):
    """Filter rows of the base rating (E9 or E10) plus the prior attributes of each dog."""
    d = e9.load(con, runs, events) if kind == "speed" else e10.load(con, runs, events)
    if kind == "speed":
        d["off"] = np.zeros(len(d["x"]))
    a = con.execute(f"""
        WITH f AS (SELECT runner_id, arg_min(struct_pack(race_date, race_kind, venue_id, born_month, sex, sire_id,
                                                         trainer_id), (race_date, event_seq)) AS s
                   FROM (SELECT runner_id, race_date, event_seq, race_kind, venue_id, born_month, sex, sire_id,
                                trainer_id FROM {events}) GROUP BY 1)
        SELECT runner_id, (s.race_date - {e1.DAY0})::BIGINT AS fday, s.race_kind <> 'race' AS ftrial, s.venue_id AS venue,
               date_diff('month', s.born_month, s.race_date) AS age, s.sex = 'd' AS male, s.sire_id AS sire,
               s.trainer_id AS trainer
        FROM f ORDER BY runner_id""").fetchnumpy()
    A = {k: (v.filled(-1) if np.ma.isMaskedArray(v) else v) for k, v in a.items()}
    if np.ma.isMaskedArray(a["age"]):
        A["age"] = a["age"].astype(float).filled(np.nan)
    keep = np.isin(A["runner_id"], np.unique(d["dog"]))       # dogs with filter rows
    return d, {k: np.asarray(v)[keep] for k, v in A.items()}


def debut(d, base_p, kind):
    """Per dog (sorted runner ids): debut day and figure (first valid x, in the filter's terms), or NaN."""
    x = d["x"] - d["off"] + (np.where(d["trial"], base_p["d_trl"], 0.0) if kind == "early" else 0.0)
    dogs, start = np.unique(d["dog"], return_index=True)
    ok = np.isfinite(x)
    idx = np.flatnonzero(ok)
    first = np.searchsorted(idx, start)                 # first valid row at or after each dog's start
    end = np.append(start[1:], len(x))
    has = (first < len(idx))
    pos = np.where(has, idx[np.minimum(first, len(idx) - 1)], 0)
    has &= pos < end
    return dogs, np.where(has, d["day"][pos], -1), np.where(has, x[pos], np.nan), np.where(has, pos, -1)


def _asat_mean(key_q, day_q, key_d, day_d, val_d):
    """For each query: (sum, count) of val_d over donors with the same key and day_d < day_q."""
    o = np.lexsort((day_d, key_d))
    kd, dd, vd = key_d[o], day_d[o], val_d[o]
    cs = np.r_[0.0, np.cumsum(vd)]
    comp_d = kd.astype(np.int64) * 200_000 + dd
    lo = np.searchsorted(comp_d, key_q.astype(np.int64) * 200_000 - 1, side="right")
    hi = np.searchsorted(comp_d, key_q.astype(np.int64) * 200_000 + day_q, side="left")
    return cs[hi] - cs[lo], (hi - lo).astype(float)


def debut_trainers(con, d, pos, events="canon.event"):
    """The trainer of each dog's debut run (-1: none)."""
    import pandas as pd
    ok = pos >= 0
    q = pd.DataFrame({"race_id": d["race_id"][pos[ok]], "runner_id": d["runner_id"][pos[ok]]})
    con.register("dq", q)
    t = con.execute(f"""SELECT q.race_id, q.runner_id, coalesce(e.trainer_id, -1) AS tr FROM dq q
                        LEFT JOIN {events} e USING (race_id, runner_id)""").df()
    con.unregister("dq")
    m = q.merge(t, how="left", on=["race_id", "runner_id"])["tr"].fillna(-1).to_numpy(np.int64)
    out = np.full(len(pos), -1, np.int64)
    out[ok] = m
    return out


def prior_design(con, d, A, base_p, kind, events="canon.event"):
    """X per dog (rows of A), its names, the debut figure y and day."""
    dogs, dday, y, pos = debut(d, base_p, kind)
    trainer_at_debut = debut_trainers(con, d, pos, events)
    assert (dogs == A["runner_id"]).all()
    dev = y - base_p["m0"]
    ok = np.isfinite(dev)
    feats = {}
    for name, key_q, key_d in (("sire", A["sire"], A["sire"]), ("trainer", A["trainer"], trainer_at_debut)):
        good_d = ok & (key_d >= 0)
        s, n = _asat_mean(key_q, A["fday"], key_d[good_d], dday[good_d], dev[good_d])
        s, n = np.where(key_q >= 0, s, 0.0), np.where(key_q >= 0, n, 0.0)
        feats[name] = s / (n + KS)
        feats[name + "_n"] = np.log1p(n)
    age = np.clip(np.nan_to_num(A["age"].astype(float), nan=24.0), 12, 72)
    venues = np.unique(A["venue"])
    cols = [np.ones(len(dogs)), (age - 24) / 12, ((age - 24) / 12) ** 2, A["male"].astype(float),
            A["ftrial"].astype(float), feats["sire"], feats["trainer"], feats["sire_n"], feats["trainer_n"]]
    names = ["const", "age", "age2", "male", "first_trial", "sire", "trainer", "sire_n", "trainer_n"]
    for v in venues[1:]:
        cols.append((A["venue"] == v).astype(float))
        names.append(f"venue_{v}")
    return np.column_stack(cols), names, y, dday


def _day(iso):
    return int((np.datetime64(iso) - np.datetime64("2000-01-01")).astype(int))      # e1.DAY0


def fit_beta(X, y, A):
    fday = A["fday"]
    lo, hi = (_day(FIT[0]), _day(FIT[1]))
    m = np.isfinite(y) & (fday >= lo) & (fday <= hi)
    beta, *_ = np.linalg.lstsq(X[m], y[m], rcond=None)
    r = y[m] - X[m] @ beta
    return beta, {"dogs": int(m.sum()), "r2": float(1 - r.var() / y[m].var()), "resid_sd": float(r.std())}


def run(d, p, m0row, nut, kind, fit=None):
    x = d["x"] - d["off"] + (np.where(d["trial"], p["d_trl"], 0.0) if kind == "early" else 0.0)
    kappa = np.where(d["trial"], p["k_trl"], 1.0)
    f = np.zeros(len(x), np.bool_) if fit is None else fit
    m, P, phi, n, ll, nf = _filter(d["dog"], d["day"], x, kappa, f, m0row, p["P0"], p["q"], p["s2"], p["nu0"], nut)
    noise = phi * p["s2"]
    return {"mu": m + d["off"], "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise),
            "n_runs": n, "ll": ll, "n_fit": nf}


def fit_mask(d):
    dates = d["race_date"].astype("datetime64[D]")
    return (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))


def fit(d, kind, t, prior_row, base_p):
    """Nelder-Mead on the predictive log-likelihood of FIT's runs. prior_row: X beta per row (or None: one m0)."""
    from scipy.optimize import minimize
    mask = fit_mask(d)
    start = dict(base_p)
    if prior_row is not None:
        start["c"] = 0.0
        start.pop("m0")
    if t:
        start["nut"] = 6.0
    names = list(start)
    lin = ("m0", "d_trl", "c")

    def unpack(v):
        return {k: (v[i] if k in lin else math.exp(v[i])) for i, k in enumerate(names)}

    def m0row(p):
        return np.full(len(d["x"]), p["m0"]) if prior_row is None else prior_row + p["c"]

    def nll(v):
        p = unpack(v)
        r = run(d, p, m0row(p), p.get("nut", 0.0), kind, mask)
        return -r["ll"] / r["n_fit"]

    v0 = np.array([start[k] if k in lin else math.log(start[k]) for k in names])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-4, "fatol": 1e-7})
    p = unpack(res.x)
    return p, m0row(p), {"loglik": -float(res.fun), "iterations": int(res.nit), "converged": bool(res.success)}
