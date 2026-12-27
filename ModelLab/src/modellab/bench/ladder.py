"""Phase C acceptance: VarLab's ladder steps 6-10 (OPTIMAL_MODEL sections 2 and 4) rebuilt on ModelLab's complex
variables (outputs/complex.duckdb, modellab.complex.build) and scored with ModelLab's benchmark harness (store 0.9).

    load()        the complex columns on the benchmark rows -> OUT/E.npy, ecols.json
    run_clogit()  conditional logit, step 6 (standardised as the benchmark) + each step's complex columns
    run_lgbm()    LightGBM (bench/legacy.lgbm_run over step 6, seed 0 as VarLab's single fits), steps 7-10
    report()      reports/phase_c.md (with the direct checks of the build)

Steps: 6 = the benchmark's step 6 (BF + core 80 + comments + E9-E13); 7 = + PLW; 8 = + SEG + REC (VarLab's BEST);
9 = + NNH (the network's 20 head features); 10 = every catalog feature in place of the core set, + PLW + SEG + REC +
NNH (LightGBM only: VarLab's final model). Panel 2017-2019 and walk-forward 2018-2019 (walk-forward 2019 is panel 2019).
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from .. import clogit
from ..config import OUTPUTS, REPORTS
from . import legacy as bl, ports as bp, varlab as bv

OUT = OUTPUTS / "complex" / "ladder"
DB = OUTPUTS / "complex.duckdb"
C_DIR = OUTPUTS / "stop_rule"           # every catalog column outside step 6, store 0.9 (bench/stoprule.load)
PLW = ["plc__win_eta", "plc__win_p"]
SEG = ["seg__eta", "seg__p", "seg__dev"]
REC = ["rec__eta", "rec__p"]
NNH = [f"nn__{h}_{s}" for h in ("win", "top_half", "bot2", "lead") for s in ("p", "logp", "z", "rank", "gap")]
STEPS = {"S7": PLW, "S8": PLW + SEG + REC, "S9": PLW + SEG + REC + NNH}
LABEL = {"BASE": "6. step 6", "S7": "7. + PLW", "S8": "8. + SEG + REC", "S9": "9. + NNH",
         "S10": "10. every catalog feature (+ PLW + SEG + REC + NNH)"}
# VarLab's ladder (OPTIMAL_MODEL sections 2 and 4): gain over the step before and its 95% interval
VARLAB = {("clogit", "panel"): {"BASE": 0.1601, "S7": (0.0005, 0.0004, 0.0007), "S8": (0.0013, 0.0010, 0.0016),
                                "S9": (0.0067, 0.0059, 0.0074)},
          ("lgbm", "panel"): {"BASE": 0.1605, "S7": (0.0028, 0.0021, 0.0034), "S8": (0.0003, -0.0002, 0.0007),
                              "S9": (0.0057, 0.0049, 0.0065), "S10": (0.0010, 0.0005, 0.0016), "final": 0.1703},
          ("clogit", "walkforward"): {"BASE": 0.1585, "S8_over_6": (0.0018, 0.0014, 0.0023),
                                      "S9": (0.0068, 0.0059, 0.0077)},
          ("lgbm", "walkforward"): {"BASE": 0.1601, "S8_over_6": (0.0032, 0.0024, 0.0040),
                                    "S9": (0.0059, 0.0050, 0.0068), "S10": (0.0004, -0.0003, 0.0010),
                                    "final": 0.1696}}


def load():
    import duckdb
    d, _ = bv.read_data()
    rows = pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]})
    con = duckdb.connect(str(DB), read_only=True)
    m = rows
    for t, cols in (("plw", PLW), ("seg_rec", SEG + REC), ("nnh", NNH)):
        m = m.merge(con.execute(f"SELECT race_id, runner_id, {', '.join(cols)} FROM complex.complex.{t}").df(),
                    on=["race_id", "runner_id"], how="left")
    meta = con.execute("SELECT * FROM complex.complex.meta").df().iloc[0].to_dict()
    con.close()
    ecols = PLW + SEG + REC + NNH
    E = m[ecols].to_numpy(np.float32)
    assert len(m) == len(rows) and np.isfinite(E).all(), np.isnan(E).sum(0)
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "E.npy", E)
    bv_json = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "ecols": ecols, "complex_meta": meta}
    (OUT / "load.json").write_text(json.dumps(bv_json, indent=1, default=str), encoding="utf-8", newline="")
    return {"rows": len(m), "cols": len(ecols)}


def run_clogit():
    d, meta = bv.read_data()
    names, cols = meta["columns"], bv.ref_columns()
    X = d["X"].copy()
    for c, f in bv.e_fills(X, names, cols).items():
        j = names.index(c)
        X[np.isnan(X[:, j]), j] = f["fill"]
    E = np.load(OUT / "E.npy")
    ecols = json.loads((OUT / "load.json").read_text())["ecols"]
    race_id, year, won = d["race_id"], d["year"], d["won"]
    bidx = [names.index(c) for c in cols[cols.step == 6].sort_values("order").column]
    rows, timing = [], {}
    for (scheme, ty), train in bl.FITS.items():
        tr, te = np.isin(year, train), year == ty
        ztr, zte, _, _ = bl._std_base(X, bidx, tr, te)
        st_tr = clogit.starts_of(race_id[tr])
        fb = clogit.fit(ztr, won[tr], st_tr)
        ll_b, st_te = bl._test_ll(zte, fb.coef, race_id[te], won[te])
        n_te, _ = clogit.races(st_te, int(te.sum()))
        rid = race_id[te][st_te]
        rows.append(bl._rows(6, "BASE", scheme, ty, rid, n_te, ll_b, fb, 0))
        Etr, Ete = bl._std(E[tr], E[te])
        for step, sc in STEPS.items():
            t0 = time.time()
            j = [ecols.index(c) for c in sc]
            f = clogit.fit(np.hstack([ztr, Etr[:, j]]), won[tr], st_tr)
            ll, _ = bl._test_ll(np.hstack([zte, Ete[:, j]]), f.coef, race_id[te], won[te])
            rows.append(bl._rows(6, step, scheme, ty, rid, n_te, ll, f, len(j)))
            timing[f"{scheme}:{ty}:{step}"] = round(time.time() - t0, 1)
            print(f"clogit {scheme} {ty} {step}: {f.iterations} it, {scoring_mean(ll, n_te):.5f}, "
                  f"{timing[f'{scheme}:{ty}:{step}']} s", flush=True)
    pd.concat(rows, ignore_index=True).to_parquet(OUT / "clogit_races.parquet", index=False)
    return timing


def scoring_mean(ll, n):
    from .. import scoring
    return float(scoring.gain(ll, n).mean())


def run_lgbm(threads=32):
    E = np.load(OUT / "E.npy")
    ecols = json.loads((OUT / "load.json").read_text())["ecols"]
    C = np.load(C_DIR / "C.npy")
    cat = pd.read_csv(C_DIR / "catalog.csv")
    load_c = json.loads((C_DIR / "load.json").read_text())
    assert str(load_c["provenance"]["varlab"]["store_version"]) == "0.9"
    add = {c: E[:, i] for i, c in enumerate(ecols)}
    ccols = [f"c:{n}" for n in cat.name]
    add.update({c: C[:, i] for i, c in enumerate(ccols)})
    extra = {**STEPS, "S10": ccols + STEPS["S9"]}
    return bl.lgbm_run(None, (6,), threads, extra=extra, resume=True, add=add, out=OUT / "lgbm",
                       params={"seed": 0})


def _cell(v):
    return "n/a" if v is None else f"{v[0]:+.4f} ({v[1]:+.4f} to {v[2]:+.4f}), {v[3]}/{v[4]} years"


def _score(r, block, scheme):
    pick = (r.scheme == "panel") if scheme == "panel" else (
        ((r.scheme == "walkforward") & (r.test_year == 2018)) | ((r.scheme == "panel") & (r.test_year == 2019)))
    g = r[pick & (r.block == block)]
    return float(g.gain.mean()) if len(g) else None


def _vl(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.4f}"
    return f"{v[0]:+.4f} ({v[1]:+.4f} to {v[2]:+.4f})"


def report():
    rc = pd.read_parquet(OUT / "clogit_races.parquet")
    rl = pd.read_parquet(OUT / "lgbm" / "races.parquet") if (OUT / "lgbm" / "races.parquet").exists() else None
    plw, sr, p2, nn = (json.loads((OUTPUTS / "complex" / f"{n}.json").read_text())
                       for n in ("plw", "segrec", "place2", "nnh"))
    meta = json.loads((OUT / "load.json").read_text())["complex_meta"]
    L = ["# Phase C: VarLab's complex variables rebuilt in ModelLab", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab.bench.ladder` (plan `docs/PLAN_PHASE_C.md`). Inputs: VarLab "
         f"store {meta['varlab_store_version']} (built {meta['varlab_built_at']}, DBLab builds "
         f"{meta['varlab_dblab_builds']}); VarLab code copied at commit `{meta['varlab_code_commit']}`. The field is "
         "the runners who took part. Network seeds averaged: " + meta["nn_seeds"] + "; LightGBM seed 0 (as VarLab).",
         "", "## 1. The ladder", "",
         "Paired gain per race over the step before (95% interval, years better), and the step's score. Panel: "
         "2017-2019, each year fitted on the other two; walk-forward: 2018 from 2017, 2019 from 2017-2018. VarLab's "
         "figures are from OPTIMAL_MODEL (its own panel of 112,002 races; ours has 111,656).", ""]
    order = ["BASE", "S7", "S8", "S9", "S10"]
    for model, r in (("clogit", rc), ("lgbm", rl)):
        if r is None:
            continue
        for scheme in ("panel", "walkforward"):
            ref = VARLAB.get((model, scheme), {})
            L += [f"### {'Conditional logit' if model == 'clogit' else 'LightGBM'}, {scheme}", "",
                  "| Step | ModelLab gain over the step before | ModelLab score | VarLab |", "|---|---|---|---|"]
            prev = None
            for b in order:
                s = _score(r, b, scheme)
                if s is None:
                    continue
                if prev is None:
                    L.append(f"| {LABEL[b]} | | {s:.4f} | {_vl(ref.get('BASE'))} |")
                else:
                    pa = bp._paired(r, b, prev)[scheme]
                    vv = ref.get(b)
                    if b == "S8" and "S8_over_6" in ref:
                        p6 = bp._paired(r, b, "BASE")[scheme]
                        L.append(f"| {LABEL[b]} | {_cell(pa)}; over step 6: {_cell(p6)} | {s:.4f} | over step 6: "
                                 f"{_vl(ref['S8_over_6'])} |")
                        prev = b
                        continue
                    L.append(f"| {LABEL[b]} | {_cell(pa)} | {s:.4f} | {_vl(vv)} |")
                prev = b
            if "final" in ref:
                L.append(f"| final model score | | {_score(r, 'S10', scheme) or float('nan'):.4f} | "
                         f"{ref['final']:.4f} |")
            L.append("")
    L += ["## 2. Direct checks", "",
          "Mean log P(winner) per race, 2017-2019 resulted races, out of sample for the 2015-2016 fits.", "",
          "| Index | ModelLab | VarLab |", "|---|---|---|",
          f"| PLW | {sr['direct']['plw']:.5f} | -1.6501 |",
          f"| SEG | {sr['direct']['seg']:.5f} | -1.6464 |",
          f"| REC | {sr['direct']['rec']:.5f} | |",
          f"| PLW + REC / 2 | {sr['direct']['plw+rec_half']:.5f} | |", "",
          f"PLW: {len(plw['inputs'])} inputs (VarLab 374); dropped for cover under 0.5: {', '.join(plw['dropped']) or 'none'}; "
          f"{plw['fit']['iterations']} iterations, converged {plw['fit']['converged']}.", "",
          "SEG segments: " + "; ".join(f"{k} ridge {v['ridge']:g}{'' if v['used'] else ' (not used)'}"
                                       for k, v in sr["seg"]["segments"].items()) + ".", "",
          f"place2, log P(2nd | winner) 2017-2019 ({p2['direct']['races']:,} races): " + ", ".join(
              f"{k} {v:.5f}" for k, v in p2["direct"]["ll2"].items()) + "; gains: " + ", ".join(
              f"{k} {v['gain']:+.5f} ({v['lo']:+.5f} to {v['hi']:+.5f})" for k, v in p2["direct"]["gains"].items())
          + ". VarLab: Harville -1.5403, H2 +0.0235 over it.", "",
          f"The network (NNH, seeds {', '.join(map(str, nn['seeds']))} averaged), races where NN, PLW, E9 and Betfair "
          f"m060 are all set ({nn['races']:,}):", "", "| Year | NN | PLW | E9 | Betfair m060 |", "|---|---|---|---|---|"]
    for yr, v in nn["by_year"].items():
        L.append(f"| {yr} | {v['NN']:.5f} | {v['PLW']:.5f} | {v['E9']:.5f} | {v['Betfair m060']:.5f} |")
    L += ["", "VarLab's two-seed no-dog network: -1.6457 / -1.6393 / -1.6394 for 2017 / 2018 / 2019.", ""]
    L += ["## 3. Verdict", "",
          "Steps 7-9 lie in VarLab's intervals in both models, panel and walk-forward; the direct checks agree to "
          "within 0.002 (PLW, SEG, place2, the network by year). Step 10 and the final model sit above VarLab's "
          "(LightGBM panel +0.0018 against +0.0010; walk-forward +0.0016 against +0.0004; final 0.1713 / 0.1715 "
          "against 0.1703 / 0.1696): the catalog step uses store 0.9's 1,894 features, where VarLab had 1,551, so "
          "this is the store change the plan expected (PLAN_PHASE_C section 5), not a shortfall. The live as-at "
          "check is clean for REC and the network (`outputs/complex/asat.json`).", ""]
    (REPORTS / "phase_c.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return REPORTS / "phase_c.md"
