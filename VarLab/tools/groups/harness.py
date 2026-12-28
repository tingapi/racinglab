"""The scoring harness of tools/groups (docs/PLAN_GROUPS.md): the benchmark's races and LightGBM over the base step 6 +
the 71 first-round ports, plus a test's own columns from a parquet; cells are column lists written to cells.json, so
worker processes need no test module. Seeds change LightGBM's bagging and column sampling only (the validation draw
stays the benchmark's); gains are paired by race against a control, each race's log-likelihood averaged over seeds.
(tools/groups/grades.py has its own copy of this harness, as it ran.)"""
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
DB = ROOT / "outputs" / "varlab.duckdb"
PORT_TABLES = ("age_rnr", "pace_rank", "pace_hl7", "beh_trn", "beh_rnr", "vsm_scope")
FITS = [("panel", 2017, (2018, 2019)), ("panel", 2018, (2017, 2019)), ("panel", 2019, (2017, 2018)),
        ("wf", 2018, (2017,))]                                   # wf 2019 = panel 2019


def _np(v):
    return np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32)


def panel(out, parquet, must_have=()):
    """X.npy (base, ports, the parquet's columns in k order), meta.npz, columns.json."""
    import duckdb
    t0 = time.time()
    con = duckdb.connect(str(DB), read_only=True)
    S = BM.column_sets(con)
    P = BM.build_panel(con, S)
    base = [n for n, _, _ in BM.step_columns(S, 6, "lgbm")]
    assert all(n in base for n in must_have), [n for n in must_have if n not in base]
    cols, names, ports = [P["X"][:, P["col"][n]] for n in base], list(base), []
    for t in PORT_TABLES:
        ns = [r[0] for r in con.execute("SELECT name FROM feat.catalog WHERE tbl = ? ORDER BY name", [t]).fetchall()]
        d = con.execute(f"SELECT {', '.join(f'f.{chr(34)}{n}{chr(34)}' for n in ns)} FROM k "
                        f"LEFT JOIN feat.{t} f USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
        for n in ns:
            cols.append(_np(d[n]))
            names.append(n)
            ports.append(n)
    assert len(ports) == 71
    con.execute(f"CREATE TEMP TABLE gc AS SELECT * FROM read_parquet('{Path(parquet).as_posix()}')")
    extra = [c for c in con.execute("SELECT * FROM gc LIMIT 0").fetchnumpy() if c not in ("race_id", "runner_id")]
    d = con.execute(f"SELECT {', '.join(f'g.{chr(34)}{c}{chr(34)}' for c in extra)}, g.race_id IS NULL AS miss FROM k "
                    f"LEFT JOIN gc g USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
    assert not np.asarray(d["miss"]).any()
    for c in extra:
        cols.append(_np(d[c]))
        names.append(c)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "X.npy", np.column_stack(cols))
    np.savez(out / "meta.npz", race=P["race"], runner=P["runner"], year=P["year"], won=P["won"])
    (out / "columns.json").write_text(json.dumps({"base": base, "names": names, "ports": ports}, indent=0), newline="\n")
    print(f"{len(P['race']):,} rows, {len(base)} base + 71 ports + {len(extra)} test columns ({time.time() - t0:,.0f}s)")


def columns(out):
    return json.loads((out / "columns.json").read_text())


def write_cells(out, cells):
    (out / "cells.json").write_text(json.dumps(cells, indent=0), newline="\n")


def _sfx(seed):
    return "" if seed == 0 else f"__s{seed}"


def _fit(job):
    out, cell, scheme, year, train, threads, seed = job
    out = Path(out)
    BM.LGB["seed"] = seed
    m = np.load(out / "meta.npz")
    c = columns(out)
    P = {"X": np.load(out / "X.npy", mmap_mode="r"), "col": {n: j for j, n in enumerate(c["names"])},
         "race": m["race"], "runner": m["runner"], "year": m["year"], "won": m["won"]}
    cols = [(n, None, None) for n in json.loads((out / "cells.json").read_text())[cell]]
    t0 = time.time()
    r = BM.fit_lgbm(P, cols, list(train), year, threads)
    (out / "ll").mkdir(exist_ok=True)
    np.save(out / "ll" / f"{cell}__{scheme}_{year}{_sfx(seed)}.npy", np.column_stack([r["race_id"], r["ll"]]))
    return cell, scheme, year, seed, float(np.mean(r["ll"])), r["best_iteration"], len(cols), time.time() - t0


def run(out, cells, seeds, workers=4, threads=6):
    jobs = [(str(out), c, s, y, tr, threads, sd) for sd in seeds for c in cells for s, y, tr in FITS
            if not (out / "ll" / f"{c}__{s}_{y}{_sfx(sd)}.npy").exists()]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for cell, s, y, sd, ll, it, nc, sec in ex.map(_fit, jobs):
            print(f"{time.time() - t0:7,.0f}s  {cell:8s} {s} {y} seed {sd}  mean ll {ll:.5f}  {nc} cols  {it} rounds  "
                  f"({sec:,.0f}s)", flush=True)


def summary(out, cells, seeds, control):
    res = {}
    for scheme, years in (("panel", (2017, 2018, 2019)), ("wf", (2018, 2019))):
        tag = lambda y: f"{'wf' if scheme == 'wf' and y == 2018 else 'panel'}_{y}"   # noqa: E731
        ld = lambda cell, y, sd: np.load(out / "ll" / f"{cell}__{tag(y)}{_sfx(sd)}.npy")   # noqa: E731
        for cell in cells:
            if cell == control:
                continue
            g_all, by, per = [], {}, {sd: [] for sd in seeds}
            for y in years:
                a = [ld(control, y, sd) for sd in seeds]
                b = [ld(cell, y, sd) for sd in seeds]
                assert all((x[:, 0] == a[0][:, 0]).all() for x in a + b)
                for sd, x, z in zip(seeds, a, b):
                    per[sd].append(z[:, 1] - x[:, 1])
                g = np.mean([z[:, 1] for z in b], 0) - np.mean([x[:, 1] for x in a], 0)
                by[y] = float(g.mean())
                g_all.append(g)
            g = np.concatenate(g_all)
            se = float(g.std(ddof=1) / np.sqrt(len(g)))
            ps = {sd: float(np.concatenate(v).mean()) for sd, v in per.items()}
            res[f"{cell}__{scheme}"] = {"gain": float(g.mean()), "se": se, "years": by, "per_seed": ps, "races": len(g)}
            print(f"{cell:8s} {scheme:5s} vs {control}, {len(seeds)} seeds: {g.mean():+.5f} (se {se:.5f}, "
                  f"{g.mean() - 1.96 * se:+.5f} .. {g.mean() + 1.96 * se:+.5f})  "
                  + "  ".join(f"{y} {by[y]:+.5f}" for y in years) + "   seeds " + " ".join(f"{v:+.5f}" for v in ps.values()))
    (out / "results.json").write_text(json.dumps(res, indent=1), newline="\n")
