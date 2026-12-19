"""Evaluation of the neural features (tools/nn) on the 112,002 benchmark races of 2017-2019, conditional logit and
LightGBM, through tools/place/compare.py's panel, fitters and sets (E.npy here: NN, then stack2's SEG / REC).
  walk-forward (default)  the final model trained on earlier years only: 2017 -> 2018, 2017-2018 -> 2019
  --panel                 the standard leave-one-year-out panel (2017, 2018, 2019), for comparability
Cells: F = the full set + E13; BEST = F + PLW + SEG + REC; BEST + NN; F + NN; BF + NN.
  python tools/nn/walkforward.py [--panel] [--workers 6 --threads 4] [--nn-only] [--years 2019]
  a variant's scores: set NN_TAG=notrn (reads and writes scores_notrn/; features.py copies the base cells there)"""
import argparse
import importlib.util
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_s = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
CP = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CP)
OUTD = ROOT / "outputs" / "reports" / "nn" / ("scores_" + os.environ["NN_TAG"] if os.environ.get("NN_TAG") else "scores")
CP.OUTD = OUTD
NN = json.loads((OUTD / "ecols.json").read_text()) if (OUTD / "ecols.json").exists() else []
CP.BSETS.update({"NN": [c for c in NN if c.startswith("nn__")],
                 "NNH": [c for c in NN if c.startswith("nn__") and "_pc" not in c],   # heads only (no fold PCs)
                 "SEG": ["seg__eta", "seg__p", "seg__dev"],
                 "REC": ["rec__eta", "rec__p"],
                 **{f"PSR{k}": [f"plw{k}__eta", f"plw{k}__p", f"seg{k}__eta", f"seg{k}__p", f"seg{k}__dev",
                                f"rec{k}__eta", f"rec{k}__p"] for k in "ER"}})   # tools/refit (expanding, rolling)
F = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
BEST = f"{F}+PLW+SEG+REC"
CELLS = [(c, m) for m in ("clogit", "lgbm") for c in (F, BEST, f"{BEST}+NN", f"{F}+NN", "BF+NN")]
# heads only: the dog-vector PCs are fitted per fold, so their signs and rotation differ between years (pc1 is +-0.93
# correlated with the win z-score, its sign flipping by fold); a model trained on one fold's rows misreads another's
_A = "BF+ALL+BS+BEP+BR+TF+CT"   # every catalog feature + E9-E13 (LightGBM only, as tools/place)
CELLS_A = [(c, "lgbm") for c in (_A, f"{_A}+PLW+SEG+REC", f"{_A}+PLW+SEG+REC+NNH")]
CELLS_R = [(c, m) for m in ("clogit", "lgbm") for c in (f"{F}+PSRE", f"{F}+PSRR", f"{F}+PSRE+NNH", f"{F}+PSRR+NNH")]
CELLS_H = [(c, m) for m in ("clogit", "lgbm") for c in (f"{BEST}+NNH", f"{F}+NNH", "BF+NNH")]
C = CP.C


def run_wf(job):
    """As tools/place/compare.py run, but trained on the years before the test year only."""
    cell, model, y, threads = job
    CP.OUTD = OUTD
    Q = CP._load()
    t0 = time.time()
    a, b = CP.split(cell)
    ia = sorted(Q["col"][n] for n in a)
    X = np.column_stack(([np.asarray(Q["X"][:, ia], np.float64)] if ia else []) +
                        ([Q["B"][:, [Q["bcol"][c] for c in b]].astype(np.float64)] if b else []))
    race, won, year = Q["race"], Q["won"], Q["year"]
    tr, te = year < y, year == y
    Xtr, Xte = X[tr], X[te]
    st_tr, st_te = C._starts(race[tr]), C._starts(race[te])
    info = {"cols": X.shape[1]}
    if model == "clogit":
        eta, _ = C.fit_clogit(Xtr, won[tr], st_tr, Xte)
    else:
        init_tr, init_te = np.zeros(tr.sum()), np.zeros(te.sum())
        if "BF" in cell.split("+"):
            j = ia.index(Q["col"]["bf"])
            bb, _ = CP.report.clogit(Xtr[:, [j]], won[tr], st_tr)
            init_tr, init_te = bb[0] * Xtr[:, j], bb[0] * Xte[:, j]
        eta, info["rounds"] = C.fit_lgbm(Xtr, won[tr], race[tr], Xte, init_tr, init_te, threads)
    g = C.race_ll(eta, won[te], st_te) + np.log(np.diff(np.append(st_te, te.sum())))
    info["s"] = round(time.time() - t0)
    return cell, model, y, g, info


def run_panel(job):
    CP.OUTD = OUTD
    return CP.run(job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--nn-only", action="store_true", help="only the cells with NN (the others copied from scores/)")
    ap.add_argument("--years", nargs="*", type=int)
    ap.add_argument("--heads", action="store_true", help="the heads-only cells (NNH) instead")
    ap.add_argument("--all", action="store_true", help="the every-catalog-feature cells (LightGBM; ~4.4 GB a fit)")
    ap.add_argument("--refit", action="store_true", help="tools/refit's fresher PLW / SEG / REC cells")
    ap.add_argument("--cells", nargs="*", help="explicit cells as set|model (overrides the lists)")
    a = ap.parse_args()
    tag, years, fn = ("panel", CP.YEARS, run_panel) if a.panel else ("wf", (2018, 2019), run_wf)
    years = a.years or years
    cells = [tuple(c.split("|")) for c in a.cells] if a.cells else CELLS_R if a.refit else CELLS_A if a.all else \
        CELLS_H if a.heads else [(c, m) for c, m in CELLS if not a.nn_only or "NN" in c.split("+")]
    out = OUTD / f"results_{tag}.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = [(c, m, y, a.threads) for c, m in cells for y in years if f"{c}|{m}|{y}" not in res]
    J.sort(key=lambda j: j[1] == "clogit")
    print(f"{tag}: {len(J)} fits", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for c, m, y, g, info in ex.map(fn, J):
            res[f"{c}|{m}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{tag}__{c}__{m}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {m:6s} {c:36s} {y} {g.mean():.4f} {info}", flush=True)


if __name__ == "__main__":
    main()
