"""Past prices at the off or 60 s before it: VarLab's suggested test (VarLab note to ModelLab, 2026-12-24, store 0.5).

    load()      the market-history tables and the non-market ports on the benchmark rows (opens the VarLab store
                briefly) -> OUT/M.npy, columns.csv, load.json
    run()       LightGBM over step 6 without its four vsm columns + the non-market ports (the base), adding the off set,
                the 60 s set, both, and the two movement variants; then step 6 + all 71 ports as before (continuity)
    report()    reports/past_prices.md

Research only: outputs in outputs/past_prices. The race being predicted is read at 60 s in every block; only the past
races' reference price differs.
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS, REPORTS
from ..inputs import open_stores
from . import ports as bp
from . import varlab as bv

OUT = OUTPUTS / "past_prices"
BEST = OUT / "best"                    # step 6 (as published) + all 71 ports, for continuity with store 0.4
MARKET = ("vsm", "vsm_scope", "vsm_m060", "vsm_scope_m060")
MOVE = ("__steam__", "__late__", "__move__")


def _non_market_port(tbl, name):
    p = bp._port_of(tbl, name)
    return p if p and p != "market" else None


def load():
    """The four market tables and the non-market port columns on the benchmark rows (bench/varlab.load first)."""
    d, meta = bv.read_data()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        live = inp.contracts["varlab"].row
        if str(live.get("store_version")) != str(meta["provenance"]["varlab"]["store_version"]):
            raise RuntimeError("the benchmark data were loaded from another store version; rerun bench-varlab load")
        cat = inp.con.execute(f"SELECT name, family, tbl FROM {inp.table('varlab', 'feat.catalog')}").df()
        cat["set"] = [t if t in MARKET else ("port" if _non_market_port(t, n) else None) for t, n in zip(cat.tbl, cat.name)]
        cat["port"] = [bp._port_of(t, n) for t, n in zip(cat.tbl, cat.name)]
        cat = cat[cat.set.notna()].reset_index(drop=True)
        con = inp.con
        con.register("rows_df", pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]}))
        M = np.full((len(d["race_id"]), len(cat)), np.nan, dtype=np.float32)
        for tbl, g in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in g.name)
            q = (f"SELECT r.race_id, r.runner_id, {sel} FROM rows_df r LEFT JOIN {inp.table('varlab', 'feat.' + tbl)} t "
                 f"ON t.source = 'dblab_gbgb' AND t.race_id = r.race_id AND t.runner_id = r.runner_id "
                 f"ORDER BY r.race_id, r.runner_id")
            x = con.execute(q).fetchnumpy()
            if not (np.array_equal(x["race_id"], d["race_id"]) and np.array_equal(x["runner_id"], d["runner_id"])):
                raise RuntimeError(f"{tbl}: rows out of order")
            for c in g.name:
                M[:, cat.index[cat.name == c][0]] = bv._f32(x[c])
        prov = inp.provenance()
    np.save(OUT / "M.npy", M)
    cat.to_csv(OUT / "columns.csv", index=False)
    info = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "columns": len(cat),
            "per_set": cat.set.value_counts().to_dict(),
            "coverage": {c: round(float(np.mean(~np.isnan(M[:, i]))), 4) for i, c in enumerate(cat.name)},
            "provenance": prov, "seconds": round(time.time() - t0, 1)}
    (OUT / "load.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8", newline="")
    return {k: v for k, v in info.items() if k != "coverage"}


def base_vsm():
    """Step 6's own vsm columns (left out of the base so that no past-price column is in it)."""
    c = bv.ref_columns()
    return list(c[(c.step == 6) & c.column.str.startswith("vsm")].column)


def blocks():
    cat = pd.read_csv(OUT / "columns.csv")
    col = lambda m: [f"m:{c}" for c in cat.name[m]]
    port = cat.set == "port"
    off = cat.set.isin(["vsm", "vsm_scope"])
    m60 = cat.set.isin(["vsm_m060", "vsm_scope_m060"])
    mov = cat.tbl.eq("vsm") & cat.name.str.contains("|".join(MOVE))
    return {"B": col(port), "B+OFF": col(port | off), "B+M60": col(port | m60), "B+BOTH": col(port | off | m60),
            "B+M60+MOVE": col(port | m60 | mov), "B+OFF-MOVE": col(port | (off & ~mov))}


def _add():
    M = np.load(OUT / "M.npy")
    cat = pd.read_csv(OUT / "columns.csv")
    return {f"m:{c}": M[:, i] for i, c in enumerate(cat.name)}


def run(threads=32):
    from . import legacy as bl
    add = _add()
    a = bl.lgbm_run(None, (6,), threads, extra=blocks(), resume=True, add=add, out=OUT, drop=base_vsm())
    cat = pd.read_csv(OUT / "columns.csv")
    allp = [f"m:{c}" for c in cat.name[cat.port.notna()]]          # the 71 ports as store 0.4 named them
    b = bl.lgbm_run(None, (6,), threads, extra={"P_all": allp}, resume=True, add=add, out=BEST)
    return {"test": a, "best": b}


COMPARE = (("off set over the base", "B+OFF", "B"), ("60 s set over the base", "B+M60", "B"),
           ("both over the base", "B+BOTH", "B"), ("off - 60 s", "B+OFF", "B+M60"),
           ("both - off", "B+BOTH", "B+OFF"), ("both - 60 s", "B+BOTH", "B+M60"),
           ("60 s + movement over the base", "B+M60+MOVE", "B"), ("off - (60 s + movement)", "B+OFF", "B+M60+MOVE"),
           ("off without movement over the base", "B+OFF-MOVE", "B"),
           ("movement's part of the off set", "B+OFF", "B+OFF-MOVE"))


def report():
    r = pd.read_parquet(OUT / "races.parquet")
    rb = pd.read_parquet(BEST / "races.parquet")
    info = json.loads((OUT / "load.json").read_text(encoding="utf-8"))
    b = blocks()
    prov = info["provenance"]["varlab"]
    rows = []
    for lab, x, y in COMPARE:
        pr = bp._paired(r, x, y)
        n = len(b[x]) - len(b["B"]) if y == "B" else f"{len(b[x]) - len(b['B'])} vs {len(b[y]) - len(b['B'])}"
        rows.append((lab, n, *bp._fmt(pr["panel"]), *bp._fmt(pr["walkforward"])))
    pb = bp._paired(rb, "P_all", "BASE")
    best = bp._paired(r.assign(block=r.block.map(lambda v: "T:" + v)).pipe(lambda t: pd.concat([t, rb])),
                      "T:B+OFF", "P_all")
    L = ["# Past prices at the off or at 60 s (VarLab store 0.5)", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `src/modellab/bench/prices.py`. VarLab store {prov['store_version']} "
         f"(built {prov['built_at']}, DBLab build {prov['dblab_builds']}); {r[r.block == 'B'].race_id.nunique():,} "
         "benchmark races. VarLab's suggested test (note to ModelLab, 2026-12-24).", "",
         f"Base: step 6 without its {len(base_vsm())} `vsm` columns ({', '.join(f'`{c}`' for c in base_vsm())}), plus "
         f"the {len(b['B'])} non-market ports (age, early, behind, home), so that no past-price column is in it. "
         "Off set: `feat.vsm` (34, with steam, late and move) + `feat.vsm_scope` (18). 60 s set: `feat.vsm_m060` + "
         "`feat.vsm_scope_m060` (36, no movement). Movement: the `vsm` steam, late and move columns (12). Today's race "
         "is read at 60 s in every block.", "",
         "LightGBM as VarLab's benchmark (BENCHMARK.md section 9); panel 2017-2019 and walk-forward 2018-2019; gain in "
         "nats per race, paired by race (95%), years better.", "",
         "| Comparison | Cols added | Panel | Years | Walk-forward | Years |", "|---|---|---|---|---|---|"]
    L += [f"| {a} | {n} | {p} | {py} | {w} | {wy} |" for a, n, p, py, w, wy in rows]
    L += ["", "Continuity with store 0.4 (step 6 as published, with its four off-based `vsm` columns now):", "",
          "| Comparison | Panel | Years | Walk-forward | Years |", "|---|---|---|---|---|",
          "| all 71 ports over step 6 (store 0.4: +0.0009 / +0.0005) | {} | {} | {} | {} |".format(
              *bp._fmt(pb["panel"]), *bp._fmt(pb["walkforward"])),
          "| base + off set - (step 6 + all 71 ports) | {} | {} | {} | {} |".format(
              *bp._fmt(best["panel"]), *bp._fmt(best["walkforward"]))]
    (REPORTS / "past_prices.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return rows
