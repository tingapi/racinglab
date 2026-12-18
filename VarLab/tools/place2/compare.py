"""Scores the E17b second-place features (build.py) over the full set + E13 on the 112,002 benchmark races of 2017-2019, leave one
year out, conditional logit and LightGBM, through tools/place/compare.py (its panel and fits; PLW from its B.npy).
Sets: PLW (E17's stacked win index), S2 (the second-place features), SEG and REC (stack2, appended here too).
  python tools/place2/compare.py [--workers 6 --threads 4]"""
import argparse
import importlib.util
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_s = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
CP = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CP)
OUTD = ROOT / "outputs" / "reports" / "place2" / "scores"
CP.OUTD = OUTD
CP.BSETS.update({"S2": ["s2__eta_off", "s2__dev", "s2__eta_free", "s2__p_second", "s2__p_top2"],
                 "SEG": ["seg__eta", "seg__p", "seg__dev"], "REC": ["rec__eta", "rec__p"]})
F = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
CELLS = [(c, m) for m in ("clogit", "lgbm") for c in
         (F, f"{F}+PLW", f"{F}+PLW+S2", f"{F}+PLW+SEG+REC", f"{F}+PLW+SEG+REC+S2")]


def append_stack2():
    """stack2's SEG / REC columns appended after S2 (same panel rows)."""
    s2 = ROOT / "outputs" / "reports" / "stack2" / "scores"
    E, c = np.load(OUTD / "E.npy"), json.loads((OUTD / "ecols.json").read_text())
    if "seg__eta" in c:
        return
    E2, c2 = np.load(s2 / "E.npy"), json.loads((s2 / "ecols.json").read_text())
    keep = [i for i, n in enumerate(c2) if n.startswith(("seg__", "rec__"))]
    np.save(OUTD / "E.npy", np.hstack([E, E2[:, keep]]))
    (OUTD / "ecols.json").write_text(json.dumps(c + [c2[i] for i in keep]))


def run(job):
    CP.OUTD = OUTD
    return CP.run(job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    append_stack2()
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
            print(f"{time.time() - t0:6.0f} s  {m:6s} {c:40s} {y} {g.mean():.4f} {info}", flush=True)


if __name__ == "__main__":
    main()
