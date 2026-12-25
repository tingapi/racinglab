"""E10 Bayesian early-pace rating (prototype and tests of the variants in tools/bayes_early; variant ct, the human
2026-12-15): for every runner, an expected early figure, the uncertainty about it, and the race features it implies
for the start: the chance of being first away and of clearing its trap neighbours.

E9's filter (drift Q per day, dog-specific noise learned from its residuals, earlier days only) with heavy-tailed
runs (tools/bayes_refine, the human 2026-12-15), run on early_speed_par (100 x early par / the time to the first timing point; higher = faster away) of clean runs
(clean_run) with a measured early time (early_rank set, not hand-timed or a handslip). Trials: noise x K_TRL and a
shift D_TRL to a race basis.

Heavy tails: a run is Student-t (NUT degrees of freedom) around the dog's ability: with e the run's error and V its
predictive variance, the run's noise is scaled by (NUT + e^2/V) / (NUT + 1) before the update, so a surprising run
(a missed break) moves the rating less, and the consistency update uses the weight (NUT + 1) / (NUT + e^2/V). The
settings maximise the t predictive density. Against normal runs: fit loglik -2.239 -> -1.875 per run, lam 0.69 ->
1.07, the early leader 0.381 vs 0.343 nats (2017-2019, direct).

Trap allowance: the early par is per track x distance, not per trap. A run's allowance is the mean residual of its
track x distance x trap (a runner's early_speed_par less its race's mean, races with 2+ early times) over the 365 days
before its day, shrunk by K0 runs. The filter reads the figure less its allowance; the race-day prediction adds the
allowance of the runner's trap that day.

Race features over the field (the runners that took part; canon.event after screen Q0), each runner's early figure taken as an
independent N(mu, (lam sd_pred)^2), lam fitted by fit_lam() on 2015-2016 early leaders:
  p_lead (first at the first timing point), log_p_lead, p_top2, p_beat_mean, p_beat_min, mu_rank, mu_gap (as E9), and
  against the nearest occupied trap inside and outside: p_beat_in, p_beat_out, p_clear (faster away than both),
  gap_in, gap_out (mu less the neighbour's). No neighbour: p 1, gap 0.

The seven settings (PARAMS) and lam (OUTCOME) are fitted on FIT (2014 burn-in) and kept as constants, like E9's.
"""
import math

import numpy as np
from numba import njit

from . import e1, e9

TBL = "bayes_early"
FIT = e9.FIT
K0 = 50.0
CAPS = ("sectionals",)
VALID = ("early_rank IS NOT NULL AND early_speed_par IS NOT NULL AND NOT coalesce(hand_timed, FALSE) "
         "AND NOT coalesce(handslip, FALSE)")
RULE = VALID + " AND coalesce(clean_run, FALSE)"
# fitted by fit() on the 2015-2016 clean early runs of the GBGB store, t runs (2026-12-15; tools/bayes_refine et)
PARAMS = {"m0": 99.7647, "P0": 2.02298, "q": 0.00789189, "s2": 1.54545, "k_trl": 1.36564, "nu0": 15.5071,
          "d_trl": 0.308649, "nut": 10.0588}
# fitted by fit_lam() on 92,376 races of 2015-2016 with PARAMS: mean log P(lead) of the leader -1.37489 (-1.37625
# unscaled, uniform -1.76949); with normal runs lam was 0.685
OUTCOME = {"lam": 1.07100}
_START = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 3.0, "k_trl": 1.5, "nu0": 20.0, "d_trl": -0.3, "nut": 6.0}

FEATURES = {
    "bep__mu": "expected early figure (early_speed_par, trap allowance added for today's trap) before the race day",
    "bep__sd_post": "posterior s.d. of the dog's early ability",
    "bep__sd_noise": "the dog's run-to-run noise scale of its early figure in a race (t runs)",
    "bep__sd_pred": "predictive scale of the next early figure: sqrt(sd_post^2 + sd_noise^2)",
    "bep__n_runs": "clean runs with an early time (races and trials) behind the rating",
    "bep__p_lead": "P(first at the first timing point) in the field",
    "bep__log_p_lead": "log of bep__p_lead",
    "bep__p_top2": "P(in the first two at the first timing point)",
    "bep__p_beat_mean": "mean P(faster away) against each rival",
    "bep__p_beat_min": "lowest P(faster away) against any rival",
    "bep__mu_rank": "rank of bep__mu in the field (1 = fastest away)",
    "bep__mu_gap": "bep__mu less the best rival's",
    "bep__p_beat_in": "P(faster away than the nearest occupied trap inside); 1 if none",
    "bep__p_beat_out": "P(faster away than the nearest occupied trap outside); 1 if none",
    "bep__p_clear": "P(faster away than both trap neighbours)",
    "bep__gap_in": "bep__mu less the inside neighbour's; 0 if none",
    "bep__gap_out": "bep__mu less the outside neighbour's; 0 if none",
}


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


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


def load(con, runs, events, race_ids=None):
    """Filter rows sorted by dog and day: the runs of `runs` (valid ones carry x; with race_ids only those races'
    dogs) and the race entries of `events` (race_ids, or all) as target rows. Every row carries its trap allowance,
    from all of `runs`."""
    ev = f"(SELECT * FROM {events} WHERE race_kind = 'race'{_ids_sql(race_ids)})"
    dr = runs if race_ids is None else f"(SELECT * FROM {runs} WHERE runner_id IN (SELECT runner_id FROM {ev}))"
    d = con.execute(f"""
        SELECT source, race_id, runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_date, x, trial, target,
               start_pos, coalesce(o.off, 0) AS off
        FROM (SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     CASE WHEN {RULE} THEN early_speed_par END AS x, (race_kind <> 'race') AS trial, FALSE AS target
              FROM {dr}
              UNION ALL
              SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos, NULL::DOUBLE,
                     FALSE, TRUE FROM {ev}) t
        LEFT JOIN ({offsets_sql(runs, ev)}) o USING (venue_id, distance_m, start_pos, race_date)
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    out = {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
           for k, v in d.items()}
    out["dog"], out["day"] = np.asarray(out["runner_id"], np.int64), np.asarray(out["day"], np.int64)
    out["x"], out["off"] = np.asarray(out["x"], np.float64), np.asarray(out["off"], np.float64)
    out["trap"] = np.asarray(out["start_pos"], np.float64)
    out["trial"], out["target"] = np.asarray(out["trial"], bool), np.asarray(out["target"], bool)
    return out


@njit(cache=True)
def _filter(dog, day, x, kappa, fit, m0, P0, q, s2, nu0, nut):
    """e9._filter with t runs (nut > 0; nut = 0: normal runs, as e9). Rows sorted by (dog, day); each row gets the
    state before its day, then the day's valid runs update it."""
    n = len(x)
    out_m, out_P, out_phi, out_n = np.empty(n), np.empty(n), np.empty(n), np.zeros(n)
    ll, nfit = 0.0, 0
    c0 = 0.0
    if nut > 0:
        c0 = math.lgamma((nut + 1) / 2) - math.lgamma(nut / 2) - 0.5 * math.log(nut * math.pi)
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
                R = phi * s2 * kappa[k]
                V = P + R
                e = x[k] - m
                z = e * e / V
                w = 1.0
                if nut > 0:
                    if fit[k]:
                        ll += c0 - 0.5 * math.log(V) - (nut + 1) / 2 * math.log1p(z / nut)
                        nfit += 1
                    w = (nut + 1) / (nut + z)
                    V = P + R / w
                elif fit[k]:
                    ll += -0.5 * (math.log(2.0 * math.pi * V) + z)
                    nfit += 1
                K = P / V
                m += K * e
                P = (1.0 - K) * P
                a += 0.5
                b += 0.5 * phi * w * z
                phi = b / a
                cnt += 1.0
            i = j
    return out_m, out_P, out_phi, out_n, ll, nfit


def run(d, p, fit=None):
    """The state before each row's day; mu includes the row's trap allowance."""
    x = d["x"] - d["off"] + np.where(d["trial"], p["d_trl"], 0.0)
    kappa = np.where(d["trial"], p["k_trl"], 1.0)
    f = np.zeros(len(x), np.bool_) if fit is None else fit
    m, P, phi, n, ll, nf = _filter(d["dog"], d["day"], x, kappa, f, p["m0"], p["P0"], p["q"], p["s2"], p["nu0"],
                                   p.get("nut", 0.0))
    noise = phi * p["s2"]
    return {"mu": m + d["off"], "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise),
            "n_runs": n, "ll": ll, "n_fit": nf}


def _fit_mask(d):
    dates = d["race_date"].astype("datetime64[D]")
    return (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))


def fit(con, runs="meas.feat", events="canon.event", log=print):
    """Empirical Bayes: the PARAMS maximising the predictive (t) log-likelihood of FIT's valid early runs."""
    from scipy.optimize import minimize
    d = load(con, runs, events)
    mask = _fit_mask(d)
    names, lin = list(_START), ("m0", "d_trl")
    unpack = lambda v: {k: (v[i] if k in lin else math.exp(v[i])) for i, k in enumerate(names)}  # noqa: E731

    def nll(v):
        r = run(d, unpack(v), mask)
        return -r["ll"] / max(r["n_fit"], 1)

    v0 = np.array([_START[k] if k in lin else math.log(_START[k]) for k in names])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-4, "fatol": 1e-7})
    p = unpack(res.x)
    log(f"bayes_early fit: {res.nit} iterations, mean loglik {-res.fun:.5f}; "
        + ", ".join(f"{k} {v:.6g}" for k, v in p.items()))
    return p, {"loglik": -res.fun, "iterations": int(res.nit), "converged": bool(res.success)}


def _targets(d):
    i = np.flatnonzero(d["target"])
    return i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]


def fit_lam(con, runs="meas.feat", events="canon.event", params=None, log=print):
    """lam maximising the mean log P(lead) of FIT's early leaders (first at the first timing point), renormalised over
    the runners with an early time; races with one leader and 2+ early times."""
    import pandas as pd
    from scipy.optimize import minimize_scalar
    d = load(con, runs, events)
    r = run(d, params or PARAMS)
    i = _targets(d)
    dates = d["race_date"][i].astype("datetime64[D]")
    i = i[(dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))]
    tg = pd.DataFrame({"race_id": d["race_id"][i], "runner_id": d["runner_id"][i], "k": np.arange(len(i))})
    L = con.execute(f"""SELECT race_id, runner_id, ({VALID}) AS valid, coalesce(early_rank = 1 AND {VALID}, FALSE)
                        AS lead FROM {runs} WHERE race_kind = 'race' AND race_date BETWEEN DATE '{FIT[0]}'
                        AND DATE '{FIT[1]}'""").df()
    tg = tg.merge(L, how="left", on=["race_id", "runner_id"]).sort_values("k")
    valid, lead = tg["valid"].fillna(False).to_numpy(bool), tg["lead"].fillna(False).to_numpy(float)
    race, mu, sp = d["race_id"][i], r["mu"][i], r["sd_pred"][i]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    ok = np.repeat((np.add.reduceat(lead, st) == 1) & (np.add.reduceat(valid.astype(float), st) >= 2),
                   np.diff(np.append(st, len(race))))
    race, mu, sp, valid, lead = race[ok], mu[ok], sp[ok], valid[ok], lead[ok]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])

    def score(lam):
        p = e9.probabilities(race, mu, lam * sp)["bys__p_win"] * valid
        return float(np.mean(np.log(np.maximum(np.add.reduceat(p * lead, st), 1e-300) / np.add.reduceat(p, st))))

    res = minimize_scalar(lambda v: -score(v), bounds=(0.3, 4.0), method="bounded", options={"xatol": 1e-4})
    log(f"bayes_early outcome fit: {len(st):,} races; lam {res.x:.6g}; mean log P(lead) {-res.fun:.5f} "
        f"(unscaled {score(1.0):.5f})")
    return {"lam": float(res.x)}, {"races": int(len(st)), "loglik": -float(res.fun)}


# ---------------------------------------------------------------- race features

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
    """race: race ids, rows of one race adjacent; s: the outcome s.d.; trap: start_pos (NaN = unknown)."""
    pr = e9.probabilities(race, mu, s)
    out = {"bep__p_lead": pr["bys__p_win"], "bep__log_p_lead": pr["bys__log_p_win"], "bep__p_top2": pr["bys__p_top2"],
           "bep__p_beat_mean": pr["bys__p_beat_mean"], "bep__p_beat_min": pr["bys__p_beat_min"],
           "bep__mu_rank": pr["bys__mu_rank"], "bep__mu_gap": pr["bys__mu_gap"]}
    t, w = np.polynomial.hermite.hermgauss(e9.NODES)
    starts = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]).astype(np.int64)
    pin, pout, pclr, gin, gout = _neigh(starts, np.asarray(mu, np.float64), np.asarray(s, np.float64),
                                        np.asarray(trap, np.float64), t, w / math.sqrt(math.pi))
    out.update(bep__p_beat_in=pin, bep__p_beat_out=pout, bep__p_clear=pclr, bep__gap_in=gin, bep__gap_out=gout)
    return out


# ---------------------------------------------------------------- entry points

def compute_early(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, params=None, outcome=None):
    missing = set(CAPS) - set(caps)
    if missing:
        skipped = [("bep__*", missing)]
        return (None, None, skipped) if on_chunk else ({}, {}, skipped)
    d = load(con, runs, events, race_ids)
    i = _targets(d)
    if len(i) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    r = run(d, params or PARAMS)
    out = {f"bep__{k}": r[k][i] for k in ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs")}
    lam = (outcome or OUTCOME)["lam"]
    out.update(probabilities(d["race_id"][i], out["bep__mu"], lam * out["bep__sd_pred"], d["trap"][i]))
    ids = {"source": d["source"][i], "race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


def tables():
    return [TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    return compute_early(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    if set(CAPS) - set(caps):
        return []
    return [dict(name=n, family="speed", key="rnr", agg="filter", description=d, capabilities=CAPS)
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
