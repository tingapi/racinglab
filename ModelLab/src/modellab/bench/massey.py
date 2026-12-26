"""Assessment of VarLab's short-decay Massey ratings (feat.massey_s, store 0.7; block 3 of
docs/requests/VARLAB_legacy_ports_2.md).

    load()      feat.massey_s on the benchmark rows (opens the VarLab store briefly) -> OUT/R.npy, massey_s.csv
    run()       LightGBM over the current best + block 2 (bench/ports2.py): + all six, + the 7-day three, + the 90-day
                three, + the legacy matchup-ratings and run-ratings themes (the bar)
    report()    reports/massey_s.md

Research only: outputs in outputs/massey_s.
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS, REPORTS
from ..inputs import open_stores
from . import ports as bp
from . import ports2 as p2
from . import prices as pp
from . import varlab as bv

OUT = OUTPUTS / "massey_s"
TABLE = "massey_s"
THEMES = ("matchup_ratings", "run_ratings")


def load():
    d, meta = bv.read_data()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        live = inp.contracts["varlab"].row
        if str(live.get("store_version")) != str(meta["provenance"]["varlab"]["store_version"]):
            raise RuntimeError("the benchmark data were loaded from another store version; rerun bench-varlab load")
        cat = inp.con.execute(f"SELECT name, family, tbl FROM {inp.table('varlab', 'feat.catalog')} "
                              f"WHERE tbl = '{TABLE}' ORDER BY name").df()
        con = inp.con
        con.register("rows_df", pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]}))
        sel = ", ".join(f't."{c}"' for c in cat.name)
        x = con.execute(f"SELECT r.race_id, r.runner_id, {sel} FROM rows_df r LEFT JOIN "
                        f"{inp.table('varlab', 'feat.' + TABLE)} t ON t.source = 'dblab_gbgb' AND t.race_id = r.race_id "
                        f"AND t.runner_id = r.runner_id ORDER BY r.race_id, r.runner_id").fetchnumpy()
        if not (np.array_equal(x["race_id"], d["race_id"]) and np.array_equal(x["runner_id"], d["runner_id"])):
            raise RuntimeError("rows out of order")
        R = np.column_stack([bv._f32(x[c]) for c in cat.name])
        prov = inp.provenance()
    np.save(OUT / "R.npy", R)
    cat.to_csv(OUT / "massey_s.csv", index=False)
    info = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "columns": len(cat),
            "coverage": {c: round(float(np.mean(~np.isnan(R[:, i]))), 4) for i, c in enumerate(cat.name)},
            "provenance": prov, "seconds": round(time.time() - t0, 1)}
    (OUT / "massey_s.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8", newline="")
    return {k: v for k, v in info.items() if k != "provenance"}


def blocks():
    cat = pd.read_csv(OUT / "massey_s.csv")
    th = pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv")
    o = p2.blocks()["O+S2"]
    r = lambda m: [f"r:{c}" for c in cat.name[m]]
    b = {"O2": o, "O2+MS": o + r(cat.name.notna()), "O2+MS7": o + r(cat.name.str.endswith("hl7d")),
         "O2+MS90": o + r(cat.name.str.endswith("hl90d"))}
    for t in THEMES:
        b[f"O2+L_{t}"] = o + list(th.name[th.theme == t])
    b["O2+MS+L_matchup_ratings"] = b["O2+MS"] + list(th.name[th.theme == "matchup_ratings"])
    return b


def run(threads=32):
    from . import legacy as bl
    S = np.load(p2.OUT / "S.npy")
    c2 = pd.read_csv(p2.OUT / "ports2.csv")
    R = np.load(OUT / "R.npy")
    cat = pd.read_csv(OUT / "massey_s.csv")
    add = (pp._add() | {f"s:{c}": S[:, i] for i, c in enumerate(c2.name)}
           | {f"r:{c}": R[:, i] for i, c in enumerate(cat.name)})
    return bl.lgbm_run(None, (6,), threads, extra=blocks(), resume=True, add=add, out=OUT, drop=pp.base_vsm())


COMPARE = (("all six massey_s", "O2+MS", "O2"), ("7-day three", "O2+MS7", "O2"), ("90-day three", "O2+MS90", "O2"),
           ("legacy matchup_ratings theme", "O2+L_matchup_ratings", "O2"),
           ("legacy run_ratings theme", "O2+L_run_ratings", "O2"),
           ("massey_s - legacy matchup theme", "O2+MS", "O2+L_matchup_ratings"),
           ("legacy matchup theme over massey_s", "O2+MS+L_matchup_ratings", "O2+MS"))


def report():
    r = pd.read_parquet(OUT / "races.parquet")
    imp = pd.read_parquet(OUT / "importance.parquet")
    info = json.loads((OUT / "massey_s.json").read_text(encoding="utf-8"))
    b = blocks()
    prov = info["provenance"]["varlab"]
    n0 = len(b["O2"])
    rows = []
    for lab, x, y in COMPARE:
        pr = bp._paired(r, x, y)
        n = len(b[x]) - n0 if y == "O2" else f"{len(b[x]) - n0} vs {len(b[y]) - n0}"
        rows.append((lab, n, *bp._fmt(pr["panel"]), *bp._fmt(pr["walkforward"])))
    i = imp[imp.block == "O2+MS"]
    share = (i[i.column.str.startswith("r:")].groupby("column").gain_importance.mean()
             / i.groupby(["scheme", "test_year"]).gain_importance.sum().mean()).sort_values(ascending=False)
    L = ["# VarLab's short-decay Massey ratings (`feat.massey_s`): assessment", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `src/modellab/bench/massey.py`. VarLab store {prov['store_version']} "
         f"(built {prov['built_at']}, DBLab build {prov['dblab_builds']}); {info['columns']} features; "
         f"{r[r.block == 'O2'].race_id.nunique():,} benchmark races. Legacy columns: VarLabLegacy store "
         f"{bp.legacy_store()}.", "",
         f"Base: the current best (step 6 without its four `vsm` columns, the 53 non-market ports, the 52 off-price "
         f"columns) + round-2 block 2 ({n0} added columns). LightGBM as VarLab's benchmark (BENCHMARK.md section 9); "
         "panel 2017-2019 and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.", "",
         "Coverage on the benchmark rows: " + ", ".join(f"`{c}` {v:.1%}" for c, v in info["coverage"].items()) + ".", "",
         "| Comparison | Cols added | Panel | Years | Walk-forward | Years |", "|---|---|---|---|---|---|"]
    L += [f"| {a} | {n} | {p} | {py} | {w} | {wy} |" for a, n, p, py, w, wy in rows]
    L += ["", "## Share of the trees' gain (all six over the base)", "", "| Feature | Share |", "|---|---|"]
    L += [f"| `{c.removeprefix('r:')}` | {v:.2%} |" for c, v in share.items()]
    (REPORTS / "massey_s.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return rows
