"""The pre-complex benchmark, for ModelLab's replication (requests ModelLab/docs/requests/VARLAB_benchmark.md and
VARLAB_benchmark_lgbm.md; spec docs/BENCHMARK.md). Rebuilds steps 0 and 2-6 of the ladder in docs/OPTIMAL_MODEL.html
(conditional logit, or with --model lgbm LightGBM from Betfair's log-odds) from the published store only (feat.*,
canon.*: docs/STORE.md), both schemes for every step:
  panel        leave one year out over 2017-2019 (test y, trained on the other two)
  walkforward  2018 <- 2017, 2019 <- 2017-2018
and writes the reference files to outputs/benchmark/: races.parquet (per race), folds.parquet (per fold and column),
years.csv (per year and overall), columns.csv (the columns of each step, in order) and manifest.json (store contract,
DBLab build, the reconciliation with the scores the ladder was drawn from). LightGBM writes to outputs/benchmark/lgbm/:
the same files (folds.parquet per fold and column: gain importance), plus fold_<scheme>_<step>_<year>.txt (the model,
save_model) and the validation race ids in validation.parquet.
  python tools/benchmark/benchmark.py [--model clogit|lgbm] [--steps 0 2 3] [--schemes panel walkforward]
         [--years 2018] [--threads 4] [--deterministic] [--out DIR] [--db STORE] [--columns-only]
"""
import argparse
import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

LGB = dict(learning_rate=0.05, num_leaves=15, min_data_in_leaf=2000, bagging_fraction=0.8, bagging_freq=1,
           lambda_l2=10.0, max_bin=63, feature_fraction=0.5, verbose=-1, seed=0)   # as the ladder's tools ran
MAX_ROUNDS, STOP, VALID_SHARE = 4000, 100, 0.15

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab import report  # noqa: E402
from varlab.features import core_set, e9, e10, e11, e12, e13  # noqa: E402

OUT = ROOT / "outputs" / "benchmark"
REP = ROOT / "outputs" / "reports"
YEARS = (2017, 2018, 2019)
SCHEMES = {"panel": {y: [x for x in YEARS if x != y] for y in YEARS},
           "walkforward": {2018: [2017], 2019: [2017, 2018]}}

# the race set and rows (docs/BENCHMARK.md "Races and rows")
RACES = """
    SELECT race_id FROM canon.event e
    WHERE race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31' AND race_kind = 'race' AND race_status = 'resulted'
    GROUP BY 1
    HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
       AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
       AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND (sp_decimal IS NULL
           OR race_id || '-' || runner_id NOT IN (SELECT race_id || '-' || runner_id FROM canon.market_m060
                                                  WHERE bf_win_back0 IS NOT NULL AND bf_win_lay0 IS NOT NULL))) = 0"""

# the E-family sets, in the order the ladder added them
FAMILY = {"E9": ("bayes_speed", list(e9.FEATURES)), "E10": ("bayes_early", list(e10.FEATURES)),
          "E11": ("bayes_rates", list(e11.FEATURES)), "E12": ("bayes_trainer", list(e12.FEATURES)),
          "E13": ("circumstance", list(e13.FEATURES))}
E_TABLES = {t for t, _ in FAMILY.values()}
# step -> (label, parts, the saved scores the ladder shows: (panel src, cell), walk-forward file pattern or None)
STEPS = {
    0: ("Betfair at 60 s alone", ["BF"], ("vf", "BF"), None),
    2: ("+ core 80 + comments (speed_par v2)", ["BF", "CORE", "CMT"], ("A", "BF+CORE+CMT"), None),
    3: ("+ E9", ["BF", "CORE", "CMT", "E9"], ("early", "BF+CORE+CMT+BS"), None),
    4: ("+ E10", ["BF", "CORE", "CMT", "E9", "E10"], ("refine", "BF+CORE+CMT+BS+ET"), None),
    5: ("+ E11 + E12", ["BF", "CORE", "CMT", "E9", "E10", "E11", "E12"], ("formsrc", "BF+CORE+CMT+BS+BEP+BR+TF"), None),
    6: ("+ E13 (the core set)", ["BF", "CORE", "CMT", "E9", "E10", "E11", "E12", "E13"],
        ("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF+CT"), "nn/scores_gru/wf__BF+CORE+CMT+BS+BEP+BR+TF+CT__{model}__{y}.npy"),
}
# LightGBM's columns are sampled by position (feature_fraction), so its order follows the tool each step was scored
# with: step 5's (tools/bayes_form) put E11's rate columns (ae, sd, p, exp per event) before its field share / rank.
E11_GROUPED = ([c for c in e11.FEATURES if not c.endswith(("__share", "__rank"))]
               + [c for c in e11.FEATURES if c.endswith(("__share", "__rank"))])


def column_sets(con):
    """Each part's columns with their table. CORE and CMT are the 'A' columns of the speed_par v2 panel: the catalog
    order (tbl, name) of the 80 core features and of every comment-dependent feature outside the E9-E13 tables
    (E11 is comment-dependent too, but it is its own step)."""
    cat = con.execute("SELECT name, tbl, capabilities FROM feat.catalog ORDER BY tbl, name").fetchall()
    core = {c for c, _ in core_set.CORE}
    S = {"BF": [("bf", "canon.market_m060")],
         "CORE": [(n, t) for n, t, _ in cat if n in core],
         "CMT": [(n, t) for n, t, cap in cat if "comments" in (cap or "") and t not in E_TABLES]}
    assert len(S["CORE"]) == len(core) == 80, "a core feature is missing from feat.catalog"
    S.update({k: [(c, t) for c in cols] for k, (t, cols) in FAMILY.items()})
    tbl_of = {n: t for n, t, _ in cat}
    for k in FAMILY:
        assert all(tbl_of.get(c) == t for c, t in S[k]), f"{k}: columns differ from feat.catalog"
    return S


def step_columns(S, step, model="clogit"):
    """(name, table, part) in fit order: bf and the core/comment columns in catalog order (tbl, name), then the
    E-family columns in the order added, each column once (LightGBM step 5: E11 grouped, E11_GROUPED)."""
    if model == "lgbm" and step == 5:
        S = {**S, "E11": [(c, "bayes_rates") for c in E11_GROUPED]}
    parts = STEPS[step][1]
    first = [p for p in parts if p in ("BF", "CORE", "CMT")]
    a = {n: (t, p) for p in first for n, t in S[p]}
    order = ["bf"] if "BF" in first else []
    order += sorted((n for n in a if n != "bf"), key=lambda n: (a[n][0], n))
    out = [(n, a[n][0], a[n][1]) for n in order]
    seen = set(order)
    for p in parts:
        if p in FAMILY:
            out += [(n, t, p) for n, t in S[p] if not (n in seen or seen.add(n))]
    return out


def build_panel(con, S):
    """Rows (race_id, runner_id order) and every column any step uses, as float32 (the original panels' storage)."""
    con.execute(f"CREATE TEMP TABLE r AS {RACES}")
    keys = con.execute("""
        CREATE TEMP TABLE k AS
        SELECT row_number() OVER (ORDER BY e.race_id, e.runner_id) - 1 AS i, e.race_id, e.runner_id,
               year(e.race_date) AS year, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won,
               ln(2 / (mk.bf_win_back0 + mk.bf_win_lay0)) AS bf
        FROM canon.event e JOIN r USING (race_id) LEFT JOIN canon.market_m060 mk USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified');
        SELECT race_id, runner_id, year, won, bf FROM k ORDER BY i""").fetchnumpy()
    names, cols = ["bf"], [np.asarray(keys["bf"], np.float32)]
    by_tbl = {}
    for p in S:
        if p != "BF":
            for n, t in S[p]:
                if n not in by_tbl.setdefault(t, []):
                    by_tbl[t].append(n)
    for t, ns in by_tbl.items():
        d = con.execute(f"SELECT {', '.join(f'f.{chr(34)}{n}{chr(34)}' for n in ns)} FROM k "
                        f"LEFT JOIN feat.{t} f USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
        for n in ns:
            v = d[n]
            cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
            names.append(n)
    X = np.column_stack(cols)
    fam = {n for p in FAMILY for n, _ in S[p]}
    filled, fill = {}, {}
    for j, n in enumerate(names):                 # E9-E13: NULLs -> the column mean over all three years (float32)
        if n in fam:
            m = np.isnan(X[:, j])
            if m.any():
                filled[n] = int(m.sum())
                fill[n] = np.nanmean(X[:, j])
                X[m, j] = fill[n]
    race = np.asarray(keys["race_id"])
    assert not np.isnan(X[:, 0]).any(), "a runner without a Betfair back and lay at 60 s"
    return {"X": X, "col": {n: j for j, n in enumerate(names)}, "race": race, "runner": np.asarray(keys["runner_id"]),
            "year": np.asarray(keys["year"]), "won": np.asarray(keys["won"], np.float64), "filled": filled,
            "fill": fill}


def starts(race):
    return np.flatnonzero(np.r_[True, race[1:] != race[:-1]])


def race_ll(eta, won, st):
    sizes = np.diff(np.append(st, len(eta)))
    mx = np.maximum.reduceat(eta, st)
    return np.add.reduceat(eta * won, st) - mx - np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes)), st))


def fit(P, cols, train_years, test_year):
    """Standardise on the training rows (mean, population sd; sd 0 -> 1), NULL -> 0 (the training mean), fit
    report.clogit, score the test year."""
    j = [P["col"][n] for n, _, _ in cols]
    tr, te = np.isin(P["year"], train_years), P["year"] == test_year
    Xtr, Xte = P["X"][tr][:, j].astype(np.float64), P["X"][te][:, j].astype(np.float64)
    mu, sd = np.nanmean(Xtr, 0), np.nanstd(Xtr, 0)
    sd = np.where(sd > 0, sd, 1.0)
    z = lambda X: np.where(np.isnan(X), 0.0, (X - mu) / sd)  # noqa: E731
    info = {}
    b, _ = report.clogit(z(Xtr), P["won"][tr], starts(P["race"][tr]), info=info)
    st = starts(P["race"][te])
    ll = race_ll(z(Xte) @ b, P["won"][te], st)
    n = np.diff(np.append(st, te.sum()))
    win = P["runner"][te][P["won"][te] == 1]
    return {"race_id": P["race"][te][st], "n_runners": n, "winner_runner_id": win, "ll": ll,
            "b": b, "mu": mu, "sd": sd, "keep": info["keep"], "iterations": info["iterations"],
            "train_races": len(starts(P["race"][tr]))}


def probs(eta, st):
    sizes = np.diff(np.append(st, len(eta)))
    e = np.exp(eta - np.repeat(np.maximum.reduceat(eta, st), sizes))
    return e / np.repeat(np.add.reduceat(e, st), sizes)


def fit_lgbm(P, cols, train_years, test_year, threads, deterministic=False):
    """LightGBM from Betfair's log-odds (docs/BENCHMARK.md section 9): init_score = b x bf (b a 1-D conditional logit
    on raw bf over the training rows), a softmax within race as the objective, early stopping on 15% of the training
    races, the test year scored at the best iteration."""
    import lightgbm as lgb
    j = [P["col"][n] for n, _, _ in cols]
    tr, te = np.isin(P["year"], train_years), P["year"] == test_year
    Xtr, Xte = P["X"][tr][:, j].astype(np.float64), P["X"][te][:, j].astype(np.float64)
    wtr, rtr = P["won"][tr], P["race"][tr]
    btr = np.nan_to_num(P["X"][tr][:, P["col"]["bf"]].astype(np.float64), nan=-5.0)
    bte = np.nan_to_num(P["X"][te][:, P["col"]["bf"]].astype(np.float64), nan=-5.0)
    b, _ = report.clogit(btr[:, None], wtr, starts(rtr))
    init_tr, init_te = b[0] * btr, b[0] * bte
    rng = np.random.default_rng(0)
    races = np.unique(rtr)
    va_races = np.sort(rng.choice(races, int(VALID_SHARE * len(races)), replace=False))
    va = np.isin(rtr, va_races)
    fit_ = ~va
    st_a, st_v = starts(rtr[fit_]), starts(rtr[va])

    def obj(preds, data):
        p = probs(preds.astype(np.float64), st_a)
        return p - data.get_label(), np.maximum(p * (1 - p), 1e-6)

    def feval(preds, data):
        return "race_ll", -race_ll(preds.astype(np.float64), data.get_label(), st_v).mean(), False

    dtr = lgb.Dataset(Xtr[fit_], label=wtr[fit_], init_score=init_tr[fit_], params={"max_bin": 63, "verbose": -1})
    dva = lgb.Dataset(Xtr[va], label=wtr[va], init_score=init_tr[va], reference=dtr)
    prm = dict(LGB, objective=obj, num_threads=threads, metric="None")
    if deterministic:
        prm.update(deterministic=True, force_row_wise=True)
    bst = lgb.train(prm, dtr, num_boost_round=MAX_ROUNDS, valid_sets=[dva], feval=feval,
                    callbacks=[lgb.early_stopping(STOP, verbose=False)])
    eta = init_te + bst.predict(Xte, raw_score=True, num_iteration=bst.best_iteration)
    st = starts(P["race"][te])
    n = np.diff(np.append(st, te.sum()))
    win = P["runner"][te][P["won"][te] == 1]
    return {"race_id": P["race"][te][st], "n_runners": n, "winner_runner_id": win, "ll": race_ll(eta, P["won"][te], st),
            # the returned booster keeps the trees up to the best iteration (they are the saved model); training ran
            # STOP rounds past it, or to MAX_ROUNDS when it never stopped (best_iteration 0: every tree is used)
            "bf_coef": float(b[0]), "best_iteration": int(bst.best_iteration),
            "rounds": int(min(bst.best_iteration + STOP, MAX_ROUNDS)) if bst.best_iteration else MAX_ROUNDS,
            "gain": bst.feature_importance("gain", iteration=bst.best_iteration), "model": bst,
            "valid_races": va_races, "train_races": len(races), "fit_races": len(races) - len(va_races)}


def reference(step, scheme, y, model="clogit"):
    """The saved per-race gains the ladder was drawn from, or None."""
    src, cell = STEPS[step][2]
    if scheme == "panel":
        sys.path.insert(0, str(ROOT / "tools" / "report"))
        import impact_report as I
        p = I.path(src, cell, model, y)
    else:
        p = REP / STEPS[step][3].format(model=model, y=y) if STEPS[step][3] else None
    return np.load(p) if p is not None and p.exists() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", nargs="+", type=int, default=list(STEPS))
    ap.add_argument("--schemes", nargs="+", default=list(SCHEMES))
    ap.add_argument("--columns-only", action="store_true", help="write columns.csv only (no fits)")
    ap.add_argument("--model", choices=("clogit", "lgbm"), default="clogit")
    ap.add_argument("--years", nargs="+", type=int, help="test years (default: every year of each scheme)")
    ap.add_argument("--threads", type=int, default=4, help="LightGBM num_threads (the ladder ran with 4)")
    ap.add_argument("--deterministic", action="store_true", help="LightGBM deterministic + force_row_wise")
    ap.add_argument("--out", help="output folder (default outputs/benchmark, or its lgbm/ for LightGBM)")
    ap.add_argument("--db", default=str(ROOT / "outputs" / "varlab.duckdb"), help="the store (default: the live one)")
    a = ap.parse_args()
    out_dir = Path(a.out) if a.out else (OUT / "lgbm" if a.model == "lgbm" else OUT)
    t0 = time.time()
    con = duckdb.connect(a.db, read_only=True)
    contract = dict(zip([d[0] for d in con.execute("SELECT * FROM feat.contract").description],
                        con.execute("SELECT * FROM feat.contract").fetchone()))
    S = column_sets(con)
    P = build_panel(con, S)
    con.close()
    print(f"panel: {len(P['race']):,} rows, {len(starts(P['race'])):,} races, {len(P['col'])} columns "
          f"({time.time() - t0:.0f} s); E9-E13 NULLs filled: {sum(P['filled'].values()):,} values "
          f"in {len(P['filled'])} columns", flush=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "columns.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["step", "order", "column", "table", "part", "null_fill", "nulls_filled"])
        for s in STEPS:
            for i, (n, t, p) in enumerate(step_columns(S, s, a.model), 1):
                fv = P["fill"].get(n)
                w.writerow([s, i, n, t if t.startswith("canon.") else f"feat.{t}", p,
                            "" if fv is None else repr(float(fv)), P["filled"].get(n, 0)])
    if a.columns_only:
        return
    races, folds, years, recon, valid = [], [], [], [], []
    for scheme in a.schemes:
        for s in a.steps:
            cols = step_columns(S, s, a.model)
            for y, train in SCHEMES[scheme].items():
                if a.years and y not in a.years:
                    continue
                t1 = time.time()
                if a.model == "lgbm":
                    r = fit_lgbm(P, cols, train, y, a.threads, a.deterministic)
                    r["model"].save_model(str(out_dir / f"fold_{scheme}_{s}_{y}.txt"))
                    valid.append(pa.table({"scheme": [scheme] * len(r["valid_races"]),
                                           "step": np.full(len(r["valid_races"]), s, np.int8),
                                           "test_year": np.full(len(r["valid_races"]), y, np.int16),
                                           "race_id": r["valid_races"]}))
                else:
                    r = fit(P, cols, train, y)
                gain = r["ll"] + np.log(r["n_runners"])
                races.append(pa.table({"model": [a.model] * len(gain), "scheme": [scheme] * len(gain),
                                       "step": np.full(len(gain), s, np.int8),
                                       "test_year": np.full(len(gain), y, np.int16), "race_id": r["race_id"],
                                       "n_runners": r["n_runners"].astype(np.int16),
                                       "winner_runner_id": r["winner_runner_id"], "ll": r["ll"], "gain": gain}))
                k = len(cols)
                base = {"scheme": [scheme] * k, "step": np.full(k, s, np.int8), "test_year": np.full(k, y, np.int16),
                        "train_years": ["-".join(map(str, train))] * k, "order": np.arange(1, k + 1, dtype=np.int16),
                        "column": [n for n, _, _ in cols], "train_races": np.full(k, r["train_races"], np.int32)}
                if a.model == "lgbm":
                    folds.append(pa.table({**base, "gain_importance": r["gain"],
                                           "bf_coef": np.full(k, r["bf_coef"]),
                                           "best_iteration": np.full(k, r["best_iteration"], np.int16),
                                           "rounds": np.full(k, r["rounds"], np.int16),
                                           "fit_races": np.full(k, r["fit_races"], np.int32),
                                           "valid_races": np.full(k, len(r["valid_races"]), np.int32)}))
                else:
                    folds.append(pa.table({**base, "coef": r["b"], "mean": r["mu"], "sd": r["sd"], "kept": r["keep"],
                                           "iterations": np.full(k, r["iterations"], np.int16)}))
                years.append((scheme, s, y, len(gain), gain.mean()))
                ref = reference(s, scheme, y, a.model)
                if ref is not None:
                    d = np.abs(gain - ref) if len(ref) == len(gain) else None
                    recon.append({"scheme": scheme, "step": s, "test_year": y, "races": len(gain),
                                  "ref_races": len(ref), "score": gain.mean(), "ref_score": float(ref.mean()),
                                  "max_abs_diff": None if d is None else float(d.max()),
                                  "races_diff_gt_1e-6": None if d is None else int((d > 1e-6).sum())})
                its = (f"best {r['best_iteration']} of {r['rounds']} rounds" if a.model == "lgbm"
                       else f"{r['iterations']} iterations")
                print(f"{scheme} step {s} {y}: {gain.mean():.6f} over {len(gain):,} races, {len(cols)} columns, "
                      f"{its}" + (f"; saved {ref.mean():.6f}, max |diff| "
                      f"{recon[-1]['max_abs_diff']:.2e}" if ref is not None and len(ref) == len(gain) else "")
                      + f" ({time.time() - t1:.0f} s)", flush=True)
    pq.write_table(pa.concat_tables(races), out_dir / "races.parquet")
    pq.write_table(pa.concat_tables(folds), out_dir / "folds.parquet")
    if valid:
        pq.write_table(pa.concat_tables(valid), out_dir / "validation.parquet")
    with open(out_dir / "years.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["scheme", "step", "test_year", "races", "score"])
        for row in years:
            w.writerow([*row[:4], f"{row[4]:.6f}"])
        for scheme in a.schemes:                   # overall: the mean over all test races (not of the year means)
            for s in a.steps:
                rs = [x for x in years if x[0] == scheme and x[1] == s]
                if not rs:
                    continue
                n = sum(x[3] for x in rs)
                w.writerow([scheme, s, "all", n, f"{sum(x[3] * x[4] for x in rs) / n:.6f}"])
    man = {"made_at": dt.datetime.now().isoformat(timespec="seconds"), "script": "tools/benchmark/benchmark.py",
           "spec": "docs/BENCHMARK.md", "feat_contract": {k: str(v) for k, v in contract.items()},
           "rows": int(len(P["race"])), "races": int(len(starts(P["race"]))),
           "races_per_year": {int(y): int(len(starts(P["race"][P["year"] == y]))) for y in YEARS},
           "e9_e13_nulls_filled": P["filled"], "reconciliation": recon, "model": a.model}
    if a.model == "lgbm":
        import lightgbm
        man["lightgbm"] = {"version": lightgbm.__version__, "num_threads": a.threads,
                           "deterministic": a.deterministic, "params": LGB, "max_rounds": MAX_ROUNDS,
                           "early_stopping": STOP, "valid_share": VALID_SHARE, "numpy": np.__version__}
    (out_dir / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8", newline="")
    print(f"written to {out_dir} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
