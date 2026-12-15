"""Speed figure variants: VarLab's speed_par with VariableFilter's ingredients added one at a time (COMMENTS_COMPARISON
section 5). Per run, from meas.speed_par (races and trials, runs to 2019-12-31), then each variant's rating in five
forms for the runners of the 2017-2019 races -> cmp.spv_feat. Used by tools/compare_vf/compare.py (sets SPV_*).

Per-run figures (100 = par on a normal day, higher = faster; t = capped finish time, P = par_s, a = allowance):
  base   100 P (1 + a) / t                                     (= speed_par today)
  log    100 + 100 ln(P (1 + a) / t)                            log scale
  clean  base, only for clean runs: |ln(t / P)| < ln 1.12, and not eased, stopped, lame, fell, hand-timed or handslip
  proj   base with the day allowance replaced by the projection allowance:
           R_j   = the runner's 30-day decayed mean of clean base figures before the day (>= 1.5 effective runs)
           x_j   = t_j R_j / (100 P_j) - 1: the allowance that runner j's time implies, given its rating
           a'_i  = (sum of x_j over the OTHER rated clean race runs at the venue that day + K a_i) / (n_others + K)
  pc     proj, clean runs only
  all    proj + clean + log
Forms (earlier days only): 30 and 120-day decayed means, 2-run decayed mean, best of the last 6 runs, last run.
Usage: python tools/speed_v2/variants.py
"""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
TO = "2019-12-31"
K = 12.0
BAND = np.log(1.12)
RATING_HL, RATING_MIN = 30, 1.5
VARIANTS = ("base", "log", "clean", "proj", "pc", "all")
UNHEALTHY = ("eased", "stopped", "lame", "fell")


def load(con):
    d = con.execute(f"""
        WITH bad AS (
            SELECT u.race_id, u.runner_id, bool_or(k.label IN {UNHEALTHY}) AS unhealthy
            FROM (SELECT race_id, runner_id, trim(unnest(string_split(comment_raw, ','))) AS token
                  FROM canon.event WHERE comment_raw IS NOT NULL AND race_date <= DATE '{TO}') u
            JOIN cmt.token k USING (token) GROUP BY 1, 2)
        SELECT s.race_id, s.runner_id, s.race_date, s.race_kind, s.venue_id, s.par_s, s.allowance, s.cap_time_s,
               s.speed_par, coalesce(c.hand_timed, FALSE) OR coalesce(c.handslip, FALSE)
                   OR coalesce(b.unhealthy, FALSE) AS unclean_flag
        FROM meas.speed_par s LEFT JOIN meas.cmt c USING (race_id, runner_id)
             LEFT JOIN bad b USING (race_id, runner_id)
        WHERE s.race_date <= DATE '{TO}' AND s.entry_status IN ('ran', 'dnf', 'disqualified')""").df()
    d["race_date"] = pd.to_datetime(d.race_date)
    d["day"] = (d.race_date - pd.Timestamp("2000-01-01")).dt.days.astype(np.int64)
    return d.sort_values(["runner_id", "day", "race_id"]).reset_index(drop=True)


# ---------------------------------------------------------------- history helpers (rows sorted by dog, day)
def _days(dog, day):
    newday = np.r_[True, (dog[1:] != dog[:-1]) | (day[1:] != day[:-1])]
    return np.cumsum(newday) - 1, np.flatnonzero(newday)


def prev_ratio(dog, day, x, w):
    """sum(w x) / sum(w) over the dog's EARLIER days, for each row (NaN x carries no weight). Scale-free in w."""
    did, ds = _days(dog, day)
    v = np.isfinite(x)
    out = []
    for arr in (np.where(v, w * x, 0.0), np.where(v, w, 0.0)):
        per = np.bincount(did, weights=arr)
        cum = pd.Series(per).groupby(dog[ds]).cumsum().to_numpy()
        out.append((cum - per)[did])
    return np.where(out[1] > 0, out[0] / np.where(out[1] > 0, out[1], 1), np.nan), out[1]


def day_mean(dog, day, x, hl):
    first = pd.Series(day).groupby(dog).transform("min").to_numpy()
    return prev_ratio(dog, day, x, np.exp(np.log(2) / hl * (day - first)))


def run_mean(dog, day, x, hl_runs):
    """Decayed mean over earlier runs with a value, weight halving every hl_runs runs."""
    v = np.isfinite(x)
    idx = pd.Series(v.astype(np.int64)).groupby(dog).cumsum().to_numpy()      # valid-run index within dog
    return prev_ratio(dog, day, x, np.exp(np.log(2) / hl_runs * idx.astype(float)))[0]


def prev_last_best(dog, day, x, n=6):
    """Last value and best of the last n values over the dog's earlier days."""
    did, ds = _days(dog, day)
    v = np.isfinite(x)
    rows = np.flatnonzero(v)
    last, best = np.full(len(x), np.nan), np.full(len(x), np.nan)
    if not len(rows):
        return last, best
    xv, dv = x[rows], dog[rows]
    roll = xv.copy()
    for k in range(1, n):
        same = np.r_[np.zeros(k, bool), dv[k:] == dv[:-k]]
        roll = np.where(same, np.fmax(roll, np.r_[np.full(k, np.nan), xv[:-k]]), roll)
    # for each day: the last valid row on an earlier day of the same dog
    last_valid_day = np.full(did[-1] + 1, -1)
    last_valid_day[did[rows]] = np.arange(len(rows))                             # last valid row (rows sorted) per day
    pm = np.maximum.accumulate(last_valid_day)
    prev = np.r_[-1, pm[:-1]]                                                    # latest valid row before this day
    ok = prev >= 0
    ok[ok] = dv[prev[ok]] == dog[ds][ok]
    lday = np.where(ok, xv[np.maximum(prev, 0)], np.nan)
    bday = np.where(ok, roll[np.maximum(prev, 0)], np.nan)
    return lday[did], bday[did]


# ---------------------------------------------------------------- the variants
def figures(d):
    t, P, a = d.cap_time_s.to_numpy(float), d.par_s.to_numpy(float), d.allowance.fillna(0.0).to_numpy(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        base = 100 * P * (1 + a) / t
        r = np.log(t / P)
    clean = (np.abs(r) < BAND) & ~d.unclean_flag.to_numpy(bool) & np.isfinite(base)
    dog, day = d.runner_id.to_numpy(), d.day.to_numpy()
    R, w = day_mean(dog, day, np.where(clean, base, np.nan), RATING_HL)
    R = np.where(w >= RATING_MIN, R, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        x = t * R / (100 * P) - 1
    use = clean & np.isfinite(x) & (d.race_kind.to_numpy() == "race")
    key = d.venue_id.astype(np.int64).to_numpy() * 100000 + day
    xs = np.where(use, x, 0.0)
    S = pd.Series(xs).groupby(key).transform("sum").to_numpy() - xs
    N = pd.Series(use.astype(float)).groupby(key).transform("sum").to_numpy() - use
    a2 = (S + K * a) / (N + K)
    with np.errstate(invalid="ignore", divide="ignore"):
        proj = 100 * P * (1 + a2) / t
        f = {"base": base, "log": 100 + 100 * np.log(P * (1 + a) / t),
             "clean": np.where(clean, base, np.nan), "proj": proj, "pc": np.where(clean, proj, np.nan),
             "all": np.where(clean, 100 + 100 * np.log(P * (1 + a2) / t), np.nan)}
    print(f"clean runs {clean.mean():.1%}; rated clean race runs {use.mean():.1%}; "
          f"corr(allowance, projection allowance) {np.corrcoef(a[use], a2[use])[0, 1]:.3f}", flush=True)
    return f


def main():
    t0 = time.time()
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"))
    d = load(con)
    print(f"runs {len(d):,} ({time.time() - t0:.0f} s)", flush=True)
    f = figures(d)
    dog, day = d.runner_id.to_numpy(), d.day.to_numpy()
    out = {"race_id": d.race_id.to_numpy(), "runner_id": dog}
    for v in VARIANTS:
        x = f[v]
        out[f"v_{v}__hl30d"] = day_mean(dog, day, x, 30)[0]
        out[f"v_{v}__hl120d"] = day_mean(dog, day, x, 120)[0]
        out[f"v_{v}__hl2r"] = run_mean(dog, day, x, 2)
        out[f"v_{v}__lst1"], out[f"v_{v}__best6"] = prev_last_best(dog, day, x)
        print(f"  {v} ({time.time() - t0:.0f} s)", flush=True)
    o = pd.DataFrame(out)
    tgt = (d.race_kind == "race") & (d.race_date >= "2017-01-01")
    o = o[tgt.to_numpy()]
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.register("o", o)
    con.execute("CREATE OR REPLACE TABLE cmp.spv_feat AS SELECT * FROM o")
    run = pd.DataFrame({"race_id": d.race_id, "runner_id": dog, **{f"fig_{v}": f[v] for v in VARIANTS}})
    con.register("r", run)
    con.execute("CREATE OR REPLACE TABLE cmp.spv_run AS SELECT * FROM r")
    print(f"cmp.spv_feat {len(o):,} rows ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    sys.exit(main())
