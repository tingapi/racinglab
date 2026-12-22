"""Replication of VarLab's pre-complex benchmark with LightGBM (steps 0 and 2-6, panel and walk-forward).

From VarLab/docs/BENCHMARK.md section 9 only, compared race by race with VarLab/outputs/benchmark/lgbm/. Uses the
rows cached by `modellab bench-varlab load` (same races, rows, folds, E9-E13 fills).

    modellab bench-varlab lgbm-run       fit every fold: outputs/varlab_benchmark/lgbm/
    modellab bench-varlab lgbm-compare   compare: comparison.json, reports/varlab_benchmark_lgbm.md
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from .. import clogit, lgbm, scoring
from ..config import OUTPUTS, REPORTS, VARLAB_BENCHMARK
from . import varlab as bv

REF = VARLAB_BENCHMARK / "lgbm"
OUT = OUTPUTS / "varlab_benchmark" / "lgbm"
TOL_LL = 1e-6
# findings from tracing a mismatch (2026-12-21, store 0.2)
NOTES = [
    "- The one race over 1e-6 (race 539097, step 5, 2019 fold, shared by panel and walk-forward: 2.2e-3) is "
    "explained. The fold's Betfair start coefficient differs from VarLab's by 4.4e-16 (2 units in the last place of "
    "the 1-D clogit). That moves the trees' leaf values by about 1e-10 from tree 116 on and flips the default "
    "missing-value direction at two nodes (trees 332 and 436, `decision_type` 8 / 10, a tie); race 539097 has a NULL "
    "there. Refitting the fold with VarLab's exact coefficient matches every race within 9e-16. Every split, threshold, "
    "best iteration and gain importance is otherwise identical.",
    "- ModelLab's fits are bit-identical at 8 and 16 threads and across four equivalent softmax formulations.",
]


def ref_columns():
    return pd.read_csv(REF / "columns.csv").sort_values(["step", "order"]).reset_index(drop=True)


def validation(scheme, test_year):
    v = pd.read_parquet(REF / "validation.parquet")
    ids = v[(v.scheme == scheme) & (v.test_year == test_year)]
    per_step = ids.groupby("step").race_id.apply(lambda s: tuple(sorted(s)))
    if per_step.nunique() != 1:
        raise ValueError(f"validation races differ between steps for {scheme} {test_year}")
    return np.array(per_step.iloc[0])


def filled_X():
    """The cached raw values with the E9-E13 all-years fill (section 4), as the benchmark uses them."""
    d, meta = bv.read_data()
    names = meta["columns"]
    X = d["X"].copy()
    fills = bv.e_fills(X, names, bv.ref_columns())
    for c, f in fills.items():
        j = names.index(c)
        X[np.isnan(X[:, j]), j] = f["fill"]
    return d, meta, names, X, fills


def run(threads=None):
    d, meta, names, X, fills = filled_X()
    cols = ref_columns()
    race_id, runner_id, year, won = d["race_id"], d["runner_id"], d["year"], d["won"]
    bf = X[:, names.index(bv.BF)]
    params = {"num_threads": threads} if threads else None
    OUT.mkdir(parents=True, exist_ok=True)
    races, folds, timing = [], [], {}
    for step in bv.STEPS:
        sc = cols[cols.step == step].sort_values("order")
        idx = [names.index(c) for c in sc.column]
        for scheme, fd in bv.FOLDS.items():
            for test, train in fd.items():
                tr, te = np.isin(year, train), year == test
                vr = validation(scheme, test)
                t0 = time.time()
                f = lgbm.fit(X[tr][:, idx], won[tr], race_id[tr], bf[tr], np.isin(race_id[tr], vr), params)
                F = lgbm.predict(f, X[te][:, idx], bf[te])
                st = clogit.starts_of(race_id[te])
                ll = lgbm.race_ll(F, won[te], st)
                n_run, _ = clogit.races(st, int(te.sum()))
                timing[f"{scheme}:{step}:{test}"] = round(time.time() - t0, 1)
                print(f"lgbm {scheme} step {step} {test}: best {f.best_iteration} of {f.rounds}, "
                      f"score {scoring.gain(ll, n_run).mean():.6f}, {timing[f'{scheme}:{step}:{test}']} s", flush=True)
                races.append(pd.DataFrame({
                    "model": "lgbm", "scheme": scheme, "step": step, "test_year": test, "race_id": race_id[te][st],
                    "n_runners": n_run, "winner_runner_id": runner_id[te][clogit.winners_of(won[te], st)], "ll": ll,
                    "gain": scoring.gain(ll, n_run)}))
                folds.append(pd.DataFrame({
                    "scheme": scheme, "step": step, "test_year": test, "train_years": "-".join(map(str, train)),
                    "order": sc.order.values, "column": sc.column.values,
                    "gain_importance": f.booster.feature_importance("gain", iteration=f.best_iteration),
                    "bf_coef": f.bf_coef, "best_iteration": f.best_iteration, "rounds": f.rounds,
                    "train_races": f.fit_races + f.valid_races, "fit_races": f.fit_races,
                    "valid_races": f.valid_races}))
                f.booster.save_model(str(OUT / f"fold_{scheme}_{step}_{test}.txt"), num_iteration=f.best_iteration)
                pd.concat(races, ignore_index=True).to_parquet(OUT / "races.parquet", index=False)
                pd.concat(folds, ignore_index=True).to_parquet(OUT / "folds.parquet", index=False)
    info = {"made_at": datetime.now().isoformat(timespec="seconds"), "data_loaded_at": meta["loaded_at"],
            "lightgbm": lgbm.lgb.__version__, "params": {**lgbm.PARAMS, **(params or {})}, "fit_seconds": timing}
    (OUT / "run.json").write_text(json.dumps(info, indent=1), encoding="utf-8", newline="")
    return {"fits": len(timing), "seconds": round(sum(timing.values()))}


def compare():
    ours, ref = pd.read_parquet(OUT / "races.parquet"), pd.read_parquet(REF / "races.parquet")
    keys = ["scheme", "step", "test_year", "race_id"]
    m = ours.merge(ref, on=keys, how="outer", suffixes=("", "_ref"), indicator=True)
    res = {"races_only_ours": int((m._merge == "left_only").sum()),
           "races_only_ref": int((m._merge == "right_only").sum())}
    m = m[m._merge == "both"].copy()
    m["dll"] = (m.ll - m.ll_ref).abs()
    res["n_runners_differ"] = int((m.n_runners != m.n_runners_ref).sum())
    res["winner_differs"] = int((m.winner_runner_id != m.winner_runner_id_ref).sum())
    k = f"races_ll_diff_gt_{TOL_LL:g}"
    per = []
    for grp, g in list(m.groupby(["scheme", "step", "test_year"])) + list(m.groupby(["scheme", "step"])):
        per.append({"scheme": grp[0], "step": int(grp[1]), "test_year": int(grp[2]) if len(grp) == 3 else "all",
                    "races": len(g), "score": float(g.gain.mean()), "ref_score": float(g.gain_ref.mean()),
                    "score_diff": float(g.gain.mean() - g.gain_ref.mean()), "max_abs_ll_diff": float(g.dll.max()),
                    k: int((g.dll > TOL_LL).sum())})
    res["per_fold"] = per
    fo, fr = pd.read_parquet(OUT / "folds.parquet"), pd.read_parquet(REF / "folds.parquet")
    f = fo.merge(fr, on=["scheme", "step", "test_year", "column"], how="outer", suffixes=("", "_ref"), indicator=True)
    res["fold_columns_unmatched"] = int((f._merge != "both").sum())
    f = f[f._merge == "both"]
    res["order_differs"] = int((f.order != f.order_ref).sum())
    res["bf_coef_max_abs_diff"] = float((f.bf_coef - f.bf_coef_ref).abs().max())
    res["best_iteration_differs"] = int((f.best_iteration != f.best_iteration_ref).sum())
    res["rounds_differ"] = int((f.rounds != f.rounds_ref).sum())
    res["races_differ"] = int(((f.fit_races != f.fit_races_ref) | (f.valid_races != f.valid_races_ref)).sum())
    res["gain_importance_max_rel_diff"] = float(((f.gain_importance - f.gain_importance_ref).abs()
                                                 / f.gain_importance_ref.abs().clip(lower=1e-9)).max())
    res["verdict"] = ("MATCH" if res["races_only_ours"] == res["races_only_ref"] == 0 and res["winner_differs"] == 0
                      and res["n_runners_differ"] == 0 and all(p[k] == 0 for p in per) else "DIFFERENCES")
    (OUT / "comparison.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="")
    write_report(res)
    return {"verdict": res["verdict"], "max_abs_ll_diff": max(p["max_abs_ll_diff"] for p in per)}


def write_report(res):
    run_info = json.loads((OUT / "run.json").read_text(encoding="utf-8"))
    _, meta = bv.read_data()
    vl = meta["provenance"]["varlab"]
    k = f"races_ll_diff_gt_{TOL_LL:g}"
    L = ["# ModelLab replication of VarLab's pre-complex benchmark: LightGBM", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab bench-varlab lgbm-run|lgbm-compare` "
         "(src/modellab/lgbm.py, src/modellab/bench/varlab_lgbm.py), from `VarLab/docs/BENCHMARK.md` section 9 and the "
         "published store only. Compared race by race with `VarLab/outputs/benchmark/lgbm/`.", "",
         f"- VarLab store {vl.get('store_version')}, built {vl.get('built_at')}, DBLab build {vl.get('dblab_builds')}; "
         f"rows {meta['rows']:,}, races {meta['races']:,}.",
         f"- LightGBM {run_info['lightgbm']}, {run_info['params']['num_threads']} threads.", "",
         f"**Verdict: {res['verdict']}** (target: every race's log P(winner) within {TOL_LL:g}).", "",
         "| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for p in sorted(res["per_fold"], key=lambda p: (p["scheme"], p["step"], str(p["test_year"]))):
        L.append(f"| {p['scheme']} | {p['step']} | {p['test_year']} | {p['races']:,} | {p['score']:.6f} | "
                 f"{p['ref_score']:.6f} | {p['score_diff']:+.1e} | {p['max_abs_ll_diff']:.1e} | {p[k]} |")
    L += ["", "## Other checks", "",
          f"- Races only in ModelLab / only in VarLab: {res['races_only_ours']} / {res['races_only_ref']}; field size "
          f"differs: {res['n_runners_differ']}; winner differs: {res['winner_differs']}.",
          f"- Fold columns unmatched: {res['fold_columns_unmatched']}; column order differs: {res['order_differs']}.",
          f"- Betfair start coefficient, max abs difference: {res['bf_coef_max_abs_diff']:.1e}.",
          f"- Fold columns whose best iteration / rounds differ: {res['best_iteration_differs']} / "
          f"{res['rounds_differ']}; fitting or validation race counts differ: {res['races_differ']}.",
          f"- Gain importance, max relative difference: {res['gain_importance_max_rel_diff']:.1e}.",
          f"- Fit times (s): {run_info['fit_seconds']}.", "", "## Notes", "", *NOTES, ""]
    (REPORTS / "varlab_benchmark_lgbm.md").write_text("\n".join(L), encoding="utf-8", newline="")
