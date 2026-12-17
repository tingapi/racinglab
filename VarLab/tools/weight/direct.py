"""Weight and early trouble (E18 direct check, tools/weight): does a dog's last measured weight, against its trap
neighbours', predict early trouble in the comments (meas.feat.tr_early: crowded, bumped, checked ... early) beyond the
trap, the dog's sex, its early pace against its neighbours (E10), race shape (shp, E14 crowding) and its own trouble
and line rates (E11)?

Weights: the last one measured on an EARLIER day (races and trials, 15-50 kg; today's weight is a result and is never
read), and the mean of the last 5. Neighbours: the nearest declared traps inside and outside (the field = the declared
entries). Logistic models fitted on 2015-2016, scored out of sample on 2017-2019 runs with a parsed comment:
  T      traps
  T+W    traps + the weight set
  C      the controls
  C+W    the controls + the weight set
Gains are mean log-likelihood per run, with a 95% interval from per-race sums (paired). Also the early-trouble rate,
and the C model's residual, by decile of the inside neighbour's weight less mine.
  python tools/weight/direct.py  -> outputs/reports/weight/direct.json"""
import json
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DB = ROOT / "outputs" / "varlab.duckdb"
OUTD = ROOT / "outputs" / "reports" / "weight"

SQL = """
WITH h AS (SELECT runner_id, race_date AS d, avg(weight_kg) AS w FROM canon.event
           WHERE weight_kg BETWEEN 15 AND 50 AND race_kind IN ('race', 'trial') GROUP BY 1, 2),
h5 AS (SELECT runner_id, d, w, avg(w) OVER (PARTITION BY runner_id ORDER BY d ROWS 4 PRECEDING) AS w5 FROM h),
t AS (SELECT race_id, runner_id, race_date, start_pos::DOUBLE AS trap, entry_status, (sex = 'b')::DOUBLE AS bitch,
             n_declared::DOUBLE AS n_decl
      FROM canon.event WHERE race_kind = 'race' AND year(race_date) BETWEEN 2015 AND 2019)
SELECT t.*, year(t.race_date) AS year, h5.w AS w_last, h5.w5, date_diff('day', h5.d, t.race_date)::DOUBLE AS w_age,
       f.tr_early::DOUBLE AS y,
       x.bep__gap_in, x.bep__gap_out, x.bep__p_beat_in, x.bep__p_beat_out, x.bep__p_clear, x.bep__mu_rank,
       x.bep__p_lead, s.shp__in_nb_lp, s.shp__out_nb_lp, s.shp__crowd_risk, s.shp__style_vs_draw, s.shp__in_nb_slow,
       s2.sh2__crowd, s2.sh2__crowd_nb, s2.sh2__interf, s2.sh2__line_exp, s2.sh2__line_vs_draw,
       r.br__tr_early__ae, r.br__tr_early__p, r.br__line_rails__p, r.br__line_wide__p
FROM t ASOF LEFT JOIN h5 ON t.runner_id = h5.runner_id AND t.race_date > h5.d
LEFT JOIN meas.feat f ON f.race_id = t.race_id AND f.runner_id = t.runner_id AND f.n_tokens > 0
LEFT JOIN feat.bayes_early x ON x.race_id = t.race_id AND x.runner_id = t.runner_id
LEFT JOIN feat.shp s ON s.race_id = t.race_id AND s.runner_id = t.runner_id
LEFT JOIN cmp.shape2 s2 ON s2.race_id = t.race_id AND s2.runner_id = t.runner_id
LEFT JOIN feat.bayes_rates r ON r.race_id = t.race_id AND r.runner_id = t.runner_id
ORDER BY t.race_id, t.trap NULLS LAST, t.runner_id"""
CONTROLS = ["bitch", "n_decl", "bep__gap_in", "bep__gap_out", "bep__p_beat_in", "bep__p_beat_out", "bep__p_clear",
            "bep__mu_rank", "bep__p_lead", "shp__in_nb_lp", "shp__out_nb_lp", "shp__crowd_risk", "shp__style_vs_draw",
            "shp__in_nb_slow", "sh2__crowd", "sh2__crowd_nb", "sh2__interf", "sh2__line_exp", "sh2__line_vs_draw",
            "br__tr_early__ae", "br__tr_early__p", "br__line_rails__p", "br__line_wide__p"]
WEIGHT = ["w_own_z", "w_dev", "w_missing", "in_diff", "out_diff", "in_rel", "out_rel", "field_diff", "w_rank",
          "in_diff_x_close", "out_diff_x_close", "in_diff_x_line", "in_heavier_wider"]


def weights(d):
    """The weight set, per declared entry (d sorted by race, trap)."""
    w = d["w_last"].to_numpy(np.float64)
    race = d["race_id"].to_numpy()
    new = np.r_[True, race[1:] != race[:-1]]
    last = np.r_[race[1:] != race[:-1], True]
    w_in = np.where(new, np.nan, np.roll(w, 1))          # nearest declared trap inside (previous row in the race)
    w_out = np.where(last, np.nan, np.roll(w, -1))
    f = pd.DataFrame(index=d.index)
    # own level within sex (bitches are lighter): z against the sex's mean and s.d.
    g = d.groupby("bitch")["w_last"]
    f["w_own_z"] = ((d["w_last"] - g.transform("mean")) / g.transform("std")).to_numpy()
    f["w_dev"] = (d["w_last"] - d["w5"]).to_numpy()
    f["w_missing"] = np.isnan(w).astype(float)
    f["in_diff"] = w_in - w                               # inside neighbour heavier than me > 0
    f["out_diff"] = w_out - w
    f["in_rel"] = w_in / w - 1
    f["out_rel"] = w_out / w - 1
    s = pd.DataFrame({"r": race, "w": w})
    tot, cnt = s.groupby("r")["w"].transform("sum"), s.groupby("r")["w"].transform("count")
    f["field_diff"] = w - ((tot - np.nan_to_num(w)) / (cnt - np.isfinite(w))).to_numpy()
    f["w_rank"] = (s.groupby("r")["w"].rank(pct=True)).to_numpy()
    close_in = 1 - np.abs(2 * d["bep__p_beat_in"].to_numpy() - 1)      # arrive together: P(beat inside) near 0.5
    close_out = 1 - np.abs(2 * d["bep__p_beat_out"].to_numpy() - 1)
    f["in_diff_x_close"] = f["in_diff"] * close_in
    f["out_diff_x_close"] = f["out_diff"] * close_out
    f["in_diff_x_line"] = f["in_diff"] * d["shp__in_nb_lp"].to_numpy()  # a heavy inside dog that runs wide
    f["in_heavier_wider"] = (np.clip(f["in_diff"], 0, None) *
                             np.clip(d["shp__in_nb_lp"].to_numpy() - d["sh2__line_exp"].to_numpy(), 0, None))
    return f


def design(d, f, cols, mu=None, sd=None):
    traps = np.column_stack([(d["trap"].to_numpy() == t).astype(float) for t in range(2, 9)])
    if not cols:
        return np.column_stack([np.ones(len(d)), traps]), None, None
    A = np.column_stack([(f[c] if c in f else d[c]).to_numpy(np.float64) for c in cols])
    if mu is None:
        mu, sd = np.nanmean(A, 0), np.nanstd(A, 0)
        sd = np.where(sd > 0, sd, 1.0)
    Z = np.clip(np.where(np.isnan(A), 0.0, (A - mu) / sd), -8, 8)
    return np.column_stack([np.ones(len(d)), traps, Z]), mu, sd


def logit(X, y, iters=30, ridge=1e-4):
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ b))
        H = (X * (p * (1 - p))[:, None]).T @ X + ridge * len(y) * np.eye(X.shape[1])
        step = np.linalg.solve(H, X.T @ (y - p) - ridge * len(y) * b)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b


def ll_rows(X, y, b):
    p = np.clip(1 / (1 + np.exp(-X @ b)), 1e-12, 1 - 1e-12)
    return y * np.log(p) + (1 - y) * np.log1p(-p), p


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    con = duckdb.connect(str(DB), read_only=True)
    d = con.execute(SQL).df()
    print(f"{len(d):,} declared entries 2015-2019 ({time.time() - t0:.0f} s)", flush=True)
    f = weights(d)
    took = d["entry_status"].isin(["ran", "dnf", "disqualified"]).to_numpy() & d["y"].notna().to_numpy()
    fm, em = took & (d["year"] <= 2016).to_numpy(), took & (d["year"] >= 2017).to_numpy()
    y = d["y"].to_numpy(np.float64)
    res = {"fit_rows": int(fm.sum()), "eval_rows": int(em.sum()), "rate_eval": float(y[em].mean()),
           "w_cover": float(1 - f["w_missing"][em].mean()), "w_age_median": float(np.nanmedian(d["w_age"][em])),
           "models": {}}
    print(f"fit {fm.sum():,} runs, eval {em.sum():,}; early-trouble rate {y[em].mean():.4f}; last weight known for "
          f"{res['w_cover']:.1%}, median {res['w_age_median']:.0f} days old", flush=True)
    race_e = d["race_id"].to_numpy()[em]
    L, P = {}, {}
    for name, cols in (("T", []), ("T+W", WEIGHT), ("C", CONTROLS), ("C+W", CONTROLS + WEIGHT),
                       ("C+in_diff", CONTROLS + ["in_diff"]), ("T+in_diff", ["in_diff"])):
        X, mu, sd = design(d[fm], f[fm], cols)
        b = logit(X, y[fm])
        Xe, _, _ = design(d[em], f[em], cols, mu, sd)
        L[name], P[name] = ll_rows(Xe, y[em], b)
        coef = dict(zip(cols, b[8:].round(4).tolist()))
        res["models"][name] = {"ll": float(L[name].mean()), "coef_per_sd": coef}
        print(f"  {name:10s} out-of-sample ll per run {L[name].mean():.6f}", flush=True)

    def gain(a, b):
        dd = pd.Series(L[a] - L[b]).groupby(race_e).sum()
        n = len(L[a])
        mu = dd.sum() / n
        se = dd.std(ddof=1) * np.sqrt(len(dd)) / n
        return {"gain": float(mu), "lo": float(mu - 1.96 * se), "hi": float(mu + 1.96 * se)}
    res["gains"] = {f"{a} vs {b}": gain(a, b) for a, b in (("T+W", "T"), ("T+in_diff", "T"), ("C", "T"),
                                                            ("C+W", "C"), ("C+in_diff", "C"))}
    for k, v in res["gains"].items():
        print(f"  {k:18s} {v['gain']:+.6f} ({v['lo']:+.6f} to {v['hi']:+.6f})", flush=True)
    print("  C+W coefficients per s.d.: " + ", ".join(f"{c} {v:+.3f}" for c, v in
                                                     res["models"]["C+W"]["coef_per_sd"].items() if c in WEIGHT),
          flush=True)
    # early trouble and the C model's residual by decile of the inside neighbour's weight less mine
    x = f["in_diff"].to_numpy()[em]
    ok = np.isfinite(x)
    q = pd.qcut(pd.Series(x[ok]).rank(method="first"), 10, labels=False).to_numpy()
    yy, pc = y[em][ok], P["C"][ok]
    res["deciles_in_diff"] = [{"decile": int(i), "in_diff": float(x[ok][q == i].mean()), "rate": float(yy[q == i].mean()),
                               "c_pred": float(pc[q == i].mean())} for i in range(10)]
    print("  by decile of in_diff (kg: rate / C model):\n    " + "\n    ".join(
        f"{r['in_diff']:+5.2f}: {r['rate']:.4f} / {r['c_pred']:.4f}" for r in res["deciles_in_diff"]), flush=True)
    # own weight within sex
    x = f["w_own_z"].to_numpy()[em]
    ok = np.isfinite(x)
    q = pd.qcut(pd.Series(x[ok]).rank(method="first"), 5, labels=False).to_numpy()
    yy, pc = y[em][ok], P["C"][ok]
    res["quintiles_own"] = [{"q": int(i), "w_own_z": float(x[ok][q == i].mean()), "rate": float(yy[q == i].mean()),
                             "c_pred": float(pc[q == i].mean())} for i in range(5)]
    print("  by quintile of own weight within sex (z: rate / C model): " + ", ".join(
        f"{r['w_own_z']:+.2f}: {r['rate']:.4f}/{r['c_pred']:.4f}" for r in res["quintiles_own"]), flush=True)
    res["seconds"] = round(time.time() - t0)
    (OUTD / "direct.json").write_text(json.dumps(res, indent=1))
    print(f"done ({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()


def split():
    """Own weight against the neighbours' own weights: which carries the gain over the controls?"""
    con = duckdb.connect(str(DB), read_only=True)
    d = con.execute(SQL).df()
    f = weights(d)
    w = d["w_last"].to_numpy(np.float64)
    race = d["race_id"].to_numpy()
    new, last = np.r_[True, race[1:] != race[:-1]], np.r_[race[1:] != race[:-1], True]
    z = f["w_own_z"].to_numpy()
    f["in_z"] = np.where(new, np.nan, np.roll(z, 1))         # the neighbours' own level within their sex
    f["out_z"] = np.where(last, np.nan, np.roll(z, -1))
    f["in_kg"] = np.where(new, np.nan, np.roll(w, 1))
    f["out_kg"] = np.where(last, np.nan, np.roll(w, -1))
    f["own_kg"] = w
    took = d["entry_status"].isin(["ran", "dnf", "disqualified"]).to_numpy() & d["y"].notna().to_numpy()
    fm, em = took & (d["year"] <= 2016).to_numpy(), took & (d["year"] >= 2017).to_numpy()
    y = d["y"].to_numpy(np.float64)
    race_e = race[em]
    L = {}
    sets = {"C": CONTROLS, "C+own": CONTROLS + ["own_kg", "w_own_z", "w_dev"],
            "C+own+nb": CONTROLS + ["own_kg", "w_own_z", "w_dev", "in_kg", "out_kg", "in_z", "out_z"],
            "C+nb": CONTROLS + ["in_kg", "out_kg", "in_z", "out_z"], "C+W": CONTROLS + WEIGHT}
    out = {}
    for name, cols in sets.items():
        X, mu, sd = design(d[fm], f[fm], cols)
        b = logit(X, y[fm])
        Xe, _, _ = design(d[em], f[em], cols, mu, sd)
        L[name], _ = ll_rows(Xe, y[em], b)
        out[name] = dict(zip(cols[len(CONTROLS):], b[8 + len(CONTROLS):].round(4).tolist()))
    for a, b_ in (("C+own", "C"), ("C+nb", "C"), ("C+own+nb", "C+own"), ("C+W", "C+own+nb")):
        dd = pd.Series(L[a] - L[b_]).groupby(race_e).sum()
        n = len(L[a])
        mu, se = dd.sum() / n, dd.std(ddof=1) * np.sqrt(len(dd)) / n
        print(f"  {a:9s} vs {b_:9s} {mu:+.6f} ({mu - 1.96 * se:+.6f} to {mu + 1.96 * se:+.6f})  coef/sd {out[a]}",
              flush=True)
