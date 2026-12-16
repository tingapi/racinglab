"""E12 Bayesian trainer form (prototype and tests in tools/bayes_form, the human 2026-12-15): how the trainer's
runners have done against the dogs' own E9 ratings, and the trainer's wins against E9's win chances.

Surprises: each race run with an E9 figure, z = (figure - mu) / sd_pred, with E9's state before the run (as e9 builds
it, PARAMS; E9 is recomputed here, so the build order does not matter). Per trainer (the run's trainer_id in
canon.event) a local-level filter on z (`e10._filter`, prior N(0, P0), drift q per day, noise s2, Student-t runs with
nut degrees of freedom, no trainer-specific noise): a slow kennel effect (q 2e-5 per day), not a hot streak.

Wins: every past race entry's E9 p_win (widened by e9.sd_out, as built) against whether it won, decayed with
half-life H, Gamma-Poisson shrunk as E11: ae_win = (a + wins) / (a + sum p_win).

Every row takes the trainer's state before its day, so a target race's own results never reach it. An entry with no
trainer gets the prior (form 0, ae_win 1). Settings (PARAMS) fitted on FIT by fit() (the predictive likelihood of the
surprises; the wins as E11's fit_rate) and kept as constants; refit when E9 is refitted. 2015-2016: loglik -1.40954 ->
-1.40395 per run with the trainer term; wins -0.44333 -> -0.44263 against p_win alone.
"""
import numpy as np
import pandas as pd

from . import e9, e10, e11

TBL = "bayes_trainer"
FIT = e9.FIT
CAPS = ("conn.trainer",)
# fitted on 2015-2016 (tools/bayes_form/build.py fit; outputs/reports/bayes_form/form.json)
PARAMS = {"P0": 0.0358576, "q": 2.04881e-05, "s2": 0.842140, "nut": 14.7213, "win": (59.8912, 4524.71)}
_START = {"P0": 0.05, "q": 1e-4, "s2": 1.0, "nut": 8.0}

FEATURES = {
    "btf__form": "trainer form: filtered mean of the trainer's runners' surprises against their E9 ratings (before "
                 "the race day; 0 = as rated)",
    "btf__form_sd": "posterior s.d. of btf__form (how sure the trainer's form is)",
    "btf__runs": "surprises behind btf__form",
    "btf__form_rel": "btf__form less the declared field's mean of it",
    "btf__ae_win": "trainer's wins against E9 p_win, Gamma-Poisson shrunk ((a + wins) / (a + sum p_win), decayed)",
    "btf__ae_win_sd": "s.d. of btf__ae_win",
    "btf__exp_win": "sum of E9 p_win behind btf__ae_win (decayed): the evidence",
}


def load(con, runs="meas.feat", events="canon.event", race_ids=None):
    """E9 state on every row (as e9 builds it), the race runs' surprises (kind 0), past race entries' wins against
    p_win (kind 1), and the race entries of `events` (race_ids or all) as targets (kind 2); sorted by (trainer, day)."""
    d9 = e9.load(con, runs, events)
    r9 = e9.run(d9, e9.PARAMS)
    tg = np.asarray(d9["target"], bool)
    j = np.flatnonzero(~tg & ~d9["trial"] & np.isfinite(d9["x"]))
    Z = pd.DataFrame({"race_id": d9["race_id"][j], "runner_id": d9["runner_id"][j],
                      "z": (d9["x"][j] - r9["mu"][j]) / r9["sd_pred"][j], "kind": 0})
    t = np.flatnonzero(tg)
    t = t[np.lexsort((d9["runner_id"][t], d9["race_id"][t]))]
    pw = e9.probabilities(d9["race_id"][t], r9["mu"][t], e9.sd_out(r9["sd_pred"][t]))["bys__p_win"]
    W = pd.DataFrame({"source": d9["source"][t], "race_id": d9["race_id"][t], "runner_id": d9["runner_id"][t],
                      "pw": pw})
    res = con.execute(f"""SELECT race_id, runner_id, coalesce(place = 1, FALSE)::DOUBLE AS won FROM {runs}
                          WHERE race_kind = 'race' AND n_took_part >= 2""").df()
    W = W.merge(res, on=["race_id", "runner_id"], how="left")
    W["kind"] = np.where(W["won"].notna(), 1, 3)
    ev = con.execute(f"""SELECT race_id, runner_id, trainer_id, race_date, event_seq FROM {events}
                         WHERE race_kind = 'race'""").df()
    tgt = W if race_ids is None else W[W["race_id"].isin(list(race_ids))]
    rows = pd.concat([Z, W[W["kind"] == 1], tgt.assign(kind=2)], ignore_index=True)
    rows = rows.merge(ev, on=["race_id", "runner_id"], how="inner")
    # no trainer: a key of its own (the prior); other trainers' keys are >= 0
    miss = rows["trainer_id"].isna().to_numpy()
    key = rows["trainer_id"].fillna(-1).to_numpy(np.int64).copy()
    key[miss] = -1 - np.arange(int(miss.sum()))
    rows["key"] = key
    rows["day"] = (pd.to_datetime(rows["race_date"]) - pd.Timestamp("1970-01-01")).dt.days
    rows = rows.sort_values(["key", "day", "event_seq", "race_id", "kind"], kind="stable").reset_index(drop=True)
    d = {c: rows[c].to_numpy() for c in rows.columns}
    d["key"], d["day"] = d["key"].astype(np.int64), d["day"].astype(np.int64)
    d["zv"] = np.where(d["kind"] == 0, d["z"].astype(np.float64), np.nan)
    d["wv"] = d["kind"] == 1
    d["won"] = np.nan_to_num(d["won"].astype(np.float64))
    d["pw"] = np.nan_to_num(d["pw"].astype(np.float64))
    d["race_date"] = d["race_date"].astype("datetime64[D]")
    return d


def run(d, p, fit=None):
    f = np.zeros(len(d["zv"]), np.bool_) if fit is None else fit
    m, P, _, n, ll, nf = e10._filter(d["key"], d["day"], d["zv"], np.ones(len(d["zv"])), f, 0.0, p["P0"], p["q"],
                                     p["s2"], 1e9, p["nut"])
    return {"form": m, "form_sd": np.sqrt(P), "runs": n, "ll": ll, "n_fit": nf}


def fit(con, runs="meas.feat", events="canon.event", log=print):
    """PARAMS on FIT, and the fit's log-likelihood against no trainer term."""
    from scipy.optimize import minimize
    d = load(con, runs, events)
    fitm = e11.fit_mask(d["race_date"]) & np.isfinite(d["zv"])
    names = list(_START)

    def nll(v):
        r = run(d, dict(zip(names, np.exp(v))), fitm)
        return -r["ll"] / max(r["n_fit"], 1)

    res = minimize(nll, np.log([_START[k] for k in names]), method="Nelder-Mead",
                   options={"maxiter": 1500, "xatol": 1e-4, "fatol": 1e-8})
    p = dict(zip(names, map(float, np.exp(res.x))))
    base = run(d, {**p, "P0": 1e-12, "q": 0.0}, fitm)
    w = e11.fit_rate(d["key"], d["day"], d["won"], d["pw"], d["wv"], e11.fit_mask(d["race_date"]))
    info = {"loglik": -float(res.fun), "loglik_no_trainer": base["ll"] / max(base["n_fit"], 1),
            "converged": bool(res.success), "runs": int(fitm.sum()), "win": w}
    log(f"  trainer form: {', '.join(f'{k} {v:.6g}' for k, v in p.items())}; loglik {info['loglik']:.5f} (no "
        f"trainer term {info['loglik_no_trainer']:.5f}); wins a {w['a']:.6g} h {w['h']:.6g} d, loglik "
        f"{w['loglik']:.5f} (p_win alone {w['loglik_base']:.5f})")
    return {**p, "win": (w["a"], w["h"])}, info


def features(d, params=None, race_ids=None):
    p = params or PARAMS
    r = run(d, p)
    a, h = p["win"]
    A, E = e11.decay(d["key"], d["day"], d["won"], d["pw"], d["wv"], h)
    i = np.flatnonzero(d["kind"] == 2)
    if race_ids is not None:
        i = i[np.isin(d["race_id"][i], list(race_ids))]
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    form, race = r["form"][i], d["race_id"][i]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    out = {"btf__form": form, "btf__form_sd": r["form_sd"][i], "btf__runs": r["runs"][i],
           "btf__form_rel": form - np.repeat(np.add.reduceat(form, st) / sz, sz) if len(i) else form,
           "btf__ae_win": (a + A[i]) / (a + E[i]), "btf__ae_win_sd": np.sqrt(a + A[i]) / (a + E[i]),
           "btf__exp_win": E[i]}
    return {"source": d["source"][i], "race_id": race, "runner_id": d["runner_id"][i]}, out


# ---------------------------------------------------------------- entry points

def compute_trainer(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, params=None):
    missing = set(CAPS) - set(caps)
    if missing:
        skipped = [("btf__*", missing)]
        return (None, None, skipped) if on_chunk else ({}, {}, skipped)
    d = load(con, runs, events, race_ids)
    ids, out = features(d, params, race_ids)
    if len(ids["race_id"]) == 0:
        return (None, None, []) if on_chunk else ({}, {}, [])
    if on_chunk:
        on_chunk(ids, out)
        return None, None, []
    return ids, out, []


def tables():
    return [TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    return compute_trainer(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    if set(CAPS) - set(caps):
        return []
    return [dict(name=n, family="form", key="trn", agg="filter", description=d, capabilities=CAPS)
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
