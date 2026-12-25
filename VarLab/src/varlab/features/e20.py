"""E20 legacy ports (ModelLab's request ModelLab/docs/requests/VARLAB_legacy_ports.md, approved 2026-12-23): five
ideas from VarLabLegacy's columns that carry value over VarLab's step 6, each designed on its own merits. Published
on request, whatever VarLab's own check shows (the human, 2026-12-23: docs/DECISIONS.md).

  age_rnr    age (birth month from canon.event; capability runner_state). Fixed attributes and the dates of the
             dog's earlier races only. Field = the runners that took part (canon.event after Q0).
               age__years       age at the race in years, from the first of the birth month
               age__rank        0.5 youngest ... -0.5 oldest in the field (ties averaged; 2+ with an age)
               age__vs_med      age minus the field's median age (years)
               age__debut       age at the first race (years); today's age for a debut
               age__career      days since the first race (0 for a debut)
               age__first_trk   age when it first raced at today's track (NULL: never raced there)
               age__first_trk_dst  age when it first raced at today's track and distance
  pace_rank  early and home pace in rank form, the same scale for any field size: per past race,
             0.5 - (rank - 1) / (n - 1) over the race's runners with a capped time, ties averaged, fastest +0.5. Early:
             the capped early time (meas.run's bound; a runner with no early time sits at the cap, 1.025 x the median,
             tied with any others there); home (late): capped finish time - capped early time. Decayed means for
             the runner, runner x track, runner x grade (decays 7, 30, 120 days and 4 runs).
  pace_hl7   the runner's capped early_rel and late_rel with a 7-day half-life (the shorter decay legacy weighted;
             VarLab's start at 14 days).
  beh_trn    capped metres behind for the trainer: per past race, metres = distance x (1 - fastest capped time /
  beh_rnr    own capped time) (capped times, so a non-finisher is at the cap, not 30 lengths), then ln(1 + metres)
             minus the race mean. Trainer and trainer x track over 7, 14, 30, 120 days; runner, runner x track,
             runner x track x distance over 30, 120, 365 days and 4 runs.
  vsm_scope  market surprise at finer scopes: per past race, won - the Betfair win mid probability at the off
             (normalised over the race; looking back: docs/VARIABLE_NOTES.md, price roles), only where the race's
             market is valid (every runner priced; back book in [1, 1 + 0.02 n], lay book in [1 - 0.02 n, 1): a
             per-runner tolerance). Decayed means shrunk to 0 with a pseudo-count of VSM_K = 10 runs (legacy's count + 10; not tuned: Betfair prices start in 2017, so
             there are no warm-up years to tune on outside the benchmark years), for trainer x track,
             trainer x track x distance, trainer x trap, runner x track x distance, and, with the same check, the
             runner and the trainer (beside vsm's unchecked ones); 365 days and no decay; counts.

As-at: past races only from earlier days (the engine's stream order, rule 1); the race-relative values (ranks,
centring) use only their own race. Nothing reads today's race except its field and fixed attributes.
"""
import numpy as np

from ..engine import kernels as K
from . import e1, e6

DAY0 = e1.DAY0
RNR, TRK, DST, TRP, GRD, TRN = "runner_id", "venue_id", "distance_m", "start_pos", "grade_raw", "trainer_id"
RACE = "race_kind = 'race'"
AGE_TBL, VSM_TBL, VSM60_TBL, VSMS_TBL = "age_rnr", "vsm_scope", "vsm_scope_m060", "vsm_short"
LEAD = 60
PAST_POINT = e6.PAST_POINT        # 'off': a past result against the market's last word
# table -> (prefix, reference point): the off (looking back) and the past race's 60 s price (a pre-off view; the
# human 2026-12-24: both published, ModelLab chooses)
VSM_REFS = {VSM_TBL: ("vsmv", PAST_POINT), VSM60_TBL: ("vsmv60", e6.POINT), VSMS_TBL: ("vsmv", PAST_POINT)}
# round 2: short decays at the trainer scopes, with the decayed sum (volume x surprise) and count beside the mean
SHORT_KEYS, SHORT_DECAYS = ("trn_trk_dst", "trn_trk", "trn", "trn_trp"), ("hl7d", "hl14d", "hl30d")
BOOK_TOL = 0.02                     # per runner


def runs_sql(runs):
    """The run rows with the E20 race-relative measures (each from its own race only)."""
    return f"""(SELECT b.*,
        CASE WHEN cap_early_s IS NOT NULL AND n_e >= 2 THEN 0.5 - (r_e - 1) / (n_e - 1) END AS early_nr,
        CASE WHEN late_s IS NOT NULL AND n_l >= 2 THEN 0.5 - (r_l - 1) / (n_l - 1) END AS late_nr,
        CASE WHEN bl IS NOT NULL AND n_b >= 2
             THEN bl - avg(bl::DECIMAL(18, 12)) OVER (PARTITION BY race_id) END AS behind_lnc   -- exact sum: repeatable
      FROM (SELECT a.*,
            count(cap_early_s) OVER (PARTITION BY race_id) AS n_e,
            rank() OVER (PARTITION BY race_id, cap_early_s IS NULL ORDER BY cap_early_s)
              + (count(*) OVER (PARTITION BY race_id, cap_early_s) - 1) / 2.0 AS r_e,
            count(late_s) OVER (PARTITION BY race_id) AS n_l,
            rank() OVER (PARTITION BY race_id, late_s IS NULL ORDER BY late_s)
              + (count(*) OVER (PARTITION BY race_id, late_s) - 1) / 2.0 AS r_l,
            count(cap_time_s) OVER (PARTITION BY race_id) AS n_b,
            ln(1 + distance_m * (1 - min(cap_time_s) OVER (PARTITION BY race_id) / cap_time_s)) AS bl
            FROM {runs} a) b)"""


K_RNR, K_TRK, K_GRD = e1.Key("rnr", (RNR,)), e1.Key("rnr_trk", (RNR, TRK), "rnr"), e1.Key("rnr_grd", (RNR, GRD), "rnr")
GROUPS = [
    e1.Group("pace_rank", "pace_rank", RNR, RACE, keys=(K_RNR, K_TRK, K_GRD), measures=("run", "early_nr", "late_nr"),
             decays=("hl7d", "hl30d", "hl120d", "hl4r"), counts=False, chunks=8),
    e1.Group("pace_hl7", "historic", RNR, RACE, keys=(K_RNR,), measures=("run", "early_rel", "late_rel"),
             decays=("hl7d",), counts=False),
    e1.Group("beh_trn", "behind", TRN, RACE,
             keys=(e1.Key("trn", (TRN,)), e1.Key("trn_trk", (TRN, TRK), "trn")), measures=("run", "behind_lnc"),
             decays=("hl7d", "hl14d", "hl30d", "hl120d"), counts=False),
    e1.Group("beh_rnr", "behind", RNR, RACE,
             keys=(K_RNR, K_TRK, e1.Key("rnr_trk_dst", (RNR, TRK, DST), "rnr_trk")), measures=("run", "behind_lnc"),
             decays=("hl30d", "hl120d", "hl365d", "hl4r"), counts=False),
    # round 2 (ModelLab's VARLAB_legacy_ports_2.md, 2026-12-24): the trainer's decayed sums (many runners beaten far
    # is not one runner beaten far) and the runner's short decays
    e1.Group("beh_trn_s", "behind", TRN, RACE,
             keys=(e1.Key("trn", (TRN,)), e1.Key("trn_trk", (TRN, TRK), "trn")), measures=("run", "behind_lnc"),
             decays=("hl7d", "hl14d", "hl30d"), counts=False, means=False,
             sums=tuple((k, "behind_lnc", d) for k in ("trn", "trn_trk") for d in ("hl7d", "hl14d", "hl30d"))),
    e1.Group("beh_rnr_s", "behind", RNR, RACE,
             keys=(K_RNR, K_TRK, e1.Key("rnr_trk_dst", (RNR, TRK, DST), "rnr_trk")), measures=("run", "behind_lnc"),
             decays=("hl7d", "hl14d"), counts=False),
]
GROUP_BY_TBL = {g.tbl: g for g in GROUPS}
# names in these groups that would repeat an existing feature are not built (none: checked by test_e20)


# ---------------------------------------------------------------- age

AGE_FEATURES = {
    "age__years": "age at the race in years, from the first of the birth month",
    "age__rank": "age rank in the field: 0.5 youngest ... -0.5 oldest (ties averaged)",
    "age__vs_med": "age minus the field's median age (years)",
    "age__debut": "age at the first race (years); today's age for a debut",
    "age__career": "days since the first race (0 for a debut)",
    "age__first_trk": "age when it first raced at today's track (years; NULL if it never has)",
    "age__first_trk_dst": "age when it first raced at today's track and distance (years; NULL if it never has)",
}
YEAR = 365.25

AGE_SQL = """
WITH t AS (SELECT source, race_id, runner_id, race_date, venue_id, distance_m, born_month
           FROM {events} WHERE race_kind = 'race'{ids}),
h AS (SELECT runner_id, venue_id, distance_m, race_date FROM {runs} WHERE race_kind = 'race'
      AND runner_id IN (SELECT runner_id FROM t)),
f AS (SELECT runner_id, min(race_date) AS d FROM h GROUP BY 1),
ft AS (SELECT runner_id, venue_id, min(race_date) AS d FROM h GROUP BY 1, 2),
fd AS (SELECT runner_id, venue_id, distance_m, min(race_date) AS d FROM h GROUP BY 1, 2, 3)
SELECT t.source, t.race_id, t.runner_id,
       date_diff('day', t.born_month, t.race_date)::DOUBLE AS age_d,
       CASE WHEN f.d < t.race_date THEN date_diff('day', t.born_month, f.d) ELSE date_diff('day', t.born_month, t.race_date)
            END::DOUBLE AS debut_d,
       CASE WHEN f.d < t.race_date THEN date_diff('day', f.d, t.race_date) ELSE 0 END::DOUBLE AS career_d,
       CASE WHEN ft.d < t.race_date THEN date_diff('day', t.born_month, ft.d) END::DOUBLE AS first_trk_d,
       CASE WHEN fd.d < t.race_date THEN date_diff('day', t.born_month, fd.d) END::DOUBLE AS first_trk_dst_d
FROM t LEFT JOIN f USING (runner_id)
LEFT JOIN ft ON ft.runner_id = t.runner_id AND ft.venue_id = t.venue_id
LEFT JOIN fd ON fd.runner_id = t.runner_id AND fd.venue_id = t.venue_id AND fd.distance_m = t.distance_m
ORDER BY t.race_id, t.runner_id
"""


def _race_rank(v, starts, sizes):
    """Ranks within each race, smallest v = 1, ties averaged; NaN stays NaN. Returns (rank, n with a value)."""
    rank, n = np.full(len(v), np.nan), np.zeros(len(v))
    for s, m in zip(starts, sizes):
        x = v[s:s + m]
        ok = ~np.isnan(x)
        k = int(ok.sum())
        n[s:s + m] = k
        if k:
            xs = x[ok]
            o = np.argsort(xs, kind="stable")
            r = np.empty(k)
            r[o] = np.arange(1, k + 1)
            for u in np.unique(xs):                 # ties: the average rank
                t = xs == u
                if t.sum() > 1:
                    r[t] = r[t].mean()
            rank[s:s + m][ok] = r
    return rank, n


def compute_age(con, events, runs, race_ids=None):
    d = con.execute(AGE_SQL.format(events=events, runs=runs, ids=e6._ids_sql(race_ids))).fetchnumpy()
    rid = np.asarray(d["race_id"])
    if len(rid) == 0:
        return d, {}
    st = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    sizes = np.diff(np.append(st, len(rid)))
    age = e6._f(d, "age_d") / YEAR
    r, n = _race_rank(age, st, sizes)
    med = np.full(len(age), np.nan)
    for s, m in zip(st, sizes):
        x = age[s:s + m]
        if (~np.isnan(x)).any():
            med[s:s + m] = np.nanmedian(x)
    f = {"age__years": age,
         "age__rank": np.where(n >= 2, 0.5 - (r - 1) / np.maximum(n - 1, 1), np.nan),
         "age__vs_med": age - med,
         "age__debut": e6._f(d, "debut_d") / YEAR, "age__career": e6._f(d, "career_d"),
         "age__first_trk": e6._f(d, "first_trk_d") / YEAR, "age__first_trk_dst": e6._f(d, "first_trk_dst_d") / YEAR}
    f["age__career"] = np.where(np.isnan(age), np.nan, f["age__career"])   # no birth month: no age row at all
    return d, f


# ---------------------------------------------------------------- market surprise at finer scopes

VSM_KEYS = {"trn_trk": (TRN, TRK), "trn_trk_dst": (TRN, TRK, DST), "trn_trp": (TRN, TRP),
            "rnr_trk_dst": (RNR, TRK, DST), "rnr": (RNR,), "trn": (TRN,)}
VSM_DECAYS = ("hl365d", "all")
# pseudo-count per key: fixed (legacy's sum / (count + 10)); Betfair prices start in 2017, so not tuned
VSM_K = {"trn_trk": 10.0, "trn_trk_dst": 10.0, "trn_trp": 10.0, "rnr_trk_dst": 10.0, "rnr": 10.0, "trn": 10.0}

VSM_SQL = """
WITH w AS (SELECT race_id, dog_id AS runner_id, back0, lay0, {q} AS q FROM {price}
           WHERE exchange = 'BF' AND market = 'WIN' AND point = '{pt}'),
tp AS (SELECT race_id, count(*) AS n FROM {runs} WHERE race_kind = 'race' GROUP BY 1),
bk AS (SELECT w.race_id, any_value(tp.n) AS n, count(*) AS n_rows,
              count(*) FILTER (WHERE back0 > 1 AND lay0 > 1) AS n_pr, round(sum(1 / back0), 9) AS bb,
              round(sum(1 / lay0), 9) AS lb
       FROM w JOIN tp USING (race_id) GROUP BY 1),
ok AS (SELECT race_id FROM bk WHERE n_pr = n AND n_rows = n AND n >= 2
       AND bb >= 1 AND bb <= 1 + {tol} * n AND lb >= 1 - {tol} * n AND lb < 1),
wn AS (SELECT race_id, runner_id, q / sum(q) OVER (PARTITION BY race_id) AS p FROM w
       WHERE race_id IN (SELECT race_id FROM ok))
SELECT (r.race_date - {day0})::INTEGER AS day, r.event_seq, {hkeys},
       (coalesce(r.place, 99) < 2)::DOUBLE - wn.p AS res_win
FROM {runs} r JOIN wn ON wn.race_id = r.race_id AND wn.runner_id = r.runner_id
JOIN {events} e ON e.race_id = r.race_id AND e.runner_id = r.runner_id
WHERE r.race_kind = 'race' AND (r.race_date - {day0}) < {tmax}
ORDER BY day, r.event_seq, r.runner_id
"""


def _hkey(cols):
    """A history key: the trainer from canon.event (as e1's history), the rest from the run row."""
    return e1._key_sql([("e." if c == TRN else "r.") + c for c in cols])


def vsm_names(tbl=VSM_TBL):
    x, pt = VSM_REFS[tbl]
    at = "the off" if pt == "off" else pt
    out = {}
    if tbl == VSMS_TBL:
        for k in SHORT_KEYS:
            for dc in SHORT_DECAYS:
                out[f"{x}__{k}__res_win__{dc}"] = (f"past races at key {k} against a valid market ({at}, 2% per "
                                                   f"runner book check): won - p, decayed mean ({dc}) shrunk to 0, "
                                                   f"k = {VSM_K[k]:g}")
                out[f"{x}__{k}__res_win_sum__{dc}"] = f"as res_win: the decayed sum of won - p ({dc}, not shrunk)"
                out[f"{x}__{k}__n__{dc}"] = f"past races at key {k} with a valid market at {at}: decayed count ({dc})"
        return out
    for k in VSM_KEYS:
        for dc in VSM_DECAYS:
            out[f"{x}__{k}__res_win__{dc}"] = (f"past races at key {k} against a valid market ({at}, 2% per runner "
                                               f"book check): won - p, decayed mean ({dc}) shrunk to 0, k = {VSM_K[k]:g}")
        out[f"{x}__{k}__n__all"] = f"past races at key {k} with a valid market at {at} (count)"
    return out


def vsm_history(con, events, runs, tmax, views, point=PAST_POINT):
    hk = ", ".join(f"{_hkey(c)} AS k_{k}" for k, c in VSM_KEYS.items())
    return con.execute(VSM_SQL.format(q=e6._q(), price=views["price"], pt=point, runs=runs, events=events,
                                      day0=DAY0, tmax=tmax, tol=BOOK_TOL, hkeys=hk)).fetchnumpy()


def compute_vsm(con, events, runs, race_ids=None, views=None, shrink=None, tbl=VSM_TBL):
    x, point = VSM_REFS[tbl]
    v = e6._views(con, views)
    tk = ", ".join(f"{e1._key_sql(c)} AS k_{k}" for k, c in VSM_KEYS.items())
    t = con.execute(f"""SELECT source, race_id, runner_id, (race_date - {DAY0})::INTEGER AS day, {tk}
                        FROM {events} WHERE race_kind = 'race'{e6._ids_sql(race_ids)} ORDER BY race_id, runner_id"""
                    ).fetchnumpy()
    if len(t["race_id"]) == 0:
        return t, {}
    h = vsm_history(con, events, runs, int(np.max(t["day"])), v, point)
    hday, hseq = np.asarray(h["day"], np.int64), np.asarray(h["event_seq"], np.int64)
    hv = e6._f(h, "res_win")[:, None] if len(hday) else np.zeros((0, 1))
    tday = np.asarray(t["day"], np.int64)
    short = tbl == VSMS_TBL
    keys, decays = (SHORT_KEYS, SHORT_DECAYS) if short else (tuple(VSM_KEYS), VSM_DECAYS)
    dec = [e1.DECAYS[x] for x in decays]
    hl_d, hl_r = np.array([x.days for x in dec]), np.array([x.runs for x in dec])
    shrink = shrink or VSM_K
    feats = {}
    for k in keys:
        tkey = np.asarray(t[f"k_{k}"], np.int64)
        ev = K.stream(np.asarray(h[f"k_{k}"], np.int64), hday, hseq, tkey, tday)
        nt = len(tday)
        om, ow, osd = (np.empty((nt, len(dec), 1), np.float32) for _ in range(3))
        K.decayed(*ev, hv, hl_d, hl_r, np.zeros((nt, len(dec), 1), np.float32), float(shrink[k]), om, ow, osd)
        miss = tkey == -1
        for j, dc in enumerate(decays):
            feats[f"{x}__{k}__res_win__{dc}"] = np.where(miss, np.nan, om[:, j, 0].astype(np.float64))
            if short:   # prior 0: sum = mean (w + k)
                w = ow[:, j, 0].astype(np.float64)
                feats[f"{x}__{k}__res_win_sum__{dc}"] = np.where(miss, np.nan, om[:, j, 0] * (w + float(shrink[k])))
                feats[f"{x}__{k}__n__{dc}"] = np.where(miss, np.nan, w)
        if short:
            continue
        feats[f"{x}__{k}__n__all"] = np.where(miss, np.nan, ow[:, VSM_DECAYS.index("all"), 0].astype(np.float64))
    return t, feats


# ---------------------------------------------------------------- entry points

def tables():
    return [AGE_TBL] + [g.tbl for g in GROUPS] + [VSM_TBL, VSM60_TBL, VSMS_TBL]


def _empty(on_chunk, skipped=()):
    return ({}, {}, list(skipped)) if not on_chunk else (None, None, list(skipped))


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, views=None):
    if tbl in GROUP_BY_TBL:
        return e1.compute_group(con, GROUP_BY_TBL[tbl], events, runs_sql(runs), race_ids, caps, on_chunk)
    need = {"runner_state"} if tbl == AGE_TBL else {"exchange", "conn.trainer", "start"}
    if need - caps:
        return _empty(on_chunk, [(f"{tbl}__*", need - caps)])
    if tbl == AGE_TBL:
        d, feats = compute_age(con, events, runs, race_ids)
    else:
        d, feats = compute_vsm(con, events, runs, race_ids, views, tbl=tbl)
    if len(d["race_id"]) == 0:
        return _empty(on_chunk)
    ids = {"source": d["source"], "race_id": d["race_id"], "runner_id": d["runner_id"]}
    if on_chunk:
        on_chunk(ids, feats)
        return None, None, []
    return ids, feats, []


def catalog(tbl, caps):
    if tbl in GROUP_BY_TBL:
        out = e1.catalog_entries(GROUP_BY_TBL[tbl], caps)
        for e in out:
            e["description"] += " (E20 legacy port)"
        return out
    if tbl == AGE_TBL:
        if "runner_state" not in caps:
            return []
        return [dict(name=n, family="age", key="rnr", agg="value", capabilities=("runner_state",), description=d)
                for n, d in AGE_FEATURES.items()]
    if {"exchange", "conn.trainer", "start"} - caps:
        return []
    return [dict(name=n, family="vs_market", key=n.split("__")[1], agg="market",
                 capabilities=("conn.trainer", "exchange", "start"), decay=n.split("__")[-1], description=d)
            for n, d in vsm_names(tbl).items()]


def harness_fn(tbl, caps):
    def fn(con, inp, race_ids):
        views = None
        if tbl in VSM_REFS:
            if inp.price is None:
                return []
            views = {"price": inp.price, "market": inp.market, "exacta": inp.exacta}
        ids, feats, _ = compute(con, tbl, inp.events, inp.runs, race_ids, caps, views=views)
        if not ids:
            return []
        names = sorted(feats)
        cols = [np.asarray(feats[n], np.float32).tolist() for n in names]
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if v != v else v for v in (c[i] for c in cols)]) for i in range(len(ids["race_id"]))]
    return fn
