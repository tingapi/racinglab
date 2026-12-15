"""Bayesian early-pace rating (prototype E10; plan agreed with the human 2026-12-15). The E9 filter
(varlab.features.e9._filter) run on early_speed_par, the speed to the first timing point against the early par.

Variants (each with its own settings, fitted on 2015-2016):
  ee  every run with a measured early time (early_rank set, not hand-timed or a handslip): a dog eased late, or
      troubled after the first point, still shows its early pace
  ec  only clean runs (E9's rule, clean_run) with a measured early time
  et  as ee, less a trap allowance: the early par is per track x distance, not per trap, so the residual of each
      trap (a runner's early_speed_par less its race's mean) over the 365 days before the day, per track x distance
      x trap, shrunk by K0 runs, is taken off the figure; the race-day prediction adds back that day's allowance
      for the runner's trap
  ct  ec's runs with et's trap allowance
Trials: noise x k_trl and a shift d_trl to a race basis (both fitted).

Race features over the declared field (higher figure = faster away), with the outcome spread lam x sd_pred, lam
fitted on the 2015-2016 early leaders (first at the first timing point among the runners with an early time):
  p_lead (P first away), log_p_lead, p_top2, p_beat_mean, p_beat_min, mu_rank, mu_gap (as E9), and against the
  trap neighbours of the declared field (next trap inside / outside): p_beat_in, p_beat_out, p_clear (faster away
  than both), gap_in, gap_out (mu less the neighbour's; none: p 1, gap 0)."""
import math
import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab.features import e1, e9  # noqa: E402

FIT = e9.FIT
K0 = 50.0
VALID = ("early_rank IS NOT NULL AND early_speed_par IS NOT NULL AND NOT coalesce(hand_timed, FALSE) "
         "AND NOT coalesce(handslip, FALSE)")
RULES = {"ee": VALID, "ec": VALID + " AND coalesce(clean_run, FALSE)", "et": VALID,
         "ct": VALID + " AND coalesce(clean_run, FALSE)"}
TRAP = {"ee": False, "ec": False, "et": True, "ct": True}
START = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 3.0, "k_trl": 1.5, "nu0": 20.0, "d_trl": -0.3}
STATE = ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs")
PROB = ("p_lead", "log_p_lead", "p_top2", "p_beat_mean", "p_beat_min", "mu_rank", "mu_gap",
        "p_beat_in", "p_beat_out", "p_clear", "gap_in", "gap_out")


def offsets_sql(runs, events):
    """(venue_id, distance_m, start_pos, race_date, off): the trap allowance as known before race_date."""
    return f"""
        WITH v AS (SELECT race_id, venue_id, distance_m, start_pos, race_date, early_speed_par AS e FROM {runs}
                   WHERE race_kind = 'race' AND start_pos IS NOT NULL AND {VALID}),
        res AS (SELECT venue_id, distance_m, start_pos, race_date, e - avg(e) OVER (PARTITION BY race_id) AS r,
                       count(*) OVER (PARTITION BY race_id) AS k FROM v),
        dly AS (SELECT venue_id, distance_m, start_pos, race_date, sum(r) AS s, count(*) AS n FROM res WHERE k >= 2
                GROUP BY ALL),
        keys AS (SELECT DISTINCT venue_id, distance_m, start_pos, race_date FROM {runs} WHERE start_pos IS NOT NULL
                 UNION SELECT DISTINCT venue_id, distance_m, start_pos, race_date FROM {events}
                 WHERE start_pos IS NOT NULL),
        kd AS (SELECT k.*, coalesce(d.s, 0) AS s, coalesce(d.n, 0) AS n FROM keys k
               LEFT JOIN dly d USING (venue_id, distance_m, start_pos, race_date))
        SELECT venue_id, distance_m, start_pos, race_date,
               coalesce(sum(s) OVER w, 0) / (coalesce(sum(n) OVER w, 0) + {K0}) AS off
        FROM kd WINDOW w AS (PARTITION BY venue_id, distance_m, start_pos ORDER BY race_date
                             RANGE BETWEEN INTERVAL 365 DAYS PRECEDING AND INTERVAL 1 DAY PRECEDING)"""


def load(con, variant, runs="meas.feat", events="canon.event", dog_runs=None, race_ids=None):
    """Filter rows sorted by dog and day: the runs (valid ones carry x) and the race entries of `events` as target
    rows. dog_runs: the runs to filter (default runs); runs is also the source of the trap allowance."""
    ids = "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids)})"
    ev = f"(SELECT * FROM {events} WHERE race_kind = 'race'{ids})"
    dr = dog_runs or runs
    off = (f"LEFT JOIN ({offsets_sql(runs, ev)}) o USING (venue_id, distance_m, start_pos, race_date)"
           if TRAP[variant] else "")
    offc = "coalesce(o.off, 0)" if TRAP[variant] else "0.0"
    d = con.execute(f"""
        SELECT race_id, runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_date, x, trial, target, start_pos,
               {offc} AS off
        FROM (SELECT race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     CASE WHEN {RULES[variant]} THEN early_speed_par END AS x, (race_kind <> 'race') AS trial,
                     FALSE AS target FROM {dr}
              UNION ALL
              SELECT race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos, NULL, FALSE, TRUE
              FROM {ev}) t {off}
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    out = {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
           for k, v in d.items()}
    out["dog"], out["day"] = np.asarray(out["runner_id"], np.int64), np.asarray(out["day"], np.int64)
    for k in ("x", "off"):
        out[k] = np.asarray(out[k], np.float64)
    out["trap"] = np.asarray(out["start_pos"], np.float64)
    out["trial"], out["target"] = np.asarray(out["trial"], bool), np.asarray(out["target"], bool)
    return out


def filt(d, p, fit=None):
    x = d["x"] - d["off"] + np.where(d["trial"], p["d_trl"], 0.0)
    kappa = np.where(d["trial"], p["k_trl"], 1.0)
    f = np.zeros(len(x), np.bool_) if fit is None else fit
    m, P, phi, n, ll, nf = e9._filter(d["dog"], d["day"], x, kappa, f, p["m0"], p["P0"], p["q"], p["s2"], p["nu0"])
    noise = phi * p["s2"]
    return {"mu": m + d["off"], "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise),
            "n_runs": n, "ll": ll, "n_fit": nf}


def fit_mask(d):
    dates = d["race_date"].astype("datetime64[D]")
    return (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))


def fit(d, log=print):
    from scipy.optimize import minimize
    mask = fit_mask(d)
    names = list(START)
    lin = ("m0", "d_trl")

    def unpack(v):
        return {k: (v[i] if k in lin else math.exp(v[i])) for i, k in enumerate(names)}

    def nll(v):
        r = filt(d, unpack(v), mask)
        return -r["ll"] / r["n_fit"]

    v0 = np.array([START[k] if k in lin else math.log(START[k]) for k in names])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-4, "fatol": 1e-7})
    return unpack(res.x), {"loglik": -float(res.fun), "iterations": int(res.nit), "converged": bool(res.success)}


def targets(d):
    i = np.flatnonzero(d["target"])
    return i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]


@njit(cache=True)
def _neigh(starts, mu, s, trap, t, w):
    n = len(mu)
    pin, pout, pclr = np.ones(n), np.ones(n), np.ones(n)
    gin, gout = np.zeros(n), np.zeros(n)
    r2 = math.sqrt(2.0)
    for r in range(len(starts)):
        lo = starts[r]
        hi = starts[r + 1] if r + 1 < len(starts) else n
        for i in range(lo, hi):
            if not math.isfinite(trap[i]):
                continue
            a, b = -1, -1
            for j in range(lo, hi):
                if j == i or not math.isfinite(trap[j]):
                    continue
                if trap[j] < trap[i] and (a < 0 or trap[j] > trap[a]):
                    a = j
                if trap[j] > trap[i] and (b < 0 or trap[j] < trap[b]):
                    b = j
            if a >= 0:
                pin[i] = 0.5 * math.erfc(-(mu[i] - mu[a]) / math.sqrt(2.0 * (s[i] ** 2 + s[a] ** 2)))
                gin[i] = mu[i] - mu[a]
            if b >= 0:
                pout[i] = 0.5 * math.erfc(-(mu[i] - mu[b]) / math.sqrt(2.0 * (s[i] ** 2 + s[b] ** 2)))
                gout[i] = mu[i] - mu[b]
            if a >= 0 or b >= 0:
                acc = 0.0
                for k in range(len(t)):
                    x = mu[i] + r2 * s[i] * t[k]
                    v = 1.0
                    if a >= 0:
                        v *= 1.0 - 0.5 * math.erfc((x - mu[a]) / (r2 * s[a]))
                    if b >= 0:
                        v *= 1.0 - 0.5 * math.erfc((x - mu[b]) / (r2 * s[b]))
                    acc += w[k] * v
                pclr[i] = acc
    return pin, pout, pclr, gin, gout


def probabilities(race, mu, s, trap):
    pr = e9.probabilities(race, mu, s)
    out = {"p_lead": pr["bys__p_win"], "log_p_lead": pr["bys__log_p_win"], "p_top2": pr["bys__p_top2"],
           "p_beat_mean": pr["bys__p_beat_mean"], "p_beat_min": pr["bys__p_beat_min"],
           "mu_rank": pr["bys__mu_rank"], "mu_gap": pr["bys__mu_gap"]}
    t, w = np.polynomial.hermite.hermgauss(e9.NODES)
    starts = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]).astype(np.int64)
    pin, pout, pclr, gin, gout = _neigh(starts, np.asarray(mu, np.float64), np.asarray(s, np.float64),
                                        np.asarray(trap, np.float64), t, w / math.sqrt(math.pi))
    out.update(p_beat_in=pin, p_beat_out=pout, p_clear=pclr, gap_in=gin, gap_out=gout)
    return out


def leaders(con, runs="meas.feat", lo=FIT[0], hi=FIT[1]):
    """race_id, runner_id, valid (an early time), lead (first at the first point) for races of [lo, hi]."""
    return con.execute(f"""
        SELECT race_id, runner_id, ({VALID}) AS valid, coalesce(early_rank = 1 AND {VALID}, FALSE) AS lead
        FROM {runs} WHERE race_kind = 'race' AND race_date BETWEEN DATE '{lo}' AND DATE '{hi}'""").fetchnumpy()


def fit_lam(con, d, r):
    """lam maximising the mean log P(lead) of FIT's early leaders, renormalised over the runners with an early time
    (races with one leader and at least two early times)."""
    import pandas as pd
    from scipy.optimize import minimize_scalar
    i = targets(d)
    dates = d["race_date"][i].astype("datetime64[D]")
    i = i[(dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))]
    tg = pd.DataFrame({"race_id": d["race_id"][i], "runner_id": d["runner_id"][i], "k": np.arange(len(i))})
    L = pd.DataFrame({k: np.asarray(v) for k, v in leaders(con).items()})
    tg = tg.merge(L, how="left", on=["race_id", "runner_id"]).sort_values("k")
    valid, lead = tg["valid"].fillna(False).to_numpy(bool), tg["lead"].fillna(False).to_numpy(float)
    race, mu, sp, trap = d["race_id"][i], r["mu"][i], r["sd_pred"][i], d["trap"][i]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    ok = np.repeat((np.add.reduceat(lead, st) == 1) & (np.add.reduceat(valid.astype(float), st) >= 2), sz)
    race, mu, sp, valid, lead = race[ok], mu[ok], sp[ok], valid[ok], lead[ok]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    nv = np.add.reduceat(valid.astype(float), st)

    def nscore(lam):
        p = e9.probabilities(race, mu, lam * sp)["bys__p_win"] * valid
        return -float(np.mean(np.log(np.maximum(np.add.reduceat(p * lead, st), 1e-300) / np.add.reduceat(p, st))))

    res = minimize_scalar(nscore, bounds=(0.5, 4.0), method="bounded", options={"xatol": 1e-3})
    return float(res.x), {"lead_loglik": -float(res.fun), "uniform": -float(np.mean(np.log(nv))),
                          "races": int(len(st)), "unscaled": -nscore(1.0)}


def features(d, r, lam, prefix):
    i = targets(d)
    cols = {"race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    for k in STATE:
        cols[f"{prefix}__{k}"] = r[k][i]
    pr = probabilities(cols["race_id"], cols[f"{prefix}__mu"], lam * cols[f"{prefix}__sd_pred"], d["trap"][i])
    cols.update({f"{prefix}__{k}": v for k, v in pr.items()})
    return cols
