"""VarLab's own check of the E20 legacy ports (ModelLab's request VARLAB_legacy_ports.md) before ModelLab's assessment:
LightGBM over the benchmark's step 6 (docs/BENCHMARK.md section 9: the same races, rows, columns, fit and seed), panel
(leave one year out over 2017-2019), each item added alone and all together, paired by race against step 6 refitted
here. The new columns go after step 6's and keep their NULLs (LightGBM's missing-value handling).
  python tools/legacy_ports/check.py panel            # build the panel arrays (store read-only)
  python tools/legacy_ports/check.py run [--workers 5 --threads 6] [--cells AGE ALL]
  python tools/legacy_ports/check.py summary
Outputs in outputs/reports/legacy_ports/: X.npy, meta.npz, columns.json, ll/<cell>__<year>.npy, results.json,
results.csv."""
import argparse
import importlib.util
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_s = importlib.util.spec_from_file_location("benchmark", ROOT / "tools" / "benchmark" / "benchmark.py")
BM = importlib.util.module_from_spec(_s)
_s.loader.exec_module(BM)
OUT = ROOT / "outputs" / "reports" / "legacy_ports"
E20_TABLES = ("age_rnr", "pace_rank", "pace_hl7", "beh_trn", "beh_rnr", "vsm_scope")


def items(names):
    """Item -> new columns (the request's numbering: 1 age, 2 early pace, 3 market, 4 behind, 5 home pace)."""
    return {
        "AGE": [n for n in names if n.startswith("age__")],
        "EARLY": [n for n in names if "__early_nr__" in n or n == "rnr__early_rel__mean__hl7d"],
        "MKT": [n for n in names if n.startswith("vsmv__")],
        "BEHIND": [n for n in names if "__behind_lnc__" in n],
        "LATE": [n for n in names if "__late_nr__" in n or n == "rnr__late_rel__mean__hl7d"],
        "ALL": list(names),
    }


def panel():
    import duckdb
    from varlab import config
    t0 = time.time()
    con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    S = BM.column_sets(con)
    cols6 = BM.step_columns(S, 6, "lgbm")
    P = BM.build_panel(con, S)
    base = [n for n, _, _ in cols6]
    new = con.execute(f"""SELECT name, tbl FROM feat.catalog WHERE tbl IN ({", ".join(f"'{t}'" for t in E20_TABLES)})
                          ORDER BY tbl, name""").fetchall()
    assert len(new) == 71, len(new)
    cols = [P["X"][:, P["col"][n]] for n in base]
    for t in E20_TABLES:
        ns = [n for n, tb in new if tb == t]
        d = con.execute(f"SELECT {', '.join(f'f.{chr(34)}{n}{chr(34)}' for n in ns)} FROM k "
                        f"LEFT JOIN feat.{t} f USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
        for n in ns:
            v = d[n]
            cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
    names = base + [n for n, _ in new]
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "X.npy", np.column_stack(cols))
    np.savez(OUT / "meta.npz", race=P["race"], runner=P["runner"], year=P["year"], won=P["won"])
    (OUT / "columns.json").write_text(json.dumps({"base": base, "new": [n for n, _ in new]}, indent=0), newline="\n")
    cov = {n: float(np.mean(~np.isnan(c))) for n, c in zip(names[len(base):], cols[len(base):])}
    print(f"{len(P['race']):,} rows, {len(base)} step-6 columns + {len(new)} new ({time.time() - t0:,.0f}s)")
    for n, c in cov.items():
        print(f"  {n:45s} coverage {c:.3f}")


def _load():
    m = np.load(OUT / "meta.npz")
    c = json.loads((OUT / "columns.json").read_text())
    names = c["base"] + c["new"]
    return {"X": np.load(OUT / "X.npy", mmap_mode="r"), "col": {n: j for j, n in enumerate(names)},
            "race": m["race"], "runner": m["runner"], "year": m["year"], "won": m["won"]}, c


def _fit(job):
    cell, year, threads = job
    P, c = _load()
    extra = [] if cell == "STEP6" else items(c["new"])[cell]
    cols = [(n, None, None) for n in c["base"] + extra]
    t0 = time.time()
    r = BM.fit_lgbm(P, cols, [y for y in BM.YEARS if y != year], year, threads)
    (OUT / "ll").mkdir(exist_ok=True)
    np.save(OUT / "ll" / f"{cell}__{year}.npy", np.column_stack([r["race_id"], r["ll"]]))
    return cell, year, float(np.mean(r["ll"])), r["best_iteration"], len(cols), time.time() - t0


def run(cells, workers, threads):
    jobs = [(c, y, threads) for c in cells for y in BM.YEARS if not (OUT / "ll" / f"{c}__{y}.npy").exists()]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for cell, y, ll, it, nc, s in ex.map(_fit, jobs):
            print(f"{time.time() - t0:7,.0f}s  {cell:7s} {y}  mean ll {ll:.5f}  {nc} cols  {it} rounds  ({s:,.0f}s)",
                  flush=True)


def summary():
    m = np.load(OUT / "meta.npz")
    u, first = np.unique(m["race"], return_index=True)
    n_run = np.diff(np.append(np.sort(first), len(m["race"])))
    uni = dict(zip(m["race"][np.sort(first)], -np.log(n_run)))   # log P(winner) of picking at random
    base = {y: np.load(OUT / "ll" / f"STEP6__{y}.npy") for y in BM.YEARS}
    res, rows = {}, []
    for cell in ["STEP6"] + list(items([])):
        if not all((OUT / "ll" / f"{cell}__{y}.npy").exists() for y in BM.YEARS):
            continue
        g_all, s_all, by = [], [], {}
        for y in BM.YEARS:
            a, b = base[y], np.load(OUT / "ll" / f"{cell}__{y}.npy")
            assert (a[:, 0] == b[:, 0]).all()
            g = b[:, 1] - a[:, 1]
            by[y] = float(g.mean())
            g_all.append(g)
            s_all.append(b[:, 1] - np.array([uni[r] for r in b[:, 0]]))
        g = np.concatenate(g_all)
        res[cell] = {"score": float(np.concatenate(s_all).mean()), "gain": float(g.mean()),
                     "se": float(g.std(ddof=1) / np.sqrt(len(g))), "years": by, "races": len(g)}
        rows.append(f"{cell},{res[cell]['score']:.6f},{res[cell]['gain']:+.6f},{res[cell]['se']:.6f},"
                    + ",".join(f"{by[y]:+.6f}" for y in BM.YEARS))
        print(f"{cell:7s} score {res[cell]['score']:.6f}  gain {res[cell]['gain']:+.5f} (se {res[cell]['se']:.5f})  "
              + "  ".join(f"{y} {by[y]:+.5f}" for y in BM.YEARS))
    (OUT / "results.json").write_text(json.dumps(res, indent=1), newline="\n")
    (OUT / "results.csv").write_text("cell,score,gain,se," + ",".join(map(str, BM.YEARS)) + "\n" + "\n".join(rows)
                                     + "\n", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("panel", "run", "summary"))
    ap.add_argument("--cells", nargs="+", default=["STEP6"] + list(items([])))
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "panel":
        panel()
    elif a.cmd == "run":
        run(a.cells, a.workers, a.threads)
    else:
        summary()


if __name__ == "__main__":
    main()
