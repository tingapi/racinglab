"""E13 prototype: change-of-circumstance variables (cc__*), for every declared race entry (tools/change).

As-at: everything comes from races of earlier days, plus what is declared for the race itself (track, distance, grade,
trap, trainer). Today's weight is a result (docs/DECISIONS.md 2026-12-16) and is never read. The grade level reads
E9's incoming rating (feat.bayes_speed, as-at by E9's own harness) only for races joined to `events` rows of earlier
days, and today's own rating for rating_vs_grade.

Parts (PARTS):
  grade     a numeric level per track x grade: decayed (365 d) mean incoming E9 rating of the runners in its races,
            shrunk to a prior (the track's letter level + a class-number slope per letter, itself shrunk to the
            letter x class level over all tracks); its step from the last race(s), the class-number step within a
            track and letter, rating vs grade, track level, open / handicap / hurdle / inter-track
  distance  ratio to the last race, band (sprint / standard / stayer / marathon) and its step, against the dog's
            usual distance, runs and first time at the band, the dog's figure at the band against its overall
  trap      move from the last race, against its usual trap, zone (1-2 / 3-4 / 5+) change, first time from the trap
  weight    past races and trials only (weights outside 15-50 kg are typos or 0 = missing): last weight against
            the dog's usual, last step, slope, spread
  trainer   runs and days with today's trainer, trainer changes in 365 days, within 3 runs of a new trainer
  multi     changes since the last race, lap and hare-side change of track (hare: outside against not outside, the
            only side the published geometry records)
"""
import numpy as np
import pandas as pd
from numba import njit

DAY0 = "DATE '2000-01-01'"
H_DAY = 365.0                      # half-life (days) of the grade levels and the dog's usual distance / trap / weight
K_CELL, K_TL = 10.0, 20.0          # grade shrinkage: pseudo-races toward the prior, and of the track letter level
K_BAND = 3.0                       # band figure gap shrinkage (runs)
STEP_FLAG = 0.25                   # |level step| counted as a rise / drop (about half a class)
SLOPE_DEFAULT = -0.55              # rating per class number when a letter has too few pairs to fit
TOOK_PART = "('ran', 'dnf', 'disqualified')"
BAND_LETTER = {"D": 0, "A": 1, "B": 1, "S": 2, "E": 3, "M": 3}

PARTS = {
    "grade": ["grd_level", "grd_level_n", "grd_step", "grd_step3", "grd_num_step", "grd_rise", "grd_drop",
              "rating_vs_grade", "track_level", "track_step", "to_open", "from_open",
              "type_open", "type_hp", "type_hurdle", "type_it"],
    "distance": ["dst_ratio", "dst_band", "dst_band_step", "dst_vs_usual", "n_at_band", "first_band", "band_sp_gap"],
    "trap": ["trp_move", "trp_move_abs", "trp_vs_usual", "trp_usual_sd", "zone_change", "first_trp"],
    "weight": ["wt_dev", "wt_step", "wt_slope", "wt_sd"],
    "trainer": ["trn_runs_with", "trn_days_with", "trn_changes_365d", "new_trn_first3"],
    "multi": ["n_changes", "lap_change", "hare_change"],
}
FEATURES = [f"cc__{f}" for v in PARTS.values() for f in v]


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

def load(con, events="canon.event", runs="meas.feat", race_ids=None, speed="feat.bayes_speed"):
    """History rows (races and trials the dog took part in, earlier days of each target by the kernel) and target rows
    (the race entries of `events`: race_ids or all), sorted by dog, day, targets first within a day; plus the race
    table for the grade levels and each venue's lap / hare as at each day."""
    dogs = "" if race_ids is None else (f" AND runner_id IN (SELECT runner_id FROM {events} WHERE race_kind = 'race'"
                                        f"{_ids_sql(race_ids)})")
    cols = """e.race_id, e.runner_id, (e.race_date - {d0})::BIGINT AS day, e.event_seq, e.race_kind = 'race' AS is_race,
              e.venue_id, nullif(e.distance_m, 0) AS distance_m, coalesce(e.grade_raw, '') AS grade_raw, e.start_pos,
              coalesce(e.trainer_id, -1) AS trainer_id""".format(d0=DAY0)
    d = _np(con.execute(f"""
        SELECT * FROM (
          SELECT {cols}, CASE WHEN e.weight_kg BETWEEN 15 AND 50 THEN e.weight_kg END AS weight_kg, r.speed_par_net AS spn, r.lap_m, r.hare, NULL::DOUBLE AS mu, FALSE AS target
          FROM {events} e LEFT JOIN {runs} r USING (race_id, runner_id)
          WHERE e.entry_status IN {TOOK_PART}{dogs}
          UNION ALL
          SELECT {cols}, NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE, NULL::VARCHAR, s.bys__mu, TRUE
          FROM {events} e LEFT JOIN {speed} s USING (race_id, runner_id)
          WHERE e.race_kind = 'race'{_ids_sql(race_ids)})
        ORDER BY runner_id, day, target DESC, event_seq, race_id""").fetchnumpy())
    # races of earlier days for the grade levels: mean incoming E9 rating of the runners that took part
    races = _np(con.execute(f"""
        SELECT e.race_id, any_value(e.venue_id) AS venue_id, any_value(e.grade_raw) AS grade_raw,
               any_value((e.race_date - {DAY0})::BIGINT) AS day, avg(s.bys__mu) AS mu, count(s.bys__mu) AS n
        FROM {events} e JOIN {speed} s USING (race_id, runner_id)
        WHERE e.race_kind = 'race' AND e.entry_status IN {TOOK_PART} AND e.grade_raw IS NOT NULL
        GROUP BY 1 HAVING count(s.bys__mu) >= 2""").fetchnumpy())
    # each target's venue lap and hare as at its day (latest earlier run at the venue)
    venue = _np(con.execute(f"""
        WITH t AS (SELECT DISTINCT venue_id, race_date FROM {events} WHERE race_kind = 'race'{_ids_sql(race_ids)}),
             g AS (SELECT venue_id, race_date, any_value(lap_m) AS lap_m, any_value(hare) AS hare FROM {runs}
                   WHERE lap_m IS NOT NULL GROUP BY 1, 2)
        SELECT t.venue_id, (t.race_date - {DAY0})::BIGINT AS day, g.lap_m, g.hare
        FROM t ASOF LEFT JOIN g ON t.venue_id = g.venue_id AND t.race_date > g.race_date""").fetchnumpy())
    return d, races, venue


# ------------------------------------------------------------------ kernels

@njit(cache=True)
def decayed_query(hkey, hday, hval, qkey, qday, lam):
    """Decayed sum S and weight W of hval over history rows of the same key on earlier days than each query.
    Inputs sorted together by the caller: rows are (key, day, is_query first) ordered; here hkey/hday/hval and
    qkey/qday are merged by sorting keys inside."""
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
        # advance history up to (k, dq - 1)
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
def dog_kernel(dog, day, target, is_race, venue, dist, band, trap, trainer, wt, spn, lap, hare, lam,
               o_last, o_last2, o_last3, out):
    """One pass over rows sorted by (dog, day, target first). For each target row: indices of its last 3 races and the
    distance / trap / weight / trainer features from earlier-day history. out columns: see FEAT_ORDER."""
    n = len(dog)
    racebuf = np.empty(n, np.int64)
    wtbuf = np.empty(n, np.int64)
    i = 0
    while i < n:
        g = dog[i]
        nr = 0
        nw = 0
        # rows of this dog: i .. e-1
        e = i
        while e < n and dog[e] == g:
            e += 1
        # history pointer p: rows [i, p) of earlier days are in the buffers
        p = i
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
                st = 0.0
                st2 = 0.0
                nb = 0
                ntr = 0
                sb = 0.0
                nbs = 0
                sa = 0.0
                nas = 0
                for q in range(nr):
                    r = racebuf[q]
                    f = np.exp(-lam * (day[t] - day[r]))
                    sw += f
                    sd += f * dist[r]
                    st += f * trap[r]
                    st2 += f * trap[r] * trap[r]
                    if band[r] == band[t]:
                        nb += 1
                        if not np.isnan(spn[r]):
                            sb += spn[r]
                            nbs += 1
                    if trap[r] == trap[t]:
                        ntr += 1
                    if not np.isnan(spn[r]):
                        sa += spn[r]
                        nas += 1
                out[t, 2] = dist[t] / (sd / sw) - 1.0 if sd > 0 else np.nan                                   # dst_vs_usual
                out[t, 3] = nb                                                           # n_at_band
                out[t, 4] = 1.0 if nb == 0 else 0.0                                      # first_band
                if nbs > 0 and nas > 0:
                    out[t, 5] = nbs / (nbs + 3.0) * (sb / nbs - sa / nas)                # band_sp_gap
                else:
                    out[t, 5] = 0.0
                out[t, 6] = trap[t] - trap[L]                                            # trp_move
                out[t, 7] = abs(trap[t] - trap[L])                                       # trp_move_abs
                mt = st / sw
                out[t, 8] = trap[t] - mt                                                 # trp_vs_usual
                out[t, 9] = np.sqrt(max(st2 / sw - mt * mt, 0.0))                        # trp_usual_sd
                zt = 0 if trap[t] <= 2 else (1 if trap[t] <= 4 else 2)
                zl = 0 if trap[L] <= 2 else (1 if trap[L] <= 4 else 2)
                out[t, 10] = zt - zl                                                     # zone_change
                out[t, 11] = 1.0 if ntr == 0 else 0.0                                    # first_trp
                # trainer spell (races with a known trainer)
                runs_with = 0
                first_day = day[t]
                changes = 0
                other = False
                prev_tr = trainer[t]
                prev_day = day[t]
                broken = trainer[t] < 0
                for q in range(nr - 1, -1, -1):
                    r = racebuf[q]
                    if trainer[r] < 0:
                        continue
                    if prev_tr >= 0 and trainer[r] != prev_tr:
                        if day[t] - prev_day <= 365:
                            changes += 1
                        broken = True
                        other = True
                    if not broken:
                        runs_with += 1
                        first_day = day[r]
                    prev_tr = trainer[r]
                    prev_day = day[r]
                out[t, 12] = runs_with                                                   # trn_runs_with
                out[t, 13] = day[t] - first_day if runs_with > 0 else 0.0                # trn_days_with
                out[t, 14] = changes                                                     # trn_changes_365d
                out[t, 15] = 1.0 if (runs_with < 3 and other) else 0.0                   # new_trn_first3
                # multi (track part; grade and band added later)
                nchg = 0.0
                if venue[t] != venue[L]:
                    nchg += 1.0
                if zt != zl:
                    nchg += 1.0
                if band[t] != band[L]:
                    nchg += 1.0
                if trainer[t] >= 0 and trainer[L] >= 0 and trainer[t] != trainer[L]:
                    nchg += 1.0
                out[t, 16] = nchg
                out[t, 17] = lap[t] - lap[L] if not (np.isnan(lap[t]) or np.isnan(lap[L])) else np.nan  # lap_change
                out[t, 18] = 1.0 if (hare[t] >= 0 and hare[L] >= 0 and hare[t] != hare[L]) else 0.0     # hare_change
            if nw >= 1:
                W1 = wt[wtbuf[nw - 1]]
                sw = 0.0
                sm = 0.0
                for q in range(nw):
                    r = wtbuf[q]
                    f = np.exp(-lam * (day[t] - day[r]))
                    sw += f
                    sm += f * wt[r]
                out[t, 19] = W1 - sm / sw                                                # wt_dev
                out[t, 20] = W1 - wt[wtbuf[nw - 2]] if nw >= 2 else 0.0                 # wt_step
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
                    out[t, 21] = num / den                                               # wt_slope
                else:
                    out[t, 21] = 0.0
                m = min(nw, 10)
                if m >= 2:
                    ym = 0.0
                    for q in range(m):
                        ym += wt[wtbuf[nw - m + q]]
                    ym /= m
                    v = 0.0
                    for q in range(m):
                        v += (wt[wtbuf[nw - m + q]] - ym) ** 2
                    out[t, 22] = np.sqrt(v / (m - 1))                                    # wt_sd
        i = e


KERNEL_COLS = ["dst_ratio", "dst_band_step", "dst_vs_usual", "n_at_band", "first_band", "band_sp_gap",
               "trp_move", "trp_move_abs", "trp_vs_usual", "trp_usual_sd", "zone_change", "first_trp",
               "trn_runs_with", "trn_days_with", "trn_changes_365d", "new_trn_first3",
               "n_changes", "lap_change", "hare_change", "wt_dev", "wt_step", "wt_slope", "wt_sd"]


# ------------------------------------------------------------------ settings

def band_map(con, events="canon.event", start="2014-01-01", end="2016-12-31"):
    """(venue_id, distance_m) -> band, from the most common grade letter of 2014-2016 races (a constant setting)."""
    rows = con.execute(f"""
        SELECT venue_id, distance_m, regexp_extract(grade_raw, '^[A-Z]+') AS l, count(*) AS n FROM {events}
        WHERE race_kind = 'race' AND race_date BETWEEN DATE '{start}' AND DATE '{end}' GROUP BY ALL""").fetchall()
    best = {}
    for v, dm, letter, n in rows:
        if letter in BAND_LETTER and n > best.get((v, dm), (None, 0))[1]:
            best[(v, dm)] = (BAND_LETTER[letter], n)
    return {k: b for k, (b, _) in best.items()}


def band_of(venue, dist, bmap):
    fall = np.select([np.isnan(dist), dist < 350, dist < 560, dist < 750], [-1, 0, 1, 2], 3)
    return np.array([f if f < 0 else bmap.get((int(v), float(d)), f) for v, d, f in zip(venue, dist, fall)], np.int64)


def fit_slopes(races, start_day, end_day, min_races=30):
    """Rating per class number for each letter: the mean step between neighbouring classes at the same track
    (2015-2016 races; cells with min_races or more)."""
    letter, k = parse_grade(races["grade_raw"])
    df = pd.DataFrame({"v": races["venue_id"], "l": letter, "k": k, "mu": races["mu"], "day": races["day"]})
    df = df[(df.day >= start_day) & (df.day <= end_day) & (df.k >= 0)]
    c = df.groupby(["v", "l", "k"]).agg(mu=("mu", "mean"), n=("mu", "size")).reset_index()
    c = c[c.n >= min_races].sort_values(["v", "l", "k"])
    c["d"] = c.groupby(["v", "l"]).mu.diff()
    c["dk"] = c.groupby(["v", "l"]).k.diff()
    p = c[c.dk == 1].groupby("l").d.agg(["mean", "size"])
    return {str(l): float(r["mean"]) for l, r in p.iterrows() if r["size"] >= 3}


# ------------------------------------------------------------------ features

def grade_levels(races, q_venue, q_grade, q_day, slopes):
    """Level of grade q_grade at q_venue as at q_day (earlier races only) and its evidence (decayed races)."""
    lam = np.log(2) / H_DAY
    hl, hk = parse_grade(races["grade_raw"])
    ql, qk = parse_grade(q_grade)
    sl = lambda L: np.array([slopes.get(x, SLOPE_DEFAULT) for x in L])  # noqa: E731
    hz = races["mu"] - sl(hl) * np.maximum(hk, 0)
    hday = np.asarray(races["day"], np.int64)
    qday = np.asarray(q_day, np.int64)

    def keys(*cols_h, cols_q):
        """Integer keys for history and query rows from columns (ints or strings), shared codes."""
        code_h = np.zeros(len(cols_h[0]), np.int64)
        code_q = np.zeros(len(cols_q[0]), np.int64)
        for ch, cq in zip(cols_h, cols_q):
            c, u = pd.factorize(np.concatenate([np.asarray(ch, object), np.asarray(cq, object)]))
            code_h = code_h * (len(u) + 1) + c[:len(ch)]
            code_q = code_q * (len(u) + 1) + c[len(ch):]
        c, _ = pd.factorize(np.concatenate([code_h, code_q]))
        return c[:len(code_h)].astype(np.int64), c[len(code_h):].astype(np.int64)

    hv = np.asarray(races["venue_id"], np.int64)
    hc, qc = keys(hv, races["grade_raw"], cols_q=(q_venue, q_grade))
    Sc, Wc = decayed_query(hc, hday, races["mu"], qc, qday, lam)
    ht, qt = keys(hv, hl, cols_q=(q_venue, ql))
    St, Wt = decayed_query(ht, hday, hz, qt, qday, lam)
    hg, qg = keys(hl, hk, cols_q=(ql, qk))
    Sg, Wg = decayed_query(hg, hday, races["mu"], qg, qday, lam)
    hA = hl == "A"
    hv2, qv2 = keys(hv[hA], cols_q=(q_venue,))
    Sv, Wv = decayed_query(hv2, hday[hA], hz[hA], qv2, qday, lam)
    glob = 100.0                                   # par on the speed_par scale (a constant: never a mean of the data)
    with np.errstate(invalid="ignore", divide="ignore"):
        lk = np.where(Wg > 0, Sg / np.maximum(Wg, 1e-12), glob)
        tl = np.where(Wt > 0, St / np.maximum(Wt, 1e-12) + sl(ql) * np.maximum(qk, 0), lk)
        prior = (Wt * tl + K_TL * lk) / (Wt + K_TL)
        level = (Sc + K_CELL * prior) / (Wc + K_CELL)
        track = np.where(Wv > 0, Sv / np.maximum(Wv, 1e-12), np.nan)
    return level, Wc, track


def features(d, races, venue, bmap, slopes):
    """cc__* for the target rows of d. Returns ids (race_id, runner_id) and a dict of float arrays."""
    lam = np.log(2) / H_DAY
    n = len(d["runner_id"])
    tgt = np.asarray(d["target"], bool)
    day = np.asarray(d["day"], np.int64)
    dist = np.asarray(d["distance_m"], np.float64)
    ven = np.asarray(d["venue_id"], np.int64)
    trap = np.asarray(d["start_pos"], np.float64)
    trn = np.asarray(d["trainer_id"], np.int64)
    band = band_of(ven, dist, bmap)
    # today's lap / hare: the venue's latest earlier run (history rows carry their own)
    vk = pd.DataFrame({"venue_id": venue["venue_id"], "day": venue["day"], "vlap": venue["lap_m"],
                       "vhare": venue["hare"]})
    key = pd.DataFrame({"venue_id": ven, "day": day}).merge(vk, on=["venue_id", "day"], how="left")
    lap = np.where(tgt, key["vlap"].to_numpy(np.float64), np.asarray(d["lap_m"], np.float64))
    hare_s = np.where(tgt, key["vhare"].to_numpy(object), np.asarray(d["hare"], object))
    # the published geometry records only an outside hare (else blank: inside or unknown): outside against not
    hare = (pd.Series(hare_s, dtype="object") == "outside").astype(np.int64).to_numpy()
    out = np.full((n, len(KERNEL_COLS)), np.nan)
    o1, o2, o3 = (np.full(n, -1, np.int64) for _ in range(3))
    dog_kernel(np.asarray(d["runner_id"], np.int64), day, tgt, np.asarray(d["is_race"], bool), ven, dist, band,
               trap, trn, np.asarray(d["weight_kg"], np.float64), np.asarray(d["spn"], np.float64), lap, hare, lam,
               o1, o2, o3, out)
    t = np.flatnonzero(tgt)
    f = {f"cc__{c}": out[t, j] for j, c in enumerate(KERNEL_COLS)}
    f["cc__dst_band"] = band[t].astype(np.float64)
    # grade: level of today's grade and of the last 3 races' grades, all as at today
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
    f["cc__grd_rise"] = (step > STEP_FLAG).astype(np.float64)
    f["cc__grd_drop"] = (step < -STEP_FLAG).astype(np.float64)
    mu = np.asarray(d["mu"], np.float64)[t]
    f["cc__rating_vs_grade"] = mu - lev[0]
    f["cc__track_level"] = trk[0]
    f["cc__track_step"] = trk[0] - trk[1]
    is_open = lambda L: (L == "OR")  # noqa: E731
    f["cc__to_open"] = (is_open(l_now) & has[0] & ~is_open(l_last)).astype(np.float64)
    f["cc__from_open"] = (~is_open(l_now) & has[0] & is_open(l_last)).astype(np.float64)
    f["cc__type_open"] = is_open(l_now).astype(np.float64)
    f["cc__type_hp"] = (l_now == "HP").astype(np.float64)
    f["cc__type_hurdle"] = np.isin(l_now, ["H", "HD", "HS"]).astype(np.float64)
    f["cc__type_it"] = np.isin(l_now, ["IT", "IV"]).astype(np.float64)
    f["cc__n_changes"] = f["cc__n_changes"] + (np.abs(np.nan_to_num(step)) > STEP_FLAG)
    ids = {"race_id": np.asarray(d["race_id"], np.int64)[t], "runner_id": np.asarray(d["runner_id"], np.int64)[t]}
    return ids, {k: f[k] for k in FEATURES}
