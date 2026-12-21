"""The pre-complex benchmark, for ModelLab's conditional-logit replication (request ModelLab/docs/requests/
VARLAB_benchmark.md; spec docs/BENCHMARK.md). Rebuilds steps 0 and 2-6 of the ladder in docs/OPTIMAL_MODEL.html
(conditional logit) from the published store only (feat.*, canon.*: docs/STORE.md), both schemes for every step:
  panel        leave one year out over 2017-2019 (test y, trained on the other two)
  walkforward  2018 <- 2017, 2019 <- 2017-2018
and writes the reference files to outputs/benchmark/: races.parquet (per race), folds.parquet (per fold and column),
years.csv (per year and overall), columns.csv (the columns of each step, in order) and manifest.json (store contract,
DBLab build, the reconciliation with the scores the ladder was drawn from).
  python tools/benchmark/benchmark.py [--steps 0 2 3] [--schemes panel walkforward] [--columns-only]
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
        ("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF+CT"), "nn/scores_gru/wf__BF+CORE+CMT+BS+BEP+BR+TF+CT__clogit__{y}.npy"),
}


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


def step_columns(S, step):
    """(name, table, part) in fit order: bf and the core/comment columns in catalog order (tbl, name), then the
    E-family columns in the order added, each column once."""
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


def reference(step, scheme, y):
    """The saved per-race gains the ladder was drawn from, or None."""
    src, cell = STEPS[step][2]
    if scheme == "panel":
        sys.path.insert(0, str(ROOT / "tools" / "report"))
        import impact_report as I
        p = I.path(src, cell, "clogit", y)
    else:
        p = REP / STEPS[step][3].format(y=y) if STEPS[step][3] else None
    return np.load(p) if p is not None and p.exists() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", nargs="+", type=int, default=list(STEPS))
    ap.add_argument("--schemes", nargs="+", default=list(SCHEMES))
    ap.add_argument("--columns-only", action="store_true", help="write columns.csv only (no fits)")
    a = ap.parse_args()
    t0 = time.time()
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    contract = dict(zip([d[0] for d in con.execute("SELECT * FROM feat.contract").description],
                        con.execute("SELECT * FROM feat.contract").fetchone()))
    S = column_sets(con)
    P = build_panel(con, S)
    con.close()
    print(f"panel: {len(P['race']):,} rows, {len(starts(P['race'])):,} races, {len(P['col'])} columns "
          f"({time.time() - t0:.0f} s); E9-E13 NULLs filled: {sum(P['filled'].values()):,} values "
          f"in {len(P['filled'])} columns", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "columns.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["step", "order", "column", "table", "part", "null_fill", "nulls_filled"])
        for s in STEPS:
            for i, (n, t, p) in enumerate(step_columns(S, s), 1):
                fv = P["fill"].get(n)
                w.writerow([s, i, n, t if t.startswith("canon.") else f"feat.{t}", p,
                            "" if fv is None else repr(float(fv)), P["filled"].get(n, 0)])
    if a.columns_only:
        return
    races, folds, years, recon = [], [], [], []
    for scheme in a.schemes:
        for s in a.steps:
            cols = step_columns(S, s)
            for y, train in SCHEMES[scheme].items():
                t1 = time.time()
                r = fit(P, cols, train, y)
                gain = r["ll"] + np.log(r["n_runners"])
                races.append(pa.table({"scheme": [scheme] * len(gain), "step": np.full(len(gain), s, np.int8),
                                       "test_year": np.full(len(gain), y, np.int16), "race_id": r["race_id"],
                                       "n_runners": r["n_runners"].astype(np.int16),
                                       "winner_runner_id": r["winner_runner_id"], "ll": r["ll"], "gain": gain}))
                folds.append(pa.table({"scheme": [scheme] * len(cols), "step": np.full(len(cols), s, np.int8),
                                       "test_year": np.full(len(cols), y, np.int16),
                                       "train_years": ["-".join(map(str, train))] * len(cols),
                                       "order": np.arange(1, len(cols) + 1, dtype=np.int16),
                                       "column": [n for n, _, _ in cols], "coef": r["b"], "mean": r["mu"],
                                       "sd": r["sd"], "kept": r["keep"],
                                       "iterations": np.full(len(cols), r["iterations"], np.int16),
                                       "train_races": np.full(len(cols), r["train_races"], np.int32)}))
                years.append((scheme, s, y, len(gain), gain.mean()))
                ref = reference(s, scheme, y)
                if ref is not None:
                    d = np.abs(gain - ref) if len(ref) == len(gain) else None
                    recon.append({"scheme": scheme, "step": s, "test_year": y, "races": len(gain),
                                  "ref_races": len(ref), "score": gain.mean(), "ref_score": float(ref.mean()),
                                  "max_abs_diff": None if d is None else float(d.max()),
                                  "races_diff_gt_1e-6": None if d is None else int((d > 1e-6).sum())})
                print(f"{scheme} step {s} {y}: {gain.mean():.6f} over {len(gain):,} races, {len(cols)} columns, "
                      f"{r['iterations']} iterations" + (f"; saved {ref.mean():.6f}, max |diff| "
                      f"{recon[-1]['max_abs_diff']:.2e}" if ref is not None and len(ref) == len(gain) else "")
                      + f" ({time.time() - t1:.0f} s)", flush=True)
    pq.write_table(pa.concat_tables(races), OUT / "races.parquet")
    pq.write_table(pa.concat_tables(folds), OUT / "folds.parquet")
    with open(OUT / "years.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["scheme", "step", "test_year", "races", "score"])
        for row in years:
            w.writerow([*row[:4], f"{row[4]:.6f}"])
        for scheme in a.schemes:                   # overall: the mean over all test races (not of the year means)
            for s in a.steps:
                rs = [x for x in years if x[0] == scheme and x[1] == s]
                n = sum(x[3] for x in rs)
                w.writerow([scheme, s, "all", n, f"{sum(x[3] * x[4] for x in rs) / n:.6f}"])
    man = {"made_at": dt.datetime.now().isoformat(timespec="seconds"), "script": "tools/benchmark/benchmark.py",
           "spec": "docs/BENCHMARK.md", "feat_contract": {k: str(v) for k, v in contract.items()},
           "rows": int(len(P["race"])), "races": int(len(starts(P["race"]))),
           "races_per_year": {int(y): int(len(starts(P["race"][P["year"] == y]))) for y in YEARS},
           "e9_e13_nulls_filled": P["filled"], "reconciliation": recon}
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8", newline="")
    print(f"written to {OUT} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
