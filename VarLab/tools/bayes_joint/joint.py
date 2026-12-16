"""Prototype (Bayesian model 5, the human 2026-12-15): a joint pace + finish rating and a race simulation with the
first-bend interaction. Not in src.

Rating. Per dog a two-state filter on (early ability, whole-run ability): component 1 observed by E10's early figure
(early_speed_par of clean runs with a measured early time, less the trap allowance, trial shift d_trl, Student-t runs),
component 2 by E9's figure (speed_par_net of clean runs, normal runs). Each component keeps its own settings from E9 /
E10 (m0, P0, q, s2, k_trl, nu0, nut) and its own dog-specific noise scale; the joint model adds three correlations:
of the prior (r0), of the daily drift (rq), and of one run's two noises (rn: a bumped run hurts both). With all three
0 it is E9 and E10 run side by side (tested). The correlations are fitted on FIT by the predictive likelihood:
E9's normal density of the whole-run figure times the t density of the early figure given it.

Race. Each declared runner's next run is drawn from its bivariate predictive: early ~ N(mu_e, (lam10 sd_e)^2),
whole ~ N(mu_s, e9.sd_out(sd_s)^2), with the predictive correlation. Early order from the early draw; a runner not
leading is crowded when its nearest declared trap neighbour inside or outside is within DELTA of it early; a crowded
runner loses PEN points of its whole-run figure with probability PC. Finish order from the whole-run draw. Monte Carlo,
the seed set from the race id (the same draws in every rebuild and in the as-at harness).
"""
import math

import numpy as np
import pandas as pd
from numba import njit

from varlab.features import e9, e10

FIT = e9.FIT
DRAWS = 1000


# ---------------------------------------------------------------- data

def load(con, runs="meas.feat", events="canon.event", race_ids=None):
    """E9's and E10's filter rows, which are the same rows in the same order, side by side."""
    d9 = e9.load(con, runs, events, race_ids)
    d10 = e10.load(con, runs, events, race_ids)
    for k in ("race_id", "runner_id", "target", "day"):
        assert (np.asarray(d9[k]) == np.asarray(d10[k])).all(), f"E9 and E10 rows differ ({k})"
    return {"source": d9["source"], "race_id": d9["race_id"], "runner_id": d9["runner_id"], "dog": d9["dog"],
            "day": d9["day"], "race_date": d9["race_date"], "target": d9["target"], "trial9": d9["trial"],
            "trial10": d10["trial"], "x9": d9["x"], "x10": d10["x"], "off": d10["off"], "trap": d10["trap"]}


# ---------------------------------------------------------------- the two-state filter

@njit(cache=True)
def _filter2(dog, day, x1, x2, k1, k2, fit, m01, m02, P01, P02, q1, q2, s21, s22, nu01, nu02, nut, r0, rq, rn):
    """Rows sorted by (dog, day); each row gets the state before its day, then the day's runs update it.
    Component 1: t runs (nut > 0), component 2: normal runs. Returns m1, m2, P11, P22, P12, phi1, phi2, n1, n2, ll, nfit."""
    n = len(x1)
    om1, om2, oP11, oP22, oP12 = np.empty(n), np.empty(n), np.empty(n), np.empty(n), np.empty(n)
    oph1, oph2, on1, on2 = np.empty(n), np.empty(n), np.zeros(n), np.zeros(n)
    ll, nfit = 0.0, 0
    c0 = 0.0
    if nut > 0:
        c0 = math.lgamma((nut + 1) / 2) - math.lgamma(nut / 2) - 0.5 * math.log(nut * math.pi)
    cq = rq * math.sqrt(q1 * q2)
    i = 0
    while i < n:
        g = dog[i]
        m1, m2 = m01, m02
        P11, P22, P12 = P01, P02, r0 * math.sqrt(P01 * P02)
        a1, b1, a2, b2 = nu01 / 2.0, nu01 / 2.0, nu02 / 2.0, nu02 / 2.0
        last = day[i]
        n1, n2 = 0.0, 0.0
        while i < n and dog[i] == g:
            j = i
            while j < n and dog[j] == g and day[j] == day[i]:
                j += 1
            dt = day[i] - last
            P11 += q1 * dt
            P22 += q2 * dt
            P12 += cq * dt
            last = day[i]
            ph1, ph2 = b1 / a1, b2 / a2
            for k in range(i, j):
                om1[k], om2[k], oP11[k], oP22[k], oP12[k] = m1, m2, P11, P22, P12
                oph1[k], oph2[k], on1[k], on2[k] = ph1, ph2, n1, n2
            for k in range(i, j):
                h1, h2 = math.isfinite(x1[k]), math.isfinite(x2[k])
                if not (h1 or h2):
                    continue
                R1, R2 = ph1 * s21 * k1[k], ph2 * s22 * k2[k]
                if h2:
                    # whole-run figure: normal, marginal (as E9)
                    V22 = P22 + R2
                    e2 = x2[k] - m2
                    z2 = e2 * e2 / V22
                    if fit[k]:
                        ll += -0.5 * (math.log(2.0 * math.pi * V22) + z2)
                        nfit += 1
                if h1:
                    V11 = P11 + R1
                    e1 = x1[k] - m1
                    if h2:
                        C = P12 + rn * math.sqrt(R1 * R2)
                        cm = C / V22 * e2                     # conditional mean shift and variance given x2
                        cv = V11 - C * C / V22
                    else:
                        cm, cv = 0.0, V11
                    z1 = (e1 - cm) ** 2 / cv
                    w = 1.0
                    if nut > 0:
                        if fit[k]:
                            ll += c0 - 0.5 * math.log(cv) - (nut + 1) / 2 * math.log1p(z1 / nut)
                            nfit += 1
                        w = (nut + 1) / (nut + z1)
                    elif fit[k]:
                        ll += -0.5 * (math.log(2.0 * math.pi * cv) + z1)
                        nfit += 1
                    R1 = R1 / w
                if h1 and h2:
                    S11, S22 = P11 + R1, P22 + R2
                    S12 = P12 + rn * math.sqrt(R1 * R2)
                    det = S11 * S22 - S12 * S12
                    i11, i22, i12 = S22 / det, S11 / det, -S12 / det
                    # K = P S^-1 ; m += K e ; P -= K P'
                    K11 = P11 * i11 + P12 * i12
                    K12 = P11 * i12 + P12 * i22
                    K21 = P12 * i11 + P22 * i12
                    K22 = P12 * i12 + P22 * i22
                    m1 += K11 * e1 + K12 * e2
                    m2 += K21 * e1 + K22 * e2
                    nP11 = P11 - (K11 * P11 + K12 * P12)
                    nP12 = P12 - (K11 * P12 + K12 * P22)
                    nP22 = P22 - (K21 * P12 + K22 * P22)
                    P11, P12, P22 = nP11, nP12, nP22
                elif h1:
                    S = P11 + R1
                    g1, g2 = P11 / S, P12 / S
                    m1 += g1 * e1
                    m2 += g2 * e1
                    P11, P12, P22 = P11 - g1 * P11, P12 - g1 * P12, P22 - g2 * P12
                else:
                    S = P22 + R2
                    g1, g2 = P12 / S, P22 / S
                    m1 += g1 * e2
                    m2 += g2 * e2
                    P11, P12, P22 = P11 - g1 * P12, P12 - g2 * P12, P22 - g2 * P22
                if h1:
                    a1 += 0.5
                    b1 += 0.5 * ph1 * w * z1
                    ph1 = b1 / a1
                    n1 += 1.0
                if h2:
                    a2 += 0.5
                    b2 += 0.5 * ph2 * z2
                    ph2 = b2 / a2
                    n2 += 1.0
            i = j
    return om1, om2, oP11, oP22, oP12, oph1, oph2, on1, on2, ll, nfit


def run(d, rho, fit=None, p9=None, p10=None):
    """rho: (r0, rq, rn). The state before each row's day; mu_e includes the row's trap allowance."""
    p9, p10 = p9 or e9.PARAMS, p10 or e10.PARAMS
    x1 = d["x10"] - d["off"] + np.where(d["trial10"], p10["d_trl"], 0.0)
    k1 = np.where(d["trial10"], p10["k_trl"], 1.0)
    k2 = np.where(d["trial9"], p9["k_trl"], 1.0)
    f = np.zeros(len(x1), np.bool_) if fit is None else fit
    m1, m2, P11, P22, P12, ph1, ph2, n1, n2, ll, nf = _filter2(
        d["dog"], d["day"], x1, d["x9"], k1, k2, f, p10["m0"], p9["m0"], p10["P0"], p9["P0"], p10["q"], p9["q"],
        p10["s2"], p9["s2"], p10["nu0"], p9["nu0"], p10.get("nut", 0.0), *map(float, rho))
    R1, R2 = ph1 * p10["s2"], ph2 * p9["s2"]
    V1, V2 = P11 + R1, P22 + R2
    corr = (P12 + rho[2] * np.sqrt(R1 * R2)) / np.sqrt(V1 * V2)
    return {"mu_e": m1 + d["off"], "mu_s": m2, "sd_e": np.sqrt(V1), "sd_s": np.sqrt(V2), "corr": corr,
            "post_corr": P12 / np.sqrt(P11 * P22), "n_e": n1, "n_s": n2, "ll": ll, "n_fit": nf}


def fit_mask(d):
    dates = np.asarray(d["race_date"]).astype("datetime64[D]")
    return (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1])) & ~d["target"]


def fit(d, log=print):
    """(r0, rq, rn) maximising the joint predictive log-likelihood of FIT's runs; with the separate fit (all 0)."""
    from scipy.optimize import minimize
    fm = fit_mask(d)

    def nll(v):
        r = run(d, np.tanh(v), fm)
        return -r["ll"] / max(r["n_fit"], 1)

    base = -nll(np.zeros(3))
    res = minimize(nll, np.array([0.3, 0.3, 0.1]), method="Nelder-Mead",
                   options={"maxiter": 400, "xatol": 1e-4, "fatol": 1e-8})
    rho = tuple(map(float, np.tanh(res.x)))
    info = {"loglik": -float(res.fun), "loglik_separate": float(base), "rho": rho, "iterations": int(res.nit)}
    log(f"  joint rating: r0 {rho[0]:.4f}, rq {rho[1]:.4f}, rn {rho[2]:.4f}; loglik {info['loglik']:.5f} per "
        f"observation (separate E9 + E10 {base:.5f})")
    return rho, info


# ---------------------------------------------------------------- race simulation

@njit(cache=True)
def _sim(starts, rid, mu1, s1, mu2, s2, rho, trap, delta, pen, pc, draws):
    """Per runner: P(win), P(top 3), P(lead), P(crowded), E[early pos], E[finish pos], P(win | no penalty)."""
    n = len(mu1)
    pw, p3, pl, pcr, ep, fp, pw0 = (np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n),
                                    np.zeros(n))
    for r in range(len(starts)):
        lo = starts[r]
        hi = starts[r + 1] if r + 1 < len(starts) else n
        m = hi - lo
        np.random.seed(rid[r] % 2147483647)
        inn, out = np.full(m, -1), np.full(m, -1)
        for a in range(m):
            if not math.isfinite(trap[lo + a]):
                continue
            for b in range(m):
                if b == a or not math.isfinite(trap[lo + b]):
                    continue
                if trap[lo + b] < trap[lo + a] and (inn[a] < 0 or trap[lo + b] > trap[lo + inn[a]]):
                    inn[a] = b
                if trap[lo + b] > trap[lo + a] and (out[a] < 0 or trap[lo + b] < trap[lo + out[a]]):
                    out[a] = b
        X1, X2, Y2 = np.empty(m), np.empty(m), np.empty(m)
        for _ in range(draws):
            for a in range(m):
                z1, z2 = np.random.standard_normal(), np.random.standard_normal()
                X1[a] = mu1[lo + a] + s1[lo + a] * z1
                c = rho[lo + a]
                X2[a] = mu2[lo + a] + s2[lo + a] * (c * z1 + math.sqrt(max(1.0 - c * c, 0.0)) * z2)
            lead = 0
            for a in range(1, m):
                if X1[a] > X1[lead]:
                    lead = a
            for a in range(m):
                Y2[a] = X2[a]
                u = np.random.random()
                if a == lead:
                    continue
                crowd = (inn[a] >= 0 and abs(X1[a] - X1[inn[a]]) < delta) or \
                        (out[a] >= 0 and abs(X1[a] - X1[out[a]]) < delta)
                if crowd:
                    pcr[lo + a] += 1.0
                    if u < pc:
                        Y2[a] = X2[a] - pen
            w, w0 = 0, 0
            for a in range(1, m):
                if Y2[a] > Y2[w]:
                    w = a
                if X2[a] > X2[w0]:
                    w0 = a
            pw[lo + w] += 1.0
            pw0[lo + w0] += 1.0
            pl[lo + lead] += 1.0
            for a in range(m):
                re, rf = 1.0, 1.0
                for b in range(m):
                    if X1[b] > X1[a]:
                        re += 1.0
                    if Y2[b] > Y2[a]:
                        rf += 1.0
                ep[lo + a] += re
                fp[lo + a] += rf
                if rf <= 3.0:
                    p3[lo + a] += 1.0
    k = 1.0 / draws
    return pw * k, p3 * k, pl * k, pcr * k, ep * k, fp * k, pw0 * k


INTER = {"delta": 1.0, "pen": 2.0, "pc": 1.0}        # placeholder until fit_inter; replaced by the fitted values


def outcome_sd(r, p9=None, o10=None):
    """The race-outcome s.d.s: E10's lam on the early predictive, e9.sd_out on the whole-run predictive."""
    return (o10 or e10.OUTCOME)["lam"] * r["sd_e"], e9.sd_out(r["sd_s"])


def simulate(race, r, trap, inter, draws=DRAWS, corr=True):
    s1, s2 = outcome_sd(r)
    starts = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]).astype(np.int64)
    rid = np.asarray(race[starts], np.int64)
    rho = np.asarray(r["corr"] if corr else np.zeros(len(race)), np.float64)
    o = _sim(starts, rid, np.asarray(r["mu_e"], np.float64), np.asarray(s1, np.float64),
             np.asarray(r["mu_s"], np.float64), np.asarray(s2, np.float64), rho, np.asarray(trap, np.float64),
             float(inter["delta"]), float(inter["pen"]), float(inter["pc"]), int(draws))
    return dict(zip(("p_win", "p_top3", "p_lead", "p_crowded", "e_early_pos", "e_fin_pos", "p_win_clean"), o))


def targets(d):
    i = np.flatnonzero(d["target"])
    return i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]


def fit_inter(con, d, r, runs="meas.feat", draws=300, log=print):
    """delta, pen (pc 1) maximising the mean log P(win) of FIT's race winners over a grid (renormalised over the
    runners that took part; races with one winner), common random numbers. Also the score with no interaction."""
    i = targets(d)
    dates = np.asarray(d["race_date"][i]).astype("datetime64[D]")
    i = i[(dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))]
    tg = pd.DataFrame({"race_id": d["race_id"][i], "runner_id": d["runner_id"][i], "k": np.arange(len(i))})
    W = con.execute(f"""SELECT race_id, runner_id, TRUE AS ran, coalesce(place = 1, FALSE) AS won FROM {runs}
                        WHERE race_kind = 'race' AND race_date BETWEEN DATE '{FIT[0]}' AND DATE '{FIT[1]}'""").df()
    tg = tg.merge(W, how="left", on=["race_id", "runner_id"]).sort_values("k")
    ran, won = tg["ran"].fillna(False).to_numpy(bool), tg["won"].fillna(False).to_numpy(float)
    race = d["race_id"][i]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    ok = np.repeat((np.add.reduceat(won, st) == 1) & (np.add.reduceat(ran.astype(float), st) >= 2),
                   np.diff(np.append(st, len(race))))
    j = i[ok]
    sub = {k: v[j] for k, v in r.items() if isinstance(v, np.ndarray) and len(v) == len(d["race_id"])}
    race, ran, won = d["race_id"][j], ran[ok], won[ok]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])

    def score(inter):
        p = np.maximum(simulate(race, sub, d["trap"][j], inter, draws)["p_win"], 0.5 / draws) * ran
        return float(np.mean(np.log(np.add.reduceat(p * won, st) / np.add.reduceat(p, st))))

    none = score({"delta": 0.0, "pen": 0.0, "pc": 0.0})
    best, grid = None, []
    for delta in (0.5, 1.0, 1.5, 2.5):
        for pen in (0.5, 1.0, 2.0, 3.5):
            s = score({"delta": delta, "pen": pen, "pc": 1.0})
            grid.append((delta, pen, s))
            if best is None or s > best[2]:
                best = (delta, pen, s)
    log(f"  interaction: {len(st):,} races; no interaction {none:.5f}; best delta {best[0]} pen {best[1]} "
        f"{best[2]:.5f}")
    return {"delta": best[0], "pen": best[1], "pc": 1.0}, {"races": int(len(st)), "score_none": none,
                                                           "score": best[2], "grid": grid}
