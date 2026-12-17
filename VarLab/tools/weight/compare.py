"""Does a dog's last known weight add to the finish (E18 cheap test, tools/weight)? Plain weight columns scored over
the full set + E13 on the 112,002 benchmark races of 2017-2019, leave one year out, conditional logit and LightGBM,
through tools/place/compare.py (the same panel, fits and base columns; its B.npy is copied here and the weight
columns appended as E.npy). LightGBM is left to find any interaction (distance, track, grade, age).
Sets:
  WTO  own weight: last kg (earlier days only), within sex z (2015-2016 moments), last less the mean of the last 5,
       kg less the field's mean, rank in the field
  WT   WTO + the inside and outside neighbours' kg and their difference to mine, the field's mean and s.d.
  python tools/weight/compare.py [--workers 6 --threads 4]"""
import argparse
import importlib.util
import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import direct as DR  # noqa: E402

_s = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
CP = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CP)
OUTD = ROOT / "outputs" / "reports" / "weight" / "scores"
CP.OUTD = OUTD
WTO = ["wt__kg", "wt__z_sex", "wt__dev5", "wt__vs_field", "wt__rank"]
WT = WTO + ["wt__in_kg", "wt__out_kg", "wt__in_diff", "wt__out_diff", "wt__field_mean", "wt__field_sd"]
CP.BSETS.update({"WTO": WTO, "WT": WT})
FULL = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
CELLS = [(c, m) for m in ("clogit", "lgbm") for c in (FULL, f"{FULL}+WTO", f"{FULL}+WT")]


def columns():
    """The weight columns for the panel rows (E.npy, ecols.json)."""
    con = duckdb.connect(str(DR.DB), read_only=True)
    d = con.execute(DR.SQL).df()
    w = d["w_last"].to_numpy(np.float64)
    race = d["race_id"].to_numpy()
    new, last = np.r_[True, race[1:] != race[:-1]], np.r_[race[1:] != race[:-1], True]
    fit = (d["year"] <= 2016).to_numpy()
    mom = d[fit].groupby("bitch")["w_last"].agg(["mean", "std"])
    s = pd.DataFrame({"r": race, "w": w})
    g = s.groupby("r")["w"]
    tot, cnt = g.transform("sum").to_numpy(), g.transform("count").to_numpy()
    others = (tot - np.nan_to_num(w)) / (cnt - np.isfinite(w))
    f = {"wt__kg": w,
         "wt__z_sex": ((d["w_last"] - d["bitch"].map(mom["mean"])) / d["bitch"].map(mom["std"])).to_numpy(),
         "wt__dev5": (d["w_last"] - d["w5"]).to_numpy(),
         "wt__vs_field": w - others,
         "wt__rank": g.rank(pct=True).to_numpy(),
         "wt__in_kg": np.where(new, np.nan, np.roll(w, 1)),
         "wt__out_kg": np.where(last, np.nan, np.roll(w, -1)),
         "wt__field_mean": g.transform("mean").to_numpy(),
         "wt__field_sd": g.transform("std").to_numpy()}
    f["wt__in_diff"] = f["wt__in_kg"] - w
    f["wt__out_diff"] = f["wt__out_kg"] - w
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    pos = {(r, u): i for i, (r, u) in enumerate(zip(race.tolist(), d["runner_id"].tolist()))}
    idx = np.array([pos[(r, u)] for r, u in zip(pk["race_id"].tolist(), pk["runner_id"].tolist())])
    E = np.column_stack([np.asarray(f[c], np.float64)[idx] for c in WT]).astype(np.float32)
    print("missing share: " + ", ".join(f"{c} {x:.2%}" for c, x in zip(WT, np.isnan(E).mean(0))), flush=True)
    OUTD.mkdir(parents=True, exist_ok=True)
    for n in ("B.npy", "cols.json"):
        shutil.copy(ROOT / "outputs" / "reports" / "place" / "scores" / n, OUTD / n)
    np.save(OUTD / "E.npy", E)
    (OUTD / "ecols.json").write_text(json.dumps(WT))


def run(job):
    CP.OUTD = OUTD
    return CP.run(job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    if not (OUTD / "E.npy").exists():
        columns()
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
