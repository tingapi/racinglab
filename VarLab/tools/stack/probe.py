"""Stacked indices for LightGBM, by feature set (tools/stack, a probe for ModelLab after E17). E17 found that one
linear win index fitted inside the fold adds +0.0025 to LightGBM over the full set + E13. Do several indices, one per
feature set, add more?
For each set S (CORE, CMT, BS = E9, BEP = E10, BR = E11, TF = E12, CT = E13) and ALL (all of them; Betfair never
enters an index), a conditional logit on the panel's own columns (compare_vf.fit_clogit: standardised, NaN -> mean),
cross-fitted inside each fold: for test year y with training years a, b, the index of y's rows from a fit on a + b,
of a's rows from a fit on b and of b's rows from a fit on a. So no row's index has seen its own race.
Columns stk__<s>_{y} (E.npy, scores/ here; tools/place/compare.py's B.npy copied). Cells over the full set + E13
(BF+CORE+CMT+BS+BEP+BR+TF+CT), both models: + G (the ALL index), + FAM (the seven set indices), + G + FAM.
  python tools/stack/probe.py [--workers 6 --threads 4]"""
import argparse
import importlib.util
import json
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_s = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
CP = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CP)
C = CP.C
PLACE = ROOT / "outputs" / "reports" / "place" / "scores"
OUTD = ROOT / "outputs" / "reports" / "stack" / "scores"
SETS = ["CORE", "CMT", "BS", "BEP", "BR", "TF", "CT"]
FOLD = (2017, 2018, 2019)
CP.BSETS.update({"G": ["stk__all_{y}"], "FAM": [f"stk__{s.lower()}_{{y}}" for s in SETS]})
FULL = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
CELLS = [(c, m) for m in ("clogit", "lgbm") for c in (FULL, f"{FULL}+G", f"{FULL}+FAM", f"{FULL}+G+FAM")]


def matrix(Q, cell):
    a, b = CP.split(cell)
    ia = sorted(Q["col"][n] for n in a)
    return np.column_stack(([np.asarray(Q["X"][:, ia], np.float64)] if ia else []) +
                           ([Q["B"][:, [Q["bcol"][c] for c in b]].astype(np.float64)] if b else []))


def indices():
    CP.OUTD = PLACE
    Q = CP._load()
    race, won, year = Q["race"], Q["won"], Q["year"]
    cols, E = [], []
    t0 = time.time()
    for s in SETS + ["ALL"]:
        X = matrix(Q, "+".join(SETS) if s == "ALL" else s)
        for y in FOLD:
            a, b = [t for t in FOLD if t != y]
            e = np.full(len(race), np.nan)
            for fit_years, pred in (((a, b), y), ((b,), a), ((a,), b)):
                tr, te = np.isin(year, fit_years), year == pred
                eta, _ = C.fit_clogit(X[tr], won[tr], C._starts(race[tr]), X[te])
                e[te] = eta
            cols.append(f"stk__{s.lower()}_{y}")
            E.append(e)
        print(f"  {s:5s} {X.shape[1]:4d} columns ({time.time() - t0:.0f} s)", flush=True)
    E = np.column_stack(E).astype(np.float32)
    assert np.isfinite(E).all()
    OUTD.mkdir(parents=True, exist_ok=True)
    for n in ("B.npy", "cols.json"):
        shutil.copy(PLACE / n, OUTD / n)
    np.save(OUTD / "E.npy", E)
    (OUTD / "ecols.json").write_text(json.dumps(cols))


def run(job):
    CP.OUTD = OUTD
    return CP.run(job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    if not (OUTD / "E.npy").exists():
        indices()
    out = OUTD / "results.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = [(c, m, y, a.threads) for c, m in CELLS for y in CP.YEARS if f"{c}|{m}|{y}" not in res]
    J.sort(key=lambda j: j[1] == "clogit")
    print(f"{len(J)} fits", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for c, m, y, g, info in ex.map(run, J):
            res[f"{c}|{m}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{c}__{m}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {m:6s} {c:34s} {y} {g.mean():.4f} {info}", flush=True)


if __name__ == "__main__":
    main()
