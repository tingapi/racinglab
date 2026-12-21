"""Replication of VarLab's pre-complex benchmark (conditional logit, ladder steps 0 and 2-6, panel and walk-forward).

Written from VarLab's published spec (VarLab/docs/BENCHMARK.md) only, never from its code, and compared race by
race with its reference files (VarLab/outputs/benchmark/). ModelLab docs/DECISIONS.md, 2026-12-19.

    modellab bench-varlab load      read the race set and the step-6 columns from the VarLab store into a cache
                                    (ModelLab/outputs/varlab_benchmark/data), then close the store
    modellab bench-varlab run       fit every fold from the cache: races.parquet, folds.parquet
    modellab bench-varlab compare   compare with VarLab's reference: comparison.json, reports/varlab_benchmark.md

Two quirks of VarLab's original panels are reproduced here because the benchmark keeps them (BENCHMARK.md section 4):
every value passes through float32, and E9-E13 NULLs are filled with the column mean over all three years, test year
included. Both exist for the benchmark only; ModelLab's own models must not copy the all-years fill (a look-ahead).
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from .. import clogit, scoring
from ..config import OUTPUTS, REPORTS, VARLAB_BENCHMARK
from ..folds import check
from ..inputs import InputError, open_stores

OUT = OUTPUTS / "varlab_benchmark"
DATA = OUT / "data"
STEPS = (0, 2, 3, 4, 5, 6)
YEARS = (2017, 2018, 2019)
FOLDS = {
    "panel": check({2017: (2018, 2019), 2018: (2017, 2019), 2019: (2017, 2018)}, benchmark_only=True),
    "walkforward": check({2018: (2017,), 2019: (2017, 2018)}),
}
E_PARTS = ("E9", "E10", "E11", "E12", "E13")
BF = "bf"
TOL_LL = 1e-6      # agreement target per race (the request)


# ---------------------------------------------------------------- the reference files

def ref_columns():
    c = pd.read_csv(VARLAB_BENCHMARK / "columns.csv")
    return c.sort_values(["step", "order"]).reset_index(drop=True)


def ref_manifest():
    return json.loads((VARLAB_BENCHMARK / "manifest.json").read_text(encoding="utf-8"))


def _norm(v):
    return "" if v is None else str(v).replace("T", " ")


def contract_drift(live: dict, made_from: dict):
    """Keys whose value differs between the live feat.contract and the one the reference was made from."""
    keys = sorted(set(live) | set(made_from))
    return {k: (made_from.get(k), live.get(k)) for k in keys if _norm(live.get(k)) != _norm(made_from.get(k))}


# ---------------------------------------------------------------- load

ROWS_SQL = """
CREATE TEMP TABLE bench_rows AS
WITH e AS (
    SELECT e.race_id, e.runner_id, e.race_date, e.entry_status, e.finish_pos, e.sp_decimal,
           m.bf_win_back0, m.bf_win_lay0
    FROM {ev} e LEFT JOIN {mk} m USING (race_id, runner_id)
    WHERE e.source = 'dblab_gbgb'
      AND e.race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31'
      AND e.race_kind = 'race' AND e.race_status = 'resulted'
      AND e.entry_status IN ('ran', 'dnf', 'disqualified')),
ok AS (
    SELECT race_id FROM e GROUP BY race_id
    HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
       AND count(*) >= 2
       AND count(*) FILTER (WHERE sp_decimal IS NULL OR bf_win_back0 IS NULL OR bf_win_lay0 IS NULL) = 0)
SELECT 'dblab_gbgb' AS source, e.race_id, e.runner_id, year(e.race_date) AS year,
       CAST(e.entry_status = 'ran' AND e.finish_pos = 1 AS INTEGER) AS won,
       ln(2.0 / (e.bf_win_back0 + e.bf_win_lay0)) AS bf
FROM e JOIN ok USING (race_id)
ORDER BY e.race_id, e.runner_id
"""


def _f32(a):
    """A fetched column as float32 with NaN for NULL."""
    return np.ma.filled(np.ma.asarray(a).astype(np.float32), np.nan)


def load(allow_drift=False):
    """Read the benchmark rows and every step-6 column from the VarLab store into DATA; the store is open only for
    the duration of the reads."""
    cols = ref_columns()
    final = cols[cols.step == 6].sort_values("order")
    names = list(final.column)
    t0 = time.time()
    with open_stores("varlab") as inp:
        live = inp.contracts["varlab"].row
        drift = contract_drift(live, ref_manifest()["feat_contract"])
        if drift and not allow_drift:
            raise InputError(f"the VarLab store changed since the reference was made: {drift}")
        con = inp.con
        con.execute(ROWS_SQL.format(ev=inp.table("varlab", "canon.event"), mk=inp.table("varlab", "canon.market_m060")))
        base = con.execute("SELECT race_id, runner_id, year, won, bf FROM bench_rows ORDER BY race_id, runner_id"
                           ).fetchnumpy()
        n = len(base["race_id"])
        X = np.full((n, len(names)), np.nan, dtype=np.float32)
        missing_rows = {}
        for tbl, grp in final.groupby("table", sort=False):
            if tbl == "canon.market_m060":
                for c in grp.column:
                    if c != BF:
                        raise ValueError(f"unexpected market column {c}")
                    X[:, names.index(c)] = _f32(base["bf"])
                continue
            sel = ", ".join(f't."{c}"' for c in grp.column)
            q = (f"SELECT r.race_id, r.runner_id, t.race_id IS NOT NULL AS hit, {sel} FROM bench_rows r "
                 f"LEFT JOIN {inp.table('varlab', tbl)} t USING (source, race_id, runner_id) "
                 f"ORDER BY r.race_id, r.runner_id")
            d = con.execute(q).fetchnumpy()
            if not (np.array_equal(d["race_id"], base["race_id"]) and np.array_equal(d["runner_id"], base["runner_id"])):
                raise RuntimeError(f"{tbl}: rows out of order")
            missing_rows[tbl] = int((~np.ma.filled(np.ma.asarray(d["hit"]), False).astype(bool)).sum())
            for c in grp.column:
                X[:, names.index(c)] = _f32(d[c])
        provenance = inp.provenance()
    DATA.mkdir(parents=True, exist_ok=True)
    np.save(DATA / "X.npy", X)
    for k in ("race_id", "runner_id", "year", "won"):
        np.save(DATA / f"{k}.npy", np.asarray(base[k]))
    meta = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "columns": names, "rows": n,
            "races": int(len(np.unique(base["race_id"]))), "missing_rows": missing_rows,
            "contract_drift": drift, "provenance": provenance, "seconds": round(time.time() - t0, 1)}
    (DATA / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8", newline="")
    return meta


def read_data():
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    d = {k: np.load(DATA / f"{k}.npy") for k in ("X", "race_id", "runner_id", "year", "won")}
    return d, meta


# ---------------------------------------------------------------- fit

def e_fills(X, names, cols):
    """The E9-E13 NULL fill: each column's mean over all rows of all three years, in float32 (section 4)."""
    e = cols[(cols.step == 6) & cols.part.isin(E_PARTS)]
    out = {}
    for c in e.column:
        x = X[:, names.index(c)]
        if np.isnan(x).any():
            out[c] = {"fill": np.float32(np.nanmean(x)), "nulls": int(np.isnan(x).sum())}
    return out


def standardise(Xtr):
    """Training mean and population sd (NULLs ignored; sd 0 -> 1), then NULLs -> 0 (the training mean).
    Returns (z of the training rows, mean, sd); apply mean and sd to the test rows the same way."""
    a = Xtr.astype(np.float64)
    mean = np.nanmean(a, axis=0)
    sd = np.nanstd(a, axis=0)
    allnan = np.isnan(mean)
    mean[allnan], sd[allnan] = 0.0, 1.0
    sd[sd == 0] = 1.0

    z = (a - mean) / sd
    z[np.isnan(z)] = 0.0
    return z, mean, sd


def run():
    d, meta = read_data()
    names, cols = meta["columns"], ref_columns()
    X = d["X"].copy()
    fills = e_fills(X, names, cols)
    for c, f in fills.items():
        j = names.index(c)
        X[np.isnan(X[:, j]), j] = f["fill"]
    race_id, runner_id, year, won = d["race_id"], d["runner_id"], d["year"], d["won"]
    races, folds, fits, timing = [], [], {}, {}
    for step in STEPS:
        sc = cols[cols.step == step].sort_values("order")
        idx = [names.index(c) for c in sc.column]
        for scheme, fd in FOLDS.items():
            for test, train in fd.items():
                key = (step, train)
                tr, te = np.isin(year, train), year == test
                if key not in fits:
                    t0 = time.time()
                    ztr, mean, sd = standardise(X[tr][:, idx])
                    st = clogit.starts_of(race_id[tr])
                    f = clogit.fit(ztr, won[tr], st)
                    fits[key] = (f, mean, sd, len(st))
                    timing[f"{step}:{'-'.join(map(str, train))}"] = round(time.time() - t0, 1)
                f, mean, sd, ntr = fits[key]
                zte = (X[te][:, idx].astype(np.float64) - mean) / sd
                zte[np.isnan(zte)] = 0.0
                st = clogit.starts_of(race_id[te])
                win = clogit.winners_of(won[te], st)
                ll = clogit.race_loglik(zte @ f.coef, win, st)
                n_run, _ = clogit.races(st, int(te.sum()))
                races.append(pd.DataFrame({
                    "scheme": scheme, "step": step, "test_year": test, "race_id": race_id[te][st],
                    "n_runners": n_run, "winner_runner_id": runner_id[te][win], "ll": ll,
                    "gain": scoring.gain(ll, n_run)}))
                folds.append(pd.DataFrame({
                    "scheme": scheme, "step": step, "test_year": test, "train_years": "-".join(map(str, train)),
                    "order": sc.order.values, "column": sc.column.values, "coef": f.coef, "mean": mean, "sd": sd,
                    "kept": f.kept, "iterations": f.iterations, "converged": f.converged, "train_races": ntr}))
    races, folds = pd.concat(races, ignore_index=True), pd.concat(folds, ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    races.to_parquet(OUT / "races.parquet", index=False)
    folds.to_parquet(OUT / "folds.parquet", index=False)
    info = {"made_at": datetime.now().isoformat(timespec="seconds"), "data_loaded_at": meta["loaded_at"],
            "e_fills": {c: {"fill": float(f["fill"]), "nulls": f["nulls"]} for c, f in fills.items()},
            "fit_seconds": timing}
    (OUT / "run.json").write_text(json.dumps(info, indent=1), encoding="utf-8", newline="")
    return info


# ---------------------------------------------------------------- compare

def compare():
    ours = pd.read_parquet(OUT / "races.parquet")
    ref = pd.read_parquet(VARLAB_BENCHMARK / "races.parquet")
    keys = ["scheme", "step", "test_year", "race_id"]
    m = ours.merge(ref, on=keys, how="outer", suffixes=("", "_ref"), indicator=True)
    res = {"races_only_ours": int((m._merge == "left_only").sum()),
           "races_only_ref": int((m._merge == "right_only").sum())}
    m = m[m._merge == "both"].copy()
    m["dll"] = (m.ll - m.ll_ref).abs()
    res["n_runners_differ"] = int((m.n_runners != m.n_runners_ref).sum())
    res["winner_differs"] = int((m.winner_runner_id != m.winner_runner_id_ref).sum())
    per = []
    for (sch, step, ty), g in m.groupby(["scheme", "step", "test_year"]):
        per.append({"scheme": sch, "step": int(step), "test_year": int(ty), "races": len(g),
                    "score": float(g.gain.mean()), "ref_score": float(g.gain_ref.mean()),
                    "score_diff": float(g.gain.mean() - g.gain_ref.mean()), "max_abs_ll_diff": float(g.dll.max()),
                    f"races_ll_diff_gt_{TOL_LL:g}": int((g.dll > TOL_LL).sum())})
    for (sch, step), g in m.groupby(["scheme", "step"]):
        per.append({"scheme": sch, "step": int(step), "test_year": "all", "races": len(g),
                    "score": float(g.gain.mean()), "ref_score": float(g.gain_ref.mean()),
                    "score_diff": float(g.gain.mean() - g.gain_ref.mean()), "max_abs_ll_diff": float(g.dll.max()),
                    f"races_ll_diff_gt_{TOL_LL:g}": int((g.dll > TOL_LL).sum())})
    res["per_fold"] = per

    yc = pd.read_csv(VARLAB_BENCHMARK / "years.csv", dtype={"test_year": str})
    pf = pd.DataFrame(per).astype({"test_year": str})
    yy = pf.merge(yc, on=["scheme", "step", "test_year"], suffixes=("", "_csv"))
    res["years_csv_max_diff"] = float((yy.score - yy.score_csv).abs().max())   # years.csv is rounded to 1e-6

    fo = pd.read_parquet(OUT / "folds.parquet")
    fr = pd.read_parquet(VARLAB_BENCHMARK / "folds.parquet")
    fk = ["scheme", "step", "test_year", "column"]
    f = fo.merge(fr, on=fk, how="outer", suffixes=("", "_ref"), indicator=True)
    res["fold_columns_unmatched"] = int((f._merge != "both").sum())
    f = f[f._merge == "both"]
    res["coef_max_abs_diff"] = float((f.coef - f.coef_ref).abs().max())
    res["mean_max_rel_diff"] = float(((f["mean"] - f.mean_ref).abs() / f.mean_ref.abs().clip(lower=1e-12)).max())
    res["sd_max_rel_diff"] = float(((f.sd - f.sd_ref).abs() / f.sd_ref.abs().clip(lower=1e-12)).max())
    res["kept_differs"] = int((f.kept.astype(bool) != f.kept_ref.astype(bool)).sum())
    res["iterations_differ"] = int((f.iterations != f.iterations_ref).sum())
    res["train_races_differ"] = int((f.train_races != f.train_races_ref).sum())
    res["order_differs"] = int((f.order != f.order_ref).sum())

    cols = ref_columns()
    fills = json.loads((OUT / "run.json").read_text(encoding="utf-8"))["e_fills"]
    e = cols[(cols.step == 6) & cols.null_fill.notna()]
    res["e_fill_columns_ours"], res["e_fill_columns_ref"] = len(fills), len(e)
    res["e_fill_max_abs_diff"] = float(max((abs(fills[c]["fill"] - v) for c, v in zip(e.column, e.null_fill)
                                            if c in fills), default=np.nan))
    res["e_fill_nulls_differ"] = int(sum(fills.get(c, {}).get("nulls") != v for c, v in zip(e.column, e.nulls_filled)))

    res["verdict"] = ("MATCH" if (res["races_only_ours"] == res["races_only_ref"] == 0 and res["n_runners_differ"] == 0
                                  and res["winner_differs"] == 0 and res["kept_differs"] == 0
                                  and all(p[f"races_ll_diff_gt_{TOL_LL:g}"] == 0 for p in per))
                      else "DIFFERENCES")
    (OUT / "comparison.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="")
    write_report(res)
    return res


def write_report(res):
    d, meta = read_data()
    run_info = json.loads((OUT / "run.json").read_text(encoding="utf-8"))
    vl = meta["provenance"]["varlab"]
    L = ["# ModelLab replication of VarLab's pre-complex benchmark", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab bench-varlab` (src/modellab/bench/varlab.py), from VarLab's "
         "published spec (`VarLab/docs/BENCHMARK.md`) and store only. Compared race by race with "
         "`VarLab/outputs/benchmark/`.", "",
         f"- VarLab store {vl.get('store_version')}, built {vl.get('built_at')}, DBLab contract "
         f"{vl.get('dblab_contract_version')} build {vl.get('dblab_builds')}; data loaded {meta['loaded_at']}.",
         f"- Rows {meta['rows']:,}, races {meta['races']:,}; feature rows missing from a table: "
         f"{sum(meta['missing_rows'].values())}.",
         f"- Contract drift since the reference was made: {meta['contract_drift'] or 'none'}.", "",
         f"**Verdict: {res['verdict']}** (target: every race's log P(winner) within {TOL_LL:g}).", "",
         "## Scores (gain per race over a uniform pick)", "",
         "| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |",
         "|---|---|---|---|---|---|---|---|---|"]
    k = f"races_ll_diff_gt_{TOL_LL:g}"
    for p in sorted(res["per_fold"], key=lambda p: (p["scheme"], p["step"], str(p["test_year"]))):
        L.append(f"| {p['scheme']} | {p['step']} | {p['test_year']} | {p['races']:,} | {p['score']:.6f} | "
                 f"{p['ref_score']:.6f} | {p['score_diff']:+.1e} | {p['max_abs_ll_diff']:.1e} | {p[k]} |")
    L += ["", "## Other checks", "",
          f"- Races only in ModelLab / only in VarLab: {res['races_only_ours']} / {res['races_only_ref']}; "
          f"field size differs: {res['n_runners_differ']}; winner differs: {res['winner_differs']}.",
          f"- Fold columns unmatched: {res['fold_columns_unmatched']}; column order differs: {res['order_differs']}; "
          f"kept/dropped differs: {res['kept_differs']}; iterations differ: {res['iterations_differ']}; "
          f"training races differ: {res['train_races_differ']}.",
          f"- Coefficients, max abs difference: {res['coef_max_abs_diff']:.1e}; standardisation mean / sd, max "
          f"relative difference: {res['mean_max_rel_diff']:.1e} / {res['sd_max_rel_diff']:.1e}.",
          f"- E9-E13 fills: {res['e_fill_columns_ours']} columns (VarLab {res['e_fill_columns_ref']}), max abs "
          f"difference {res['e_fill_max_abs_diff']:.1e}, null counts differ in {res['e_fill_nulls_differ']}.",
          f"- `years.csv` (rounded to 1e-6), max difference: {res['years_csv_max_diff']:.1e}.",
          f"- Fit times (s), step:train years: {run_info['fit_seconds']}.", ""]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "varlab_benchmark.md").write_text("\n".join(L), encoding="utf-8", newline="")
