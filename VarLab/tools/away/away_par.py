"""E16 prototype: away par v2 (tools/away). An early-pace figure with its own day allowance, a rating that allows
for a change of track or distance, and what the early pace means at today's first bend.

Step 1 (transfer.py) kept the percent scale: early_speed_par carries better across tracks and distances than
seconds lost or m/s, and its slope does not depend on the away distance (no fixed break offset).

Figure v2 (per run):
  allow_e    the day's early allowance at the venue, judged from the runners' incoming early ratings (as speed_par
             v2's allowance_proj): R_j = the dog's 30-day decayed mean of clean early figures before the day (>= 1.5
             runs), x_j = R_j / early_speed_par_j - 1 (the allowance its away time implies), allow_e = the sum of x
             over the OTHER rated clean race runs at the venue that day / (their number + K_E). Positive: a slow day.
  early_v2   early_speed_par x (1 + allow_e): 100 = par on a normal day, as speed_par.
  As-at: ratings of earlier days and results of day D only: known from the next day, never changed later.
Rating (E10's filter with t runs, on early_v2, its trap allowance from early_v2 too) plus a change term: when a
row's track x distance differs from the dog's last valid run's, its state variance grows by c_trk (other track) or
c_dst (same track, other distance) for that row's prediction and update. So a figure from elsewhere counts for less
and a dog new to the track or distance gets a wider sd. Fitted on FIT (E10's) by the t predictive likelihood.
Race features as E10 (bea__), the change flags, and at the first bend (published run to the first bend, NaN else):
  gap_bend_m   mu_gap / 100 x run to the bend: the metres the pace gap would make by the bend
  gap_in_m, gap_out_m   the same against the trap neighbours
  p_lead_short p_lead x 80 / run to the bend (early pace counts for more on a short run)."""
import math

import numpy as np
import pyarrow as pa
from numba import njit

from varlab import speed_par as SP
from varlab.features import e1, e9, e10

K_E = 12.0
RTB_REF = 80.0
CORE = ["mu", "sd_post", "sd_noise", "sd_pred", "n_runs", "p_lead", "log_p_lead", "p_top2", "p_beat_mean",
        "p_beat_min", "mu_rank", "mu_gap", "p_beat_in", "p_beat_out", "p_clear", "gap_in", "gap_out", "new_trk",
        "new_dst"]
BEND = ["gap_bend_m", "gap_in_m", "gap_out_m", "p_lead_short"]
FEATURES = [f"bea__{c}" for c in CORE + BEND]
_START_C = {"c_trk": 0.5, "c_dst": 0.5}


# ---------------------------------------------------------------- figure v2

def allowance(con, runs="meas.feat"):
    """(race_id, runner_id, allow_e, early_v2) for every run of `runs`."""
    d = con.execute(f"""
        SELECT race_id, runner_id, (race_date - DATE '2000-01-01')::BIGINT AS day, race_kind = 'race' AS is_race,
               venue_id, CASE WHEN {e10.RULE} THEN early_speed_par END AS e
        FROM {runs} ORDER BY runner_id, day, race_id""").fetchnumpy()
    f = {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else np.asarray(v)
         for k, v in d.items()}
    e = np.asarray(f["e"], np.float64)
    return f["race_id"], f["runner_id"], *_allow(f["runner_id"], f["day"], f["venue_id"], f["is_race"], e)


def _allow(dog, day, venue, is_race, e):
    R, w = SP._prev_days_mean(dog, day, e, SP.RATING_HL)
    R = np.where(w >= SP.RATING_MIN, R, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        x = R / e - 1
    use = np.isfinite(x) & np.asarray(is_race, bool)
    _, key = np.unique(np.stack([np.asarray(venue, np.int64), np.asarray(day, np.int64)]), axis=1,
                       return_inverse=True)
    key = key.ravel()
    xs = np.where(use, x, 0.0)
    S = np.bincount(key, weights=xs)[key] - xs                     # the other runners at the venue that day
    N = np.bincount(key, weights=use.astype(float))[key] - use
    a = S / (N + K_E)
    return a, e * (1 + a)


def runs_v2(con, runs="meas.feat", name="_away_allow"):
    """Registers the allowance of `runs` and returns a table expression: `runs` with early_speed_par = early_v2."""
    rid, nid, a, _ = allowance(con, runs)
    con.register(name, pa.table({"race_id": rid, "runner_id": nid, "allow_e": a}))
    return (f"(SELECT f.* REPLACE (f.early_speed_par * (1 + coalesce(a.allow_e, 0)) AS early_speed_par) "
            f"FROM {runs} f LEFT JOIN {name} a USING (race_id, runner_id))")


# ---------------------------------------------------------------- rating

def load(con, runs, events, race_ids=None):
    """e10.load plus each row's track x distance."""
    ev = f"(SELECT * FROM {events} WHERE race_kind = 'race'{e10._ids_sql(race_ids)})"
    dr = runs if race_ids is None else f"(SELECT * FROM {runs} WHERE runner_id IN (SELECT runner_id FROM {ev}))"
    d = con.execute(f"""
        SELECT source, race_id, runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_date, x, trial, target,
               start_pos, venue_id, distance_m, coalesce(o.off, 0) AS off
        FROM (SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     CASE WHEN {e10.RULE} THEN early_speed_par END AS x, (race_kind <> 'race') AS trial,
                     FALSE AS target
              FROM {dr}
              UNION ALL
              SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     NULL::DOUBLE, FALSE, TRUE FROM {ev}) t
        LEFT JOIN ({e10.offsets_sql(runs, ev)}) o USING (venue_id, distance_m, start_pos, race_date)
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    out = {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
           for k, v in d.items()}
    out["dog"], out["day"] = np.asarray(out["runner_id"], np.int64), np.asarray(out["day"], np.int64)
    out["x"], out["off"] = np.asarray(out["x"], np.float64), np.asarray(out["off"], np.float64)
    out["trap"] = np.asarray(out["start_pos"], np.float64)
    out["trial"], out["target"] = np.asarray(out["trial"], bool), np.asarray(out["target"], bool)
    out["trk"] = np.asarray(out["venue_id"], np.int64)
    dist = np.nan_to_num(np.asarray(out["distance_m"], np.float64), nan=0.0)
    out["geo"] = out["trk"] * 100_000 + dist.round().astype(np.int64)
    return out


@njit(cache=True)
def _filter(dog, day, x, kappa, fit, geo, trk, m0, P0, q, s2, nu0, nut, c_trk, c_dst):
    """e10._filter plus the change term (c_trk = c_dst = 0: e10._filter exactly). Also returns each row's change
    kind against the dog's last valid run before its day: 0 none (or no earlier run), 1 other track, 2 other
    distance at the same track."""
    n = len(x)
    out_m, out_P, out_phi, out_n = np.empty(n), np.empty(n), np.empty(n), np.zeros(n)
    kind = np.zeros(n, np.int64)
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
        lg, lt = -1, -1
        while i < n and dog[i] == g:
            j = i
            while j < n and dog[j] == g and day[j] == day[i]:
                j += 1
            P += q * (day[i] - last)
            last = day[i]
            phi = b / a
            for k in range(i, j):
                c = 0.0
                if lg >= 0 and geo[k] != lg:
                    if trk[k] != lt:
                        c, kind[k] = c_trk, 1
                    else:
                        c, kind[k] = c_dst, 2
                out_m[k], out_P[k], out_phi[k], out_n[k] = m, P + c, phi, cnt
            for k in range(i, j):
                if not math.isfinite(x[k]):
                    continue
                Pk = P
                if lg >= 0 and geo[k] != lg:
                    Pk = P + (c_trk if trk[k] != lt else c_dst)
                R = phi * s2 * kappa[k]
                V = Pk + R
                e = x[k] - m
                z = e * e / V
                w = 1.0
                if nut > 0:
                    if fit[k]:
                        ll += c0 - 0.5 * math.log(V) - (nut + 1) / 2 * math.log1p(z / nut)
                        nfit += 1
                    w = (nut + 1) / (nut + z)
                    V = Pk + R / w
                elif fit[k]:
                    ll += -0.5 * (math.log(2.0 * math.pi * V) + z)
                    nfit += 1
                K = Pk / V
                m += K * e
                P = (1.0 - K) * Pk
                a += 0.5
                b += 0.5 * phi * w * z
                phi = b / a
                cnt += 1.0
                lg, lt = geo[k], trk[k]
            i = j
    return out_m, out_P, out_phi, out_n, kind, ll, nfit


def run(d, p, fit=None):
    x = d["x"] - d["off"] + np.where(d["trial"], p["d_trl"], 0.0)
    kappa = np.where(d["trial"], p["k_trl"], 1.0)
    f = np.zeros(len(x), np.bool_) if fit is None else fit
    m, P, phi, n, kind, ll, nf = _filter(d["dog"], d["day"], x, kappa, f, d["geo"], d["trk"], p["m0"], p["P0"],
                                         p["q"], p["s2"], p["nu0"], p.get("nut", 0.0), p.get("c_trk", 0.0),
                                         p.get("c_dst", 0.0))
    noise = phi * p["s2"]
    return {"mu": m + d["off"], "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise),
            "n_runs": n, "new_trk": (kind == 1).astype(float), "new_dst": (kind == 2).astype(float), "ll": ll,
            "n_fit": nf}


def fit(d, start, free, log=print):
    """Nelder-Mead on the mean t predictive log-likelihood of FIT's valid early runs over the names in `free`
    (the rest fixed at `start`)."""
    from scipy.optimize import minimize
    mask = e10._fit_mask(d)
    lin = ("m0", "d_trl")
    pk = lambda v: {**start, **{k: (v[i] if k in lin else math.exp(v[i])) for i, k in enumerate(free)}}  # noqa: E731

    def nll(v):
        r = run(d, pk(v), mask)
        return -r["ll"] / max(r["n_fit"], 1)

    v0 = np.array([start[k] if k in lin else math.log(max(start[k], 1e-6)) for k in free])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 600 * len(free), "xatol": 1e-4,
                                                           "fatol": 1e-7})
    p = pk(res.x)
    log(f"  fit {free}: {res.nit} iterations, mean loglik {-res.fun:.5f}; "
        + ", ".join(f"{k} {v:.6g}" for k, v in p.items()))
    return p, {"loglik": -float(res.fun), "iterations": int(res.nit), "converged": bool(res.success)}


def fit_lam(con, d, r, runs, log=print):
    """e10.fit_lam on a run already made: lam maximising the mean log P(lead) of FIT's early leaders."""
    import pandas as pd
    from scipy.optimize import minimize_scalar
    i = e10._targets(d)
    dates = d["race_date"][i].astype("datetime64[D]")
    i = i[(dates >= np.datetime64(e10.FIT[0])) & (dates <= np.datetime64(e10.FIT[1]))]
    tg = pd.DataFrame({"race_id": d["race_id"][i], "runner_id": d["runner_id"][i], "k": np.arange(len(i))})
    L = con.execute(f"""SELECT race_id, runner_id, ({e10.VALID}) AS valid,
                               coalesce(early_rank = 1 AND {e10.VALID}, FALSE) AS lead
                        FROM {runs} WHERE race_kind = 'race'
                          AND race_date BETWEEN DATE '{e10.FIT[0]}' AND DATE '{e10.FIT[1]}'""").df()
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
    log(f"  lam {res.x:.6g}: {len(st):,} races, mean log P(lead) {-res.fun:.5f} (unscaled {score(1.0):.5f})")
    return float(res.x), -float(res.fun)


# ---------------------------------------------------------------- race features

def bend(con, race_ids):
    """Published run to the first bend per race (NaN when not published)."""
    import pandas as pd
    g = con.execute("SELECT race_id, run_to_bend_m::DOUBLE AS rtb FROM geo.race").df()
    return pd.DataFrame({"race_id": race_ids}).merge(g, how="left", on="race_id")["rtb"].to_numpy(np.float64)


def features(d, r, lam, rtb, prefix="bea", bend_feats=True):
    """Race features of the target rows (sorted by race, runner) from a run; rtb per target row."""
    i = e10._targets(d)
    out = {f"{prefix}__{k}": r[k][i] for k in ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs")}
    pr = e10.probabilities(d["race_id"][i], out[f"{prefix}__mu"], lam * out[f"{prefix}__sd_pred"], d["trap"][i])
    out.update({f"{prefix}__{k[5:]}": v for k, v in pr.items()})
    out[f"{prefix}__new_trk"], out[f"{prefix}__new_dst"] = r["new_trk"][i], r["new_dst"][i]
    if bend_feats:
        with np.errstate(invalid="ignore", divide="ignore"):
            out[f"{prefix}__gap_bend_m"] = out[f"{prefix}__mu_gap"] / 100 * rtb
            out[f"{prefix}__gap_in_m"] = out[f"{prefix}__gap_in"] / 100 * rtb
            out[f"{prefix}__gap_out_m"] = out[f"{prefix}__gap_out"] / 100 * rtb
            out[f"{prefix}__p_lead_short"] = out[f"{prefix}__p_lead"] * RTB_REF / rtb
    ids = {"source": d["source"][i], "race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    return ids, out
