"""E13 change of circumstance (prototype and tests in tools/change, the human 2026-12-16): how today's race differs
from the dog's recent ones, in grade, distance and weight (cc__*, feat.circumstance).

  grade     a numeric level per track x grade: the decayed (half-life H_DAY) mean incoming E9 rating (bys__mu) of the
            runners in its races, shrunk (K_CELL pseudo-races) to a prior: the track's letter level plus a slope per
            class number (SLOPES), itself shrunk (K_TL) to the letter x class level over all tracks (par 100 when
            nothing is known). Today's level and its evidence, the step from the last race and from the last 3, the
            class-number step within a track and letter, rise / drop flags, the dog's rating against the grade, the
            track's level (its A grades) and its step, to / from open races, and the race type (open, handicap,
            hurdle, inter-track).
  distance  ratio to the last race's distance and to the dog's usual (decayed), the band (sprint / standard / stayer /
            marathon: BANDS, the most common grade letter of the track x distance, else metres) and its step, runs and
            first time at the band, and the dog's speed figure at the band against its overall (shrunk, K_BAND runs).
  weight    from earlier races and trials only (weights outside 15-50 kg are typos or 0 = missing): the last weight
            against the dog's usual (decayed), the step since the one before, the slope over the last 5 and the spread
            over the last 10.

As-at: everything comes from the dog's races and trials of earlier days, plus what is declared for the race (track,
distance, grade). Today's weight is a result (docs/DECISIONS.md 2026-12-16) and is never read: a target row carries
none, and weight_kg is an as-at result column. The grade levels read feat.bayes_speed (E9, as-at by its own harness:
bys__mu is the rating before the race), only for races of earlier days, and today's own bys__mu for rating_vs_grade;
so e13 builds after e9. Settings (SLOPES, BANDS) fitted on 2014-2016 by fit() and kept as constants; refit when E9 is
refitted. Tried in the prototype and not adopted: trap, trainer and track (lap, hare) changes (tools/change).
"""
import numpy as np
import pandas as pd
from numba import njit

TBL = "circumstance"
CAPS_WEIGHT = ("weights",)
SPEED = "feat.bayes_speed"
DAY0 = "DATE '2000-01-01'"
H_DAY = 365.0                      # half-life (days) of the grade levels and the dog's usual distance / weight
K_CELL, K_TL = 10.0, 20.0          # grade shrinkage: pseudo-races toward the prior, and of the track letter level
K_BAND = 3.0                       # band figure gap shrinkage (runs)
STEP_FLAG = 0.25                   # |level step| counted as a rise / drop (about half a class)
SLOPE_DEFAULT = -0.55              # rating per class number when a letter has too few pairs to fit
TOOK_PART = "('ran', 'dnf', 'disqualified')"
BAND_LETTER = {"D": 0, "A": 1, "B": 1, "S": 2, "E": 3, "M": 3}
FIT_BANDS = ("2014-01-01", "2016-12-31")
FIT_SLOPES = ("2015-01-01", "2016-12-31")

# fitted (fit(); tools/change/build.py fit, outputs/reports/change/change.json)
SLOPES = {"A": -0.545790647450277, "B": -0.5701350951481756, "D": -1.0418293678729957, "P": -0.6698767996104152,
          "S": -0.5955778300364712}
# (venue_id, distance_m) -> band (0 sprint .. 3 marathon), 2014-2016
BANDS = {(1, 470.0): 1, (1, 590.0): 2, (1, 670.0): 3, (2, 265.0): 0, (2, 480.0): 1, (2, 642.0): 2, (2, 893.0): 3,
         (3, 263.0): 0, (3, 450.0): 1, (3, 485.0): 1, (4, 380.0): 1, (4, 540.0): 2, (4, 714.0): 3, (4, 874.0): 3,
         (5, 275.0): 0, (5, 450.0): 1, (5, 483.0): 1, (7, 258.0): 0, (7, 480.0): 1, (7, 645.0): 2, (8, 238.0): 0,
         (8, 285.0): 0, (8, 415.0): 1, (8, 592.0): 2, (9, 277.0): 0, (9, 428.0): 1, (9, 460.0): 1, (9, 550.0): 2,
         (10, 285.0): 0, (10, 515.0): 1, (10, 695.0): 2, (11, 268.0): 0, (11, 462.0): 1, (11, 650.0): 2,
         (11, 844.0): 3, (12, 264.0): 0, (12, 480.0): 1, (12, 630.0): 2, (12, 684.0): 3, (13, 290.0): 0,
         (13, 480.0): 1, (13, 640.0): 2, (14, 305.0): 0, (14, 480.0): 1, (14, 500.0): 1, (14, 680.0): 2,
         (14, 730.0): 3, (16, 275.0): 0, (16, 285.0): 0, (16, 480.0): 1, (17, 250.0): 0, (17, 420.0): 1,
         (17, 435.0): 1, (17, 620.0): 2, (17, 805.0): 3, (18, 37.0): 1, (18, 450.0): 1, (18, 640.0): 2,
         (19, 400.0): 1, (19, 575.0): 2, (19, 750.0): 3, (20, 300.0): 2, (20, 480.0): 1, (20, 500.0): 1,
         (21, 280.0): 0, (21, 480.0): 1, (21, 500.0): 1, (21, 660.0): 2, (22, 245.0): 0, (22, 435.0): 1,
         (22, 590.0): 2, (23, 375.0): 1, (23, 545.0): 2, (23, 700.0): 3, (24, 261.0): 0, (24, 450.0): 1,
         (24, 640.0): 2, (25, 285.0): 0, (25, 480.0): 1, (25, 685.0): 2, (26, 260.0): 0, (26, 480.0): 1,
         (26, 500.0): 1, (26, 655.0): 2, (26, 906.0): 3, (28, 480.0): 1, (28, 687.0): 2, (29, 277.0): 0,
         (29, 462.0): 1, (29, 659.0): 2, (29, 843.0): 3}

FEATURES = {
    "cc__grd_level": "level of today's track x grade (decayed mean incoming E9 rating of its runners, shrunk to the "
                     "track letter + class prior)",
    "cc__grd_level_n": "decayed races behind cc__grd_level (its evidence)",
    "cc__grd_step": "today's grade level less the last race's grade level (both as at today; + = a harder race)",
    "cc__grd_step3": "today's grade level less the mean level of the last 3 races' grades",
    "cc__grd_num_step": "class-number step from the last race at the same track and letter (+ = up in class, e.g. A3 "
                        "to A2), else 0",
    "cc__grd_rise": "1 if cc__grd_step > 0.25 (about half a class up)",
    "cc__grd_drop": "1 if cc__grd_step < -0.25",
    "cc__rating_vs_grade": "the dog's incoming E9 rating (bys__mu) less today's grade level",
    "cc__track_level": "the track's level (its A grades, on the class-1 scale): how strong its racing is",
    "cc__track_step": "today's track level less the last race's",
    "cc__to_open": "1 if an open race (OR) after a graded one",
    "cc__from_open": "1 if a graded race after an open one",
    "cc__type_open": "1 if an open race (OR)",
    "cc__type_hp": "1 if a handicap (HP)",
    "cc__type_hurdle": "1 if a hurdle race (H, HD, HS)",
    "cc__type_it": "1 if an inter-track race (IT, IV)",
    "cc__dst_ratio": "today's distance / the last race's, less 1",
    "cc__dst_band": "distance band: 0 sprint, 1 standard, 2 stayer, 3 marathon (the track x distance's usual letter)",
    "cc__dst_band_step": "band less the last race's band",
    "cc__dst_vs_usual": "today's distance / the dog's usual (decayed mean of its races), less 1",
    "cc__n_at_band": "earlier races at today's band",
    "cc__first_band": "1 if the first race at today's band",
    "cc__band_sp_gap": "the dog's mean speed figure (speed_par_net) at today's band less its overall, shrunk "
                       "(n / (n + 3))",
    "cc__wt_dev": "last weight (earlier races and trials) less the dog's usual weight (decayed mean), kg",
    "cc__wt_step": "last weight less the one before, kg",
    "cc__wt_slope": "weight trend over the last 5 weighings, kg per run",
    "cc__wt_sd": "s.d. of the last 10 weights, kg",
}
GRADE = [f for f in FEATURES if f.startswith(("cc__grd", "cc__rating", "cc__track", "cc__to_", "cc__from_",
                                              "cc__type"))]
DISTANCE = [f for f in FEATURES if f.startswith(("cc__dst", "cc__n_at", "cc__first_band", "cc__band"))]
WEIGHT = [f for f in FEATURES if f.startswith("cc__wt")]


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids)})"


def _np(d):
    return {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else np.asarray(v)
            for k, v in d.items()}


def parse_grade(g):
    """grade_raw -> (letter, class number or -1)."""
    s = pd.Series(g, dtype="object").fillna("").astype(str)
    letter = s.str.extract(r"^([A-Z]+)")[0].fillna("")
    k = pd.to_numeric(s.str.extract(r"([0-9]+)$")[0], errors="coerce").fillna(-1).astype(np.int64)
    return letter.to_numpy(object), k.to_numpy(np.int64)


# ------------------------------------------------------------------ loading

def load(con, events="canon.event", runs="meas.feat", race_ids=None, speed=SPEED, weights=True):
    """History rows (the races and trials the dog took part in; the kernel uses earlier days only) and target rows
    (the race entries of `events`: race_ids or all; no weight), sorted by dog, day, targets first within a day; and
    the race table for the grade levels (mean incoming E9 rating of the runners)."""
    dogs = "" if race_ids is None else (f" AND runner_id IN (SELECT runner_id FROM {events} WHERE race_kind = 'race'"
                                        f"{_ids_sql(race_ids)})")
    cols = f"""e.source, e.race_id, e.runner_id, (e.race_date - {DAY0})::BIGINT AS day, e.event_seq,
               e.race_kind = 'race' AS is_race, e.venue_id, nullif(e.distance_m, 0) AS distance_m,
               coalesce(e.grade_raw, '') AS grade_raw"""
    wt = "CASE WHEN e.weight_kg BETWEEN 15 AND 50 THEN e.weight_kg END" if weights else "NULL::DOUBLE"
    d = _np(con.execute(f"""
        SELECT * FROM (
          SELECT {cols}, {wt} AS weight_kg, r.speed_par_net AS spn, NULL::DOUBLE AS mu, FALSE AS target
          FROM {events} e LEFT JOIN {runs} r USING (race_id, runner_id)
          WHERE e.entry_status IN {TOOK_PART}{dogs}
          UNION ALL
          SELECT {cols}, NULL::DOUBLE, NULL::DOUBLE, s.bys__mu, TRUE
          FROM {events} e LEFT JOIN {speed} s USING (race_id, runner_id)
          WHERE e.race_kind = 'race'{_ids_sql(race_ids)})
        ORDER BY runner_id, day, target DESC, event_seq, race_id""").fetchnumpy())
    races = _np(con.execute(f"""
        SELECT e.race_id, any_value(e.venue_id) AS venue_id, any_value(e.grade_raw) AS grade_raw,
               any_value((e.race_date - {DAY0})::BIGINT) AS day, avg(s.bys__mu) AS mu, count(s.bys__mu) AS n
        FROM {events} e JOIN {speed} s USING (race_id, runner_id)
        WHERE e.race_kind = 'race' AND e.entry_status IN {TOOK_PART} AND e.grade_raw IS NOT NULL
        GROUP BY 1 HAVING count(s.bys__mu) >= 2""").fetchnumpy())
    return d, races


# ------------------------------------------------------------------ kernels

@njit(cache=True)
def decayed_query(hkey, hday, hval, qkey, qday, lam):
    """Decayed sum S and weight W of hval over the history rows of each query's key on EARLIER days than the query."""
    nh, nq = len(hkey), len(qkey)
    S = np.zeros(nq)
    W = np.zeros(nq)
    oh = np.argsort(hkey * 100000 + hday)
    oq = np.argsort(qkey * 100000 + qday)
    i = 0
    cur_key = -1
    s = 0.0
    w = 0.0
    last = 0
    for jj in range(nq):
        j = oq[jj]
        k, dq = qkey[j], qday[j]
        while i < nh:
            h = oh[i]
            if hkey[h] < k or (hkey[h] == k and hday[h] < dq):
                if hkey[h] != cur_key:
                    cur_key = hkey[h]
                    s = 0.0
                    w = 0.0
                    last = hday[h]
                f = np.exp(-lam * (hday[h] - last))
                s = s * f + hval[h]
                w = w * f + 1.0
                last = hday[h]
                i += 1
            else:
                break
        if cur_key == k:
            f = np.exp(-lam * (dq - last))
            S[j] = s * f
            W[j] = w * f
    return S, W


@njit(cache=True, error_model="numpy")
def dog_kernel(dog, day, target, is_race, dist, band, wt, spn, lam, o_last, o_last2, o_last3, out):
    """One pass over rows sorted by (dog, day, target first). For each target row: its last 3 races of earlier days
    (o_last*) and the distance and weight features from earlier-day history (out columns: KERNEL_COLS)."""
    n = len(dog)
    racebuf = np.empty(n, np.int64)
    wtbuf = np.empty(n, np.int64)
    i = 0
    while i < n:
        g = dog[i]
        nr = 0
        nw = 0
        e = i
        while e < n and dog[e] == g:
            e += 1
        p = i                                    # rows [i, p) of earlier days are in the buffers
        for t in range(i, e):
            if not target[t]:
                continue
            while p < e and day[p] < day[t]:
                if not target[p]:
                    if is_race[p]:
                        racebuf[nr] = p
                        nr += 1
                    if not np.isnan(wt[p]):
                        wtbuf[nw] = p
                        nw += 1
                p += 1
            o_last[t] = racebuf[nr - 1] if nr >= 1 else -1
            o_last2[t] = racebuf[nr - 2] if nr >= 2 else -1
            o_last3[t] = racebuf[nr - 3] if nr >= 3 else -1
            if nr >= 1:
                L = racebuf[nr - 1]
                out[t, 0] = dist[t] / dist[L] - 1.0 if dist[L] > 0 else np.nan          # dst_ratio
                out[t, 1] = band[t] - band[L]                                            # dst_band_step
                sw = 0.0
                sd = 0.0
                nb = 0
                sb = 0.0
                nbs = 0
                sa = 0.0
                nas = 0
                for q in range(nr):
                    r = racebuf[q]
                    if not np.isnan(dist[r]):
                        f = np.exp(-lam * (day[t] - day[r]))
                        sw += f
                        sd += f * dist[r]
                    if band[r] == band[t]:
                        nb += 1
                        if not np.isnan(spn[r]):
                            sb += spn[r]
                            nbs += 1
                    if not np.isnan(spn[r]):
                        sa += spn[r]
                        nas += 1
                out[t, 2] = dist[t] / (sd / sw) - 1.0 if sd > 0 else np.nan              # dst_vs_usual
                out[t, 3] = nb                                                           # n_at_band
                out[t, 4] = 1.0 if nb == 0 else 0.0                                      # first_band
                out[t, 5] = nbs / (nbs + K_BAND) * (sb / nbs - sa / nas) if nbs > 0 else 0.0   # band_sp_gap
            if nw >= 1:
                W1 = wt[wtbuf[nw - 1]]
                sw = 0.0
                sm = 0.0
                for q in range(nw):
                    r = wtbuf[q]
                    f = np.exp(-lam * (day[t] - day[r]))
                    sw += f
                    sm += f * wt[r]
                out[t, 6] = W1 - sm / sw                                                 # wt_dev
                out[t, 7] = W1 - wt[wtbuf[nw - 2]] if nw >= 2 else 0.0                  # wt_step
                m = min(nw, 5)
                if m >= 3:
                    xm = (m - 1) / 2.0
                    ym = 0.0
                    for q in range(m):
                        ym += wt[wtbuf[nw - m + q]]
                    ym /= m
                    num = 0.0
                    den = 0.0
                    for q in range(m):
                        num += (q - xm) * (wt[wtbuf[nw - m + q]] - ym)
                        den += (q - xm) * (q - xm)
                    out[t, 8] = num / den                                                # wt_slope
                else:
                    out[t, 8] = 0.0
                m = min(nw, 10)
                if m >= 2:
                    ym = 0.0
                    for q in range(m):
                        ym += wt[wtbuf[nw - m + q]]
                    ym /= m
                    v = 0.0
                    for q in range(m):
                        v += (wt[wtbuf[nw - m + q]] - ym) ** 2
                    out[t, 9] = np.sqrt(v / (m - 1))                                     # wt_sd
        i = e


KERNEL_COLS = ["dst_ratio", "dst_band_step", "dst_vs_usual", "n_at_band", "first_band", "band_sp_gap",
               "wt_dev", "wt_step", "wt_slope", "wt_sd"]


# ------------------------------------------------------------------ settings

def band_map(con, events="canon.event", start=FIT_BANDS[0], end=FIT_BANDS[1]):
    """(venue_id, distance_m) -> band, from the most common grade letter of the window's races."""
    rows = con.execute(f"""
        SELECT venue_id, distance_m, regexp_extract(grade_raw, '^[A-Z]+') AS l, count(*) AS n FROM {events}
        WHERE race_kind = 'race' AND race_date BETWEEN DATE '{start}' AND DATE '{end}' GROUP BY ALL
        ORDER BY ALL""").fetchall()
    best = {}
    for v, dm, letter, n in rows:
        if letter in BAND_LETTER and n > best.get((v, dm), (None, 0))[1]:
            best[(v, dm)] = (BAND_LETTER[letter], n)
    return {(int(v), float(dm)): b for (v, dm), (b, _) in best.items()}


def band_of(venue, dist, bmap):
    """Band per row: BANDS where the track x distance is known, else by metres (<350, <560, <750, longer); -1 if no
    distance."""
    fall = np.select([np.isnan(dist), dist < 350, dist < 560, dist < 750], [-1, 0, 1, 2], 3)
    return np.array([f if f < 0 else bmap.get((int(v), float(d)), f) for v, d, f in zip(venue, dist, fall)], np.int64)


def fit_slopes(races, start_day, end_day, min_races=30):
    """Rating per class number for each letter: the mean step between neighbouring classes at the same track (cells
    with min_races or more races in the window)."""
    letter, k = parse_grade(races["grade_raw"])
    df = pd.DataFrame({"v": races["venue_id"], "l": letter, "k": k, "mu": races["mu"], "day": races["day"]})
    df = df[(df.day >= start_day) & (df.day <= end_day) & (df.k >= 0)]
    c = df.groupby(["v", "l", "k"]).agg(mu=("mu", "mean"), n=("mu", "size")).reset_index()
    c = c[c.n >= min_races].sort_values(["v", "l", "k"])
    c["d"] = c.groupby(["v", "l"]).mu.diff()
    c["dk"] = c.groupby(["v", "l"]).k.diff()
    p = c[c.dk == 1].groupby("l").d.agg(["mean", "size"])
    return {str(l): float(r["mean"]) for l, r in p.iterrows() if r["size"] >= 3}


def fit(con, events="canon.event", runs="meas.feat", log=print):
    """SLOPES and BANDS from the store (feat.bayes_speed must be built): paste the result into this module."""
    _, races = load(con, events, runs, race_ids=[-1])
    day = lambda s: (pd.Timestamp(s) - pd.Timestamp("2000-01-01")).days  # noqa: E731
    slopes = fit_slopes(races, day(FIT_SLOPES[0]), day(FIT_SLOPES[1]))
    bands = band_map(con, events)
    log(f"  slopes {slopes}; {len(bands)} track x distance bands")
    return slopes, bands


# ------------------------------------------------------------------ features

def _keys(cols_h, cols_q):
    """Shared integer codes for history and query rows of several columns (ints or strings)."""
    code_h = np.zeros(len(cols_h[0]), np.int64)
    code_q = np.zeros(len(cols_q[0]), np.int64)
    for ch, cq in zip(cols_h, cols_q):
        c, u = pd.factorize(np.concatenate([np.asarray(ch, object), np.asarray(cq, object)]))
        code_h = code_h * (len(u) + 1) + c[:len(ch)]
        code_q = code_q * (len(u) + 1) + c[len(ch):]
    c, _ = pd.factorize(np.concatenate([code_h, code_q]))
    return c[:len(code_h)].astype(np.int64), c[len(code_h):].astype(np.int64)


def grade_levels(races, q_venue, q_grade, q_day, slopes):
    """Level of grade q_grade at q_venue as at q_day (races of earlier days only), its evidence, and the track level."""
    lam = np.log(2) / H_DAY
    hl, hk = parse_grade(races["grade_raw"])
    ql, qk = parse_grade(q_grade)
    sl = lambda L: np.array([slopes.get(x, SLOPE_DEFAULT) for x in L], np.float64)  # noqa: E731
    mu = np.asarray(races["mu"], np.float64)
    hz = mu - sl(hl) * np.maximum(hk, 0)
    hday = np.asarray(races["day"], np.int64)
    qday = np.asarray(q_day, np.int64)
    hv = np.asarray(races["venue_id"], np.int64)
    hc, qc = _keys((hv, races["grade_raw"]), (q_venue, q_grade))
    Sc, Wc = decayed_query(hc, hday, mu, qc, qday, lam)
    ht, qt = _keys((hv, hl), (q_venue, ql))
    St, Wt = decayed_query(ht, hday, hz, qt, qday, lam)
    hg, qg = _keys((hl, hk), (ql, qk))
    Sg, Wg = decayed_query(hg, hday, mu, qg, qday, lam)
    hA = hl == "A"
    hv2, qv2 = _keys((hv[hA],), (q_venue,))
    Sv, Wv = decayed_query(hv2, hday[hA], hz[hA], qv2, qday, lam)
    par = 100.0                                    # par on the speed_par scale (a constant: never a mean of the data)
    with np.errstate(invalid="ignore", divide="ignore"):
        lk = np.where(Wg > 0, Sg / np.maximum(Wg, 1e-12), par)
        tl = np.where(Wt > 0, St / np.maximum(Wt, 1e-12) + sl(ql) * np.maximum(qk, 0), lk)
        prior = (Wt * tl + K_TL * lk) / (Wt + K_TL)
        level = (Sc + K_CELL * prior) / (Wc + K_CELL)
        track = np.where(Wv > 0, Sv / np.maximum(Wv, 1e-12), np.nan)
    return level, Wc, track


def features(d, races, bmap=None, slopes=None):
    """cc__* for the target rows of d, sorted by (race_id, runner_id). Returns ids and a dict of float arrays."""
    bmap = BANDS if bmap is None else bmap
    slopes = SLOPES if slopes is None else slopes
    lam = np.log(2) / H_DAY
    n = len(d["runner_id"])
    tgt = np.asarray(d["target"], bool)
    day = np.asarray(d["day"], np.int64)
    dist = np.asarray(d["distance_m"], np.float64)
    ven = np.asarray(d["venue_id"], np.int64)
    band = band_of(ven, dist, bmap)
    out = np.full((n, len(KERNEL_COLS)), np.nan)
    o1, o2, o3 = (np.full(n, -1, np.int64) for _ in range(3))
    dog_kernel(np.asarray(d["runner_id"], np.int64), day, tgt, np.asarray(d["is_race"], bool), dist, band,
               np.asarray(d["weight_kg"], np.float64), np.asarray(d["spn"], np.float64), lam, o1, o2, o3, out)
    t = np.flatnonzero(tgt)
    t = t[np.lexsort((np.asarray(d["runner_id"])[t], np.asarray(d["race_id"])[t]))]
    f = {f"cc__{c}": out[t, j] for j, c in enumerate(KERNEL_COLS)}
    f["cc__dst_band"] = band[t].astype(np.float64)
    # grade: the level of today's grade and of the last 3 races' grades, all as at today
    grade = np.asarray(d["grade_raw"], object)
    qv, qg, qd = [ven[t]], [grade[t]], [day[t]]
    for o in (o1, o2, o3):
        j = o[t]
        ok = j >= 0
        qv.append(np.where(ok, ven[np.maximum(j, 0)], -1))
        qg.append(np.where(ok, grade[np.maximum(j, 0)], ""))
        qd.append(day[t])
    m = len(t)
    lev, wc, trk = grade_levels(races, np.concatenate(qv), np.concatenate(qg), np.concatenate(qd), slopes)
    lev, wc, trk = lev.reshape(4, m), wc.reshape(4, m), trk.reshape(4, m)
    has = [o[t] >= 0 for o in (o1, o2, o3)]
    for k in range(1, 4):
        lev[k][~has[k - 1]] = np.nan
        trk[k][~has[k - 1]] = np.nan
    lev[0][grade[t] == ""] = np.nan
    f["cc__grd_level"] = lev[0]
    f["cc__grd_level_n"] = wc[0]
    step = lev[0] - lev[1]
    f["cc__grd_step"] = step
    with np.errstate(invalid="ignore"):
        n3 = np.isfinite(lev[1:]).sum(0)
        f["cc__grd_step3"] = np.where(n3 > 0, lev[0] - np.nansum(lev[1:], 0) / np.maximum(n3, 1), np.nan)
    l_now, k_now = parse_grade(grade[t])
    j1 = np.maximum(o1[t], 0)
    l_last, k_last = parse_grade(np.where(has[0], grade[j1], ""))
    same = has[0] & (ven[j1] == ven[t]) & (l_now == l_last) & (k_now >= 0) & (k_last >= 0)
    f["cc__grd_num_step"] = np.where(same, k_last - k_now, 0).astype(np.float64)
    with np.errstate(invalid="ignore"):
        f["cc__grd_rise"] = (step > STEP_FLAG).astype(np.float64)
        f["cc__grd_drop"] = (step < -STEP_FLAG).astype(np.float64)
    f["cc__rating_vs_grade"] = np.asarray(d["mu"], np.float64)[t] - lev[0]
    f["cc__track_level"] = trk[0]
    f["cc__track_step"] = trk[0] - trk[1]
    is_open = l_now == "OR"
    was_open = l_last == "OR"
    f["cc__to_open"] = (is_open & has[0] & ~was_open).astype(np.float64)
    f["cc__from_open"] = (~is_open & has[0] & was_open).astype(np.float64)
    f["cc__type_open"] = is_open.astype(np.float64)
    f["cc__type_hp"] = (l_now == "HP").astype(np.float64)
    f["cc__type_hurdle"] = np.isin(l_now, ["H", "HD", "HS"]).astype(np.float64)
    f["cc__type_it"] = np.isin(l_now, ["IT", "IV"]).astype(np.float64)
    ids = {"source": np.asarray(d["source"], object)[t], "race_id": np.asarray(d["race_id"], np.int64)[t],
           "runner_id": np.asarray(d["runner_id"], np.int64)[t]}
    return ids, {k: f[k] for k in FEATURES}


# ---------------------------------------------------------------- entry points

def compute_circumstance(con, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, speed=SPEED):
    weights = not (set(CAPS_WEIGHT) - set(caps))
    skipped = [] if weights else [("cc__wt_*", set(CAPS_WEIGHT))]
    sch, tb = speed.split(".")
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
                       [sch, tb]).fetchone()[0]:
        skipped = [("cc__*", {"E9 (" + speed + ")"})]                 # no E9 ratings for this source
        return (None, None, skipped) if on_chunk else ({}, {}, skipped)
    d, races = load(con, events, runs, race_ids, speed, weights)
    ids, out = features(d, races)
    if not weights:
        out = {k: v for k, v in out.items() if k not in WEIGHT}
    if len(ids["race_id"]) == 0:
        return (None, None, skipped) if on_chunk else ({}, {}, skipped)
    if on_chunk:
        on_chunk(ids, out)
        return None, None, skipped
    return ids, out, skipped


def tables():
    return [TBL]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    return compute_circumstance(con, events, runs, race_ids, caps, on_chunk)


def catalog(tbl, caps):
    weights = not (set(CAPS_WEIGHT) - set(caps))
    out = []
    for n, desc in FEATURES.items():
        if n in WEIGHT and not weights:
            continue
        agg = "level" if n in GRADE else ("change" if n in DISTANCE else "trend")
        out.append(dict(name=n, family="change", key="rnr", agg=agg, description=desc,
                        capabilities=CAPS_WEIGHT if n in WEIGHT else ()))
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
