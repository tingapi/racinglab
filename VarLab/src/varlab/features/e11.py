"""E11 shrunk event rates (prototype and tests in tools/bayes_form, the human 2026-12-15): for every runner and each of
12 events, how often the dog has done it against what was expected of it, shrunk to the average by the evidence.

For each event and each race run, the outcome y (0 / 1) and an expected rate e for a dog in that spot:
  win, top3       e = 1 / runners, 3 / runners (field events; runners = took part, today = declared);
  the others      e = the base rate of the run's track x distance x trap over the 365 days before its day, shrunk to
                  the track x distance rate (K1 runs), itself shrunk to the all-tracks rate (trap events).
Per dog, the counts A = sum y and E = sum e over its race runs (2+ took part) on days before the race day, decayed
with a half-life of h days. The rate against expectation is Gamma-Poisson: ae = (a + A) / (a + E), s.d.
sqrt(a + A) / (a + E); the dog's chance today p = min(e_today x ae, 0.995). A dog 2 from 3 is pulled to the average
much more than one 20 from 30.

Events and what they need: win, top3 (core); led_early (first at the first timing point; sectionals, runs with a
measured early time as E10's VALID); break_slow, break_quick, tr_any, tr_early, tr_severe, line_rails, line_wide,
fin_strong, fin_weak (the comment flags of meas.feat; comments, runs with a parsed comment). Features per event:
br__{event}__ae, __sd, __p, __exp (E, the expected count behind the rate); for win, top3, led_early, break_slow also
__share (p / the declared field's sum of p) and __rank (1 = highest p in the field).

a and h per event (PARAMS) are fitted by fit() on FIT (2014 burn-in), by the Bernoulli log-likelihood of every run's
outcome given p from the runs before its day, and kept as constants; refit when the comment flags, the early ranks or
the field rules change. Shrinkage beats the raw decayed share for every event (2015-2016 log-likelihood per run).
"""
import math

import numpy as np
from numba import njit

from . import e1, e9, e10

TBL = "bayes_rates"
FIT = e9.FIT
K0, K1 = 50.0, 200.0
EARLY_VALID = e10.VALID
CMT_VALID = "n_tokens > 0"
# event -> (outcome SQL, expected (field events: count of places) or validity SQL (trap events), capability)
FIELD = {"win": ("place = 1", "1.0", None), "top3": ("place <= 3", "3.0", None)}
TRAP = {"led_early": ("early_rank = 1", EARLY_VALID, "sectionals"),
        **{k: (k, CMT_VALID, "comments") for k in ("break_slow", "break_quick", "tr_any", "tr_early", "tr_severe",
                                                    "line_rails", "line_wide", "fin_strong", "fin_weak")}}
EVENTS = list(FIELD) + list(TRAP)
FIELD_REL = ("win", "top3", "led_early", "break_slow")      # also share and rank of the field's p

# fitted on 2015-2016 (tools/bayes_form/build.py fit; outputs/reports/bayes_form/form.json): a, half-life h (days)
PARAMS = {"win": (27.8915, 2.76320e11), "top3": (11.9276, 153.954), "led_early": (1.06451, 243.540),
          "break_slow": (1.19454, 158.018), "break_quick": (0.753521, 192.861), "tr_any": (11.0932, 282.640),
          "tr_early": (9.03454, 256.004), "tr_severe": (7.02861, 306.957), "line_rails": (1.44411, 97.9851),
          "line_wide": (1.38437, 155.604), "fin_strong": (1.03850, 180.372), "fin_weak": (0.185867, 94.3278)}

_WHAT = {"win": "won", "top3": "finished in the first three", "led_early": "led at the first timing point",
         "break_slow": "broke slowly (comment)", "break_quick": "broke quickly (comment)",
         "tr_any": "met any trouble (comment)", "tr_early": "met early trouble (comment)",
         "tr_severe": "met severe trouble (comment)", "line_rails": "ran on the rails (comment)",
         "line_wide": "ran wide (comment)", "fin_strong": "finished strongly (comment)",
         "fin_weak": "finished weakly (comment)"}


def _cap(k):
    return (FIELD.get(k) or TRAP[k])[2]


def events_for(caps):
    return [k for k in EVENTS if _cap(k) is None or _cap(k) in caps]


def _features():
    out = {}
    for k in EVENTS:
        w = _WHAT[k]
        out[f"br__{k}__ae"] = f"times the dog {w} against expected, Gamma-Poisson shrunk ((a + A) / (a + E), decayed)"
        out[f"br__{k}__sd"] = f"s.d. of br__{k}__ae (sqrt(a + A) / (a + E)): how sure the rate is"
        out[f"br__{k}__p"] = f"chance the dog {w} today: today's expected rate x br__{k}__ae (at most 0.995)"
        out[f"br__{k}__exp"] = f"expected count E behind br__{k}__ae (decayed): the evidence"
        if k in FIELD_REL:
            out[f"br__{k}__share"] = f"br__{k}__p / the declared field's sum of it"
            out[f"br__{k}__rank"] = f"rank of br__{k}__p in the declared field (1 = highest)"
    return out


FEATURES = _features()


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


# ---------------------------------------------------------------- kernels (also used by E12)

@njit(cache=True)
def decay(key, day, y, e, valid, h):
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
        A, E = decay(key, day, y, e, valid, math.exp(v[1]))
        return -_bern_ll(y, e, A, E, math.exp(v[0]), m)

    # start from the best point of a coarse grid (the surface has a poor local optimum at short half-lives)
    grid = [(a, h) for a in (0.5, 2.0, 8.0, 30.0, 100.0) for h in (30.0, 120.0, 365.0, 1000.0, 3000.0)]
    v0 = min((np.log([a, h]) for a, h in grid), key=nll)
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 300, "xatol": 1e-3, "fatol": 1e-7})
    a, h = map(float, np.exp(res.x))
    A, E = decay(key, day, y, e, valid, h)
    return {"a": a, "h": h, "loglik": -float(res.fun), "loglik_base": _bern_ll(y, e, A * 0, E * 0, 1.0, m),
            "loglik_a_small": _bern_ll(y, e, A, E, 0.05, m), "rows": int(m.sum())}


def fit_mask(dates):
    dates = np.asarray(dates).astype("datetime64[D]")
    return (dates >= np.datetime64(FIT[0])) & (dates <= np.datetime64(FIT[1]))


def _np(d):
    return {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
            for k, v in d.items()}


def field_rel(race, p):
    """Rows grouped by race: p / the race's sum of p, and the rank of p in the race (1 = highest)."""
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    tot = np.repeat(np.add.reduceat(p, st), sz)
    order = np.lexsort((-p, race))
    rank = np.empty(len(p))
    rank[order] = np.arange(len(p)) - np.repeat(st, sz) + 1
    return p / np.maximum(tot, 1e-12), rank


# ---------------------------------------------------------------- data

def base_sql(runs, events, trap):
    """(venue_id, distance_m, start_pos, race_date) -> base rate b_<event> of each trap event before race_date, and
    bv_<event> of the track x distance."""
    rr = f"(SELECT * FROM {runs} WHERE race_kind = 'race' AND n_took_part >= 2)"
    sums = ", ".join(f"sum(CASE WHEN {TRAP[k][1]} THEN coalesce(({TRAP[k][0]})::INT, 0) END)::DOUBLE AS s_{k}, "
                     f"count(*) FILTER (WHERE {TRAP[k][1]})::DOUBLE AS n_{k}" for k in trap)
    keys = (f"SELECT DISTINCT venue_id, distance_m, start_pos, race_date FROM {rr} t UNION "
            f"SELECT DISTINCT venue_id, distance_m, start_pos, race_date FROM {events} WHERE race_kind = 'race'")

    def lvl(name, by):
        w = (f"(PARTITION BY {', '.join(by)} ORDER BY race_date " if by else "(ORDER BY race_date ") + \
            "RANGE BETWEEN INTERVAL 365 DAYS PRECEDING AND INTERVAL 1 DAY PRECEDING)"
        cols = ", ".join(f"coalesce(sum(coalesce(s_{k}, 0)) OVER {w}, 0) AS {name}s_{k}, "
                         f"coalesce(sum(coalesce(n_{k}, 0)) OVER {w}, 0) AS {name}n_{k}" for k in trap)
        kk = ", ".join(by + ["race_date"])
        return (f"{name} AS (SELECT {kk}, {cols} FROM (SELECT DISTINCT {kk} FROM keys) q "
                f"LEFT JOIN (SELECT {kk}, {sums} FROM {rr} GROUP BY ALL) s USING ({kk}))")

    rate = ", ".join(
        f"((t.ts_{k} + {K0} * ((v.vs_{k} + {K1} * ((g.gs_{k} + 0.1) / (g.gn_{k} + 1))) / (v.vn_{k} + {K1}))) / "
        f"(t.tn_{k} + {K0})) AS b_{k}, "
        f"((v.vs_{k} + {K1} * ((g.gs_{k} + 0.1) / (g.gn_{k} + 1))) / (v.vn_{k} + {K1})) AS bv_{k}" for k in trap)
    return f"""
        WITH keys AS ({keys}),
        {lvl('t', ['venue_id', 'distance_m', 'start_pos'])},
        {lvl('v', ['venue_id', 'distance_m'])},
        {lvl('g', [])}
        SELECT t.venue_id, t.distance_m, t.start_pos, t.race_date, {rate}
        FROM t JOIN v USING (venue_id, distance_m, race_date) JOIN g USING (race_date)"""


def load(con, runs="meas.feat", events="canon.event", race_ids=None, evs_list=None):
    """Rows sorted by (dog, day): race runs (2+ took part: outcome, expected, valid per event) and the race entries of
    `events` (race_ids or all) as targets (expected for today's spot, field = every declared entry)."""
    evl = list(EVENTS if evs_list is None else evs_list)
    field = [k for k in evl if k in FIELD]
    trap = [k for k in evl if k in TRAP]
    ev = f"(SELECT *, count(*) OVER (PARTITION BY race_id) AS n_decl FROM {events} WHERE race_kind = 'race')"
    evs = f"(SELECT * FROM {ev} WHERE TRUE{_ids_sql(race_ids)})"
    rr = f"(SELECT * FROM {runs} WHERE race_kind = 'race' AND n_took_part >= 2)"
    if race_ids is not None:
        rr = f"(SELECT * FROM {rr} WHERE runner_id IN (SELECT runner_id FROM {evs}))"
    ys = ", ".join([f"coalesce(({FIELD[k][0]})::INT, 0)::DOUBLE AS y_{k}" for k in field] +
                   [f"coalesce(({TRAP[k][0]})::INT, 0)::DOUBLE AS y_{k}, coalesce({TRAP[k][1]}, FALSE) AS v_{k}"
                    for k in trap])
    nul = ", ".join(["0.0"] * len(field) + ["0.0, FALSE"] * len(trap))
    es = ", ".join([f"least({FIELD[k][1]} / t.n, 1.0) AS e_{k}" for k in field] +
                   [f"coalesce(b.b_{k}, bv.bv_{k}) AS e_{k}" for k in trap])
    if trap:
        bv_cols = ", ".join(f"bv_{k}" for k in trap)
        with_base = (f"base AS ({base_sql(runs, events, trap)}), "
                     f"bvd AS (SELECT venue_id, distance_m, race_date, {bv_cols} FROM base QUALIFY row_number() "
                     f"OVER (PARTITION BY venue_id, distance_m, race_date ORDER BY start_pos) = 1),")
        joins = ("LEFT JOIN base b USING (venue_id, distance_m, start_pos, race_date) "
                 "LEFT JOIN bvd bv USING (venue_id, distance_m, race_date)")
    else:
        with_base, joins = "", ""
    d = con.execute(f"""
        WITH {with_base}
        t AS (SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     n_took_part::DOUBLE AS n, FALSE AS target, {ys} FROM {rr}
              UNION ALL
              SELECT source, race_id, runner_id, race_date, event_seq, venue_id, distance_m, start_pos,
                     n_decl::DOUBLE, TRUE, {nul} FROM {evs})
        SELECT t.*, (t.race_date - {e1.DAY0})::BIGINT AS day, {es}
        FROM t {joins}
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    d = _np(d)
    d["dog"], d["day"] = np.asarray(d["runner_id"], np.int64), np.asarray(d["day"], np.int64)
    d["target"] = np.asarray(d["target"], bool)
    d["events"] = evl
    for k in field:
        d[f"v_{k}"] = ~d["target"]
    for k in evl:
        d[f"y_{k}"], d[f"e_{k}"] = np.asarray(d[f"y_{k}"], np.float64), np.asarray(d[f"e_{k}"], np.float64)
        d[f"v_{k}"] = np.asarray(d[f"v_{k}"], bool) & ~d["target"] & np.isfinite(d[f"e_{k}"])
    return d


# ---------------------------------------------------------------- fit and features

def fit(con, runs="meas.feat", events="canon.event", log=print):
    """(a, h) per event on FIT, as PARAMS."""
    d = load(con, runs, events)
    fitm = fit_mask(d["race_date"])
    out = {}
    for k in d["events"]:
        o = out[k] = fit_rate(d["dog"], d["day"], d[f"y_{k}"], d[f"e_{k}"], d[f"v_{k}"], fitm)
        log(f"  rate {k:11s} a {o['a']:8.3f} h {o['h']:7.1f} d; loglik {o['loglik']:.5f} (no dog info "
            f"{o['loglik_base']:.5f}, raw share {o['loglik_a_small']:.5f}); {o['rows']:,} runs")
    return out


def _targets(d):
    i = np.flatnonzero(d["target"])
    return i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]


def features(d, params=None, race_ids=None):
    params = params or PARAMS
    i = _targets(d)
    if race_ids is not None:
        i = i[np.isin(d["race_id"][i], race_ids)]
    out = {}
    for k in d["events"]:
        a, h = params[k] if isinstance(params[k], tuple) else (params[k]["a"], params[k]["h"])
        A, E = decay(d["dog"], d["day"], d[f"y_{k}"], d[f"e_{k}"], d[f"v_{k}"], h)
        A, E, e = A[i], E[i], d[f"e_{k}"][i]
        ae = (a + A) / (a + E)
        p = np.minimum(np.nan_to_num(e, nan=0.0) * ae, 0.995)
        out.update({f"br__{k}__ae": ae, f"br__{k}__sd": np.sqrt(a + A) / (a + E), f"br__{k}__p": p,
                    f"br__{k}__exp": E})
        if k in FIELD_REL:
            out[f"br__{k}__share"], out[f"br__{k}__rank"] = field_rel(d["race_id"][i], p)
    ids = {"source": d["source"][i], "race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    return ids, out


def _skipped(caps):
    return [(f"br__{k}__*", {_cap(k)}) for k in EVENTS if _cap(k) is not None and _cap(k) not in caps]


# ---------------------------------------------------------------- entry points

def compute_rates(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, params=None):
    skipped = _skipped(caps)
    d = load(con, runs, events, race_ids, events_for(caps))
    ids, out = features(d, params, race_ids)
    if len(ids["race_id"]) == 0:
        return (None, None, skipped) if on_chunk else ({}, {}, skipped)
    if on_chunk:
        on_chunk(ids, out)
        return None, None, skipped
    return ids, out, skipped


def tables():
    return [TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    return compute_rates(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    ev = set(events_for(caps))
    return [dict(name=n, family="form", key="rnr", agg="filter", description=d,
                 capabilities=(() if _cap(n.split("__")[1]) is None else (_cap(n.split("__")[1]),)))
            for n, d in FEATURES.items() if n.split("__")[1] in ev]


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
