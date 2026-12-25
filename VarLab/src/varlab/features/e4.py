"""E4 field-relative families (docs/PILOT.md step 4): race shape, head to head, match-up.

Today's field is the runners that took part (root CLAUDE.md; store 0.8): canon.event holds only them (screen Q0;
a non-runner is withdrawn before the off, so the field is known before it; DATA_NOTES R2). Inputs about today's runners are their stored as-at features (feat.*: computed only
from earlier days, each verified by the harness), so these families only combine them within the race; the harness
checks that they read nothing else of today's race (results).

Past opponents come from pairs of runners in the same past race (races only, runners that took part): who beat whom
(NFP), NFP and speed_par differences, and each runner's as-at speed_par rating at the time (rnr__speed_par__mean__hl4r).
"""
import numpy as np
import pyarrow as pa

from ..engine import kernels as K
from . import e1

DAY0 = e1.DAY0
SHP_TBL, H2H_TBL, MUP_TBL = "shp", "h2h", "mup"
CHUNKS = 8
RATING = ("hist_speed_par", "rnr__speed_par__mean__hl4r")      # a runner's as-at speed_par rating

# race-shape inputs: (table, feature) -> short name, and the capabilities each needs
SHAPE_IN = {
    "ep": ("hist_speed_par", "rnr__early_speed_par__mean__hl365d", ("sectionals",)),
    "led": ("cmt_rnr", "rnr__led_early__mean__all", ("comments",)),
    "lp": ("cmt_rnr", "rnr__line_pos__mean__all", ("comments",)),
    "slow": ("cmt_rnr", "rnr__break_slow__mean__hl365d", ("comments",)),
    "tre": ("cmt_rnr", "rnr__tr_early__mean__hl365d", ("comments",)),
    "gapq": ("speed_par_q", "rnr__speed_par_clean_minus_speed_par_traffic__gap__all", ("comments",)),
    "speed_par": RATING + ((),),
}
EP_SCALE = 2.0      # early-speed_par points: two runners within about this reach the first bend together


def _ids_sql(race_ids, col="race_id"):
    if race_ids is None:
        return ""
    return f" AND {col} IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


def _has_table(con, tbl):
    return con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'feat' AND table_name = ?",
                       [tbl]).fetchone()[0] > 0


# ---------------------------------------------------------------- race shape

SHAPE_FEATURES = {
    "shp__ep_rank": ("ep", "rank of my early pace in the field, 0 = fastest, 1 = slowest"),
    "shp__ep_z": ("ep", "my early pace against the field (z-score)"),
    "shp__ep_gap_best_other": ("ep", "my early pace minus the best of the others"),
    "shp__n_faster_inside": ("ep", "runners drawn inside me with more early pace"),
    "shp__n_faster_outside": ("ep", "runners drawn outside me with more early pace"),
    "shp__led_rank": ("led", "rank of my early-lead share in the field, 0 = highest"),
    "shp__style_vs_draw": ("lp", "my usual line (0 rails .. 2 wide) minus my draw's position (0 inside .. 2 outside)"),
    "shp__in_nb_lp": ("lp", "usual line of my inside neighbour (nearest occupied trap inside)"),
    "shp__out_nb_lp": ("lp", "usual line of my outside neighbour"),
    "shp__in_nb_ep_diff": ("ep", "inside neighbour's early pace minus mine"),
    "shp__out_nb_ep_diff": ("ep", "outside neighbour's early pace minus mine"),
    "shp__in_nb_slow": ("slow", "inside neighbour's slow-away share"),
    "shp__crowd_risk": ("lp", "crossing risk with my neighbours: inside line > outside line, weighted by how close "
                              "their early pace is and by 1 / trap gap"),
    "shp__race_crowd": ("lp", "the race's total crossing risk over adjacent pairs"),
    "shp__risk_x_traffic_loss": ("gapq", "crowd risk x my clean-minus-traffic speed_par gap"),
    "shp__risk_x_early_trouble": ("tre", "crowd risk x my early-trouble share"),
    "shp__speed_par_rank": ("speed_par", "rank of my speed_par rating in the field, 0 = best"),
    "shp__speed_par_gap_best_other": ("speed_par", "my speed_par rating minus the best of the others"),
}


def _shape_caps(name):
    return SHAPE_IN[SHAPE_FEATURES[name][0]][2]


def _field(con, events, race_ids, caps):
    ins = {k: v for k, v in SHAPE_IN.items() if set(v[2]) <= caps and _has_table(con, v[0])}
    tbls = sorted({v[0] for v in ins.values()})
    cols = ", ".join(f't_{v[0]}."{v[1]}" AS {k}' for k, v in ins.items())
    joins = " ".join(f"LEFT JOIN feat.{t} t_{t} ON t_{t}.race_id = e.race_id AND t_{t}.runner_id = e.runner_id"
                     for t in tbls)
    d = con.execute(f"""SELECT e.source, e.race_id, e.runner_id, e.start_pos{', ' + cols if cols else ''}
                        FROM {events} e {joins}
                        WHERE e.race_kind = 'race'{_ids_sql(race_ids, 'e.race_id')}
                        ORDER BY e.race_id, e.start_pos, e.runner_id""").fetchnumpy()
    out = {}
    for k, v in d.items():
        out[k] = v.filled(np.nan) if np.ma.isMaskedArray(v) and v.dtype.kind == "f" else \
            (v.filled(-1) if np.ma.isMaskedArray(v) else v)
    return out, set(ins)


def _rank01(v, race, starts, higher_better=True):
    """Within-race rank scaled 0 (best) .. 1 (worst); NaN where v is NaN or the race has < 2 values.
    Ties keep row order (rows are sorted by race, trap, runner). `race` is each row's race index (0..), contiguous."""
    n = len(v)
    ok = ~np.isnan(v)
    key = np.where(ok, -v if higher_better else v, np.inf)
    order = np.lexsort((np.arange(n), key, race))
    rank = np.empty(n)
    rank[order] = np.arange(n) - starts[race[order]]
    m = np.bincount(race, weights=ok, minlength=len(starts))[race]
    return np.where(ok & (m >= 2), rank / np.where(m >= 2, m - 1, 1), np.nan)


def _race_max(v, race, nr):
    """Per race: max of the non-NaN values (-inf if none)."""
    out = np.full(nr, -np.inf)
    np.maximum.at(out, race, np.where(np.isnan(v), -np.inf, v))
    return out


def _best_other(v, race, nr):
    """For each row, the max of the other rows' non-NaN values in its race (NaN if none)."""
    top = _race_max(v, race, nr)
    is_top = v == top[race]                                           # False where v is NaN
    n_top = np.bincount(race, weights=is_top, minlength=nr)
    second = _race_max(np.where(is_top, np.nan, v), race, nr)        # max below the top
    out = np.where(is_top & (n_top[race] == 1), second[race], top[race])
    return np.where(np.isneginf(out), np.nan, out)


def _mean_std(v, race, nr):
    """Per-race mean and population sd of the non-NaN values (NaN if none); sd is exactly 0 when all are equal."""
    ok = ~np.isnan(v)
    x = np.where(ok, v, 0.0)
    cnt = np.bincount(race, weights=ok, minlength=nr)
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = np.bincount(race, weights=x, minlength=nr) / cnt
        dev = np.where(ok, v - mu[race], 0.0)
        sd = np.sqrt(np.bincount(race, weights=dev * dev, minlength=nr) / cnt)
    lo = -_race_max(-v, race, nr)
    sd = np.where(lo == _race_max(v, race, nr), 0.0, sd)               # all equal (or one value)
    return np.where(cnt > 0, mu, np.nan), np.where(cnt > 0, sd, np.nan)


def _shape_values(race, trap, g):
    """The race-shape features from the field arrays: rows sorted by race, trap, runner; `race` the row's race index
    (0.., contiguous); `trap` the draw (NaN = unknown, so not an occupied trap); g the inputs by short name."""
    n = len(race)
    nr = int(race[-1]) + 1 if n else 0
    starts = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]) if n else np.zeros(0, np.int64)
    f = {}
    ep, lp, slow = g["ep"], g["lp"], g["slow"]
    f["shp__ep_rank"] = _rank01(ep, race, starts)
    mu, sd = _mean_std(ep, race, nr)
    mu, sd = mu[race], sd[race]
    with np.errstate(invalid="ignore"):
        f["shp__ep_z"] = np.where(sd > 0, (ep - mu) / np.where(sd > 0, sd, 1), np.nan)
    f["shp__ep_gap_best_other"] = ep - _best_other(ep, race, nr)
    f["shp__led_rank"] = _rank01(g["led"], race, starts)
    f["shp__speed_par_rank"] = _rank01(g["speed_par"], race, starts)
    f["shp__speed_par_gap_best_other"] = g["speed_par"] - _best_other(g["speed_par"], race, nr)

    # occupied traps, in trap order within each race: neighbours are the adjacent rows of the same race
    ok_t = ~np.isnan(trap)
    occ = np.lexsort((np.arange(n), np.where(ok_t, trap, np.inf), race))
    occ = occ[ok_t[occ]]
    r_occ = race[occ]
    n_occ = np.bincount(r_occ, minlength=nr)
    a, b = occ[:-1], occ[1:]                                          # a inside, b outside
    adj = r_occ[:-1] == r_occ[1:]
    with np.errstate(invalid="ignore"):
        gap = np.maximum(trap[b] - trap[a], 1.0)
        close = np.exp(-np.abs(ep[a] - ep[b]) / EP_SCALE)
        pr = np.maximum(0.0, lp[a] - lp[b]) * close / gap             # NaN if either line or pace is unknown
    pr = np.where(adj, pr, np.nan)
    has_pr = adj & ~np.isnan(pr)
    tot = np.bincount(r_occ[:-1][has_pr], weights=pr[has_pr], minlength=nr)
    tot = np.where(np.bincount(r_occ[:-1][has_pr], minlength=nr) > 0, tot, np.nan)

    in_lp, out_lp, in_ep, out_ep, in_slow = (np.full(n, np.nan) for _ in range(5))
    j_in, i_nb = b[adj], a[adj]                                       # row j and its inside neighbour
    in_lp[j_in], in_ep[j_in], in_slow[j_in] = lp[i_nb], ep[i_nb] - ep[j_in], slow[i_nb]
    j_out, o_nb = a[adj], b[adj]                                      # row j and its outside neighbour
    out_lp[j_out], out_ep[j_out] = lp[o_nb], ep[o_nb] - ep[j_out]

    parts = np.zeros(n)
    n_parts = np.zeros(n)
    hp = has_pr
    np.add.at(parts, b[hp], pr[hp])
    np.add.at(parts, a[hp], pr[hp])
    np.add.at(n_parts, b[hp], 1)
    np.add.at(n_parts, a[hp], 1)
    risk = np.full(n, np.nan)
    risk[occ] = np.where(n_parts[occ] > 0, parts[occ], np.where(n_occ[r_occ] == 1, 0.0, np.nan))
    race_risk = np.full(n, np.nan)
    race_risk[occ] = tot[r_occ]

    tmax = _race_max(np.where(ok_t, trap, np.nan), race, nr)
    draw = np.full(n, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        dv = lp[occ] - 2.0 * (trap[occ] - 1) / (tmax[r_occ] - 1)
    draw[occ] = np.where((tmax[r_occ] > 1) & ~np.isnan(lp[occ]), dv, np.nan)

    # faster dogs inside / outside: compare each occupied runner with those k places further out in the race
    nfi, nfo = np.zeros(n), np.zeros(n)
    for k in range(1, int(n_occ.max()) if nr else 1):
        lo_, hi_ = occ[:-k], occ[k:]                                  # lo_ is k places inside hi_
        same = r_occ[:-k] == r_occ[k:]
        strict = same & (trap[lo_] < trap[hi_])
        with np.errstate(invalid="ignore"):
            np.add.at(nfi, hi_[strict & (ep[lo_] > ep[hi_])], 1)      # a faster dog drawn inside hi_
            np.add.at(nfo, lo_[strict & (ep[hi_] > ep[lo_])], 1)      # a faster dog drawn outside lo_
    has_ep = np.zeros(n, bool)
    has_ep[occ] = ~np.isnan(ep[occ])
    nfi, nfo = np.where(has_ep, nfi, np.nan), np.where(has_ep, nfo, np.nan)

    f.update({"shp__n_faster_inside": nfi, "shp__n_faster_outside": nfo, "shp__in_nb_lp": in_lp,
              "shp__out_nb_lp": out_lp, "shp__in_nb_ep_diff": in_ep, "shp__out_nb_ep_diff": out_ep,
              "shp__in_nb_slow": in_slow, "shp__crowd_risk": risk, "shp__race_crowd": race_risk,
              "shp__style_vs_draw": draw, "shp__risk_x_traffic_loss": risk * g["gapq"],
              "shp__risk_x_early_trouble": risk * g["tre"]})
    return f


def compute_shape(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    if "start" not in caps:
        return ({}, {}, [(n, {"start"}) for n in SHAPE_FEATURES]) if not on_chunk else (None, None, [])
    d, have = _field(con, events, race_ids, caps)
    n = len(d["race_id"])
    if n == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    rid = d["race_id"]
    race = np.cumsum(np.r_[False, rid[1:] != rid[:-1]])
    nan = np.full(n, np.nan)
    g = {k: d[k].astype(float) if k in have else nan for k in SHAPE_IN}
    f = _shape_values(race, d["start_pos"].astype(float), g)
    wanted, skipped = shape_names(caps)
    f = {k: v for k, v in f.items() if k in wanted}
    ids = {"source": d["source"], "race_id": rid, "runner_id": d["runner_id"]}
    if on_chunk:
        on_chunk(ids, f)
        return None, None, skipped
    return ids, f, skipped


def shape_names(caps):
    ok, skipped = [], []
    for nme in SHAPE_FEATURES:
        need = set(_shape_caps(nme)) | {"start"}
        (ok if need <= caps else skipped).append(nme if need <= caps else (nme, need - caps))
    return ok, skipped


# ---------------------------------------------------------------- pairs: head to head and match-up

H2H_DECAYS = ("all", "hl365d")
MUP_DECAYS = ("hl120d", "hl365d", "all")
MUP_MEASURES = ("run", "opp_rating", "opp_rating_beaten", "opp_rating_lost", "beat_better", "rating_edge")
MUP_PRIOR = {"run": 1.0, "opp_rating": e1.PRIORS["speed_par"], "opp_rating_beaten": e1.PRIORS["speed_par"],
             "opp_rating_lost": e1.PRIORS["speed_par"], "beat_better": 0.25, "rating_edge": 0.0}


def _pairs_sql(events, runs, anchor_mod):
    """Past pairs (i, j) of runners that took part in the same race (races only), with i's view of the meeting."""
    return f"""
        WITH r AS (
            SELECT m.race_id, m.runner_id, m.race_date, m.event_seq, m.nfp, m.speed_par, h."{RATING[1]}" AS rating
            FROM {runs} m LEFT JOIN feat.{RATING[0]} h USING (race_id, runner_id)
            WHERE m.race_kind = 'race' AND m.nfp IS NOT NULL
        )
        SELECT a.runner_id AS i, b.runner_id AS j, (a.race_date - {DAY0})::INTEGER AS day, a.event_seq,
               (a.nfp > b.nfp)::DOUBLE AS beat, a.nfp - b.nfp AS nfp_diff, a.speed_par - b.speed_par AS speed_par_diff,
               b.rating AS opp_rating, CASE WHEN a.nfp > b.nfp THEN b.rating END AS opp_rating_beaten,
               CASE WHEN a.nfp < b.nfp THEN b.rating END AS opp_rating_lost,
               CASE WHEN a.rating IS NOT NULL AND b.rating IS NOT NULL
                    THEN (a.nfp > b.nfp AND b.rating > a.rating)::DOUBLE END AS beat_better,
               a.rating - b.rating AS rating_edge
        FROM r a JOIN r b ON a.race_id = b.race_id AND a.runner_id <> b.runner_id
        WHERE {anchor_mod.format(col='a.runner_id')}
        ORDER BY a.event_seq, a.runner_id, b.runner_id"""


def _f(d, c):
    v = d[c]
    return v.filled(np.nan).astype(np.float64) if np.ma.isMaskedArray(v) else np.asarray(v, np.float64)


def _decayed(h_key, h_day, h_seq, hv, t_key, t_day, decays, prior, k):
    dec = [e1.DECAYS[x] for x in decays]
    ev = K.stream(h_key, h_day, h_seq, t_key, t_day)
    nt, m = len(t_key), hv.shape[1]
    om, ow, osd = (np.empty((nt, len(dec), m), np.float32) for _ in range(3))
    K.decayed(*ev, hv, np.array([x.days for x in dec]), np.array([x.runs for x in dec]),
              np.ascontiguousarray(np.broadcast_to(prior, (nt, len(dec), m)).astype(np.float32)), k, om, ow, osd)
    return om, ow


def compute_pairs(con, kind, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    """kind 'h2h' (today's opponents) or 'mup' (all past opponents)."""
    if not _has_table(con, RATING[0]):
        return ({}, {}, []) if not on_chunk else (None, None, [])
    out_ids, out_feats = [], []
    for c in range(CHUNKS):
        mod = "{col} % " + str(CHUNKS) + " = " + str(c)
        h = con.execute(_pairs_sql(events, runs, mod)).fetchnumpy()
        if kind == "h2h":
            t = con.execute(f"""
                SELECT a.source, a.race_id, a.runner_id AS i, b.runner_id AS j, (a.race_date - {DAY0})::INTEGER AS day
                FROM {events} a JOIN {events} b ON a.race_id = b.race_id AND a.runner_id <> b.runner_id
                WHERE a.race_kind = 'race' AND a.runner_id % {CHUNKS} = {c}{_ids_sql(race_ids, 'a.race_id')}
                ORDER BY a.race_id, a.runner_id, b.runner_id""").fetchnumpy()
        else:
            t = con.execute(f"""
                SELECT source, race_id, runner_id AS i, (race_date - {DAY0})::INTEGER AS day FROM {events}
                WHERE race_kind = 'race' AND runner_id % {CHUNKS} = {c}{_ids_sql(race_ids)}
                ORDER BY race_id, runner_id""").fetchnumpy()
        nt = len(t["race_id"])
        if nt == 0:
            continue
        hday, hseq = np.asarray(h["day"], np.int64), np.asarray(h["event_seq"], np.int64)
        if kind == "h2h":
            pk = lambda i, j: np.asarray(i, np.int64) * 10_000_000_019 + np.asarray(j, np.int64)  # noqa: E731
            hv = np.column_stack([np.ones(len(hday)), _f(h, "beat"), _f(h, "nfp_diff"), _f(h, "speed_par_diff")])
            om, ow = _decayed(pk(h["i"], h["j"]), hday, hseq, hv, pk(t["i"], t["j"]),
                              np.asarray(t["day"], np.int64), H2H_DECAYS, np.zeros(4, np.float32), 0.0)
            # aggregate today's opponents per (race, i)
            rid, ii = np.asarray(t["race_id"]), np.asarray(t["i"])
            starts = np.flatnonzero(np.r_[True, (rid[1:] != rid[:-1]) | (ii[1:] != ii[:-1])])
            feats = {}
            for di, dname in enumerate(H2H_DECAYS):
                w = ow[:, di, 0].astype(np.float64)
                met = (w > 0).astype(float)
                W = np.add.reduceat(w, starts)
                feats[f"h2h__meetings__{dname}"] = W
                feats[f"h2h__opp_met__{dname}"] = np.add.reduceat(met, starts)
                for mi, mname in ((1, "beat_share"), (2, "nfp_diff"), (3, "speed_par_diff")):
                    v = np.nan_to_num(om[:, di, mi].astype(np.float64)) * ow[:, di, mi]
                    wm = ow[:, di, mi].astype(np.float64)
                    S, Wm = np.add.reduceat(v, starts), np.add.reduceat(wm, starts)
                    feats[f"h2h__{mname}__{dname}"] = np.where(Wm > 0, S / np.where(Wm > 0, Wm, 1), np.nan)
            ids = {"source": np.asarray(t["source"])[starts], "race_id": rid[starts], "runner_id": ii[starts]}
        else:
            cols = [c2 for c2 in MUP_MEASURES if c2 != "run"]
            hv = np.column_stack([np.ones(len(hday))] + [_f(h, c2) for c2 in cols])
            prior = np.array([MUP_PRIOR[m] for m in MUP_MEASURES], np.float32)
            om, ow = _decayed(np.asarray(h["i"], np.int64), hday, hseq, hv, np.asarray(t["i"], np.int64),
                              np.asarray(t["day"], np.int64), MUP_DECAYS, prior, e1.SHRINK_K)
            feats = {}
            for di, dname in enumerate(MUP_DECAYS):
                feats[f"mup__opponents__n__{dname}"] = ow[:, di, 0]
                for mi, mname in enumerate(MUP_MEASURES):
                    if mname != "run":
                        feats[f"mup__{mname}__mean__{dname}"] = om[:, di, mi]
            ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["i"]}
        if on_chunk:
            on_chunk(ids, feats)
        else:
            out_ids.append(ids)
            out_feats.append(feats)
    if on_chunk or not out_ids:
        return (None, None, []) if on_chunk else ({}, {}, [])
    ids = {c2: np.concatenate([x[c2] for x in out_ids]) for c2 in out_ids[0]}
    feats = {n: np.concatenate([x[n] for x in out_feats]) for n in out_feats[0]}
    return ids, feats, []


def pair_names(kind):
    if kind == "h2h":
        return [(f"h2h__{m}__{d}", f"{m} against today's opponents in past meetings, decay {d}")
                for d in H2H_DECAYS for m in ("meetings", "opp_met", "beat_share", "nfp_diff", "speed_par_diff")]
    out = []
    for d in MUP_DECAYS:
        out.append((f"mup__opponents__n__{d}", f"past opponents faced (decayed count), decay {d}"))
        out += [(f"mup__{m}__mean__{d}", f"{m} over past opponents (ratings as at the meeting), decay {d}")
                for m in MUP_MEASURES if m != "run"]
    return out


# ---------------------------------------------------------------- entry points

def tables():
    return [SHP_TBL, H2H_TBL, MUP_TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    if tbl == SHP_TBL:
        return compute_shape(con, events, runs, race_ids, caps, on_chunk)
    return compute_pairs(con, tbl, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    if tbl == SHP_TBL:
        ok, _ = shape_names(caps)
        return [dict(name=n, family="race_shape", key="race", agg="field", description=SHAPE_FEATURES[n][1],
                     capabilities=tuple(sorted(set(_shape_caps(n)) | {"start"}))) for n in ok]
    fam = "head_to_head" if tbl == H2H_TBL else "match_up"
    return [dict(name=n, family=fam, key="rnr_pair" if tbl == H2H_TBL else "rnr", agg="pairs", description=desc)
            for n, desc in pair_names(tbl)]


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
