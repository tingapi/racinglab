"""Step 2 of the porting plan: rebuild leading VarLabLegacy columns from DBLab's data and match them value by value
against the store's values on the benchmark rows (docs/LEGACY_DEFINITIONS.md). Research only: outputs in
outputs/legacy_rebuild, nothing is published.

    cache()      one short read of DBLab's model views into outputs/legacy_rebuild/runs.parquet
    target()     the benchmark rows (race_id, dog_id, race_date) and their store values for the rebuilt columns
    then the column builders, and match() for a candidate against the store value.
"""
import json
import time

import numpy as np
import pandas as pd

from ..config import OUTPUTS
from ..inputs import open_stores
from . import varlab as bv

OUT = OUTPUTS / "legacy_rebuild"
LEGACY = OUTPUTS / "legacy_assessment" / "data"


def cache():
    """Every run (races and trials, every status) with its race's fields and the Betfair win prices 60 s before the
    off. One read; the store is closed before anything is computed."""
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("dblab") as inp:
        run, race, bf = (inp.table("dblab", v) for v in ("model.run", "model.race", "model.bf_price"))
        sql = f"""
        SELECT r.race_id, r.race_date, r.track_id, r.race_kind, r.trap, r.dog_id, r.trainer_id, r.owner_group_id,
               r.sire_id, r.dam_id, r.dog_born_month, r.status, r.position, r.dead_heat, r.btn_lengths,
               r.cum_btn_lengths, r.run_time, r.sectional, r.weight_kg, r.sp_decimal, r.prize_won,
               ra.status AS race_status, ra.distance_m, ra.class_raw, ra.race_no, ra.off_time, ra.n_ran,
               ra.prize_total_stated, ra.going_hundredths,
               p.back0 AS bf_back0, p.lay0 AS bf_lay0
        FROM {run} r JOIN {race} ra USING (race_id)
        LEFT JOIN (SELECT race_id, dog_id, back0, lay0 FROM {bf}
                   WHERE exchange = 'BF' AND market = 'WIN' AND point = 'm060') p USING (race_id, dog_id)
        """
        df = inp.con.execute(sql).df()
        prov = inp.provenance()
    df.to_parquet(OUT / "runs.parquet", index=False)
    meta = {"rows": len(df), "seconds": round(time.time() - t0, 1), "provenance": prov}
    (OUT / "cache.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8", newline="")
    return meta


def runs():
    return pd.read_parquet(OUT / "runs.parquet")


def target(columns):
    """The benchmark rows and the store's values of `columns` (float64, NaN = NULL)."""
    d, _ = bv.read_data()
    L = np.load(LEGACY / "L.npy", mmap_mode="r")
    names = list(pd.read_parquet(LEGACY / "catalog.parquet").name)
    t = pd.DataFrame({"race_id": d["race_id"], "dog_id": d["runner_id"]})
    for c in columns:
        t[c] = np.asarray(L[:, names.index(c)], dtype=np.float64)
    return t


def match(t, col, cand, tol=1e-4):
    """Compare a rebuilt column (aligned to t) with the store value: share of rows within tol (relative to 1 or the
    value), correlation, NULL agreement."""
    a, b = t[col].to_numpy(float), np.asarray(cand, float)
    na, nb = np.isnan(a), np.isnan(b)
    both = ~na & ~nb
    close = np.abs(a[both] - b[both]) <= tol * np.maximum(1, np.abs(a[both]))
    return {"column": col, "rows": int(len(a)), "both": int(both.sum()), "store_only": int((~na & nb).sum()),
            "rebuild_only": int((na & ~nb).sum()), "within_tol": round(float(close.mean()), 5) if both.any() else None,
            "corr": round(float(np.corrcoef(a[both], b[both])[0, 1]), 6) if both.sum() > 2 else None,
            "max_abs": float(np.abs(a[both] - b[both]).max()) if both.any() else None}


def day(s):
    """Days since 1899-12-30 (the legacy date number)."""
    return ((pd.to_datetime(s) - pd.Timestamp("1899-12-30")).dt.days).to_numpy()


def history(h, t, keys, val, n=None, agg="sum"):
    """For each target row (keys, race_date), aggregate `val` over the history rows with the same keys and an earlier
    race date. n: half-life in days (None = rw0, unweighted). agg: sum, mea (weighted mean), max, min, count.
    Returns an array aligned to t (NaN where there is no history)."""
    hk = h[keys].copy()
    hk["_d"] = day(h["race_date"])
    hk["_x"] = 1.0 if agg == "count" else h[val].to_numpy(float)
    hk = hk[~np.isnan(hk["_x"].to_numpy())]
    g = hk.groupby(keys, sort=False, dropna=True).ngroup()
    hk = hk.assign(_g=g.to_numpy())
    hk = hk[hk._g >= 0].sort_values(["_g", "_d"], kind="stable")
    tg = t[keys].merge(hk.drop_duplicates(keys)[keys + ["_g"]], on=keys, how="left")["_g"].to_numpy()
    td = day(t["race_date"])
    gid, d, x = hk._g.to_numpy(), hk._d.to_numpy(), hk._x.to_numpy()
    d0 = pd.Series(d).groupby(gid).transform("min").to_numpy()
    if agg in ("max", "min"):
        acc = pd.Series(x).groupby(gid).cummax() if agg == "max" else pd.Series(x).groupby(gid).cummin()
        acc, wsum = acc.to_numpy(), None
    else:
        w = np.ones_like(x) if n is None else np.exp2((d - d0) / n)
        acc = pd.Series(w * x).groupby(gid).cumsum().to_numpy()
        wsum = pd.Series(w).groupby(gid).cumsum().to_numpy()
    key = gid.astype(np.int64) * 100000 + d
    ok = ~np.isnan(tg)
    tk = np.where(ok, np.nan_to_num(tg, nan=0).astype(np.int64) * 100000 + td, -1)
    i = np.searchsorted(key, tk, side="left") - 1
    hit = ok & (i >= 0) & (gid[np.clip(i, 0, None)] == np.nan_to_num(tg, nan=-1))
    out = np.full(len(t), np.nan)
    ii = i[hit]
    if agg in ("max", "min"):
        out[hit] = acc[ii]
    else:
        scale = 1.0 if n is None else np.exp2(-(td[hit] - d0[ii]) / n)
        out[hit] = acc[ii] * scale if agg in ("sum", "count") else acc[ii] / wsum[ii]
    return out


LOOKBACK_DAYS = 1095   # found 2026-12-22: history starts 1095 days before the first day of the previous month


def window_start(dates):
    """First history date for target race dates: (first day of the previous month) - 1095 days, inclusive."""
    m = pd.to_datetime(dates).dt.to_period("M").dt.to_timestamp() - pd.DateOffset(months=1)
    return m - pd.Timedelta(days=LOOKBACK_DAYS)


def hist_runs(R):
    """The runs legacy history reads: races (no trials) that resulted, runs ran / dnf / disqualified, races of 3 or
    more such runs."""
    h = R[(R.race_kind == "race") & R.status.isin(["ran", "dnf", "disqualified"]) & (R.race_status == "resulted")]
    return h[h.groupby("race_id").dog_id.transform("size") >= 3].copy()


def windowed(h, t, keys, val, n=None, agg="sum"):
    """history() over the legacy window [window_start(D), D). sum / count / mea subtract the history before the
    start (decayed to D); max / min are computed month by month on the window's runs. NaN where the window has no
    run."""
    if agg in ("max", "min"):
        out = np.full(len(t), np.nan)
        mo = t.race_date.dt.to_period("M")
        for p in mo.unique():
            sel = (mo == p).to_numpy()
            s0 = window_start(pd.Series([p.to_timestamp()])).iloc[0]
            out[sel] = history(h[h.race_date >= s0], t[sel], keys, val, n, agg)
        return out
    tb = t.assign(race_date=window_start(t.race_date))
    k = 1.0 if n is None else np.exp2(-(day(t.race_date) - day(tb.race_date)) / n)

    def part(hh, a):
        return history(hh, t, keys, val, n, a) - k * np.nan_to_num(history(hh, tb, keys, val, n, a))

    hv = h if val is None else h[~h[val].isna()]
    w = part(hv, "count")
    # presence from the unweighted count: a decayed weight can be tiny (rw7, last run months ago) and still give
    # legacy's mean (fixed 2026-12-23: a 1e-12 cut-off had dropped 12,812 hr_rw7 rows)
    k0 = history(hv, t, keys, val, None, "count") - np.nan_to_num(history(hv, tb, keys, val, None, "count"))
    w[~(k0 > 0.5)] = np.nan
    if agg == "count":
        return w
    s = part(hv, "sum")
    s[np.isnan(w)] = np.nan
    return s / w if agg == "mea" else s


# ---- the general builder: h<scope>_rw<n>_<agg>_<measure> for the decoded measures ----

import re

SCOPE = {"r": "dog_id", "t": "trainer_id", "m": "dam_id", "s": "sire_id", "o": "owner_group_id", "k": "track_id",
         "d": "distance_m", "g": "class_raw", "p": "trap"}
PATTERN = re.compile(r"^h([a-z]+)_rw(\d+)_(sum|mea|max|min)_(.+)$")


def run_measures(h, off_prices=None):
    """The decoded per-run measures on the history runs (docs/LEGACY_DEFINITIONS.md, reports/legacy_rebuild.md)."""
    m = pd.DataFrame(index=h.index)
    rid = h.race_id
    n = h.groupby("race_id").dog_id.transform("size").to_numpy(float)
    fin = h.position.astype(float).fillna(99).groupby(rid).rank(method="average")
    m["ru_nfp"] = 0.5 - (fin - 1) / (n - 1)
    aw = h.sectional.groupby(rid).rank(method="average")
    nn = h.sectional.notna().groupby(rid).transform("sum").to_numpy(float)
    m["ru_nap"] = 0.5 - (aw - 1) / (nn - 1)
    age = (h.race_date - h.dog_born_month).dt.days.astype(float)
    m["ru_act_runnerage"] = age / 365
    ar = age.groupby(rid).rank(method="average")
    na = age.notna().groupby(rid).transform("sum").to_numpy(float)
    m["ru_nrap"] = 0.5 - (ar - 1) / (na - 1)
    med = h.sectional.groupby(rid).transform("median")
    cap = np.where(h.sectional.isna(), med * 1.05, np.minimum(np.maximum(h.sectional, med * 0.9), med * 1.05))
    m["ru_ctrcapawaytime"] = (pd.Series(cap.astype("float32").astype(float), index=h.index) - med).where(med > 0)
    awm = h.sectional.groupby(rid).rank(method="min")
    fm = h.position.astype(float).fillna(99).groupby(rid).rank(method="min")
    m["ru_countpositionchange"] = (awm - fm).abs()
    m["ru_winner"] = (h.position == 1).astype(float)
    m["ru_topthree"] = (h.position <= 3).astype(float)
    m["ra_prize_total_stated"] = h.prize_total_stated.astype(float)
    m["ru_winner_by_ra_prize_total_stated"] = m.ru_winner * m.ra_prize_total_stated
    m["ra_med_ru_run_time"] = h.run_time.groupby(rid).transform("median")
    m["ru_count"] = 1.0
    # metres behind (2026-12-23): own time capped at 1.015 x the race median run time, a missing time (dnf,
    # disqualified) at the cap; metres = distance x (1 - winner's time / capped time)
    rmed = h.run_time.groupby(rid).transform("median")
    crt = np.where(h.run_time.isna(), 1.015 * rmed, np.minimum(h.run_time, 1.015 * rmed))
    mb = pd.Series(h.distance_m.to_numpy() * (1 - h.run_time.groupby(rid).transform("min").to_numpy() / crt),
                   index=h.index)
    m["ru_capmetresbehind"] = mb
    m["ru_logcapmetresbehind"] = np.log1p(mb)
    m["ru_ctrlogcapmetresbehind"] = m.ru_logcapmetresbehind - m.ru_logcapmetresbehind.groupby(rid).transform("mean")
    m["ra_med_ru_capmetresbehind"] = mb.groupby(rid).transform("median")
    # weight (2026-12-23): the change is from the dog's previous history run
    m["ru_weight_kg"] = h.weight_kg
    m["ra_med_ru_weight_kg"] = h.weight_kg.groupby(rid).transform("median")
    hs = h.sort_values(["dog_id", "race_date", "race_id"])
    m["ru_weight_kg_delta"] = (hs.weight_kg - hs.groupby("dog_id").weight_kg.shift()).reindex(h.index)
    # the human, 2026-12-23: the dog's weight over the race median weight, minus 1 (prior run's values, as seen from
    # the race being predicted; in history that is the past run's own weight)
    m["ru_normrunnerweight"] = h.weight_kg / m.ra_med_ru_weight_kg - 1
    # nhp, normalised home position (the human): rank of home time = capped run time - capped away time, in float32,
    # ties in finishing order; 97.9% of single runs, the rest near-ties legacy's precision decided
    f = np.float32
    capaw = np.where(h.sectional.isna(), med * 1.05, np.minimum(np.maximum(h.sectional, med * 0.9), med * 1.05))
    c32 = np.where(h.run_time.isna(), f(1.015) * rmed.astype(f), np.minimum(h.run_time.astype(f), f(1.015) * rmed.astype(f)))
    hs = h.assign(_x=c32.astype(f) - capaw.astype(f)).sort_values(["race_id", "position"], na_position="last")
    rk = hs._x.groupby(hs.race_id).rank(method="first")
    m["ru_nhp"] = (0.5 - (rk - 1) / (hs.groupby("race_id").dog_id.transform("size") - 1)).reindex(h.index)
    return m


def bf_prob(h, points, point="off", per_runner=0.02):
    """Betfair win mid probability, normalised over the race, at one point (points = bf_points.parquet). NaN for the
    whole race unless every runner is priced and both books are within `per_runner` x runners of 1 (the human's
    legacy rule, 2026-12-23: back book in [1, 1 + 0.02 n], lay book in [1 - 0.02 n, 1))."""
    q = h[["race_id", "dog_id"]].merge(points[points.point == point][["race_id", "dog_id", "back0", "lay0"]],
                                       on=["race_id", "dog_id"], how="left")
    r = q.race_id
    mid = 2 / (q.back0 + q.lay0)
    n = q.groupby("race_id").dog_id.transform("size")
    bb, lb = (1 / q.back0).groupby(r).transform("sum"), (1 / q.lay0).groupby(r).transform("sum")
    allp = (q.back0.notna() & q.lay0.notna()).groupby(r).transform("all")
    ok = allp & (bb >= 1) & (bb - 1 <= per_runner * n) & (lb < 1) & (1 - lb <= per_runner * n)
    return (mid / mid.groupby(r).transform("sum")).where(ok).to_numpy()


def parse(name):
    p = PATTERN.match(name)
    if not p:
        return None
    scope, n, agg, meas = p.groups()
    if scope[-1] not in SCOPE or any(c not in SCOPE for c in scope):
        return None
    return {"keys": [SCOPE[c] for c in scope], "n": None if n == "0" else int(n), "agg": agg, "measure": meas}


def build(h, t, name, measures, scope_map=None):
    """One column for the target rows t. scope_map replaces scope letters' columns (e.g. {'g': 'grade_x'}) or
    drops them ({'g': None})."""
    p = parse(name)
    keys = []
    for c, k in zip(re.match(r"^h([a-z]+)_", name).group(1), p["keys"]):
        if scope_map and c in scope_map:
            if scope_map[c] is None:
                continue
            k = scope_map[c]
        keys.append(k)
    hh = h[keys + ["race_date"]].assign(v=measures[p["measure"]].to_numpy())
    agg = p["agg"]
    if p["measure"] == "ru_count":
        return windowed(hh, t, keys, None, p["n"], "count" if agg == "sum" else agg)
    return windowed(hh, t, keys, "v", p["n"], agg)
