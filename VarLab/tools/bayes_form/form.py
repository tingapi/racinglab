"""Prototype: shrunk event rates (BR) and trainer form (BTF), both as-at (earlier days only). Not in src.

Event rates (Bayesian ideas 2, the human 2026-12-15). For each event and each race run, the outcome y (0 / 1) and an
expected rate e for a dog in that spot:
  win, top3       e = 1 / runners, 3 / runners (field events);
  the others      e = the base rate of the run's track x distance x trap over the 365 days before its day, shrunk to
                  the track x distance rate (K1 runs), itself shrunk to the all-tracks rate (trap events).
Per dog, the counts A = sum y and E = sum e, decayed with a half-life of H days, before the race day. The rate against
expectation is Gamma-Poisson: ae = (a + A) / (a + E), s.d. sqrt(a + A) / (a + E); the dog's chance today
p = min(e_today x ae, 0.995). a and H are fitted per event on 2015-2016 by the Bernoulli log-likelihood of every run's
outcome given p from the runs before its day. A dog 2 from 3 is pulled to the average much more than one 20 from 30.

Trainer form (idea 3). Each clean race run's surprise against the dog's own E9 rating before the run,
z = (figure - mu) / sd_pred (figure and state as E9 builds them). Per trainer (the run's trainer in canon.event) a
local-level filter on z: drift q per day, noise s2, prior N(0, P0), t runs (nut); fitted on 2015-2016 by the predictive
log-likelihood. Also wins against E9's p_win (widened, as built): ae_win = (a + wins) / (a + sum p_win), decayed
(half-life H), a and H fitted like the event rates.
"""
import math

import numpy as np
import pandas as pd
from numba import njit

from varlab.features import e1, e9, e10

FIT = e9.FIT
K0, K1 = 50.0, 200.0
EARLY_VALID = e10.VALID
FIELD = {"win": ("place = 1", "1.0"), "top3": ("place <= 3", "3.0")}
TRAP = {"led_early": ("early_rank = 1", EARLY_VALID), "break_slow": ("break_slow", None),
        "break_quick": ("break_quick", None), "tr_any": ("tr_any", None), "tr_early": ("tr_early", None),
        "tr_severe": ("tr_severe", None), "line_rails": ("line_rails", None), "line_wide": ("line_wide", None),
        "fin_strong": ("fin_strong", None), "fin_weak": ("fin_weak", None)}
EVENTS = list(FIELD) + list(TRAP)
FIELD_REL = ("win", "top3", "led_early", "break_slow")      # also rank and share of the field's p
CMT_VALID = "n_tokens > 0"


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


# ---------------------------------------------------------------- shared kernels

@njit(cache=True)
def _decay(key, day, y, e, valid, h):
    """Rows sorted by (key, day): decayed sum of y and e of the key's valid rows on earlier days, per row."""
    n = len(y)
    A, E = np.zeros(n), np.zeros(n)
    i = 0
    while i < n:
        g = key[i]
        s, x, last = 0.0, 0.0, day[i]
        while i < n and key[i] == g:
            j = i
            while j < n and key[j] == g and day[j] == day[i]:
                j += 1
            f = 2.0 ** (-(day[i] - last) / h)
            s *= f
            x *= f
            last = day[i]
            for k in range(i, j):
                A[k], E[k] = s, x
            for k in range(i, j):
                if valid[k]:
                    s += y[k]
                    x += e[k]
            i = j
    return A, E


@njit(cache=True)
def _bern_ll(y, e, A, E, a, m):
    ll, n = 0.0, 0
    for k in range(len(y)):
        if m[k]:
            p = min(max(e[k] * (a + A[k]) / (a + E[k]), 1e-6), 0.995)
            ll += y[k] * math.log(p) + (1 - y[k]) * math.log(1 - p)
            n += 1
    return ll / max(n, 1)


def fit_rate(key, day, y, e, valid, fitm):
    """(a, h) maximising the Bernoulli log-likelihood of the valid FIT rows' outcomes."""
    from scipy.optimize import minimize
    m = valid & fitm

    def nll(v):
        A, E = _decay(key, day, y, e, valid, math.exp(v[1]))
        return -_bern_ll(y, e, A, E, math.exp(v[0]), m)

    # start from the best point of a coarse grid (the surface has a poor local optimum at short half-lives)
    grid = [(a, h) for a in (0.5, 2.0, 8.0, 30.0, 100.0) for h in (30.0, 120.0, 365.0, 1000.0, 3000.0)]
    v0 = min((np.log([a, h]) for a, h in grid), key=nll)
    res = minimize(nll, v0, method="Nelder-Mead",
                   options={"maxiter": 300, "xatol": 1e-3, "fatol": 1e-7})
    a, h = map(float, np.exp(res.x))
    # the same rows scored with no dog information (p = e) and with the raw share (a -> 0) for reference
    A, E = _decay(key, day, y, e, valid, h)
    return {"a": a, "h": h, "loglik": -float(res.fun), "loglik_base": _bern_ll(y, e, A * 0, E * 0, 1.0, m),
            "loglik_a_small": _bern_ll(y, e, A, E, 0.05, m), "rows": int(m.sum())}


def _fitm(dates):
    dates = dates.astype("datetime64[D]")
    return (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))


def _np(d):
    return {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
            for k, v in d.items()}


# ---------------------------------------------------------------- event rates

def base_sql(runs, events):
    """(venue_id, distance_m, start_pos, race_date) -> base rate b_<event> of each trap event before race_date."""
    rr = f"(SELECT * FROM {runs} WHERE race_kind = 'race' AND n_took_part >= 2)"
    sums = ", ".join(f"sum(CASE WHEN {v or CMT_VALID} THEN coalesce(({c})::INT, 0) END)::DOUBLE AS s_{k}, "
                     f"count(*) FILTER (WHERE {v or CMT_VALID})::DOUBLE AS n_{k}" for k, (c, v) in TRAP.items())
    keys = (f"SELECT DISTINCT venue_id, distance_m, start_pos, race_date FROM {rr} t UNION "
            f"SELECT DISTINCT venue_id, distance_m, start_pos, race_date FROM {events} WHERE race_kind = 'race'")

    def lvl(name, by):
        part = ", ".join(by)
        w = (f"(PARTITION BY {part} ORDER BY race_date " if by else "(ORDER BY race_date ") + \
            "RANGE BETWEEN INTERVAL 365 DAYS PRECEDING AND INTERVAL 1 DAY PRECEDING)"
        cols = ", ".join(f"coalesce(sum(coalesce(s_{k}, 0)) OVER {w}, 0) AS {name}s_{k}, "
                         f"coalesce(sum(coalesce(n_{k}, 0)) OVER {w}, 0) AS {name}n_{k}" for k in TRAP)
        kk = ", ".join(by + ["race_date"])
        return (f"{name} AS (SELECT {kk}, {cols} FROM (SELECT DISTINCT {kk} FROM keys) q "
                f"LEFT JOIN (SELECT {kk}, {sums} FROM {rr} GROUP BY ALL) s USING ({kk}))")

    rate = ", ".join(
        f"((t.ts_{k} + {K0} * ((v.vs_{k} + {K1} * ((g.gs_{k} + 0.1) / (g.gn_{k} + 1))) / (v.vn_{k} + {K1}))) / "
        f"(t.tn_{k} + {K0})) AS b_{k}, "
        f"((v.vs_{k} + {K1} * ((g.gs_{k} + 0.1) / (g.gn_{k} + 1))) / (v.vn_{k} + {K1})) AS bv_{k}" for k in TRAP)
    return f"""
        WITH keys AS ({keys}),
        {lvl('t', ['venue_id', 'distance_m', 'start_pos'])},
        {lvl('v', ['venue_id', 'distance_m'])},
        {lvl('g', [])}
        SELECT t.venue_id, t.distance_m, t.start_pos, t.race_date, {rate}
        FROM t JOIN v USING (venue_id, distance_m, race_date) JOIN g USING (race_date)"""


def load_rates(con, runs="meas.feat", events="canon.event", race_ids=None):
    """Rows sorted by (dog, day): race runs (outcome, expected, valid per event) and the race entries of `events`
    (race_ids or all) as targets (expected for today's spot)."""
    ev = f"(SELECT *, count(*) OVER (PARTITION BY race_id) AS n_decl FROM {events} WHERE race_kind = 'race')"
    evs = f"(SELECT * FROM {ev} WHERE TRUE{_ids_sql(race_ids)})"
    rr = f"(SELECT * FROM {runs} WHERE race_kind = 'race' AND n_took_part >= 2)"
    if race_ids is not None:
        rr = f"(SELECT * FROM {rr} WHERE runner_id IN (SELECT runner_id FROM {evs}))"
    ys = ", ".join([f"coalesce(({c})::INT, 0)::DOUBLE AS y_{k}" for k, (c, _) in FIELD.items()] +
                   [f"coalesce(({c})::INT, 0)::DOUBLE AS y_{k}, coalesce({v or CMT_VALID}, FALSE) AS v_{k}"
                    for k, (c, v) in TRAP.items()])
    nul = ", ".join(["0.0"] * len(FIELD) + ["0.0, FALSE"] * len(TRAP))
    es = ", ".join([f"least({x} / t.n, 1.0) AS e_{k}" for k, (_, x) in FIELD.items()] +
                   [f"coalesce(b.b_{k}, bv.bv_{k}) AS e_{k}" for k in TRAP])
    bv_cols = ", ".join(f"bv_{k}" for k in TRAP)
    d = con.execute(f"""
        WITH base AS ({base_sql(runs, events)}),
        bvd AS (SELECT venue_id, distance_m, race_date, {bv_cols} FROM base
                QUALIFY row_number() OVER (PARTITION BY venue_id, distance_m, race_date ORDER BY start_pos) = 1),
        t AS (SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     n_took_part::DOUBLE AS n, FALSE AS target, {ys} FROM {rr}
              UNION ALL
              SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     n_decl::DOUBLE, TRUE, {nul} FROM {evs})
        SELECT t.*, (t.race_date - {e1.DAY0})::BIGINT AS day, {es}
        FROM t LEFT JOIN base b USING (venue_id, distance_m, start_pos, race_date)
        LEFT JOIN bvd bv USING (venue_id, distance_m, race_date)
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    d = _np(d)
    d["dog"], d["day"] = np.asarray(d["runner_id"], np.int64), np.asarray(d["day"], np.int64)
    d["target"] = np.asarray(d["target"], bool)
    for k in FIELD:
        d[f"v_{k}"] = ~d["target"]
    for k in EVENTS:
        d[f"y_{k}"], d[f"e_{k}"] = np.asarray(d[f"y_{k}"], np.float64), np.asarray(d[f"e_{k}"], np.float64)
        d[f"v_{k}"] = np.asarray(d[f"v_{k}"], bool) & ~d["target"] & np.isfinite(d[f"e_{k}"])
    return d


def fit_rates(d, log=print):
    fitm = _fitm(d["race_date"])
    out = {}
    for k in EVENTS:
        out[k] = fit_rate(d["dog"], d["day"], d[f"y_{k}"], d[f"e_{k}"], d[f"v_{k}"], fitm)
        o = out[k]
        log(f"  rate {k:11s} a {o['a']:8.3f} h {o['h']:7.1f} d; loglik {o['loglik']:.5f} (no dog info "
            f"{o['loglik_base']:.5f}, raw share {o['loglik_a_small']:.5f}); {o['rows']:,} runs")
    return out


def _targets(d):
    i = np.flatnonzero(d["target"])
    return i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]


def _field_rel(race, p):
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    tot = np.repeat(np.add.reduceat(p, st), sz)
    order = np.lexsort((-p, race))
    rank = np.empty(len(p))
    pos = np.arange(len(p)) - np.repeat(st, sz)
    rank[order] = pos + 1
    return p / np.maximum(tot, 1e-12), rank


def rate_features(d, params, race_ids=None):
    i = _targets(d)
    if race_ids is not None:
        i = i[np.isin(d["race_id"][i], race_ids)]
    out = {}
    for k in EVENTS:
        a, h = params[k]["a"], params[k]["h"]
        A, E = _decay(d["dog"], d["day"], d[f"y_{k}"], d[f"e_{k}"], d[f"v_{k}"], h)
        A, E, e = A[i], E[i], d[f"e_{k}"][i]
        ae = (a + A) / (a + E)
        p = np.minimum(np.nan_to_num(e, nan=0.0) * ae, 0.995)
        out.update({f"br__{k}__ae": ae, f"br__{k}__sd": np.sqrt(a + A) / (a + E), f"br__{k}__p": p,
                    f"br__{k}__exp": E})
        if k in FIELD_REL:
            out[f"br__{k}__share"], out[f"br__{k}__rank"] = _field_rel(d["race_id"][i], p)
    ids = {"race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    return ids, out


# ---------------------------------------------------------------- trainer form

_TST = {"P0": 0.05, "q": 1e-4, "s2": 1.0, "nut": 8.0}


def load_trainer(con, runs="meas.feat", events="canon.event", race_ids=None):
    """E9 state on every row (as e9 builds it), the race runs' surprise z, past race entries' wins against p_win,
    and the requested race entries as targets; rows per trainer, sorted by (trainer, day)."""
    d9 = e9.load(con, runs, events)
    r9 = e9.run(d9, e9.PARAMS)
    trial = d9["trial"]
    tg = np.asarray(d9["target"], bool)
    # surprises of race runs with a figure
    j = np.flatnonzero(~tg & ~trial & np.isfinite(d9["x"]))
    Z = pd.DataFrame({"race_id": d9["race_id"][j], "runner_id": d9["runner_id"][j],
                      "z": (d9["x"][j] - r9["mu"][j]) / r9["sd_pred"][j], "kind": 0})
    # every race entry: E9 p_win (widened, as built)
    t = np.flatnonzero(tg)
    t = t[np.lexsort((d9["runner_id"][t], d9["race_id"][t]))]
    pw = e9.probabilities(d9["race_id"][t], r9["mu"][t], e9.sd_out(r9["sd_pred"][t]))["bys__p_win"]
    W = pd.DataFrame({"race_id": d9["race_id"][t], "runner_id": d9["runner_id"][t], "pw": pw})
    res = con.execute(f"""SELECT race_id, runner_id, coalesce(place = 1, FALSE)::DOUBLE AS won FROM {runs}
                          WHERE race_kind = 'race' AND n_took_part >= 2""").df()
    W = W.merge(res, on=["race_id", "runner_id"], how="left")
    W["kind"] = np.where(W["won"].notna(), 1, 3)
    ev = con.execute(f"""SELECT race_id, runner_id, trainer_id, race_date, event_seq FROM {events}
                         WHERE race_kind = 'race' AND trainer_id IS NOT NULL""").df()
    # kind 0: a run's surprise; 1: a past entry's result; 2: every race entry (or race_ids') as a target row. Each
    # row gets the state before its day, so a target race's own results never reach its target rows.
    tgt = W if race_ids is None else W[W["race_id"].isin(race_ids)]
    rows = pd.concat([Z, W[W["kind"] == 1], tgt.assign(kind=2)], ignore_index=True)
    rows = rows.merge(ev, on=["race_id", "runner_id"], how="inner")
    rows["day"] = (pd.to_datetime(rows["race_date"]) - pd.Timestamp("1970-01-01")).dt.days
    rows = rows.sort_values(["trainer_id", "day", "event_seq", "race_id", "kind"], kind="stable").reset_index(drop=True)
    d = {c: rows[c].to_numpy() for c in rows.columns}
    d["key"], d["day"] = d["trainer_id"].astype(np.int64), d["day"].astype(np.int64)
    d["zv"] = np.where(d["kind"] == 0, d["z"].astype(np.float64), np.nan)
    d["wv"] = d["kind"] == 1
    d["won"] = np.nan_to_num(d["won"].astype(np.float64))
    d["pw"] = np.nan_to_num(d["pw"].astype(np.float64))
    d["race_date"] = d["race_date"].astype("datetime64[D]")
    return d


def trainer_run(d, p, fit=None):
    f = np.zeros(len(d["zv"]), np.bool_) if fit is None else fit
    m, P, _, n, ll, nf = e10._filter(d["key"], d["day"], d["zv"], np.ones(len(d["zv"])), f, 0.0, p["P0"], p["q"],
                                     p["s2"], 1e9, p["nut"])
    return {"form": m, "form_sd": np.sqrt(P), "runs": n, "ll": ll, "n_fit": nf}


def fit_trainer(d, log=print):
    from scipy.optimize import minimize
    fitm = _fitm(d["race_date"]) & np.isfinite(d["zv"])
    names = list(_TST)

    def nll(v):
        r = trainer_run(d, dict(zip(names, np.exp(v))), fitm)
        return -r["ll"] / max(r["n_fit"], 1)

    res = minimize(nll, np.log([_TST[k] for k in names]), method="Nelder-Mead",
                   options={"maxiter": 1500, "xatol": 1e-4, "fatol": 1e-8})
    p = dict(zip(names, map(float, np.exp(res.x))))
    base = trainer_run(d, {**p, "P0": 1e-12, "q": 0.0}, fitm)        # no trainer term
    info = {"loglik": -float(res.fun), "loglik_no_trainer": base["ll"] / max(base["n_fit"], 1),
            "iterations": int(res.nit), "converged": bool(res.success), "runs": int(fitm.sum())}
    w = fit_rate(d["key"], d["day"], d["won"], d["pw"], d["wv"], _fitm(d["race_date"]))
    log(f"  trainer form: {', '.join(f'{k} {v:.4g}' for k, v in p.items())}; loglik {info['loglik']:.5f} "
        f"(no trainer term {info['loglik_no_trainer']:.5f}); wins a {w['a']:.2f} h {w['h']:.0f} d, loglik "
        f"{w['loglik']:.5f} (p_win alone {w['loglik_base']:.5f})")
    return {**p, "win": w}, info


def trainer_features(d, p, race_ids=None):
    r = trainer_run(d, p)
    A, E = _decay(d["key"], d["day"], d["won"], d["pw"], d["wv"], p["win"]["h"])
    i = np.flatnonzero(d["kind"] == 2)
    if race_ids is not None:
        i = i[np.isin(d["race_id"][i], race_ids)]
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    a = p["win"]["a"]
    form = r["form"][i]
    race = d["race_id"][i]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    out = {"btf__form": form, "btf__form_sd": r["form_sd"][i], "btf__runs": r["runs"][i],
           "btf__form_rel": form - np.repeat(np.add.reduceat(form, st) / sz, sz),
           "btf__ae_win": (a + A[i]) / (a + E[i]), "btf__ae_win_sd": np.sqrt(a + A[i]) / (a + E[i]),
           "btf__exp_win": E[i]}
    return {"race_id": race, "runner_id": d["runner_id"][i]}, out
