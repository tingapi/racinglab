"""Assessment of VarLab's ports of the legacy ideas (docs/requests/VARLAB_legacy_ports.md; VarLab store 0.4, E20).

    load()      the port features on the benchmark rows (opens the VarLab store briefly) -> OUT/P.npy, ports.json
    realign()   the cached VarLabLegacy columns (store-0.2 rows) onto the store-0.4 benchmark rows -> legacy L.npy
    run()       LightGBM over step 6 (bench/legacy.lgbm_run) for each port, all ports, the matching legacy themes,
                all 818 legacy columns, and ports + all legacy
    report()    reports/legacy_ports.md

Research only: outputs in outputs/legacy_ports. As the request says, each port is compared with step 6 and with the
legacy columns of its theme (the bar), and all ports with all 818 legacy columns.
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS, REPORTS
from ..inputs import open_stores
from . import varlab as bv


def legacy_store():
    """The VarLabLegacy store version the cached legacy columns were loaded from."""
    m = json.loads((LEG / "data" / "meta.json").read_text(encoding="utf-8"))
    return m["provenance"]["varlablegacy"]["store_version"]

OUT = OUTPUTS / "legacy_ports"
LEG = OUTPUTS / "legacy_assessment"
LEG02 = LEG / "data_store02"                 # the store-0.2 copy the legacy columns are aligned to
BENCH02 = OUTPUTS / "varlab_benchmark" / "data_store02"

# VarLab's answer (VarLab/docs/DECISIONS.md, 2026-12-23): request item -> its tables
PORTS = {"age": ("age_rnr",), "early": ("pace_rank:early", "pace_hl7:early"),
         "market": ("vsm_scope",), "behind": ("beh_trn", "beh_rnr"), "home": ("pace_rank:late", "pace_hl7:late")}
THEMES = {"age": "age", "early": "early_pace", "market": "market_surprise", "behind": "metres_behind",
          "home": "home_time"}


def _port_of(tbl, name):
    for p, specs in PORTS.items():
        for s in specs:
            t, _, part = s.partition(":")
            if tbl == t and (not part or f"__{part}_" in name):
                return p
    return None


def load():
    """The 71 port columns on the benchmark rows (bench/varlab.load must have run on the same store)."""
    d, meta = bv.read_data()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        live = inp.contracts["varlab"].row
        if str(live.get("store_version")) != str(meta["provenance"]["varlab"]["store_version"]):
            raise RuntimeError("the benchmark data were loaded from another store version; rerun bench-varlab load")
        cat = inp.con.execute(f"SELECT name, family, tbl FROM {inp.table('varlab', 'feat.catalog')}").df()
        cat["port"] = [_port_of(t, n) for t, n in zip(cat.tbl, cat.name)]
        cat = cat[cat.port.notna()].reset_index(drop=True)
        con = inp.con
        con.register("rows_df", pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]}))
        P = np.full((len(d["race_id"]), len(cat)), np.nan, dtype=np.float32)
        for tbl, g in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in g.name)
            q = (f"SELECT r.race_id, r.runner_id, {sel} FROM rows_df r LEFT JOIN {inp.table('varlab', 'feat.' + tbl)} t "
                 f"ON t.source = 'dblab_gbgb' AND t.race_id = r.race_id AND t.runner_id = r.runner_id "
                 f"ORDER BY r.race_id, r.runner_id")
            x = con.execute(q).fetchnumpy()
            if not (np.array_equal(x["race_id"], d["race_id"]) and np.array_equal(x["runner_id"], d["runner_id"])):
                raise RuntimeError(f"{tbl}: rows out of order")
            for c in g.name:
                P[:, cat.index[cat.name == c][0]] = bv._f32(x[c])
        prov = inp.provenance()
    np.save(OUT / "P.npy", P)
    cat.to_csv(OUT / "ports.csv", index=False)
    info = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "columns": len(cat),
            "per_port": cat.port.value_counts().to_dict(), "coverage": {c: round(float(np.mean(~np.isnan(P[:, i]))), 4)
                                                                      for i, c in enumerate(cat.name)},
            "provenance": prov, "seconds": round(time.time() - t0, 1)}
    (OUT / "ports.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8", newline="")
    return {k: v for k, v in info.items() if k != "coverage"}


def realign():
    """Map the store-0.2 legacy columns onto the current benchmark rows by (race_id, runner_id)."""
    d, _ = bv.read_data()
    old = pd.DataFrame({"race_id": np.load(BENCH02 / "race_id.npy"), "runner_id": np.load(BENCH02 / "runner_id.npy")})
    old["i"] = np.arange(len(old))
    new = pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]})
    idx = new.merge(old, on=["race_id", "runner_id"], how="left")["i"].to_numpy()
    miss = np.isnan(idx)
    L0 = np.load(LEG02 / "L.npy", mmap_mode="r")
    L = np.full((len(new), L0.shape[1]), np.nan, dtype=L0.dtype)
    L[~miss] = L0[idx[~miss].astype(np.int64)]
    np.save(LEG / "data" / "L.npy", L)
    return {"rows": len(new), "missing": int(miss.sum()), "races_missing": int(new[miss].race_id.nunique()),
            "old_rows": len(old)}


def blocks():
    th = pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv")
    cat = pd.read_csv(OUT / "ports.csv")
    pn = lambda p: [f"port:{c}" for c in cat.name[cat.port == p]]
    b = {f"P_{p}": pn(p) for p in PORTS}
    b["P_all"] = [f"port:{c}" for c in cat.name]
    for p, t in THEMES.items():
        b[f"L_{t}"] = list(th.name[th.theme == t])
    b["L_all"] = list(th.name)
    b["P_all+L_all"] = b["P_all"] + b["L_all"]
    return b


def run(threads=16):
    from . import legacy as bl
    P = np.load(OUT / "P.npy")
    cat = pd.read_csv(OUT / "ports.csv")
    add = {f"port:{c}": P[:, i] for i, c in enumerate(cat.name)}
    return bl.lgbm_run(None, (6,), threads, extra=blocks(), resume=True, add=add, out=OUT)


def _paired(r, a, b):
    """a - b per race, panel and walk-forward: mean, 95% interval, years better."""
    out = {}
    # walk-forward 2019 trains on 2017-2018: the same fit as panel 2019, stored once under the panel scheme
    pick = {"panel": (r.scheme == "panel"),
            "walkforward": ((r.scheme == "walkforward") & (r.test_year == 2018)) | ((r.scheme == "panel") & (r.test_year == 2019))}
    for scheme in ("panel", "walkforward"):
        x = r[pick[scheme] & (r.block == a)][["test_year", "race_id", "gain"]]
        y = r[pick[scheme] & (r.block == b)][["test_year", "race_id", "gain"]]
        m = x.merge(y, on=["test_year", "race_id"], suffixes=("_a", "_b"))
        if m.empty:
            out[scheme] = None
            continue
        dlt = m.gain_a - m.gain_b
        se = dlt.std(ddof=1) / np.sqrt(len(dlt))
        yrs = dlt.groupby(m.test_year).mean()
        out[scheme] = (dlt.mean(), dlt.mean() - 1.96 * se, dlt.mean() + 1.96 * se, int((yrs > 0).sum()), len(yrs))
    return out


def _fmt(v):
    if v is None:
        return "n/a", ""
    m, lo, hi, k, n = v
    return f"{m:+.4f} ({lo:+.4f} to {hi:+.4f})", f"{k}/{n}"


def report():
    r = pd.read_parquet(OUT / "races.parquet")
    info = json.loads((OUT / "ports.json").read_text(encoding="utf-8"))
    imp = pd.read_parquet(OUT / "importance.parquet")
    b = blocks()
    rows = []
    for p, t in THEMES.items():
        for lab, x, y in ((f"{p}: port over step 6", f"P_{p}", "BASE"), (f"{p}: legacy theme over step 6", f"L_{t}", "BASE"),
                          (f"{p}: port - legacy theme", f"P_{p}", f"L_{t}")):
            pr = _paired(r, x, y)
            rows.append((lab, len(b[x]) if x in b else 0, *_fmt(pr["panel"]), *_fmt(pr["walkforward"])))
    for lab, x, y in (("all ports over step 6", "P_all", "BASE"), ("all 818 legacy over step 6", "L_all", "BASE"),
                      ("all ports - all legacy", "P_all", "L_all"),
                      ("ports + legacy over step 6", "P_all+L_all", "BASE"),
                      ("legacy over step 6 + ports", "P_all+L_all", "P_all")):
        pr = _paired(r, x, y)
        rows.append((lab, len(b[x]), *_fmt(pr["panel"]), *_fmt(pr["walkforward"])))
    share = {}
    for s in ("panel", "walkforward"):
        num, den = _paired(r, "P_all", "BASE")[s][0], _paired(r, "L_all", "BASE")[s][0]
        share[s] = num / den if den else float("nan")
    i = imp[imp.block == "P_all"]
    top = (i[i.column.str.startswith("port:")].groupby("column").gain_importance.mean()
           / i.groupby(["scheme", "test_year"]).gain_importance.sum().mean()).sort_values(ascending=False).head(15)
    prov = info["provenance"]["varlab"]
    L = [f"# VarLab's ports of the legacy ideas: assessment",
         "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `src/modellab/bench/ports.py`. VarLab store {prov['store_version']} "
         f"(built {prov['built_at']}, DBLab contract {prov['dblab_contract_version']}, build {prov['dblab_builds']}); "
         f"{info['columns']} port features (VarLab DECISIONS 2026-12-23, E20). Benchmark rows "
         f"({r[(r.block == 'BASE')].race_id.nunique():,} races); the VarLabLegacy columns are store {legacy_store()}'s, "
         "joined by race and runner.",
         "",
         "LightGBM as VarLab's benchmark (BENCHMARK.md section 9) over step 6; panel 2017-2019 (leave one year out) "
         "and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.",
         "",
         "| Comparison | Cols | Panel | Years | Walk-forward | Years |",
         "|---|---|---|---|---|---|"]
    L += [f"| {a} | {n} | {p} | {py} | {w} | {wy} |" for a, n, p, py, w, wy in rows]
    L += ["", "**Share of the legacy gain the ports recover:** " +
          ", ".join(f"{s} {v:.0%}" for s, v in share.items()) + ".", "",
          "## The ports that carry the trees (all ports over step 6)", "",
          "| Feature | Share of the trees' gain |", "|---|---|"]
    L += [f"| `{c.removeprefix('port:')}` | {v:.2%} |" for c, v in top.items()]
    (REPORTS / "legacy_ports.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return {"rows": rows, "share": share}


# ---- what is left: the legacy themes over step 6 + all ports ----

def rank_blocks():
    th = pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv")
    ports = blocks()["P_all"]
    return {f"P_all+T_{t}": ports + list(g.name) for t, g in th.groupby("theme", sort=True)}


def rank_run(threads=16):
    """Step 6 + all ports + each theme (22 x 4 fits); P_all from run() is the comparison."""
    from . import legacy as bl
    P = np.load(OUT / "P.npy")
    cat = pd.read_csv(OUT / "ports.csv")
    add = {f"port:{c}": P[:, i] for i, c in enumerate(cat.name)}
    return bl.lgbm_run(None, (6,), threads, extra=rank_blocks(), resume=True, add=add, out=OUT)


def rank_report():
    r = pd.read_parquet(OUT / "races.parquet")
    imp = pd.read_parquet(OUT / "importance.parquet")
    th = pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv").set_index("name").theme
    i = imp[imp.block == "P_all+L_all"].copy()
    tot = i.groupby(["scheme", "test_year"]).gain_importance.transform("sum")
    i["share"] = i.gain_importance / tot
    i["theme"] = i.column.map(th)
    share = i.dropna(subset=["theme"]).groupby(["scheme", "test_year", "theme"]).share.sum().groupby("theme").mean()
    colshare = i.dropna(subset=["theme"]).groupby(["theme", "column"]).share.mean()
    rows = []
    for t in sorted(th.unique()):
        b = f"P_all+T_{t}"
        if b not in set(r.block):
            continue
        pr = _paired(r, b, "P_all")
        rows.append((t, int((th == t).sum()), pr["panel"], pr["walkforward"], share.get(t, 0.0),
                     colshare.loc[t].sort_values(ascending=False).head(3) if t in colshare.index else None))
    rows.sort(key=lambda x: -x[2][0])
    L = ["# What is left: the legacy themes over step 6 + VarLab's ports", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `src/modellab/bench/ports.py` (rank_run, rank_report). As "
         f"`reports/legacy_ports.md`: VarLabLegacy store {legacy_store()}, LightGBM over step 6, here with all 71 ports in the base; "
         "each theme's legacy columns added. Gain in nats per race, paired by race (95%); walk-forward = 2018 (trained "
         "on 2017) and 2019 (trained on 2017-2018). Share: the theme's share of the trees' gain with all ports and all "
         "818 legacy columns (mean of 4 fits).", "",
         "| Theme | Cols | Over step 6 + ports, panel | Years | Walk-forward | Years | Share | Leading columns |",
         "|---|---|---|---|---|---|---|---|"]
    for t, n, p, w, s, top in rows:
        a, ay = _fmt(p)
        b_, by = _fmt(w)
        lead = ", ".join(f"`{c}`" for c in top.index) if top is not None else ""
        L.append(f"| {t} | {n} | {a} | {ay} | {b_} | {by} | {s:.1%} | {lead} |")
    (REPORTS / "legacy_ports_left.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return rows
