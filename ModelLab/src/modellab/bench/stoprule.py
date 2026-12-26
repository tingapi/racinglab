"""The porting stop-rule measurement (root docs/requests/MODELLAB_porting_stop_rule.md; VarLab store 0.9).

    load()      every VarLab catalog feature that is not a step-6 column, on the benchmark rows (opens the VarLab
                store briefly) -> OUT/C.npy, catalog.csv (with each column's group: port, block2, massey_s, weight, rest)
    run()       LightGBM over step 6 (bench/legacy.lgbm_run) for B, B + legacy, B + the rest of the catalog and
                B + the rest + legacy, once per seed -> OUT/seed<k>/
    report()    reports/porting_stop_rule.md

B = step 6 as VarLab publishes it (its own 60 s market columns, no off-price set) + the 71 E20 ports + round-2 block 2
(beh_trn_s, beh_rnr_s) + massey_s + the four weight tables (wt_field, wt_change, wt_rel, wt_brd).
Rule (root docs/DECISIONS.md, 2026-12-24): porting closes when the 818 legacy columns add under +0.0003 per race
walk-forward over VarLab's set, or that gain's interval includes zero.
"""
import json
import re
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS, REPORTS
from ..inputs import open_stores
from . import ports as bp, varlab as bv

OUT = OUTPUTS / "stop_rule"
SEEDS = (0, 1, 2)
GROUPS = {"beh_trn_s": "block2", "beh_rnr_s": "block2", "massey_s": "massey_s", "wt_field": "weight",
          "wt_change": "weight", "wt_rel": "weight", "wt_brd": "weight"}
RULE = 0.0003


def _group(tbl, name):
    if bp._port_of(tbl, name) is not None:
        return "port"
    return GROUPS.get(tbl, "rest")


def load():
    """The catalog columns outside step 6 on the benchmark rows (bench/varlab.load must have run on the same store)."""
    from . import varlab_lgbm as vg
    d, meta = bv.read_data()
    s6 = set(vg.ref_columns().query("step == 6").column)
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        live = inp.contracts["varlab"].row
        if str(live.get("store_version")) != str(meta["provenance"]["varlab"]["store_version"]):
            raise RuntimeError("the benchmark data were loaded from another store version; rerun bench-varlab load")
        cat = inp.con.execute(f"SELECT name, family, tbl FROM {inp.table('varlab', 'feat.catalog')} "
                              "ORDER BY tbl, name").df()
        cat = cat[~cat.name.isin(s6)].reset_index(drop=True)
        cat["group"] = [_group(t, n) for t, n in zip(cat.tbl, cat.name)]
        con = inp.con
        con.register("rows_df", pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]}))
        C = np.full((len(d["race_id"]), len(cat)), np.nan, dtype=np.float32)
        for tbl, g in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in g.name)
            q = (f"SELECT r.race_id, r.runner_id, {sel} FROM rows_df r LEFT JOIN {inp.table('varlab', 'feat.' + tbl)} t "
                 f"ON t.source = 'dblab_gbgb' AND t.race_id = r.race_id AND t.runner_id = r.runner_id "
                 f"ORDER BY r.race_id, r.runner_id")
            x = con.execute(q).fetchnumpy()
            if not (np.array_equal(x["race_id"], d["race_id"]) and np.array_equal(x["runner_id"], d["runner_id"])):
                raise RuntimeError(f"{tbl}: rows out of order")
            for c in g.name:
                C[:, g.index[g.name == c][0]] = bv._f32(x[c])
        prov = inp.provenance()
    np.save(OUT / "C.npy", C)
    cat.to_csv(OUT / "catalog.csv", index=False)
    info = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "columns": len(cat),
            "per_group": cat.group.value_counts().to_dict(), "tables": int(cat.tbl.nunique()),
            "provenance": prov, "seconds": round(time.time() - t0, 1)}
    (OUT / "load.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8", newline="")
    return {k: v for k, v in info.items() if k != "provenance"}


def blocks():
    cat = pd.read_csv(OUT / "catalog.csv")
    legacy = list(pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv").name)
    c = lambda m: [f"c:{n}" for n in cat.name[m]]
    b = c(cat.group != "rest")
    rest = c(cat.group == "rest")
    return {"B": b, "B+L": b + legacy, "B+C": b + rest, "B+C+L": b + rest + legacy}


def run(threads=32, seeds=SEEDS):
    from . import legacy as bl
    C = np.load(OUT / "C.npy")
    cat = pd.read_csv(OUT / "catalog.csv")
    add = {f"c:{n}": C[:, i] for i, n in enumerate(cat.name)}
    out = {}
    for s in seeds:
        out[s] = bl.lgbm_run(None, (6,), threads, extra=blocks(), resume=True, add=add, out=OUT / f"seed{s}",
                             params={"seed": s})
    return out


# ---------------------------------------------------------------- report

COMPARISONS = [("B over step 6", "B", "BASE"),
               ("2. legacy over B (the stop-rule number)", "B+L", "B"),
               ("3. control: the rest of the catalog over B", "B+C", "B"),
               ("4. legacy over B + the whole catalog", "B+C+L", "B+C"),
               ("legacy over B, less the control's gain (B+L - B+C)", "B+L", "B+C")]


def _races(seeds):
    r = []
    for s in seeds:
        p = OUT / f"seed{s}" / "races.parquet"
        if p.exists():
            r.append(pd.read_parquet(p, columns=["block", "scheme", "test_year", "race_id", "gain"]).assign(seed=s))
    return pd.concat(r, ignore_index=True)


def _base_measure(measure):
    """The innermost runner measure of a legacy column (approximate: the text after the last 'ru_', before any
    operator suffix)."""
    m = str(measure)
    i = m.rfind("ru_")
    m = m[i + 3:] if i >= 0 else m
    return re.split(r"_(?:divby|minus|plus|by|beat|comp|lost|ctr|delta|log)(?:_|$)", m)[0] or m


def report(seeds=SEEDS):
    r = _races(seeds)
    seeds = sorted(r.seed.unique())
    avg = r.groupby(["block", "scheme", "test_year", "race_id"], as_index=False).gain.mean()
    cat = pd.read_csv(OUT / "catalog.csv")
    info = json.loads((OUT / "load.json").read_text(encoding="utf-8"))
    prov = info["provenance"]["varlab"]
    bl_ = blocks()
    rows = []
    for label, a, b in COMPARISONS:
        pooled = bp._paired(avg, a, b)
        per = {s: bp._paired(r[r.seed == s], a, b) for s in seeds}
        na, nb = len(bl_.get(a, [])), len(bl_.get(b, []))
        row = {"label": label, "a": a, "b": b, "cols": na - nb if na >= nb else f"{na - 146} vs {nb - 146}"}
        for sch in ("panel", "walkforward"):
            row[sch] = pooled[sch]
            row[f"{sch}_seeds"] = [per[s][sch][0] if per[s][sch] else np.nan for s in seeds]
        rows.append(row)

    def fmt_seeds(v):
        v = np.asarray(v, dtype=float)
        return f"{v.min():+.4f} to {v.max():+.4f}" if len(v) > 1 else f"{v[0]:+.4f}"

    def rule(row):
        if (row["a"], row["b"]) not in (("B+L", "B"), ("B+C+L", "B+C")):     # the rule is read on 2 and 4 only
            return ""
        m, lo, hi, _, _ = row["walkforward"]
        met = m < RULE or lo <= 0
        return ("**met**" if met else "**not met**") + f" (walk-forward {m:+.4f}, {'interval includes 0' if lo <= 0 else 'interval above 0'})"

    grp = cat.group.value_counts()
    L = [f"# The porting stop rule on VarLab store {prov['store_version']}", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `src/modellab/bench/stoprule.py`, for the root chat's request "
         "`docs/requests/MODELLAB_porting_stop_rule.md`. VarLab store "
         f"{prov['store_version']} (built {prov.get('built_at')}); VarLabLegacy store {bp.legacy_store()}. "
         "LightGBM as VarLab's benchmark (BENCHMARK.md section 9), the benchmark's 111,656 races (2017-2019); panel "
         "2017-2019 and walk-forward 2018-2019; gains in nats per race, paired by race with 95% intervals; nothing "
         f"from 2020 on. Seeds {', '.join(map(str, seeds))} (LightGBM `seed`, which drives the row bagging (0.8) and "
         "the feature fraction (0.5)).", "",
         "**Rule (root `docs/DECISIONS.md`, 2026-12-24):** porting closes when the 818 legacy columns add under "
         "+0.0003 per race walk-forward over VarLab's set, or that gain's interval includes zero.", "",
         "## B, VarLab's set", "",
         "| Part | Tables | Columns |", "|---|---|---|",
         "| step 6, as VarLab publishes it (its own 60 s market columns) | the benchmark's step-6 tables | 380 |",
         f"| the E20 ports | {', '.join(sorted(cat.tbl[cat.group == 'port'].unique()))} (the port columns only) | {grp.get('port', 0)} |",
         f"| round-2 block 2 | beh_trn_s, beh_rnr_s | {grp.get('block2', 0)} |",
         f"| massey_s | massey_s | {grp.get('massey_s', 0)} |",
         f"| weight (store 0.9) | wt_field, wt_change, wt_rel, wt_brd | {grp.get('weight', 0)} |",
         f"| **B** | | **{380 + int((cat.group != 'rest').sum())}** |", "",
         "The off-price set (`vsm` / `vsm_scope` at the off) is not in B: on store 0.8 it no longer beat the 60 s set "
         "(`reports/past_prices.md`). The control is every other catalog feature: "
         f"{int(grp.get('rest', 0))} columns from {int(cat.tbl[cat.group == 'rest'].nunique())} tables. Legacy: the 818 "
         "VarLabLegacy columns.", "",
         "## Results", "",
         "Gain: the seeds' race gains averaged, then paired. Seed spread: the range of the seeds' own mean gains.", "",
         "| Comparison | Cols added | Panel (95%) | Years | Seed spread | Walk-forward (95%) | Years | Seed spread | Rule |",
         "|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        p, pk = bp._fmt(row["panel"])
        w, wk = bp._fmt(row["walkforward"])
        L.append(f"| {row['label']} | {row['cols']} | {p} | {pk} | {fmt_seeds(row['panel_seeds'])} | {w} | {wk} | "
                 f"{fmt_seeds(row['walkforward_seeds'])} | {rule(row)} |")
    L.append("")
    L += ["Per seed, walk-forward:", "", "| Comparison | " + " | ".join(f"seed {s}" for s in seeds) + " |",
          "|---|" + "---|" * len(seeds)]
    for row in rows:
        L.append(f"| {row['label']} | " + " | ".join(f"{v:+.4f}" for v in row["walkforward_seeds"]) + " |")
    L.append("")
    need = [row for row in rows if rule(row).startswith("**not met")]
    if need:
        L += _carriers([row["a"] for row in need], seeds)
    (REPORTS / "porting_stop_rule.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return {"report": str(REPORTS / "porting_stop_rule.md"),
            "rows": [(row["label"], bp._fmt(row["panel"])[0], bp._fmt(row["walkforward"])[0], rule(row)) for row in rows]}


def _carriers(models, seeds):
    """Item 6: the legacy columns that carry the gain in the models where the rule is not met."""
    th = pd.read_csv(OUTPUTS / "legacy_porting" / "themes.csv")
    lset = set(th.name)
    L = ["## Item 6: the legacy columns that carry the gain", "",
         "Share of the trees' gain (split gain at the best iteration), averaged over the fits and seeds, in "
         f"{' and '.join(models)}. Base measure: the innermost runner measure of the column's name (approximate).", ""]
    for m in models:
        imp = []
        for s in seeds:
            p = OUT / f"seed{s}" / "importance.parquet"
            i = pd.read_parquet(p)
            i = i[i.block == m]
            i["share"] = i.gain_importance / i.groupby(["scheme", "test_year"]).gain_importance.transform("sum")
            imp.append(i.assign(seed=s))
        i = pd.concat(imp, ignore_index=True)
        nfit = i.groupby(["seed", "scheme", "test_year"]).ngroups
        sh = i.groupby("column").share.sum() / nfit
        lg = sh[sh.index.isin(lset)].rename("share").reset_index().merge(th, left_on="column", right_on="name")
        lg["base"] = lg.measure.fillna(lg.column).map(_base_measure)
        L += [f"### {m}", "", f"Legacy columns' total share: {lg.share.sum():.1%} of the model's gain "
              f"(818 of {len(sh)} columns).", "", "| Theme | Cols | Share |", "|---|---|---|"]
        for t, g in lg.groupby("theme").share.agg(["size", "sum"]).sort_values("sum", ascending=False).iterrows():
            L.append(f"| {t} | {int(g['size'])} | {g['sum']:.2%} |")
        L += ["", "| Base measure | Cols | Share |", "|---|---|---|"]
        for t, g in lg.groupby("base").share.agg(["size", "sum"]).sort_values("sum", ascending=False).head(20).iterrows():
            L.append(f"| `{t}` | {int(g['size'])} | {g['sum']:.2%} |")
        L += ["", "| Column | Theme | Share |", "|---|---|---|"]
        for _, x in lg.sort_values("share", ascending=False).head(20).iterrows():
            L.append(f"| `{x.column}` | {x.theme} | {x.share:.2%} |")
        L.append("")
    return L
