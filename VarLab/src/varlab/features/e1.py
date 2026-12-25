"""E1 aggregate families (docs/PILOT.md step 1): historic, consistency, delta, trials, connections, context (decayed
aggregates over a key), and last run, days since, change events (the runner's run sequence).

Inputs: a canon.event-like table (`events`: targets = its race entries; keys and trainer / sire / dam of past runs)
and a run-measures table (`runs`, varlab.measures). Every value for a target on day D uses only runs of days < D (the
kernels' stream order), never the target race's results. `compute(...)` serves the full build and the as-at harness.

Names: {key}__{measure}__{agg}__{decay}, e.g. rnr_trk__nfp__mean__hl120d; sequence features lst1__nfp, ds__race,
chg__new_trainer. Means are shrunk toward the parent key's value (crosses) or a fixed warm-up prior (top keys) with a
pseudo-count of SHRINK_K runs; `n` is the decayed effective count behind them.
"""
from dataclasses import dataclass, field

import numpy as np

from ..engine import kernels as K

DAY0 = "DATE '2000-01-01'"
SHRINK_K = 3.0

# Priors: race means of the warm-up years 2014-2016 (meas.run, build 32), fixed so they hold no later information.
PRIORS = {"run": 1.0, "nfp": 0.0, "win": 0.171, "top3": 0.510, "time_rel": 1.0, "early_rel": 0.9996,
          "late_rel": 1.0003, "pos_gain": -0.0616, "behind_s": 0.328, "slow": 0.0714, "trial_nfp": 0.0,
          # E2 (meas.speed_par, build 33; speed_par values from version 2, 2026-12-14): speed_par 100 = par
          "speed_par": 100.051, "early_speed_par": 100.055, "late_speed_par": 100.035, "lap_speed": 16.544, "early_speed": 13.455,
          "allowance": 0.0006, "speed_par_trl": 100.051, "speed_par_any": 100.051,
          # E3 (meas.feat, build 33): comment measures and comment-qualified speed vs par
          "tr_any": 0.500, "tr_early": 0.4045, "tr_late": 0.2043, "tr_severe": 0.1415, "break_slow": 0.1714,
          "break_quick": 0.0751, "early_pace": 0.1487, "led_early": 0.1791, "line_rails": 0.1318,
          "line_middle": 0.2011, "line_wide": 0.1581, "fin_strong": 0.1162, "fin_weak": 0.0028, "clear_run": 0.0607,
          "line_pos": 1.0865, "speed_par_clean": 100.451, "speed_par_cleanrace": 100.199, "speed_par_traffic": 99.661,
          "nfp_clean": 0.130, "nfp_traffic": -0.129,
          # trouble-corrected speed (varlab.trouble; speed_par version 2, 2026-12-14)
          "speed_par_net_any": 100.419, "trouble_lost": 0.370,
          # E20 (legacy ports, 2026-12-23): race-relative by construction, so their race mean is 0
          "early_nr": 0.0, "late_nr": 0.0, "behind_lnc": 0.0,
          # E21 (weight, 2026-12-25; canon.event of store 0.8, screened weights, 2014-2016): kg change from the dog's
          # previous weighing, weight / its race's median - 1, the race's median weight (kg)
          "wt_delta": 0.012, "wt_rel": 0.0044, "fld_wt": 29.735}

# Trial -> race speed_par offset (docs/PILOT.md trials): a dog's next race within 28 days against its trial, warm-up
# years 2014-2016, by trial field size (1, 2, 3+). Early speed_par showed no offset.
TRIAL_SPEED_PAR_OFFSET = {1: -0.405, 2: -0.35, 3: -0.24}
# Hand-slipped solo trials (comment "(Handslip)", E3) are left out: no traps, no away time, about 2 points slower.
_TRL_ADJ = ("CASE WHEN coalesce(handslip, FALSE) THEN NULL ELSE speed_par + CASE least(n_took_part, 3) " +
            " ".join(f"WHEN {k} THEN {v}" for k, v in TRIAL_SPEED_PAR_OFFSET.items()) + " END END")
_TRL_ADJ_NET = _TRL_ADJ.replace("ELSE speed_par +", "ELSE speed_par_net +")
assert _TRL_ADJ_NET != _TRL_ADJ
# E3 comment measures (varlab.comments, meas.feat): booleans as 0 / 1, NULL when the run has no comment
COMMENT_MEASURES = ("tr_any", "tr_early", "tr_late", "tr_severe", "break_slow", "break_quick", "early_pace",
                    "led_early", "line_rails", "line_middle", "line_wide", "fin_strong", "fin_weak", "clear_run")

# History measures: SQL on the joined run row (meas.run + trainer / sire / dam), and capabilities needed.
MEASURES = {
    "run": ("1.0", ()),
    "nfp": ("nfp", ()),
    "win": ("coalesce((place < 2)::DOUBLE, 0.0)", ()),        # a dead heat for first counts as a win
    "top3": ("coalesce((place <= 3)::DOUBLE, 0.0)", ()),
    "time_rel": ("time_rel", ()),
    "early_rel": ("early_rel", ("sectionals",)),
    "late_rel": ("late_rel", ("sectionals",)),
    "pos_gain": ("pos_gain", ("sectionals",)),
    "behind_s": ("behind_s", ()),
    "slow": ("CASE WHEN time_capped = 'invalid' THEN NULL WHEN time_capped IN ('high', 'missing') THEN 1.0 "
             "WHEN med_time_s IS NOT NULL THEN 0.0 END", ()),
    "trial_nfp": ("CASE WHEN n_took_part >= 3 THEN nfp END", ()),
    # E2 speed vs par (varlab.speed_par)
    "speed_par": ("speed_par", ()),
    "early_speed_par": ("early_speed_par", ("sectionals",)),
    "late_speed_par": ("late_speed_par", ("sectionals",)),
    "lap_speed": ("lap_speed", ("sectionals",)),
    "early_speed": ("early_speed", ("sectionals",)),
    "allowance": ("allowance", ()),
    "speed_par_trl": (_TRL_ADJ, ()),
    "speed_par_any": (f"CASE WHEN race_kind = 'race' THEN speed_par ELSE {_TRL_ADJ} END", ()),
    # E3 comments
    **{m: (f"{m}::DOUBLE", ("comments",)) for m in COMMENT_MEASURES},
    "line_pos": ("line_pos", ("comments",)),        # 0 rails, 1 middle, 2 wide (mean of start and end line)
    "speed_par_clean": ("speed_par_clean", ("comments",)),      # speed_par with no trouble noted for the runner, not hand-timed
    "speed_par_cleanrace": ("speed_par_cleanrace", ("comments",)),   # ... and none for anyone in the race
    "speed_par_traffic": ("speed_par_traffic", ("comments",)),  # speed_par when the runner met trouble
    "nfp_clean": ("nfp_clean", ("comments",)),
    "nfp_traffic": ("nfp_traffic", ("comments",)),
    # trouble-corrected speed (varlab.trouble, 2026-12-14): races and trials (trials with the trial offset)
    "speed_par_net_any": (f"CASE WHEN race_kind = 'race' THEN speed_par_net ELSE {_TRL_ADJ_NET} END", ("comments",)),
    "trouble_lost": ("trouble_lost", ("comments",)),           # speed_par points lost to trouble in the run
    # E20 (legacy ports): columns added to the run rows by e20.runs_sql, not in meas.feat itself
    "early_nr": ("early_nr", ("sectionals",)),     # early time rank, 0.5 fastest ... -0.5 slowest
    "late_nr": ("late_nr", ("sectionals",)),       # late (home) time rank, same form
    "behind_lnc": ("behind_lnc", ()),              # ln(1 + metres behind, capped), minus the race mean
    # E21 (weight): columns added to the run rows by e21.runs_sql; screened weights only (canon.event, Q1 / Q1b)
    "wt_delta": ("wt_delta", ("weights",)),        # kg change from the dog's previous weighing (races and trials)
    "wt_rel": ("wt_rel", ("weights",)),            # weight / the race's median weight - 1 (races, 2+ weighed)
    "fld_wt": ("fld_wt", ("weights",)),            # the race's median weight, kg (races, 2+ weighed)
}


@dataclass(frozen=True)
class Decay:
    name: str
    days: float = np.inf
    runs: float = 0.0


DECAYS = {d.name: d for d in [Decay("hl7d", 7), Decay("hl14d", 14), Decay("hl30d", 30), Decay("hl60d", 60), Decay("hl120d", 120),
                               Decay("hl365d", 365),
                               Decay("all"), Decay("hl4r", runs=4)]}


@dataclass(frozen=True)
class Key:
    name: str
    cols: tuple
    parent: str | None = None
    caps: tuple = ()


CAP_OF_COL = {"start_pos": "start", "trainer_id": "conn.trainer", "sire_id": "conn.sire", "dam_id": "conn.dam"}


def key_caps(key):
    return tuple(sorted({CAP_OF_COL[c] for c in key.cols if c in CAP_OF_COL} | set(key.caps)))


@dataclass(frozen=True)
class Group:
    """Decayed aggregates over several keys sharing an anchor (the entity the work is chunked by)."""
    tbl: str
    family: str
    anchor: str
    history: str                 # SQL filter on history runs
    keys: tuple
    measures: tuple
    decays: tuple
    sd: tuple = ()               # (key, measure, decay) with a weighted sd output (consistency family)
    deltas: tuple = ()           # (key, measure, short decay, long decay) -> mean difference (delta family)
    gaps: tuple = ()             # (key, measure a, measure b, decay) -> mean a - mean b (e.g. clean - traffic)
    chunks: int = 4
    since_2014: bool = False     # long careers: 'all' never fully warms up (PILOT.md)
    counts: bool = True          # output n per key x decay (off where another group already has the same counts)
    means: bool = True           # output the shrunk mean per key x measure x decay
    sums: tuple = ()             # (key, measure, decay) -> the decayed sum (volume x level; E20 round 2)


RNR, TRK, DST, TRP, GRD = "runner_id", "venue_id", "distance_m", "start_pos", "grade_raw"
RACE = "race_kind = 'race'"

GROUPS = [
    Group("hist_rnr", "historic", RNR, RACE,
          keys=(Key("rnr", (RNR,)), Key("rnr_trk", (RNR, TRK), "rnr"), Key("rnr_trk_dst", (RNR, TRK, DST), "rnr_trk"),
                Key("rnr_trp", (RNR, TRP), "rnr"), Key("rnr_grd", (RNR, GRD), "rnr")),
          measures=("run", "nfp", "win", "top3", "time_rel", "early_rel", "late_rel", "pos_gain", "behind_s", "slow"),
          decays=("hl30d", "hl120d", "hl365d", "all", "hl4r"),
          sd=tuple(("rnr", m, d) for m in ("nfp", "time_rel", "early_rel", "late_rel") for d in ("hl120d", "hl365d")),
          deltas=tuple(("rnr", m, s, l) for m in ("nfp", "time_rel", "early_rel", "late_rel", "win")
                       for s, l in (("hl30d", "hl365d"), ("hl4r", "all"))),
          chunks=8),
    Group("trial_rnr", "trials", RNR, "race_kind = 'trial'",
          keys=(Key("rnr_trl", (RNR,)),), measures=("run", "trial_nfp", "time_rel"), decays=("hl365d", "all")),
    Group("conn_trn", "connections", "trainer_id", RACE,
          keys=(Key("trn", ("trainer_id",)), Key("trn_trk", ("trainer_id", TRK), "trn")),
          measures=("run", "nfp", "win", "top3"), decays=("hl14d", "hl30d", "hl120d", "hl365d")),
    Group("conn_sir", "connections", "sire_id", RACE, keys=(Key("sir", ("sire_id",)),),
          measures=("run", "nfp", "win", "top3"), decays=("hl120d", "hl365d", "all"), since_2014=True),
    Group("conn_dam", "connections", "dam_id", RACE, keys=(Key("dam", ("dam_id",)),),
          measures=("run", "nfp", "win", "top3"), decays=("hl120d", "hl365d", "all"), since_2014=True),
    Group("ctx_trk", "context", TRK, RACE, keys=(Key("trk_dst_trp", (TRK, DST, TRP)),),
          measures=("run", "nfp", "win"), decays=("hl365d", "all"), since_2014=True),
    # ---- E2: speed vs par (meas.speed_par) ----
    Group("hist_speed_par", "speed", RNR, RACE,
          keys=(Key("rnr", (RNR,)), Key("rnr_trk", (RNR, TRK), "rnr"), Key("rnr_trk_dst", (RNR, TRK, DST), "rnr_trk"),
                Key("rnr_dstb", (RNR, "dist_band"), "rnr")),
          measures=("run", "speed_par", "early_speed_par", "late_speed_par", "lap_speed", "early_speed"),
          decays=("hl30d", "hl120d", "hl365d", "all", "hl4r"),
          sd=(("rnr", "speed_par", "hl120d"), ("rnr", "speed_par", "hl365d"), ("rnr", "lap_speed", "hl365d")),
          deltas=tuple(("rnr", m, s, l) for m in ("speed_par", "lap_speed", "early_speed_par")
                       for s, l in (("hl30d", "hl365d"), ("hl4r", "all"))),
          chunks=8, counts=False),
    Group("trial_speed_par", "trials", RNR, "race_kind = 'trial'",
          keys=(Key("rnr_trf", (RNR,)),), measures=("run", "speed_par_trl", "early_speed_par"), decays=("hl60d", "hl365d", "all"),
          counts=False),
    Group("any_speed_par", "speed", RNR, "TRUE", keys=(Key("rnr_any", (RNR,)),), measures=("run", "speed_par_any"),
          decays=("hl30d", "hl120d", "hl365d")),
    Group("geo_rnr", "geometry", RNR, RACE,
          keys=(Key("rnr_lapb", (RNR, "lap_band")), Key("rnr_hare", (RNR, "hare"))),
          measures=("run", "nfp", "speed_par", "early_speed_par"), decays=("hl365d", "all")),
    # ---- E3: comments (meas.feat) ----
    Group("cmt_rnr", "comments", RNR, RACE, keys=(Key("rnr", (RNR,)),),
          measures=("run",) + COMMENT_MEASURES + ("line_pos",), decays=("hl120d", "hl365d", "all", "hl4r"),
          counts=False, chunks=8),
    Group("cmt_ctx", "comments", RNR, RACE,
          keys=(Key("rnr_trp", (RNR, TRP)), Key("rnr_trk", (RNR, TRK))),
          measures=("run", "tr_early", "tr_any", "line_pos", "early_pace", "break_slow", "led_early"),
          decays=("hl365d", "all"), counts=False),
    Group("speed_par_q", "speed", RNR, RACE,
          keys=(Key("rnr", (RNR,)), Key("rnr_trk", (RNR, TRK), "rnr")),
          measures=("run", "speed_par_clean", "speed_par_cleanrace", "speed_par_traffic", "nfp_clean", "nfp_traffic"),
          decays=("hl120d", "hl365d", "all", "hl4r"), counts=False, chunks=8,
          gaps=tuple(("rnr", a, b, d) for a, b in (("speed_par_clean", "speed_par_traffic"), ("nfp_clean", "nfp_traffic"))
                     for d in ("hl120d", "hl365d", "all", "hl4r"))),
    Group("net_speed_par", "speed", RNR, "TRUE", keys=(Key("rnr_net", (RNR,)),),
          measures=("run", "speed_par_net_any", "trouble_lost"), decays=("hl30d", "hl120d", "hl365d", "hl4r"),
          counts=False),
    Group("ctx_allow", "context", TRK, RACE, keys=(Key("trk", (TRK,)),), measures=("run", "allowance"),
          decays=("hl14d", "hl30d", "hl365d"), counts=False),
]
GROUP_BY_TBL = {g.tbl: g for g in GROUPS}


def _key_sql(cols):
    nn = " AND ".join(f"{c} IS NOT NULL" for c in cols)
    return f"CASE WHEN {nn} THEN (hash({', '.join(cols)}) >> 1)::BIGINT ELSE -1 END"


def _ids_sql(race_ids):
    if race_ids is None:
        return ""
    ids = ", ".join(str(int(r)) for r in race_ids) or "NULL"
    return f" AND race_id IN ({ids})"


def _targets_sql(events):
    """Target rows: race entries of `events` with the race's geometry keys (geo.race)."""
    return f"""(SELECT e.*, g.lap_band, g.dist_band, g.hare FROM {events} e LEFT JOIN geo.race g USING (race_id))"""


def _history_sql(events, runs):
    return f"""(SELECT m.*, e.trainer_id, e.sire_id, e.dam_id
                FROM {runs} m JOIN {events} e USING (race_id, runner_id))"""


def _fetch(con, sql):
    """Columns as numpy arrays; columns with NULLs come back masked (see _num)."""
    return dict(con.execute(sql).fetchnumpy())


def _objects(a):
    """Object column as a list, masked (NULL) entries as None."""
    if np.ma.isMaskedArray(a):
        return [None if m else v for v, m in zip(a.data, np.ma.getmaskarray(a))]
    return list(a)


def _num(a):
    """numpy array from a (possibly masked) fetch column; NULL -> NaN for floats, -1 for keys."""
    if np.ma.isMaskedArray(a):
        return a.filled(np.nan if a.dtype.kind == "f" else -1)
    return a


def supported(group, caps):
    """(keys, measures) of `group` the source supports, and the (feature-ish name, missing caps) skipped."""
    skipped, keys, meas = [], [], []
    for k in group.keys:
        missing = set(key_caps(k)) - caps
        if missing or (k.parent is not None and k.parent not in {x.name for x in keys}):
            skipped.append((f"{k.name}__*", missing or {f"parent {k.parent}"}))
        else:
            keys.append(k)
    for m in group.measures:
        missing = set(MEASURES[m][1]) - caps
        if missing:
            skipped.append((f"*__{m}__*", missing))
        else:
            meas.append(m)
    return keys, meas, skipped


def feature_names(group, keys, meas):
    out = []
    for k in keys:
        for d in group.decays:
            if group.counts:
                out.append((f"{k.name}__run__n__{d}", k, "run", "n", d))
            if group.means:
                out += [(f"{k.name}__{m}__mean__{d}", k, m, "mean", d) for m in meas if m != "run"]
    knames, mset = {k.name for k in keys}, set(meas)
    out += [(f"{kn}__{m}__sum__{d}", None, m, "sum", d) for kn, m, d in group.sums if kn in knames and m in mset]
    out += [(f"{kn}__{m}__sd__{d}", None, m, "sd", d) for kn, m, d in group.sd if kn in knames and m in mset]
    out += [(f"{kn}__{m}__delta__{s}_{l}", None, m, "delta", f"{s}-{l}") for kn, m, s, l in group.deltas
            if kn in knames and m in mset]
    out += [(f"{kn}__{a}_minus_{b}__gap__{d}", None, a, "gap", d) for kn, a, b, d in group.gaps
            if kn in knames and a in mset and b in mset]
    return out


def compute_group(con, group, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    """Compute `group` for the race entries of `events` (or only `race_ids`). on_chunk(ids, feats) receives each
    chunk; without it the chunks are concatenated and returned as (ids, feats)."""
    keys, meas, skipped = supported(group, caps)
    if not keys or not meas:
        return {}, {}, skipped
    names = feature_names(group, keys, meas)
    if not names:          # e.g. only counts are supported and the group has counts=False
        return ({}, {}, skipped) if not on_chunk else (None, None, skipped)
    dec = [DECAYS[d] for d in group.decays]
    hl_days = np.array([d.days for d in dec], np.float64)
    hl_runs = np.array([d.runs for d in dec], np.float64)
    prior0 = np.array([PRIORS[m] for m in meas], np.float32)
    m_sql = ", ".join(f"{MEASURES[m][0]} AS m_{m}" for m in meas)
    k_sql = ", ".join(f"{_key_sql(k.cols)} AS k_{k.name}" for k in keys)
    anchor = f"coalesce({group.anchor}, 0) % {group.chunks}"
    hist_src = _history_sql(events, runs)
    out_ids, out_feats = [], []
    for c in range(group.chunks):
        h = _fetch(con, f"""SELECT (race_date - {DAY0})::INTEGER AS day, event_seq, {m_sql}, {k_sql}
                            FROM {hist_src} WHERE {group.history} AND {group.anchor} IS NOT NULL AND {anchor} = {c}
                            ORDER BY event_seq, runner_id""")
        t = _fetch(con, f"""SELECT source, race_id, runner_id, (race_date - {DAY0})::INTEGER AS day, {k_sql}
                            FROM {_targets_sql(events)} WHERE race_kind = 'race' AND {anchor} = {c}{_ids_sql(race_ids)}
                            ORDER BY race_id, runner_id""")
        nt = len(t["race_id"])
        if nt == 0:
            continue
        hv = np.column_stack([_num(h[f"m_{m}"]).astype(np.float64) for m in meas]) if len(h["day"]) else \
            np.zeros((0, len(meas)))
        res = {}
        for k in keys:  # parents come first in group.keys
            prior = (np.broadcast_to(prior0, (nt, len(dec), len(meas))).astype(np.float32) if k.parent is None
                     else res[k.parent][0])
            ev = K.stream(_num(h[f"k_{k.name}"]).astype(np.int64), h["day"].astype(np.int64),
                          h["event_seq"].astype(np.int64), _num(t[f"k_{k.name}"]).astype(np.int64),
                          t["day"].astype(np.int64))
            om = np.empty((nt, len(dec), len(meas)), np.float32)
            ow = np.empty_like(om)
            osd = np.empty_like(om)
            K.decayed(*ev, hv, hl_days, hl_runs, np.ascontiguousarray(prior), SHRINK_K, om, ow, osd)
            res[k.name] = (om, ow, osd, prior)
        feats = {}
        mi, di = {m: i for i, m in enumerate(meas)}, {d: i for i, d in enumerate(group.decays)}
        for name, k, m, agg, d in names:
            if agg == "n":
                feats[name] = res[k.name][1][:, di[d], mi["run"]]
            elif agg == "mean":
                feats[name] = res[k.name][0][:, di[d], mi[m]]
        for kn, m, d in group.sd:
            if kn in res and m in mi:
                feats[f"{kn}__{m}__sd__{d}"] = res[kn][2][:, di[d], mi[m]]
        for kn, m, d in group.sums:
            if kn in res and m in mi:   # mean = (sum + k prior) / (w + k), so sum = mean (w + k) - k prior
                om, ow, _, pr = res[kn]
                j, c = di[d], mi[m]
                feats[f"{kn}__{m}__sum__{d}"] = (om[:, j, c].astype(np.float64) * (ow[:, j, c] + SHRINK_K)
                                                 - SHRINK_K * pr[:, j, c]).astype(np.float32)
        for kn, m, s, l in group.deltas:
            if kn in res and m in mi:
                feats[f"{kn}__{m}__delta__{s}_{l}"] = res[kn][0][:, di[s], mi[m]] - res[kn][0][:, di[l], mi[m]]
        for kn, a, b, d in group.gaps:
            if kn in res and a in mi and b in mi:
                feats[f"{kn}__{a}_minus_{b}__gap__{d}"] = res[kn][0][:, di[d], mi[a]] - res[kn][0][:, di[d], mi[b]]
        ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
        if on_chunk:
            on_chunk(ids, feats)
        else:
            out_ids.append(ids)
            out_feats.append(feats)
    if on_chunk:
        return None, None, skipped
    if not out_ids:
        return {}, {}, skipped
    ids = {c: np.concatenate([x[c] for x in out_ids]) for c in out_ids[0]}
    feats = {n: np.concatenate([x[n] for x in out_feats]) for n in out_feats[0]}
    return ids, feats, skipped


def catalog_entries(group, caps):
    keys, meas, _ = supported(group, caps)
    out = []
    for name, k, m, agg, d in feature_names(group, keys, meas):
        kname = name.split("__")[0]
        what = "decayed sum" if agg == "sum" else agg
        kobj = next(x for x in group.keys if x.name == kname)
        need = tuple(sorted(set(key_caps(kobj)) | set(MEASURES[m][1])))
        out.append(dict(name=name, family={"sd": "consistency", "delta": "delta"}.get(agg, group.family),
                        key=kname, measure=m, agg=agg, decay=d, capabilities=need,
                        since_2014=group.since_2014 and d == "all",
                        description=f"{what} of {m} over past {group.history} runs matching key {kname}, decay {d}"))
    return out


# ---- the runner's run sequence: last run, days since, change events ----

SEQ_TBL = "seq_rnr"
SEQ_CHUNKS = 8
LAST_K = 3
# last-run measures (races): name -> capabilities
LAST_MEASURES = {"nfp": (), "place": (), "time_rel": (), "early_rel": ("sectionals",), "late_rel": ("sectionals",),
                 "pos_gain": ("sectionals",), "behind_s": (), "slow": (),
                 "speed_par": (), "early_speed_par": ("sectionals",), "lap_speed": ("sectionals",)}
BEST_K = 6                                 # best / mean of the last races' speed_par
BEST_MEASURES = {"speed_par": (), "early_speed_par": ("sectionals",), "lap_speed": ("sectionals",)}
# last race's comment measures (E3)
LAST1_COMMENT = ("tr_any", "tr_early", "tr_late", "tr_severe", "break_slow", "led_early", "line_pos", "clear_run",
                 "fin_strong", "hand_timed")
# streams: name -> (history filter on the joined row, key columns); all keyed on the runner first
SEQ_STREAMS = {
    "race": (RACE, (RNR,)), "run": ("TRUE", (RNR,)), "trial": ("race_kind = 'trial'", (RNR,)),
    "win": (f"{RACE} AND place < 2", (RNR,)), "trk": (RACE, (RNR, TRK)), "trk_dst": (RACE, (RNR, TRK, DST)),
    "trp": (RACE, (RNR, TRP)), "grd": (RACE, (RNR, GRD)),
}
STREAM_CAPS = {"trp": ("start",)}


def seq_features(caps):
    """(name, family, capabilities, description) of the sequence features the source supports, and skipped."""
    out, skipped = [], []

    def add(name, family, need, desc):
        miss = set(need) - caps
        (skipped.append((name, miss)) if miss else out.append((name, family, tuple(sorted(need)), desc)))
    for r in range(1, LAST_K + 1):
        for m, need in LAST_MEASURES.items():
            add(f"lst{r}__{m}", "last_run", need, f"{m} of the runner's {r}-th last race")
    add("lst1__trap", "last_run", ("start",), "trap of the last race")
    add("lst1__dist_change", "last_run", (), "today's distance minus the last race's (m)")
    add("lst1__same_trk", "last_run", (), "last race at today's track")
    add("lst1__same_grd", "last_run", (), "last race in today's grade")
    add("lst1__same_trp", "last_run", ("start",), "last race from today's trap")
    add("lst_any__trial", "last_run", (), "the last run of any kind was a trial")
    for m, need in BEST_MEASURES.items():
        add(f"best{BEST_K}__{m}", "speed", need, f"best {m} of the last {BEST_K} races")
        add(f"mean3__{m}", "speed", need, f"mean {m} of the last 3 races (those with a value)")
    add(f"ds__best{BEST_K}_speed_par", "days_since", (), f"days since the best speed_par of the last {BEST_K} races")
    add("lst_trl__speed_par", "trials", (), "speed_par of the last trial, adjusted to the race scale (TRIAL_SPEED_PAR_OFFSET)")
    for m in LAST1_COMMENT:
        add(f"lst1__{m}", "comments", ("comments",), f"{m} in the last race's comment (NULL: no comment)")
    for s in SEQ_STREAMS:
        add(f"ds__{s}", "days_since", STREAM_CAPS.get(s, ()), f"days since the last {s} run (stream {s})")
    add("gap__1_2", "delta", (), "days between the last and second-last races")
    add("gap__2_3", "delta", (), "days between the second- and third-last races")
    add("trl__since_race", "trials", (), "trials since the last race (all trials if none)")
    add("chg__debut", "change", (), "no earlier race")
    add("chg__new_trainer", "change", ("conn.trainer",), "trainer differs from the last run's (any kind)")
    add("chg__first_trk", "change", (), "has raced, but never at today's track")
    add("chg__first_trk_dst", "change", (), "has raced, but never at today's track and distance")
    add("chg__first_grd", "change", (), "has raced, but never in today's grade")
    add("chg__ds_season", "change", ("season",), "days since the bitch's last season (season_status Season)")
    return out, skipped


def compute_seq(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    feats_def, skipped = seq_features(caps)
    wanted = {f[0] for f in feats_def}
    k_hist = ", ".join(f"CASE WHEN {flt} THEN {_key_sql(cols)} ELSE -1 END AS k_{s}"
                       for s, (flt, cols) in SEQ_STREAMS.items())
    k_tgt = ", ".join(f"{_key_sql(cols)} AS k_{s}" for s, (flt, cols) in SEQ_STREAMS.items())
    lm = ", ".join(f"{MEASURES[m][0] if m in MEASURES else m} AS m_{m}" for m in LAST_MEASURES)
    lm += f", {MEASURES['speed_par_trl'][0]} AS m_speed_par_trl"
    lm += "".join(f", {m}::DOUBLE AS c_{m}" for m in LAST1_COMMENT) if "comments" in caps else ""
    anchor = f"coalesce(runner_id, 0) % {SEQ_CHUNKS}"
    out_ids, out_feats = [], []
    for c in range(SEQ_CHUNKS):
        h = _fetch(con, f"""SELECT (race_date - {DAY0})::INTEGER AS day, event_seq, race_kind = 'race' AS is_race,
                                   race_kind = 'trial' AS is_trial, {lm}, start_pos, distance_m, venue_id, grade_raw,
                                   trainer_id, {k_hist}
                            FROM {_history_sql(events, runs)} WHERE {anchor} = {c}
                            ORDER BY event_seq, runner_id""")
        t = _fetch(con, f"""SELECT source, race_id, runner_id, (race_date - {DAY0})::INTEGER AS day, start_pos,
                                   distance_m, venue_id, grade_raw, trainer_id,
                                   CASE WHEN season_status = 'Season' AND season_date < race_date
                                        THEN (race_date - season_date)::DOUBLE END AS ds_season, {k_tgt}
                            FROM {_targets_sql(events)} WHERE race_kind = 'race' AND {anchor} = {c}{_ids_sql(race_ids)}
                            ORDER BY race_id, runner_id""")
        nt = len(t["race_id"])
        if nt == 0:
            continue
        hday, tday = h["day"].astype(np.int64), t["day"].astype(np.int64)
        hseq = h["event_seq"].astype(np.int64)
        last = {}
        for s in SEQ_STREAMS:
            ev = K.stream(_num(h[f"k_{s}"]).astype(np.int64), hday, hseq, _num(t[f"k_{s}"]).astype(np.int64), tday)
            k = BEST_K if s == "race" else LAST_K if s == "run" else 1
            idx = np.empty((nt, k), np.int64)
            K.last_k(ev[0], ev[2], ev[3], k, idx)
            last[s] = idx

        def gather(col, idx, fill=np.nan):
            v = h[col] if len(hday) else np.zeros(0)
            v = np.array(_objects(v), dtype=object) if v.dtype.kind == "O" else _num(v).astype(np.float64)
            out = np.full(idx.shape[0], fill, dtype=v.dtype if v.dtype.kind == "O" else np.float64)
            ok = idx >= 0
            out[ok] = v[idx[ok]]
            return out

        f = {}
        for r in range(LAST_K):
            for m in LAST_MEASURES:
                f[f"lst{r + 1}__{m}"] = gather(f"m_{m}", last["race"][:, r])
        i1 = last["race"][:, 0]
        has = i1 >= 0

        def flag(cond, ok):
            return np.where(ok, cond.astype(np.float64), np.nan)
        f["lst1__trap"] = gather("start_pos", i1)
        f["lst1__dist_change"] = _num(t["distance_m"]).astype(np.float64) - gather("distance_m", i1)
        f["lst1__same_trk"] = flag(gather("venue_id", i1) == _num(t["venue_id"]).astype(np.float64), has)
        g_last = gather("grade_raw", i1, fill=None)
        g_now = _objects(t["grade_raw"])
        f["lst1__same_grd"] = flag(np.array([a is not None and a == b for a, b in zip(g_last, g_now)], bool), has)
        f["lst1__same_trp"] = flag(gather("start_pos", i1) == _num(t["start_pos"]).astype(np.float64), has)
        f["lst_any__trial"] = flag(gather("is_trial", last["run"][:, 0]) == 1, last["run"][:, 0] >= 0)
        for m in BEST_MEASURES:
            vals = np.column_stack([gather(f"m_{m}", last["race"][:, r]) for r in range(BEST_K)])
            ok = ~np.isnan(vals)
            any_ok = ok.any(1)
            f[f"best{BEST_K}__{m}"] = np.where(any_ok, np.nanmax(np.where(ok, vals, -np.inf), 1), np.nan)
            ok3 = ok[:, :3]
            n3 = ok3.sum(1)
            f[f"mean3__{m}"] = np.where(n3 > 0, np.where(ok3, vals[:, :3], 0).sum(1) / np.maximum(n3, 1), np.nan)
            if m == "speed_par":
                arg = np.argmax(np.where(ok, vals, -np.inf), 1)
                best_idx = last["race"][np.arange(nt), arg]
                f[f"ds__best{BEST_K}_speed_par"] = np.where(any_ok, tday - gather("day", best_idx), np.nan)
        f["lst_trl__speed_par"] = gather("m_speed_par_trl", last["trial"][:, 0])
        if "comments" in caps:
            for m in LAST1_COMMENT:
                f[f"lst1__{m}"] = gather(f"c_{m}", i1)
        for s in SEQ_STREAMS:
            f[f"ds__{s}"] = tday - gather("day", last[s][:, 0])
        d1, d2, d3 = (gather("day", last["race"][:, r]) for r in range(3))
        f["gap__1_2"], f["gap__2_3"] = d1 - d2, d2 - d3
        ev = K.stream(_num(h["k_run"]).astype(np.int64), hday, hseq, _num(t["k_run"]).astype(np.int64), tday)
        cnt = np.empty(nt, np.int64)
        K.count_since(ev[0], ev[2], ev[3], np.asarray(h["is_race"], bool), np.asarray(h["is_trial"], bool), cnt)
        f["trl__since_race"] = cnt.astype(np.float64)
        f["chg__debut"] = (~has).astype(np.float64)
        tr_last = gather("trainer_id", last["run"][:, 0])
        tr_now = _num(t["trainer_id"]).astype(np.float64)
        f["chg__new_trainer"] = flag(tr_last != tr_now, ~np.isnan(tr_last) & ~np.isnan(tr_now))
        f["chg__first_trk"] = flag(last["trk"][:, 0] < 0, has)
        f["chg__first_trk_dst"] = flag(last["trk_dst"][:, 0] < 0, has)
        f["chg__first_grd"] = flag(last["grd"][:, 0] < 0, has)
        f["chg__ds_season"] = _num(t["ds_season"]).astype(np.float64)
        f = {n: v for n, v in f.items() if n in wanted}
        ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
        if on_chunk:
            on_chunk(ids, f)
        else:
            out_ids.append(ids)
            out_feats.append(f)
    if on_chunk or not out_ids:
        return ({}, {}, skipped) if not on_chunk else (None, None, skipped)
    ids = {c: np.concatenate([x[c] for x in out_ids]) for c in out_ids[0]}
    feats = {n: np.concatenate([x[n] for x in out_feats]) for n in out_feats[0]}
    return ids, feats, skipped


def seq_catalog(caps):
    out, _ = seq_features(caps)
    return [dict(name=n, family=fam, key="rnr", agg="last", capabilities=need, description=desc)
            for n, fam, need, desc in out]


# ---- race-level geometry (geo.race): the same for every runner of a race ----

GEO_TBL = "ctx_geo"
GEO_FEATURES = {
    "geo__lap_m": ("lap_m", "lap length used (m): published or fitted (varlab.geometry)"),
    "geo__laps": ("laps", "distance / lap"),
    "geo__n_bends": ("n_bends::DOUBLE", "bends (published, else floor(4 x distance / lap))"),
    "geo__x_early_m": ("x_early_m", "distance covered by the away time (distance - lap)"),
    "geo__run_to_bend_m": ("run_to_bend_m", "published run to the first bend (m), for the distance or the track"),
    "geo__hare_outside": ("CASE hare WHEN 'outside' THEN 1.0 WHEN 'inside' THEN 0.0 END", "outside hare (1) / inside (0)"),
    "geo__lap_fitted": ("CASE WHEN lap_source LIKE 'fitted%' THEN 1.0 WHEN lap_source IS NOT NULL THEN 0.0 END",
                        "the lap length is fitted from away times, not published"),
}


def compute_geo(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    cols = ", ".join(f"({sql})::DOUBLE AS {n}" for n, (sql, _) in GEO_FEATURES.items())
    d = _fetch(con, f"""SELECT e.source, e.race_id, e.runner_id, {cols}
                        FROM {events} e LEFT JOIN geo.race g USING (race_id)
                        WHERE e.race_kind = 'race'{_ids_sql(race_ids).replace('race_id', 'e.race_id')}
                        ORDER BY e.race_id, e.runner_id""")
    if len(d["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    ids = {k: d[k] for k in ("source", "race_id", "runner_id")}
    feats = {n: _num(d[n]).astype(np.float64) for n in GEO_FEATURES}
    if on_chunk:
        on_chunk(ids, feats)
        return None, None, []
    return ids, feats, []


def geo_catalog(caps):
    return [dict(name=n, family="geometry", key="race", agg="value", description=desc)
            for n, (_, desc) in GEO_FEATURES.items()]


# ---- build and harness entry points ----

def tables():
    return [g.tbl for g in GROUPS] + [SEQ_TBL, GEO_TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    if tbl == SEQ_TBL:
        return compute_seq(con, events, runs, race_ids, caps, on_chunk)
    if tbl == GEO_TBL:
        return compute_geo(con, events, runs, race_ids, caps, on_chunk)
    return compute_group(con, GROUP_BY_TBL[tbl], events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    if tbl == GEO_TBL:
        return geo_catalog(caps)
    return seq_catalog(caps) if tbl == SEQ_TBL else catalog_entries(GROUP_BY_TBL[tbl], caps)


def harness_fn(tbl, caps):
    """fn(con, inputs, race_ids) for asat.check: rows (race_id, runner_id, values...) with NaN as None."""
    def fn(con, inp, race_ids):
        ids, feats, _ = compute(con, tbl, inp.events, inp.runs, race_ids, caps)
        if not ids:
            return []
        names = sorted(feats)
        cols = [np.asarray(feats[n], np.float32).tolist() for n in names]
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if v != v else v for v in (c[i] for c in cols)]) for i in range(len(ids["race_id"]))]
    return fn
