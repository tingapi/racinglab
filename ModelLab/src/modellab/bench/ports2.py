"""Assessment of VarLab's round-2 ports (docs/requests/VARLAB_legacy_ports_2.md; VarLab store 0.6, E20).

    load()      the three round-2 tables on the benchmark rows (opens the VarLab store briefly) -> OUT/S.npy, ports2.csv
    run()       LightGBM over the current best (step 6 without its four vsm columns + the 53 non-market ports + the 52
                off-price columns, bench/prices.py): + block 1, + block 2, + both, + the legacy market-surprise and
                metres-behind themes (the bar)
    report()    reports/legacy_ports_2.md

Research only: outputs in outputs/legacy_ports_2.
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS, REPORTS
from ..inputs import open_stores
from . import ports as bp
from . import prices as pp
from . import varlab as bv

OUT = OUTPUTS / "legacy_ports_2"
TABLES = {"vsm_short": "S1", "beh_trn_s": "S2", "beh_rnr_s": "S2"}
THEMES = ("market_surprise", "metres_behind")


def load():
    d, meta = bv.read_data()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        live = inp.contracts["varlab"].row
        if str(live.get("store_version")) != str(meta["provenance"]["varlab"]["store_version"]):
            raise RuntimeError("the benchmark data were loaded from another store version; rerun bench-varlab load")
        cat = inp.con.execute(f"SELECT name, family, tbl FROM {inp.table('varlab', 'feat.catalog')}").df()
        cat = cat[cat.tbl.isin(list(TABLES))].reset_index(drop=True)
        cat["block"] = cat.tbl.map(TABLES)
        con = inp.con
        con.register("rows_df", pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]}))
        S = np.full((len(d["race_id"]), len(cat)), np.nan, dtype=np.float32)
        for tbl, g in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in g.name)
            q = (f"SELECT r.race_id, r.runner_id, {sel} FROM rows_df r LEFT JOIN {inp.table('varlab', 'feat.' + tbl)} t "
                 f"ON t.source = 'dblab_gbgb' AND t.race_id = r.race_id AND t.runner_id = r.runner_id "
                 f"ORDER BY r.race_id, r.runner_id")
            x = con.execute(q).fetchnumpy()
            if not (np.array_equal(x["race_id"], d["race_id"]) and np.array_equal(x["runner_id"], d["runner_id"])):
                raise RuntimeError(f"{tbl}: rows out of order")
            for c in g.name:
                S[:, cat.index[cat.name == c][0]] = bv._f32(x[c])
        prov = inp.provenance()
    np.save(OUT / "S.npy", S)
    cat.to_csv(OUT / "ports2.csv", index=False)
    info = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "columns": len(cat),
            "per_table": cat.tbl.value_counts().to_dict(),
            "coverage": {c: round(float(np.mean(~np.isnan(S[:, i]))), 4) for i, c in enumerate(cat.name)},
            "provenance": prov, "seconds": round(time.time() - t0, 1)}
    (OUT / "ports2.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8", newline="")
    return {k: v for k, v in info.items() if k != "coverage"}


def blocks():
    cat = pd.read_csv(OUT / "ports2.csv")
    th = pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv")
    o = pp.blocks()["B+OFF"]
    s = lambda b: [f"s:{c}" for c in cat.name[cat.block == b]]
    lt = {t: list(th.name[th.theme == t]) for t in THEMES}
    return {"O": o, "O+S1": o + s("S1"), "O+S2": o + s("S2"), "O+S1+S2": o + s("S1") + s("S2"),
            "O+L_market_surprise": o + lt["market_surprise"], "O+L_metres_behind": o + lt["metres_behind"]}


def run(threads=32):
    from . import legacy as bl
    S = np.load(OUT / "S.npy")
    cat = pd.read_csv(OUT / "ports2.csv")
    add = pp._add() | {f"s:{c}": S[:, i] for i, c in enumerate(cat.name)}
    return bl.lgbm_run(None, (6,), threads, extra=blocks(), resume=True, add=add, out=OUT, drop=pp.base_vsm())


COMPARE = (("block 1: market surprise, short decays", "O+S1", "O"),
           ("legacy market_surprise theme", "O+L_market_surprise", "O"),
           ("block 1 - legacy theme", "O+S1", "O+L_market_surprise"),
           ("block 2: metres behind, short decays and sums", "O+S2", "O"),
           ("legacy metres_behind theme", "O+L_metres_behind", "O"),
           ("block 2 - legacy theme", "O+S2", "O+L_metres_behind"),
           ("blocks 1 and 2", "O+S1+S2", "O"),
           ("blocks 1 and 2 - block 2", "O+S1+S2", "O+S2"))


def report():
    r = pd.read_parquet(OUT / "races.parquet")
    imp = pd.read_parquet(OUT / "importance.parquet")
    info = json.loads((OUT / "ports2.json").read_text(encoding="utf-8"))
    b = blocks()
    prov = info["provenance"]["varlab"]
    n0 = len(b["O"])
    rows = []
    for lab, x, y in COMPARE:
        pr = bp._paired(r, x, y)
        n = len(b[x]) - n0 if y == "O" else f"{len(b[x]) - n0} vs {len(b[y]) - n0}"
        rows.append((lab, n, *bp._fmt(pr["panel"]), *bp._fmt(pr["walkforward"])))
    i = imp[imp.block == "O+S1+S2"]
    top = (i[i.column.str.startswith("s:")].groupby("column").gain_importance.mean()
           / i.groupby(["scheme", "test_year"]).gain_importance.sum().mean()).sort_values(ascending=False).head(12)
    L = ["# VarLab's legacy ports, round 2: assessment", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `src/modellab/bench/ports2.py`. VarLab store {prov['store_version']} "
         f"(built {prov['built_at']}, DBLab build {prov['dblab_builds']}); {info['columns']} round-2 features "
         f"({', '.join(f'`feat.{t}` {n}' for t, n in info['per_table'].items())}); "
         f"{r[r.block == 'O'].race_id.nunique():,} benchmark races. The legacy columns are VarLabLegacy store "
         f"{bp.legacy_store()}'s.", "",
         f"Base (the current best, `reports/past_prices.md`): step 6 without its four `vsm` columns, the 53 non-market "
         f"ports and the 52 off-price columns ({n0} added columns). LightGBM as VarLab's benchmark (BENCHMARK.md "
         "section 9); panel 2017-2019 and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years "
         "better.", "",
         "| Comparison | Cols added | Panel | Years | Walk-forward | Years |", "|---|---|---|---|---|---|"]
    L += [f"| {a} | {n} | {p} | {py} | {w} | {wy} |" for a, n, p, py, w, wy in rows]
    L += ["", "## Round-2 features that carry the trees (blocks 1 and 2 over the base)", "",
          "| Feature | Share of the trees' gain |", "|---|---|"]
    L += [f"| `{c.removeprefix('s:')}` | {v:.2%} |" for c, v in top.items()]
    (REPORTS / "legacy_ports_2.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return rows
