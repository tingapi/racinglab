"""Porting list: which VarLabLegacy ideas are worth porting to VarLab (docs/DECISIONS.md, 2026-12-21 and 2026-12-22).

Every legacy column is assigned to one idea (a theme) from its family and measure. Per theme, over step 6:
LightGBM with the theme's columns added (the model that found the value), its share of the trees' gain with all 818
added, its best clogit single, how often the in-fold selection picks it, and how much of it VarLab's whole catalog
explains (within-race R^2, every column).

    modellab bench-porting themes     the theme of every legacy column (outputs/legacy_porting/themes.csv)
    modellab bench-porting r2         within-race R^2 of every legacy column on VarLab's catalog
    modellab bench-porting fit        LightGBM, step 6 + each theme (results in outputs/legacy_lgbm)
    modellab bench-porting report     reports/legacy_porting.md
"""
import re
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS, REPORTS
from . import legacy as bl
from . import varlab as bv

OUT = OUTPUTS / "legacy_porting"
PREFIX = "theme:"

# family -> theme (families that are one idea each)
BY_FAMILY = {"legacy:competitor": "opponents_beaten", "legacy:head_to_head": "head_to_head",
             "legacy:matchup_ratings": "matchup_ratings", "legacy:run_ratings": "run_ratings",
             "legacy:price_price_final": "price_now", "legacy:trap_position": "trap",
             "legacy:first_run": "layoff_changes", "legacy:days_since": "layoff_changes"}
# measure pattern -> theme, first match wins (the other families: historic, delta)
BY_MEASURE = [
    ("market_surprise", r"winner_minus_.*prob_norm"),
    ("price_history", r"prob_norm|_npp"),
    ("race_value", r"prize_total|win_pool"),
    ("position_change", r"countpositionchange|entropyrating"),
    ("early_pace", r"_nap\b|_nap_|capawaytime|ctrcapawaytime"),
    ("home_time", r"caphometime|_nhp"),
    ("metres_behind", r"metresbehind"),
    ("speed_figures", r"floorspeed|clearspeed|troublespeed"),
    ("run_time", r"run_time"),
    ("weight", r"weight_kg|runnerweight"),
    ("age", r"runnerage|_nrap|dog_born"),
    ("comments", r"_com_"),
    ("layoff_changes", r"lastrun|dayssince|distancechange|gradechange|first_runnerrun"),
    ("trap", r"_ntp|trap"),
    ("finishing", r"nfp|winner|topthree|toptwo|finishingposition|nglrp"),
    ("experience", r"ru_count"),
    ("race_shape", r"distance"),
]


def themes():
    cat = pd.read_parquet(bl.DATA / "catalog.parquet")
    out = []
    for _, r in cat.iterrows():
        t = BY_FAMILY.get(r.family)
        if t is None:
            m = r.measure if isinstance(r.measure, str) else r["name"]    # deltas stay with their measure's idea
            t = next((th for th, pat in BY_MEASURE if re.search(pat, "_" + m)), "other")
        out.append({"name": r["name"], "family": r.family, "key": r.key, "measure": r.measure, "agg": r["agg"],
                    "decay": r.decay, "theme": t, "coverage_sel": r.coverage_sel})
    t = pd.DataFrame(out)
    OUT.mkdir(parents=True, exist_ok=True)
    t.to_csv(OUT / "themes.csv", index=False)
    return t


def r2_catalog():
    """Within-race R^2 of every legacy column on all of VarLab's published features (the cached catalog), and its
    nearest catalog feature."""
    d, _ = bv.read_data()
    rid = d["race_id"]
    vcat = pd.read_parquet(bl.FOLLOW / "varlab_catalog.parquet")
    t0 = time.time()
    VA, PA, kA = bl._space(bl._within(np.load(bl.FOLLOW / "varlab_all.npy"), rid))
    anames = [n for n, k in zip(vcat.name, kA) if k]
    cat = pd.read_parquet(bl.DATA / "catalog.parquet")
    L = np.load(bl.DATA / "L.npy")
    out = []
    for j0 in range(0, L.shape[1], 64):
        C = bl._within(L[:, j0:j0 + 64], rid)
        B = VA.T @ C
        for j in range(C.shape[1]):
            y, b = C[:, j], B[:, j]
            yy = float(y @ y)
            r = b / (np.sqrt(yy) * np.sqrt(len(y))) if yy > 0 else np.zeros_like(b)
            t = int(np.argmax(np.abs(r)))
            out.append({"name": cat.name.iloc[j0 + j], "r2_catalog": float(b @ PA @ b / yy) if yy > 0 else np.nan,
                        "nearest": anames[t], "r_nearest": float(r[t])})
    res = pd.DataFrame(out)
    res.to_csv(OUT / "r2_catalog.csv", index=False)
    return {"columns": len(res), "seconds": round(time.time() - t0, 1)}


def fit(baselines=(6,), threads=8, resume=True):
    t = pd.read_csv(OUT / "themes.csv")
    extra = {PREFIX + th: list(g.name) for th, g in t.groupby("theme")}
    return bl.lgbm_run(None, baselines, threads, extra=extra, resume=resume)


def evidence():
    """Per legacy column: theme, LightGBM gain share (all 818 over step 6, mean of the 4 fits), clogit single over
    step 6 (panel), in-fold top-50 picks over step 6 (folds), R^2 on VarLab's catalog and the nearest feature."""
    t = pd.read_csv(OUT / "themes.csv")
    imp = pd.read_parquet(bl.LGB / "importance.parquet")
    a = imp[(imp.baseline == 6) & (imp.block == "ALL")].copy()
    a["share"] = a.gain_importance / a.groupby(["scheme", "test_year"]).gain_importance.transform("sum")
    share = a[a.legacy].groupby("column").share.mean().rename("lgbm_share")
    st = bl.single_table(pd.read_parquet(bl.OUT / "singles.parquet"))
    s6 = st[(st.baseline == 6) & (st.scheme == "panel")].set_index("name")[["diff", "half", "better_years"]]
    s6.columns = ["clogit_single", "clogit_half", "clogit_years"]
    pk = pd.read_parquet(bl.FOLLOW / "picks.parquet")
    picks = pk[(pk.baseline == 6) & (pk.block == "top50_all")].groupby("name").size().rename("picked_folds")
    r2 = pd.read_csv(OUT / "r2_catalog.csv").set_index("name")
    e = t.set_index("name").join(share).join(s6).join(picks).join(r2)
    e["picked_folds"] = e.picked_folds.fillna(0).astype(int)
    return e.reset_index()


def report():
    e = evidence()
    bt = bl.block_table(pd.read_parquet(bl.LGB / "races.parquet"))
    bt = bt[(bt.baseline == 6) & bt.block.str.startswith(PREFIX)].assign(theme=lambda x: x.block.str[len(PREFIX):])
    p = bt[bt.scheme == "panel"].set_index("theme")
    w = bt[bt.scheme == "walkforward"].set_index("theme")
    g = e.groupby("theme")
    th = pd.DataFrame({
        "cols": g.size(), "share": g.lgbm_share.sum(), "picked": g.picked_folds.sum(),
        "best_single": g.clogit_single.max(), "r2_median": g.r2_catalog.median(),
        "low_r2_share": g.apply(lambda x: x.loc[x.r2_catalog < 0.5, "lgbm_share"].sum(), include_groups=False)})
    th = th.join(p[["diff", "lo", "hi", "better_years", "years"]]).join(
        w[["diff", "lo", "hi", "better_years", "years"]], rsuffix="_wf").sort_values("diff", ascending=False)
    th.to_csv(OUT / "themes_summary.csv")
    e.to_csv(OUT / "evidence.csv", index=False)
    L = ["# Porting list: which VarLabLegacy ideas are worth porting to VarLab", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab bench-porting` (src/modellab/bench/porting.py). Store 0.2 "
         "benchmark rows; baseline step 6 (the full non-complex VarLab set), LightGBM as VarLab's benchmark; panel and "
         "walk-forward as `reports/legacy_lgbm.md`.", "",
         "Each legacy column is assigned to one idea (theme) from its family and measure (`outputs/legacy_porting/"
         "themes.csv`). Columns:", "",
         "- **LightGBM gain**: step 6 + only that theme's legacy columns, nats per race over step 6 (95%), years better.",
         "- **Share**: the theme's share of the trees' gain when all 818 legacy columns are added (mean of 4 fits); "
         "**low-R^2 share**: the part of it from columns VarLab's catalog explains less than half of.",
         "- **Picks**: in-fold top-50 selections over step 6 (column x fold, out of 200).",
         "- **Best single**: the theme's best clogit single variable over step 6 (panel).",
         "- **R^2 median**: within-race R^2 of the theme's columns on all 1,671 VarLab features (1 = VarLab has it).", "",
         "## Themes, ranked by LightGBM gain over step 6", "",
         "| Theme | Cols | LightGBM panel (95%) | Years | Walk-forward (95%) | Years | Share | Low-R^2 share | Picks | "
         "Best single | R^2 median |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, x in th.iterrows():
        L.append(f"| {name} | {x.cols} | {x['diff']:+.4f} ({x.lo:+.4f} to {x.hi:+.4f}) | {x.better_years:.0f}/"
                 f"{x.years:.0f} | {x.diff_wf:+.4f} ({x.lo_wf:+.4f} to {x.hi_wf:+.4f}) | {x.better_years_wf:.0f}/"
                 f"{x.years_wf:.0f} | {x.share:.1%} | {x.low_r2_share:.1%} | {x.picked} | {x.best_single:+.5f} | "
                 f"{x.r2_median:.2f} |")
    L += ["", "## The strongest columns of each theme", "",
          "By LightGBM gain share (all 818 over step 6). Key letters as the legacy grammar writes them; `rw<n>` is "
          "the window in days (`rw0` = all history).", ""]
    for name in th.index:
        x = e[e.theme == name].sort_values("lgbm_share", ascending=False).head(6)
        L += [f"### {name}", "", "| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |",
              "|---|---|---|---|---|---|"]
        for _, c in x.iterrows():
            L.append(f"| `{c['name']}` | {c.lgbm_share:.2%} | {c.clogit_single:+.5f} | {c.picked_folds} | "
                     f"{c.r2_catalog:.2f} | `{c.nearest}` ({c.r_nearest:+.2f}) |")
        L.append("")
    (REPORTS / "legacy_porting.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return {"report": str(REPORTS / "legacy_porting.md"), "themes": len(th)}
