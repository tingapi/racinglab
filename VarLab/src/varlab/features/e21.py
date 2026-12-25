"""E21 weight (ModelLab's third porting request, ModelLab/docs/requests/VARLAB_weight_ports.md, approved 2026-12-25):
four tables, each designed on its own merits from the legacy weight columns' evidence. Published on request, whatever
VarLab's own check shows (the human, 2026-12-25: docs/DECISIONS.md).

Weights are canon.event's screened weights (Q1 18-45 kg, Q1b jumps: blank). Today's weight is a result
(docs/DECISIONS.md 2026-12-16) and is never read: the dog's weight here is always from its earlier days.

  wt_field   the dog's weight against today's field (the runners that take part, canon.event after Q0). Two weights
             per runner: its last weighing (races and trials, earlier days) and its 30-day decayed mean weight (no
             shrinkage). For each: minus the mean of the other runners with one; / the field's median - 1; minus the
             other runners' mean weighted by 1 / |trap difference| (trap neighbours count most); rank 0.5 heaviest ..
             -0.5 lightest. NULL when fewer than 2 runners have one. Also the two weights (kg) and the field median.
  wt_change  the dog's run-to-run weight changes (kg, from its previous weighing, races and trials): decayed mean
             (shrunk to the warm-up prior) and decayed sum, half-lives 7, 30 and 120 days.
  wt_rel     relative weight in past races: per race, weight / the race's median weight - 1 (races with 2+ weighed
             runners that took part), and the race's median weight (how heavy the fields were). Decayed means
             (120, 365 days, all) for the runner and runner x distance; the minimum and maximum relative weight over
             all past races.
  wt_brd     the same per-race measures summarised over a sire's, a sire x distance's and a dam's offspring: decayed
             means (120, 365 days, all), minimum and maximum relative weight over all their past races.

As-at: every per-race measure uses only its own race; history counts from the next day (the kernels' stream order).
"""
import numpy as np
from numba import njit

from ..engine import kernels as K
from . import e1, e6

DAY0 = e1.DAY0
RNR, DST, TRP = "runner_id", "distance_m", "start_pos"
RACE = "race_kind = 'race'"
CAPS = ("weights",)
FIELD_TBL, CHANGE_TBL, REL_TBL, BRD_TBL = "wt_field", "wt_change", "wt_rel", "wt_brd"
FIELD_HL = 30.0                        # half-life (days) of the dog's recent mean weight


def runs_sql(runs, events):
    """The run rows with the E21 weight measures: wt (kg), wt_delta (from the dog's previous weighing), wt_rel and
    fld_wt (races with 2+ weighed runners: weight / the race median - 1, the race median). Each from its own race and
    the dog's own earlier weighings only."""
    return f"""(SELECT m.*, w.wt, w.wt_delta, w.wt_rel, w.fld_wt FROM {runs} m LEFT JOIN (
        SELECT race_id, runner_id, weight_kg AS wt,
               weight_kg - lag(weight_kg) OVER (PARTITION BY runner_id ORDER BY race_date, event_seq) AS wt_delta,
               CASE WHEN race_kind = 'race' AND n_w >= 2 THEN weight_kg / med - 1 END AS wt_rel,
               CASE WHEN race_kind = 'race' AND n_w >= 2 THEN med END AS fld_wt
        FROM (SELECT race_id, runner_id, race_date, event_seq, race_kind, weight_kg,
                     median(weight_kg) OVER (PARTITION BY race_id) AS med, count(*) OVER (PARTITION BY race_id) AS n_w
              FROM {events} WHERE weight_kg IS NOT NULL)) w USING (race_id, runner_id))"""


K_RW = e1.Key("rnr_wt", (RNR,))
K_RWD = e1.Key("rnr_wt_dst", (RNR, DST), "rnr_wt")
K_SIR, K_SIRD, K_DAM = (e1.Key("sir_wt", ("sire_id",)), e1.Key("sir_wt_dst", ("sire_id", DST), "sir_wt"),
                        e1.Key("dam_wt", ("dam_id",)))
CHANGE_DECAYS = ("hl7d", "hl30d", "hl120d")
REL_DECAYS = ("hl120d", "hl365d", "all")
CHANGE = e1.Group(CHANGE_TBL, "weight", RNR, "TRUE", keys=(K_RW,), measures=("run", "wt_delta"),
                  decays=CHANGE_DECAYS, counts=False, sums=tuple(("rnr_wt", "wt_delta", d) for d in CHANGE_DECAYS))
REL = e1.Group(REL_TBL, "weight", RNR, RACE, keys=(K_RW, K_RWD), measures=("run", "wt_rel", "fld_wt"),
               decays=REL_DECAYS, counts=False, chunks=8)
BRD_SIR = e1.Group(BRD_TBL, "weight", "sire_id", RACE, keys=(K_SIR, K_SIRD), measures=("run", "wt_rel", "fld_wt"),
                   decays=REL_DECAYS, counts=False, since_2014=True)
BRD_DAM = e1.Group(BRD_TBL, "weight", "dam_id", RACE, keys=(K_DAM,), measures=("run", "wt_rel", "fld_wt"),
                   decays=REL_DECAYS, counts=False, since_2014=True)
GROUPS = {CHANGE_TBL: (CHANGE,), REL_TBL: (REL,), BRD_TBL: (BRD_SIR, BRD_DAM)}
MINMAX_KEYS = {REL_TBL: (K_RW, K_RWD), BRD_TBL: (K_SIR, K_SIRD, K_DAM)}

FIELD_FEATURES = {"wtf__fld_med_kg": "median of the field's last weights (kg; 2+ runners with one)"}
for _w, _what in (("last", "last weight (earlier races and trials)"),
                  ("m30", f"mean weight over earlier days, decayed (half-life {FIELD_HL:g} days, not shrunk)")):
    FIELD_FEATURES.update({
        f"wtf__{_w}_kg": f"the dog's {_what}, kg",
        f"wtf__{_w}__vs_field": f"{_what} minus the mean of the other runners' (kg)",
        f"wtf__{_w}__ratio_med": f"{_what} / the field's median of it - 1",
        f"wtf__{_w}__vs_nbr": f"{_what} minus the other runners' mean weighted by 1 / |trap difference| (kg)",
        f"wtf__{_w}__rank": f"rank of the {_what} in the field: 0.5 heaviest ... -0.5 lightest (ties averaged)"})


def minmax_names(tbl):
    return {f"{k.name}__wt_rel__{a}__all": f"{'lowest' if a == 'min' else 'highest'} relative weight (weight / race "
            f"median - 1) over all past races matching key {k.name}" for k in MINMAX_KEYS[tbl] for a in ("min", "max")}


# ---------------------------------------------------------------- kernels

@njit(cache=True)
def _minmax_last(ev_key, ev_kind, ev_idx, hv, o_min, o_max, o_last):
    """Running min, max and last value of hv per key, read by targets before their own day's history."""
    cur, started = -1, False
    mn, mx, last = np.inf, -np.inf, np.nan
    for e in range(ev_key.shape[0]):
        if (not started) or ev_key[e] != cur:
            cur, started = ev_key[e], True
            mn, mx, last = np.inf, -np.inf, np.nan
        i = ev_idx[e]
        if ev_kind[e] == 0:
            o_min[i] = mn if mn < np.inf else np.nan
            o_max[i] = mx if mx > -np.inf else np.nan
            o_last[i] = last
        else:
            v = hv[i]
            if v == v:
                mn, mx, last = min(mn, v), max(mx, v), v


@njit(cache=True)
def _field(starts, sizes, x, trap, o_vs, o_ratio, o_nbr, o_rank, o_med):
    """Per race (rows starts[g] .. + sizes[g]): x against the other runners with a value."""
    for g in range(starts.shape[0]):
        s, m = starts[g], sizes[g]
        n, tot = 0, 0.0
        for i in range(s, s + m):
            if x[i] == x[i]:
                n += 1
                tot += x[i]
        med = np.nan
        if n >= 2:
            v = np.empty(n)
            k = 0
            for i in range(s, s + m):
                if x[i] == x[i]:
                    v[k] = x[i]
                    k += 1
            med = np.median(v)
        for i in range(s, s + m):
            o_med[i] = med
            xi = x[i]
            o_vs[i], o_ratio[i], o_nbr[i], o_rank[i] = np.nan, np.nan, np.nan, np.nan
            if xi != xi or n < 2:
                continue
            o_vs[i] = xi - (tot - xi) / (n - 1)
            o_ratio[i] = xi / med - 1.0
            heavier, ties, sw, sx = 0.0, 0.0, 0.0, 0.0
            for j in range(s, s + m):
                if j == i or x[j] != x[j]:
                    continue
                if x[j] > xi:
                    heavier += 1.0
                elif x[j] == xi:
                    ties += 1.0
                if trap[i] > 0 and trap[j] > 0 and trap[j] != trap[i]:
                    w = 1.0 / abs(trap[i] - trap[j])
                    sw += w
                    sx += w * x[j]
            r = 1.0 + heavier + ties / 2.0                 # 1 = heaviest, ties averaged
            o_rank[i] = 0.5 - (r - 1.0) / (n - 1)
            if sw > 0.0:
                o_nbr[i] = xi - sx / sw


# ---------------------------------------------------------------- computes

def _targets(con, events, race_ids, extra=""):
    return e1._fetch(con, f"""SELECT source, race_id, runner_id, (race_date - {DAY0})::INTEGER AS day{extra}
                              FROM {e1._targets_sql(events)} WHERE race_kind = 'race'{e1._ids_sql(race_ids)}
                              ORDER BY race_id, runner_id""")


def compute_field(con, events, race_ids=None):
    t = _targets(con, events, race_ids, f", coalesce({TRP}, -1)::BIGINT AS trap")
    nt = len(t["race_id"])
    if nt == 0:
        return t, {}
    tmax = int(np.max(t["day"]))
    h = e1._fetch(con, f"""SELECT runner_id, (race_date - {DAY0})::INTEGER AS day, event_seq, weight_kg FROM {events}
                           WHERE weight_kg IS NOT NULL AND (race_date - {DAY0}) < {tmax}
                             AND runner_id IN (SELECT runner_id FROM {events} WHERE race_kind = 'race'{e1._ids_sql(race_ids)})
                           ORDER BY runner_id, day, event_seq""")
    ev = K.stream(np.asarray(h["runner_id"], np.int64), np.asarray(h["day"], np.int64),
                  np.asarray(h["event_seq"], np.int64), np.asarray(t["runner_id"], np.int64),
                  np.asarray(t["day"], np.int64))
    hv = np.asarray(h["weight_kg"], np.float64)
    last, mn, mx = (np.full(nt, np.nan) for _ in range(3))
    _minmax_last(ev[0], ev[2], ev[3], hv, mn, mx, last)
    om, ow, osd = (np.empty((nt, 1, 1), np.float32) for _ in range(3))
    K.decayed(*ev, hv[:, None], np.array([FIELD_HL]), np.array([0.0]), np.zeros((nt, 1, 1), np.float32), 0.0,
              om, ow, osd)
    m30 = om[:, 0, 0].astype(np.float64)
    rid = np.asarray(t["race_id"])
    st = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]]).astype(np.int64)
    sizes = np.diff(np.append(st, nt)).astype(np.int64)
    trap = np.asarray(t["trap"], np.int64)
    f = {}
    for w, x in (("last", last), ("m30", m30)):
        o = [np.empty(nt) for _ in range(5)]
        _field(st, sizes, x, trap, *o)
        f[f"wtf__{w}_kg"] = x
        f[f"wtf__{w}__vs_field"], f[f"wtf__{w}__ratio_med"], f[f"wtf__{w}__vs_nbr"], f[f"wtf__{w}__rank"] = o[:4]
        if w == "last":
            f["wtf__fld_med_kg"] = o[4]
    return t, f


def _join_key(race_id, runner_id):
    return (np.asarray(race_id, np.int64) << 31) | np.asarray(runner_id, np.int64)


def compute_hist(con, tbl, events, runs, race_ids=None, caps=frozenset()):
    """wt_change, wt_rel, wt_brd: e1 groups over the E21 run rows, plus (wt_rel, wt_brd) the running min / max."""
    t = _targets(con, events, race_ids)
    nt = len(t["race_id"])
    if nt == 0:
        return t, {}, []
    order = _join_key(t["race_id"], t["runner_id"])          # targets are sorted by (race_id, runner_id): ascending
    rsql = runs_sql(runs, events)
    feats, skipped = {}, []
    for g in GROUPS[tbl]:
        ids, fg, sk = e1.compute_group(con, g, events, rsql, race_ids, caps)
        skipped += sk
        if not ids:
            continue
        pos = np.searchsorted(order, _join_key(ids["race_id"], ids["runner_id"]))
        for n, v in fg.items():
            out = np.full(nt, np.nan)
            out[pos] = v
            feats[n] = out
    if tbl in MINMAX_KEYS:
        keys = MINMAX_KEYS[tbl]
        ks = ", ".join(f"{e1._key_sql(k.cols)} AS k_{k.name}" for k in keys)
        tk = e1._fetch(con, f"""SELECT {ks} FROM {e1._targets_sql(events)} WHERE race_kind = 'race'{e1._ids_sql(race_ids)}
                                ORDER BY race_id, runner_id""")
        h = e1._fetch(con, f"""SELECT (race_date - {DAY0})::INTEGER AS day, event_seq, wt_rel, {ks}
                               FROM {e1._history_sql(events, rsql)} WHERE {RACE} AND wt_rel IS NOT NULL
                               ORDER BY event_seq, runner_id""")
        hday, hseq, hv = (np.asarray(h["day"], np.int64), np.asarray(h["event_seq"], np.int64),
                          np.asarray(h["wt_rel"], np.float64))
        for k in keys:
            ev = K.stream(e1._num(h[f"k_{k.name}"]).astype(np.int64), hday, hseq,
                          e1._num(tk[f"k_{k.name}"]).astype(np.int64), np.asarray(t["day"], np.int64))
            mn, mx, last = (np.full(nt, np.nan) for _ in range(3))
            _minmax_last(ev[0], ev[2], ev[3], hv, mn, mx, last)
            feats[f"{k.name}__wt_rel__min__all"], feats[f"{k.name}__wt_rel__max__all"] = mn, mx
    return t, feats, skipped


# ---------------------------------------------------------------- entry points

def tables():
    return [FIELD_TBL, CHANGE_TBL, REL_TBL, BRD_TBL]


def _empty(on_chunk, skipped=()):
    return ({}, {}, list(skipped)) if not on_chunk else (None, None, list(skipped))


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    if set(CAPS) - caps:
        return _empty(on_chunk, [(f"{tbl}__*", set(CAPS) - caps)])
    if tbl == FIELD_TBL:
        d, feats = compute_field(con, events, race_ids)
        skipped = []
    else:
        d, feats, skipped = compute_hist(con, tbl, events, runs, race_ids, caps)
    if len(d["race_id"]) == 0 or not feats:
        return _empty(on_chunk, skipped)
    ids = {"source": d["source"], "race_id": d["race_id"], "runner_id": d["runner_id"]}
    if on_chunk:
        on_chunk(ids, feats)
        return None, None, skipped
    return ids, feats, skipped


def catalog(tbl, caps):
    if set(CAPS) - caps:
        return []
    if tbl == FIELD_TBL:
        return [dict(name=n, family="weight", key="rnr", agg="field", capabilities=CAPS, description=d + " (E21)")
                for n, d in FIELD_FEATURES.items()]
    out = []
    for g in GROUPS[tbl]:
        for e in e1.catalog_entries(g, caps):
            e["description"] += " (E21 weight)"
            out.append(e)
    if tbl in MINMAX_KEYS:
        out += [dict(name=n, family="weight", key=n.split("__")[0], measure="wt_rel", agg=n.split("__")[2],
                     decay="all", capabilities=tuple(sorted(set(CAPS) | set(e1.key_caps(
                         next(k for k in MINMAX_KEYS[tbl] if k.name == n.split("__")[0]))))),
                     description=d + " (E21 weight)") for n, d in minmax_names(tbl).items()]
    return out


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
