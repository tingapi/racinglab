"""VarLab's own check of the round-2 legacy ports (ModelLab's request VARLAB_legacy_ports_2.md) before ModelLab's
assessment: LightGBM as the benchmark's (docs/BENCHMARK.md section 9: the same races, rows, fit and seed) over the base
PORTS = step 6 + the 71 first-round ports (E20), each block added alone, paired by race against PORTS refitted here.
Both schemes: panel (leave one year out over 2017-2019) and walk-forward (2018 <- 2017, 2019 <- 2017-2018; the 2019
fit is the panel's). New columns go after the base and keep their NULLs.
  MKT_SHORT   feat.vsm_short (block 1, 36)       BEHIND_SHORT  feat.beh_trn_s + beh_rnr_s (block 2, 12)
  ROUND2      both blocks (48)                   MUP_SHORT / RATE_SHORT  block 3's research columns (research.py)
  python tools/legacy_ports2/check.py panel --db <store with the round-2 tables>
  python tools/legacy_ports2/check.py run [--workers 4 --threads 6]
  python tools/legacy_ports2/check.py summary
Outputs in outputs/reports/legacy_ports2/: X.npy, meta.npz, columns.json, ll/<cell>__<scheme>_<year>.npy,
results.json, results.csv."""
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
OUT = ROOT / "outputs" / "reports" / "legacy_ports2"
PORT_TABLES = ("age_rnr", "pace_rank", "pace_hl7", "beh_trn", "beh_rnr", "vsm_scope")
NEW_TABLES = {"MKT_SHORT": ("vsm_short",), "BEHIND_SHORT": ("beh_trn_s", "beh_rnr_s")}
RESEARCH = {"MUP_SHORT": "mup_short", "RATE_SHORT": "rate_short"}
CELLS = ("PORTS", "MKT_SHORT", "BEHIND_SHORT", "ROUND2", "MUP_SHORT", "RATE_SHORT")
FITS = [("panel", 2017, (2018, 2019)), ("panel", 2018, (2017, 2019)), ("panel", 2019, (2017, 2018)),
        ("wf", 2018, (2017,))]                                   # wf 2019 = panel 2019


def panel(db):
    import duckdb
    import pyarrow.parquet as pq
    t0 = time.time()
    con = duckdb.connect(db, read_only=True)
    S = BM.column_sets(con)
    P = BM.build_panel(con, S)
    base = [n for n, _, _ in BM.step_columns(S, 6, "lgbm")]
    cols, names, groups = [P["X"][:, P["col"][n]] for n in base], list(base), {}

    def add_tables(tbls, group):
        for t in tbls:
            ns = [r[0] for r in con.execute("SELECT name FROM feat.catalog WHERE tbl = ? ORDER BY name", [t]).fetchall()]
            d = con.execute(f"SELECT {', '.join(f'f.{chr(34)}{n}{chr(34)}' for n in ns)} FROM k "
                            f"LEFT JOIN feat.{t} f USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
            for n in ns:
                v = d[n]
                cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
                names.append(n)
                groups.setdefault(group, []).append(n)
    add_tables(PORT_TABLES, "PORTS")
    assert len(groups["PORTS"]) == 71, len(groups["PORTS"])
    for cell, tbls in NEW_TABLES.items():
        add_tables(tbls, cell)
    keys = con.execute("SELECT race_id, runner_id FROM k ORDER BY i").fetchnumpy()
    for cell, f in RESEARCH.items():
        if not (OUT / f"{f}.parquet").exists():
            print(f"{cell}: {f}.parquet not there yet, left out (run panel again once it is)")
            continue
        tb = pq.read_table(OUT / f"{f}.parquet")
        con.register("res_tbl", tb)
        ns = [c for c in tb.column_names if c not in ("race_id", "runner_id")]
        d = con.execute(f"SELECT {', '.join(f'x.{chr(34)}{n}{chr(34)}' for n in ns)} FROM k "
                        f"LEFT JOIN res_tbl x USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
        for n in ns:
            v = d[n]
            cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
            names.append(n)
            groups.setdefault(cell, []).append(n)
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "X.npy", np.column_stack(cols))
    np.savez(OUT / "meta.npz", race=P["race"], runner=P["runner"], year=P["year"], won=P["won"],
             keys_race=keys["race_id"], keys_runner=keys["runner_id"])
    (OUT / "columns.json").write_text(json.dumps({"base": base, "names": names, "groups": groups}, indent=0),
                                      newline="\n")
    print(f"{len(P['race']):,} rows, {len(base)} step-6 columns + " + ", ".join(f"{g} {len(v)}" for g, v in groups.items())
          + f" ({time.time() - t0:,.0f}s)")
    for g, ns in groups.items():
        if g != "PORTS":
            for n in ns:
                print(f"  {g:12s} {n:45s} coverage {float(np.mean(~np.isnan(cols[names.index(n)]))):.3f}")


def _load():
    m = np.load(OUT / "meta.npz")
    c = json.loads((OUT / "columns.json").read_text())
    return {"X": np.load(OUT / "X.npy", mmap_mode="r"), "col": {n: j for j, n in enumerate(c["names"])},
            "race": m["race"], "runner": m["runner"], "year": m["year"], "won": m["won"]}, c


def cell_columns(c, cell):
    g = c["groups"]
    extra = {"PORTS": [], "ROUND2": g["MKT_SHORT"] + g["BEHIND_SHORT"]}.get(cell, g.get(cell, []))
    return c["base"] + g["PORTS"] + extra


def _fit(job):
    cell, scheme, year, train, threads = job
    P, c = _load()
    cols = [(n, None, None) for n in cell_columns(c, cell)]
    t0 = time.time()
    r = BM.fit_lgbm(P, cols, list(train), year, threads)
    (OUT / "ll").mkdir(exist_ok=True)
    np.save(OUT / "ll" / f"{cell}__{scheme}_{year}.npy", np.column_stack([r["race_id"], r["ll"]]))
    return cell, scheme, year, float(np.mean(r["ll"])), r["best_iteration"], len(cols), time.time() - t0


def run(cells, workers, threads):
    jobs = [(c, s, y, tr, threads) for c in cells for s, y, tr in FITS
            if not (OUT / "ll" / f"{c}__{s}_{y}.npy").exists()]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for cell, s, y, ll, it, nc, sec in ex.map(_fit, jobs):
            print(f"{time.time() - t0:7,.0f}s  {cell:12s} {s} {y}  mean ll {ll:.5f}  {nc} cols  {it} rounds  ({sec:,.0f}s)",
                  flush=True)


def summary():
    res, rows = {}, []
    for scheme, years in (("panel", (2017, 2018, 2019)), ("wf", (2018, 2019))):
        tag = lambda y: f"{'wf' if scheme == 'wf' and y == 2018 else 'panel'}_{y}"   # noqa: E731
        base = {y: np.load(OUT / "ll" / f"PORTS__{tag(y)}.npy") for y in years}
        for cell in CELLS[1:]:
            if not all((OUT / "ll" / f"{cell}__{tag(y)}.npy").exists() for y in years):
                continue
            g_all, by = [], {}
            for y in years:
                a, b = base[y], np.load(OUT / "ll" / f"{cell}__{tag(y)}.npy")
                assert (a[:, 0] == b[:, 0]).all()
                g = b[:, 1] - a[:, 1]
                by[y] = float(g.mean())
                g_all.append(g)
            g = np.concatenate(g_all)
            se = float(g.std(ddof=1) / np.sqrt(len(g)))
            res[f"{cell}__{scheme}"] = {"gain": float(g.mean()), "se": se, "years": by, "races": len(g)}
            rows.append(f"{cell},{scheme},{g.mean():+.6f},{se:.6f}," + ",".join(f"{y}:{by[y]:+.6f}" for y in years))
            print(f"{cell:12s} {scheme:5s} gain {g.mean():+.5f} (se {se:.5f}, {g.mean() - 1.96 * se:+.5f} .. "
                  f"{g.mean() + 1.96 * se:+.5f})  " + "  ".join(f"{y} {by[y]:+.5f}" for y in years))
    (OUT / "results.json").write_text(json.dumps(res, indent=1), newline="\n")
    (OUT / "results.csv").write_text("cell,scheme,gain,se,years\n" + "\n".join(rows) + "\n", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("panel", "run", "summary"))
    ap.add_argument("--db", default=str(ROOT / "outputs" / "varlab.duckdb"))
    ap.add_argument("--cells", nargs="+", default=list(CELLS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "panel":
        panel(a.db)
    elif a.cmd == "run":
        run(a.cells, a.workers, a.threads)
    else:
        summary()


if __name__ == "__main__":
    main()
