"""VariableFilter's speed figure, trouble costs and cm_ variables (VF_SPEC sections 3-5), rebuilt on DBLab data.

build(con, events, targets, coef, pop) runs the whole method from a canon.event-like table: parse every comment,
figure every run, then the cm_ variables of the target runners from their runs on earlier days. Both the impact
coefficients (fit_impact) and the shrinkage targets (population rates) are fitted once on 2014-2016 and passed in as
constants (VF_SPEC 7.3, 7.4).

Deviations from VF (VF_SPEC 7): a track x distance with no earlier year has no par (VF used that year's own median,
which sees later runs) except in the warm-up year (the first year of data, where VF and the rebuild both use the
year itself; no target falls in it).
"""
import numpy as np
import pandas as pd

import vf_parse as P

K = 12.0                 # variant shrinkage (runs)
PAR_HL = 2.0             # years: recency weight of yearly par medians
CLEAN_BAND = np.log(1.12)
SEC_PER_LENGTH = 0.08
RATING_HL, RATING_MIN_N = 30, 1.5
HALF_LIVES = (7, 30, 120)
A_PRIOR = 3.0
FIT_YEARS = (2014, 2015, 2016)
RATES = ["if_any", "if_ph1", "if_ph2", "clr", "brk_qaw", "brk_slow", "led_early", "line_rails", "line_mid", "line_wide"]
VALUES = ["fig", "fig_net", "lost"]
IMPACT_INTERF = ["if_crd", "if_bmp", "if_blk", "if_baulk", "if_ck", "if_stb", "if_ko", "if_hitrls", "if_imp",
                 "if_mvdoff", "if_fcdw", "if_struck", "if_awk", "if_hit"]
IMPACT_BREAK = ["brk_qaw", "brk_saw", "brk_msdbrk", "brk_ep", "brk_lckep", "brk_modaway", "brk_swv", "brk_pkd"]
IMPACT_LINE = ["line_mid", "line_wide", "line_vwide", "line_move_in", "line_move_out", "line_none"]
TOOK_PART = "('ran', 'dnf', 'disqualified')"


# ---------------------------------------------------------------- inputs
def load(con, events, targets=None, to_date=None):
    """Runs that took part (races and trials) plus the declared runners of the target races."""
    lim = f"AND race_date <= DATE '{to_date}'" if to_date else ""
    tgt = ("" if targets is None else f"OR race_id IN ({targets})" if isinstance(targets, str)
           else f"OR race_id IN ({', '.join(str(int(r)) for r in targets) or 'NULL'})")
    d = con.execute(f"""
        SELECT race_id, runner_id, meeting_id, race_date, race_kind, venue_id, distance_m, grade_raw, going_value,
               start_pos, finish_pos, finish_time_s, comment_raw, entry_status
        FROM {events}
        WHERE ((entry_status IN {TOOK_PART} {lim}) {tgt}) AND runner_id IS NOT NULL""").df()
    d["race_date"] = pd.to_datetime(d.race_date)
    d["took_part"] = d.entry_status.isin(["ran", "dnf", "disqualified"])
    return d


def parse_runs(d):
    u = d.comment_raw.fillna("").str.upper()
    uniq = pd.unique(u)
    f = pd.DataFrame([P.parse(c) for c in uniq], index=uniq)
    x = f.reindex(u.to_numpy())
    x.index = d.index                            # no comment parses as "" (fully parsed, no events), as in VF
    return x


# ---------------------------------------------------------------- speed figure (C2, variant proj)
def _decayed_prev(dog, day, cols, h):
    """For each row: decayed sums over the dog's EARLIER days, as (sum w*x, sum w) per column. dog, day: arrays
    (day = integer days); cols: dict name -> array (NaN = no value). Rows must be sorted by dog, day."""
    lam = np.log(2) / h
    first = pd.Series(day).groupby(dog).transform("min").to_numpy()
    t = (day - first).astype(float)
    e = np.exp(lam * t)
    newday = np.r_[True, (dog[1:] != dog[:-1]) | (day[1:] != day[:-1])]
    did = np.cumsum(newday) - 1
    dstart = np.flatnonzero(newday)
    ddog = dog[dstart]
    out = {}
    for c, x in cols.items():
        v = np.isfinite(x)
        for nm, arr in ((f"{c}_s", np.where(v, x * e, 0.0)), (f"{c}_w", np.where(v, e, 0.0))):
            per_day = np.bincount(did, weights=arr)
            cum = pd.Series(per_day).groupby(ddog).cumsum().to_numpy()
            prev = cum - per_day                                   # strictly earlier days of the same dog
            out[nm] = prev[did] / e
    return out


def speed(d, warmup_own_par=True):
    """Adds par, r, g, variant, fig, fig_ok to d (VF_SPEC section 3)."""
    d["year"] = d.race_date.dt.year
    d["grade"] = d.grade_raw.fillna("NA").str.upper().str.strip()
    d["td"] = d.venue_id.astype("int64") * 10000 + d.distance_m.fillna(0).round().astype("int64")
    t = d.finish_time_s.where(d.finish_time_s > 0)
    d["lnt"] = np.log(t)
    bad = (d[["fl_handtime", "fl_handslip", "hl_eased", "hl_lame", "hl_stopped", "if_fell"]].fillna(0).sum(axis=1) > 0)
    d["clean0"] = d.took_part & d.lnt.notna() & ~bad & d.finish_pos.notna() & (d.distance_m > 0)
    for c in ("par", "r", "g", "variant", "fig"):
        d[c] = np.nan
    d["fig_ok"] = False
    years = sorted(d.year.unique())
    for Y in years:
        cur = d.year == Y
        hist = d[(d.year < Y) & d.clean0]
        if len(hist):
            ym = hist.groupby(["td", "year"]).lnt.median().rename("m").reset_index()
            ym["w"] = 0.5 ** ((Y - 1 - ym.year) / PAR_HL)
            par = (ym.m * ym.w).groupby(ym.td).sum() / ym.w.groupby(ym.td).sum()
        elif warmup_own_par:
            hist = d[cur & d.clean0]
            par = hist.groupby("td").lnt.median()
        else:
            continue
        c = d.loc[cur].copy()
        c["par"] = c.td.map(par)
        c["r"] = c.lnt - c.par
        c["clean"] = c.clean0 & (c.r.abs() < CLEAN_BAND)
        hr = hist.lnt - hist.td.map(par)
        h2 = hist.assign(r=hr)[hr.abs() < CLEAN_BAND]
        grade = h2.groupby("grade").r.median()
        c["g"] = c.grade.map(grade).fillna(0.0)
        h2 = h2.assign(g=h2.grade.map(grade).fillna(0.0))
        hm = h2.assign(e=h2.r - h2.g).groupby("meeting_id").agg(e=("e", "mean"), going=("going_value", "median")).dropna()
        beta = float(np.polyfit(hm.going, hm.e, 1)[0]) if len(hm) > 100 and hm.going.std() > 0 else 0.0
        cc = c[c.clean]
        agg = cc.assign(e=cc.r - cc.g).groupby("meeting_id").agg(s=("e", "sum"), n=("e", "size"))
        going = c.groupby("meeting_id").going_value.median().fillna(0.0)
        var = (agg.s + K * beta * going.reindex(agg.index).fillna(0.0)) / (agg.n + K)
        c["variant"] = c.meeting_id.map(var)
        c["variant"] = c.variant.fillna(beta * c.going_value.fillna(0.0))
        c["fig"] = -(c.r - c.variant) * 100
        c["fig_ok"] = c.clean
        d.loc[cur, ["par", "r", "g", "variant", "fig", "fig_ok"]] = c[["par", "r", "g", "variant", "fig", "fig_ok"]]
    d["fig_ok"] = d.fig_ok.astype(bool)
    _projection(d)
    d["fig_len"] = np.exp(d.par) * d.fig / 100 / SEC_PER_LENGTH
    return d


def _projection(d):
    """Variant = leave-one-out mean over the meeting's other rated clean runs of (r + R/100), shrunk to pass 1."""
    o = d.sort_values(["runner_id", "race_date", "race_id"]).index
    s = d.loc[o]
    day = (s.race_date - pd.Timestamp("2000-01-01")).dt.days.to_numpy()
    fig1 = s.fig.where(s.fig_ok).to_numpy(float)
    dec = _decayed_prev(s.runner_id.to_numpy(), day, {"f": fig1}, RATING_HL)
    R = np.where(dec["f_w"] >= RATING_MIN_N, dec["f_s"] / np.where(dec["f_w"] > 1e-9, dec["f_w"], 1), np.nan)
    d.loc[o, "R"] = R
    use = (d.fig_ok & d.R.notna()).to_numpy()
    x = np.where(use, d.r.to_numpy() + np.nan_to_num(d.R.to_numpy()) / 100, 0.0)
    m = d.meeting_id.to_numpy()
    S = pd.Series(x).groupby(m).transform("sum").to_numpy() - x
    N = pd.Series(use.astype(float)).groupby(m).transform("sum").to_numpy() - use
    v1 = d.variant.to_numpy()
    v = np.where(np.isnan(v1), np.nan, (S + K * np.nan_to_num(v1)) / (N + K))
    d["variant"] = v
    d["fig"] = -(d.r - d.variant) * 100


# ---------------------------------------------------------------- what trouble costs (C3)
def _line_dummies(d):
    ls, le = d.line_start, d.line_end
    return pd.DataFrame({"line_mid": ((le >= 0.75) & (le < 1.75)).astype(float),
                         "line_wide": ((le >= 1.75) & (le < 2.75)).astype(float),
                         "line_vwide": (le >= 2.75).astype(float),
                         "line_move_in": (le < ls).astype(float), "line_move_out": (le > ls).astype(float),
                         "line_none": le.isna().astype(float)}, index=d.index)


def fit_impact(d, years=FIT_YEARS):
    """fig = a[dog x quarter] + trap x track + sum b_k x_k on clean, fully parsed runs of `years` (exact fixed
    effects by demeaning). Returns {term: coefficient} for the main model (interference, break, line)."""
    x = d[d.year.isin(years) & d.fig_ok & (d.unparsed == 0) & d.start_pos.between(1, 8)].copy()
    x = pd.concat([x, _line_dummies(x)], axis=1)
    x["grp"] = x.runner_id.astype("int64") * 100 + (x.year - 2000) * 4 + (x.race_date.dt.month - 1) // 3
    x = x[x.groupby("grp").grp.transform("size") >= 2]
    cols = IMPACT_INTERF + IMPACT_BREAK + IMPACT_LINE
    tt = pd.get_dummies(x.venue_id.astype("int64") * 10 + x.start_pos.astype("int64"), prefix="tt", drop_first=True,
                        dtype=float)
    X = pd.concat([x[cols].astype(float), tt], axis=1)
    g = x.grp.to_numpy()
    Xd = (X - X.groupby(g).transform("mean")).to_numpy()
    yd = (x.fig - x.fig.groupby(g).transform("mean")).to_numpy()
    b, *_ = np.linalg.lstsq(Xd, yd, rcond=None)
    return {c: float(v) for c, v in zip(cols, b[:len(cols)])}, len(x)


# ---------------------------------------------------------------- per-run inputs and cm_ variables (C4)
def per_run(d, coef):
    d["lost"] = -sum(coef[k] * d[k].fillna(0).astype(float) for k in IMPACT_INTERF)
    ok = d.fig_ok & (d.unparsed == 0)
    d["figv"] = d.fig.where(ok)
    d["fig_net"] = d.figv + d.lost
    d["lost"] = d.lost.where(d.unparsed == 0)
    full = d.unparsed == 0
    d["brk_slow"] = ((d.brk_saw + d.brk_msdbrk) > 0).astype(float)
    d["brk_qaw1"] = (d.brk_qaw > 0).astype(float)
    d["if_ph1b"] = (d.if_ph1 > 0).astype(float)
    d["if_ph2b"] = (d.if_ph2 > 0).astype(float)
    le = d.line_end
    d["line_rails"] = (le < 0.75).astype(float).where(le.notna())
    d["line_mid"] = ((le >= 0.75) & (le < 1.75)).astype(float).where(le.notna())
    d["line_wide"] = (le >= 1.75).astype(float).where(le.notna())
    for c in ("if_any", "clr", "led_early", "brk_slow", "brk_qaw1", "if_ph1b", "if_ph2b"):
        d[c] = d[c].where(full)
    return d


RATE_SRC = {"if_any": "if_any", "if_ph1": "if_ph1b", "if_ph2": "if_ph2b", "clr": "clr", "brk_qaw": "brk_qaw1",
            "brk_slow": "brk_slow", "led_early": "led_early", "line_rails": "line_rails", "line_mid": "line_mid",
            "line_wide": "line_wide"}
VALUE_SRC = {"fig": "figv", "fig_net": "fig_net", "lost": "lost"}


def population(d, years=FIT_YEARS):
    """Shrinkage targets: the event rates over runs of `years` (VF used all years; VF_SPEC 7.4)."""
    h = per_run(d[d.year.isin(years) & d.took_part].copy(), dict.fromkeys(IMPACT_INTERF, 0.0))
    return {k: float(h[v].mean()) for k, v in RATE_SRC.items()}


def variables(d, target_mask, pop):
    """cm_ variables for the rows in target_mask, from each dog's runs on earlier days (history = runs that took part;
    a target row contributes nothing to its own or later same-day values)."""
    hist = d.took_part.to_numpy()
    o = np.lexsort((d.race_id.to_numpy(), d.race_date.to_numpy(), d.runner_id.to_numpy()))
    s = d.iloc[o]
    dog = s.runner_id.to_numpy()
    day = (s.race_date - pd.Timestamp("2000-01-01")).dt.days.to_numpy()
    h = hist[o]
    f = {}
    srcs = {**{k: v for k, v in VALUE_SRC.items()}, **RATE_SRC}
    cols = {k: np.where(h, s[v].to_numpy(float), np.nan) for k, v in srcs.items()}
    for hl in HALF_LIVES:
        dec = _decayed_prev(dog, day, cols, hl)
        f[f"cm_n_hl{hl}"] = dec["fig_w"]
        for c in VALUES:
            f[f"cm_{c}_hl{hl}"] = np.where(dec[f"{c}_w"] > 1e-9, dec[f"{c}_s"] / np.where(dec[f"{c}_w"] > 1e-9, dec[f"{c}_w"], 1), np.nan)
        for c in RATES:
            f[f"cm_{c}_hl{hl}"] = (dec[f"{c}_s"] + A_PRIOR * pop[c]) / (dec[f"{c}_w"] + A_PRIOR)
    # last dog-day and best of the last five dog-days (history runs only)
    last_src = {"fig": "figv", "fig_net": "fig_net", "lost": "lost", "if_any": "if_any", "line_end": "line_end",
                "brk_slow": "brk_slow", "clr": "clr"}
    newday = np.r_[True, (dog[1:] != dog[:-1]) | (day[1:] != day[:-1])]
    did = np.cumsum(newday) - 1
    nd = did[-1] + 1 if len(did) else 0
    hd = np.bincount(did, weights=h, minlength=nd) > 0                # a day with at least one history run
    last_row = np.full(nd, -1)
    hr = np.flatnonzero(h)
    last_row[did[hr]] = hr                                           # last history run of the day (rows sorted)
    ddog = dog[np.flatnonzero(newday)]
    dday = day[np.flatnonzero(newday)]
    # previous history day of the same dog: the latest history day before this one (days are sorted by dog)
    idx = np.where(hd, np.arange(nd), -1)
    pm = np.r_[-1, np.maximum.accumulate(idx)[:-1]] if nd else idx
    prev_day = np.where((pm >= 0) & (ddog[np.maximum(pm, 0)] == ddog), pm, np.nan)
    for k, v in last_src.items():
        val = np.full(nd, np.nan)
        val[hd] = s[v].to_numpy(float)[last_row[hd]]
        out = np.full(nd, np.nan)
        ok = ~np.isnan(prev_day)
        out[ok] = val[prev_day[ok].astype(int)]
        f[f"cm_last_{k}"] = out[did]
    dl = np.full(nd, np.nan)
    ok = ~np.isnan(prev_day)
    dl[ok] = dday[ok] - dday[prev_day[ok].astype(int)]
    f["cm_days_last"] = dl[did]
    for k, v, nm in (("fig", "figv", "fig"), ("fig_net", "fig_net", "fignet")):
        mx = pd.Series(np.where(h, s[v].to_numpy(float), np.nan)).groupby(did).max().reindex(range(nd)).to_numpy()
        mx = np.where(hd, mx, np.nan)
        hi = np.flatnonzero(hd)
        hdog, hmx = ddog[hi], mx[hi]
        b5h = hmx.copy()
        for k in range(1, 5):                                        # best of this and the 4 previous history days
            same = np.r_[np.zeros(k, bool), hdog[k:] == hdog[:-k]]
            prev = np.r_[np.full(k, np.nan), hmx[:-k]]
            b5h = np.where(same, np.fmax(b5h, prev), b5h)
        b5_at = np.full(nd, np.nan)
        b5_at[hi] = b5h
        out = np.full(nd, np.nan)
        out[ok] = b5_at[prev_day[ok].astype(int)]
        f[f"cm_best5_{nm}"] = out[did]
    f = pd.DataFrame(f)
    f["cm_netgap_hl30"] = f.cm_fig_net_hl30 - f.cm_fig_hl30
    trap = s.start_pos.to_numpy(float)
    f["cm_trapfit"] = np.where(trap <= 2, -f.cm_line_wide_hl120, 0) + np.where(trap >= 5, -f.cm_line_rails_hl120, 0)
    f.insert(0, "race_id", s.race_id.to_numpy())
    f.insert(1, "runner_id", s.runner_id.to_numpy())
    f = f[target_mask[o]].reset_index(drop=True)
    rc = [c for c in f.columns if c.startswith(("cm_fig", "cm_best5", "cm_last_fig", "cm_lost"))]
    for c in rc:
        f[f"{c}_rc"] = f[c] - f.groupby("race_id")[c].transform("mean")
    return f


def prepare(con, events, to_date=None, targets=None, warmup_own_par=True):
    d = load(con, events, targets, to_date)
    d = pd.concat([d, parse_runs(d)], axis=1)
    return speed(d, warmup_own_par)


def build(con, events, target_races, coef, pop, to_date=None, warmup_own_par=True, d=None):
    """cm_ variables for the declared runners of target_races (a list of race ids)."""
    if d is None:
        d = prepare(con, events, to_date, target_races, warmup_own_par)
    d = per_run(d, coef)
    tm = d.race_id.isin(list(target_races)).to_numpy()
    return variables(d, tm, pop)
