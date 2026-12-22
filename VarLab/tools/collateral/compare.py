"""Does collateral form (tools/collateral, cf.parquet) add? The 112,002 benchmark races of 2017-2019 (store 0.1's
panel, the one the final model's inputs exist for), leave one year out, through tools/place/compare.py: B.npy and E.npy
from the final model's folder (outputs/reports/nn/scores_gru_nodog2s), the CF columns appended to E.npy. Every base
cell is refitted here, so each comparison is paired exactly (same code, threads and seeds).
Cells: Betfair + core 80; the core set F (+ E9-E13); BEST + NNH; the final model (every catalog feature, LightGBM);
and Betfair + CF. Then the direct check: log P(winner) of cf__p_best against E9's bys__p_win.
  python -u tools/collateral/compare.py [--workers 6 --threads 6] [--cells set|model ...]"""
import argparse
import importlib.util
import json
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_s = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
CP = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CP)
SRC = ROOT / "outputs" / "reports" / "nn" / "scores_gru_nodog2s"
OUTD = ROOT / "outputs" / "reports" / "collateral" / "scores"
CF_FILE = ROOT / "outputs" / "reports" / "collateral" / "cf.parquet"
KEYS_DB = ROOT / "outputs" / "varlab_store01_build33.duckdb"      # the panel's own store (row keys only)
CP.OUTD = OUTD
CF = ["cf__mu", "cf__sd", "cf__z", "cf__gap", "cf__p_best", "cf__n_runs", "cf__n_meet", "cf__days"]
NN = json.loads((SRC / "ecols.json").read_text())
CP.BSETS.update({"NNH": [c for c in NN if c.startswith("nn__") and "_pc" not in c],
                 "SEG": ["seg__eta", "seg__p", "seg__dev"], "REC": ["rec__eta", "rec__p"], "CF": CF})
F = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
BEST = f"{F}+PLW+SEG+REC"
FINAL = "BF+ALL+BS+BEP+BR+TF+CT+PLW+SEG+REC+NNH"
CELLS = ([(c, m) for m in ("clogit", "lgbm") for b in ("BF+CORE", F, f"{BEST}+NNH") for c in (b, f"{b}+CF")]
         + [(FINAL, "lgbm"), (f"{FINAL}+CF", "lgbm"), ("BF", "clogit"), ("BF+CF", "clogit")])


def prepare():
    """B / E from the final model's folder, CF appended to E (panel rows: race_id, runner_id order)."""
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(KEYS_DB), read_only=True)
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").df()
    con.close()
    meta = np.load(CP.BA.OUTD / "meta.npz")
    assert (pk["race_id"].to_numpy() == meta["race"]).all(), "panel row order differs"
    cf = pd.read_parquet(CF_FILE)
    m = pk.merge(cf, on=["race_id", "runner_id"], how="left")
    assert len(m) == len(pk) and m["cf__mu"].notna().all(), "panel rows missing from cf.parquet"
    m["cf__days"] = m["cf__days"].fillna(730.0)                      # no run in the window
    E = np.hstack([np.load(SRC / "E.npy"), m[CF].to_numpy(np.float32)])
    for n in ("B.npy", "cols.json"):
        shutil.copy(SRC / n, OUTD / n)
    np.save(OUTD / "E.npy", E)
    (OUTD / "ecols.json").write_text(json.dumps(NN + CF))
    print("CF on the panel:\n" + m[CF].describe().round(3).to_string(), flush=True)
    return m


def direct(m):
    """log P(winner) + ln n per race: CF's p_best against E9's bys__p_win, on the panel."""
    Q = CP._load()
    won, race = Q["won"].astype(bool), Q["race"]
    n = pd.Series(race).map(pd.Series(race).value_counts()).to_numpy()
    out = {}
    for name, p in (("cf__p_best", m["cf__p_best"].to_numpy()), ("bys__p_win", Q["B"][:, Q["bcol"]["bys__p_win"]])):
        p = np.clip(np.asarray(p, np.float64), 1e-4, 1)
        s = pd.Series(p).groupby(race).transform("sum").to_numpy()       # renormalise within the race
        g = np.log(p[won] / s[won]) + np.log(n[won])
        out[name] = {"gain": float(g.mean()), **{str(y): float(g[Q["year"][won] == y].mean()) for y in CP.YEARS}}
        print(f"direct: {name:11s} {out[name]['gain']:.4f}  " +
              "  ".join(f"{y} {out[name][str(y)]:.4f}" for y in CP.YEARS), flush=True)
    c = np.corrcoef(m["cf__mu"], Q["B"][:, Q["bcol"]["bys__mu"]])[0, 1]
    print(f"corr(cf__mu, bys__mu) {c:.3f}", flush=True)
    return out


def run(job):
    CP.OUTD = OUTD
    return CP.run(job)


def summary(res):
    rows = []
    for c, m in CELLS:
        if "+CF" not in c:
            continue
        b = c.replace("+CF", "")
        if not all(f"{x}|{m}|{y}" in res for x in (b, c) for y in CP.YEARS):
            continue
        d = [float(np.mean(np.load(OUTD / f"{c}__{m}__{y}.npy") - np.load(OUTD / f"{b}__{m}__{y}.npy")))
             for y in CP.YEARS]
        g = np.concatenate([np.load(OUTD / f"{c}__{m}__{y}.npy") - np.load(OUTD / f"{b}__{m}__{y}.npy")
                            for y in CP.YEARS])
        base = np.concatenate([np.load(OUTD / f"{b}__{m}__{y}.npy") for y in CP.YEARS]).mean()
        rows.append({"base": b, "model": m, "base_score": round(float(base), 4), "gain": round(float(g.mean()), 5),
                     "se": round(float(g.std() / np.sqrt(len(g))), 5), **{str(y): round(v, 5) for y, v in
                                                                          zip(CP.YEARS, d)}})
    df = pd.DataFrame(rows)
    print(df.to_string(index=False), flush=True)
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--cells", nargs="*", help="set|model (default all)")
    a = ap.parse_args()
    m = prepare()
    dres = direct(m)
    cells = [tuple(c.split("|")) for c in a.cells] if a.cells else CELLS
    out = OUTD / "results.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = [(c, mo, y, a.threads) for c, mo in cells for y in CP.YEARS if f"{c}|{mo}|{y}" not in res]
    J.sort(key=lambda j: (j[1] == "clogit", -len(j[0])))             # the heavy LightGBM fits first
    print(f"{len(J)} fits", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for c, mo, y, g, info in ex.map(run, J):
            res[f"{c}|{mo}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{c}__{mo}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {mo:6s} {c:44s} {y} {g.mean():.4f} {info}", flush=True)
    df = summary(res)
    df.to_csv(OUTD.parent / "gains.csv", index=False)
    (OUTD.parent / "direct.json").write_text(json.dumps(dres, indent=1))


if __name__ == "__main__":
    main()
