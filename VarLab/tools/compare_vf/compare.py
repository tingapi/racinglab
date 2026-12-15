"""Which comment variables are better: VarLab's or VariableFilter's (rebuilt)? Out-of-sample on the selection years.

Races: the pilot benchmark races of 2017-2019 (one winner, at least 2 runners, every runner with an SP and a Betfair
back and lay at m060; varlab.report.screen_set). Folds: leave one year out (fit two years, score the third).
Score: log-likelihood of the winner per race on the held-out year, minus the uniform model's (nats per race).

Models, the same for every cell:
  clogit  varlab.report.clogit; columns standardised on the training rows, missing -> 0 (the mean).
  lgbm    LightGBM with VF's settings (VF_SPEC section 6) and a softmax-within-race objective; Betfair cells start
          from a fitted Betfair offset (init_score), as VF's did from its market input. Early stopping on a random
          15% of the training races. Missing values are left to the trees.

Feature sets:
  SPB     VarLab speed_par base (report.SPEED_PAR_BASE, 3)
  SPF     VarLab speed_par in VF's five forms (30, 120-day means, 2-run mean, best of 6, last run) + race-centred
          copies (10): like for like with BEY
  BEY     VF Beyer-style figure in VF's own forms (cm_fig_hl7/30/120, cm_best5_fig, cm_last_fig and _rc copies)
  VL      VarLab comment features (catalog capability 'comments', trf excluded)
  VF      VF comment variables (cm_ without BEY, run counts and days since last run)
  VFALL   every cm_ variable
  VFNET   the part of VF built on its trouble costs: net figure, time lost, net gap (and _rc copies)
  VFRATE  the rest of VF: event rates, last-run events, trap fit
  BF      log Betfair mid-price probability at 60 s
Usage: python tools/compare_vf/compare.py [--workers 8] [--threads 4]
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab import report  # noqa: E402

PANEL = ROOT / "outputs" / "reports" / "compare_vf_panel.npz"
OUT = ROOT / "outputs" / "reports" / "compare_vf.json"
YEARS = (2017, 2018, 2019)
LGB = dict(learning_rate=0.05, num_leaves=15, min_data_in_leaf=2000, bagging_fraction=0.8, bagging_freq=1,
           lambda_l2=10.0, max_bin=63, feature_fraction=0.5, verbose=-1, seed=0)
MAX_ROUNDS, STOP = 4000, 100


# ---------------------------------------------------------------- the panel
SPF = ("rnr__speed_par__mean__hl30d", "rnr__speed_par__mean__hl120d", "rnr__speed_par__mean__hl2r",
       "best6__speed_par", "lst1__speed_par")
EXTRA = ("spv_feat", "net_feat")   # cmp tables of speed variants (tools/speed_v2): sets SPV_<v> = v_<v>__* + race-centred


def _extra(con):
    have = {r[0] for r in con.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name = 'cmp'").fetchall()}
    cols = {}
    for t in EXTRA:
        if t in have:
            cols[t] = [r[0] for r in con.execute(f"DESCRIBE cmp.{t}").fetchall() if r[0].startswith("v_")]
    return cols


def sets(con):
    cat = con.execute("SELECT name, tbl FROM feat.catalog WHERE capabilities LIKE '%comments%' AND tbl <> 'trf' "
                      "ORDER BY tbl, name").fetchall()
    vl = [n for n, _ in cat]
    tbl_of = dict(cat)
    for n in report.SPEED_PAR_BASE:
        tbl_of[n] = con.execute("SELECT tbl FROM feat.catalog WHERE name = ?", [n]).fetchone()[0]
    cm = [r[0] for r in con.execute("DESCRIBE cmp.vf_cmt").fetchall() if r[0].startswith("cm_")]
    pure = ["cm_fig_hl7", "cm_fig_hl30", "cm_fig_hl120", "cm_best5_fig", "cm_last_fig"]
    bey = [c for c in cm if c in pure or c in [p + "_rc" for p in pure]]
    other = [c for c in cm if c.startswith(("cm_n_hl", "cm_days_last"))]
    vf = [c for c in cm if c not in bey and c not in other]
    spf = list(SPF)
    for n in spf:
        tbl_of[n] = con.execute("SELECT tbl FROM feat.catalog WHERE name = ?", [n]).fetchone()[0]
    net = [c for c in vf if c.startswith(("cm_fig_net", "cm_lost", "cm_netgap", "cm_best5_fignet", "cm_last_fig_net",
                                          "cm_last_lost"))]
    spv = {}
    for cols in _extra(con).values():
        for c in cols:
            spv.setdefault("SPV_" + c[2:].split("__")[0], []).append(c)
    spv = {k: v + [c + "_rc" for c in v] for k, v in spv.items()}
    return {**spv, "VFNET": net, "VFRATE": [c for c in vf if c not in net],
            "SPB": list(report.SPEED_PAR_BASE), "SPF": spf + [n + "_rc" for n in spf], "BEY": bey, "VL": vl, "VF": vf, "VFALL": cm}, tbl_of


def build_panel():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    S, tbl_of = sets(con)
    feats = S["SPB"] + list(SPF) + S["VL"]
    tbls = sorted(set(tbl_of[c] for c in feats))
    joins = " ".join(f"LEFT JOIN feat.{t} USING (race_id, runner_id)" for t in tbls)
    extra = _extra(con)
    xcols = [c for t in extra.values() for c in t]
    cols = ", ".join(f'"{c}"' for c in feats + S["VFALL"] + xcols)
    d = con.execute(f"""
        WITH r AS (SELECT race_id FROM canon.event e
                   WHERE race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31' AND race_kind = 'race'
                     AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND (sp_decimal IS NULL
                          OR race_id || '-' || runner_id NOT IN (SELECT race_id || '-' || runner_id FROM canon.market_m060
                          WHERE bf_win_back0 IS NOT NULL AND bf_win_lay0 IS NOT NULL))) = 0)
        SELECT e.race_id, year(e.race_date) AS year, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won,
               ln(2 / (mk.bf_win_back0 + mk.bf_win_lay0)) AS bf, {cols}
        FROM canon.event e JOIN r USING (race_id) {joins}
             LEFT JOIN cmp.vf_cmt USING (race_id, runner_id)
             {" ".join(f"LEFT JOIN cmp.{t} USING (race_id, runner_id)" for t in extra)}
             LEFT JOIN canon.market_m060 mk USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    feats = list(dict.fromkeys(feats))
    names = ["bf"] + feats + S["VFALL"] + xcols
    X = np.column_stack([np.asarray(d[c].filled(np.nan) if np.ma.isMaskedArray(d[c]) else d[c], np.float32)
                         for c in names])
    race = np.asarray(d["race_id"])
    st = _starts(race)
    sizes = np.diff(np.append(st, len(race)))
    rc = []
    rcs = list(SPF) + xcols
    for n in rcs:                                   # race-centred copies: value minus the race mean of known values
        v = X[:, names.index(n)].astype(np.float64)
        ok = ~np.isnan(v)
        mu = np.add.reduceat(np.where(ok, v, 0), st) / np.maximum(np.add.reduceat(ok.astype(float), st), 1)
        rc.append((v - np.repeat(mu, sizes)).astype(np.float32))
    X = np.column_stack([X] + rc)
    names += [n + "_rc" for n in rcs]
    np.savez(PANEL, X=X, names=np.array(names), race=np.asarray(d["race_id"]), year=np.asarray(d["year"]),
             won=np.asarray(d["won"], np.float64), sets=json.dumps(S))
    print(f"panel: {X.shape[0]:,} rows, {len(np.unique(d['race_id'])):,} races, {X.shape[1]} columns; "
          f"sets {({k: len(v) for k, v in S.items()})}", flush=True)


# ---------------------------------------------------------------- models
_P = {}


def _load():
    if not _P:
        z = np.load(PANEL, allow_pickle=False)
        _P.update(X=z["X"], names=list(z["names"]), race=z["race"], year=z["year"], won=z["won"],
                  sets=json.loads(str(z["sets"])))
        _P["col"] = {n: i for i, n in enumerate(_P["names"])}
    return _P


def _starts(race):
    return np.flatnonzero(np.r_[True, race[1:] != race[:-1]])


def race_ll(eta, won, starts):
    """Per-race log-likelihood of the winner."""
    sizes = np.diff(np.append(starts, len(eta)))
    mx = np.maximum.reduceat(eta, starts)
    return np.add.reduceat(eta * won, starts) - mx - np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes)), starts))


def _probs(eta, starts):
    sizes = np.diff(np.append(starts, len(eta)))
    e = np.exp(eta - np.repeat(np.maximum.reduceat(eta, starts), sizes))
    return e / np.repeat(np.add.reduceat(e, starts), sizes)


def columns(cell):
    P = _load()
    names = []
    for part in cell.split("+"):
        names += ["bf"] if part == "BF" else P["sets"][part]
    seen = set()
    return [n for n in names if not (n in seen or seen.add(n))]


def fit_clogit(Xtr, wtr, st_tr, Xte):
    mu, sd = np.nanmean(Xtr, 0), np.nanstd(Xtr, 0)
    sd = np.where(sd > 0, sd, 1.0)
    z = lambda X: np.where(np.isnan(X), 0.0, (X - mu) / sd)  # noqa: E731
    b, _ = report.clogit(z(Xtr), wtr, st_tr)
    return z(Xte) @ b, z(Xtr) @ b


def fit_lgbm(Xtr, wtr, rtr, Xte, init_tr, init_te, threads):
    import lightgbm as lgb
    rng = np.random.default_rng(0)
    races = np.unique(rtr)
    va_races = set(rng.choice(races, int(0.15 * len(races)), replace=False).tolist())
    va = np.fromiter((r in va_races for r in rtr), bool, len(rtr))
    tr = ~va
    st_a, st_v = _starts(rtr[tr]), _starts(rtr[va])

    def obj(preds, data):
        p = _probs(preds.astype(np.float64), st_a)
        y = data.get_label()
        return p - y, np.maximum(p * (1 - p), 1e-6)

    def feval(preds, data):
        return "race_ll", -race_ll(preds.astype(np.float64), data.get_label(), st_v).mean(), False

    dtr = lgb.Dataset(Xtr[tr], label=wtr[tr], init_score=init_tr[tr], params={"max_bin": 63, "verbose": -1})
    dva = lgb.Dataset(Xtr[va], label=wtr[va], init_score=init_tr[va], reference=dtr)
    bst = lgb.train(dict(LGB, objective=obj, num_threads=threads, metric="None"), dtr, num_boost_round=MAX_ROUNDS,
                    valid_sets=[dva], feval=feval, callbacks=[lgb.early_stopping(STOP, verbose=False)])
    return init_te + bst.predict(Xte, raw_score=True, num_iteration=bst.best_iteration), bst.best_iteration


def run_cell(args):
    cell, model, test_year, threads = args
    P = _load()
    t0 = time.time()
    cols = [P["col"][n] for n in columns(cell)]
    X, won, race, year = P["X"], P["won"], P["race"], P["year"]
    tr, te = year != test_year, year == test_year
    Xtr, Xte = X[tr][:, cols].astype(np.float64), X[te][:, cols].astype(np.float64)
    st_tr, st_te = _starts(race[tr]), _starts(race[te])
    info = {}
    if model == "clogit":
        eta_te, _ = fit_clogit(Xtr, won[tr], st_tr, Xte)
    else:
        init_tr, init_te = np.zeros(tr.sum()), np.zeros(te.sum())
        if "BF" in cell.split("+"):
            bfc = P["col"]["bf"]
            btr = np.nan_to_num(X[tr][:, bfc].astype(np.float64), nan=-5.0)
            bte = np.nan_to_num(X[te][:, bfc].astype(np.float64), nan=-5.0)
            b, _ = report.clogit(btr[:, None], won[tr], st_tr)
            init_tr, init_te = b[0] * btr, b[0] * bte
        eta_te, info["rounds"] = fit_lgbm(Xtr, won[tr], race[tr], Xte, init_tr, init_te, threads)
    ll = race_ll(eta_te, won[te], st_te)
    sizes = np.diff(np.append(st_te, te.sum()))
    gain = ll + np.log(sizes)                                   # vs uniform, per race
    return cell, model, test_year, gain.astype(np.float64), {**info, "cols": len(cols), "s": round(time.time() - t0)}


CELLS = [
    # speed ratings
    "SPB", "BEY", "SPB+BEY", "BF", "BF+SPB", "BF+BEY", "BF+SPB+BEY",
    # comment sets on each base
    "VL", "VF", "VL+VF",
    "SPB+VL", "SPB+VF", "SPB+VL+VF",
    "BEY+VL", "BEY+VF", "BEY+VL+VF",
    "BF+SPB+VL", "BF+SPB+VF", "BF+SPB+VL+VF",
    "BF+BEY+VL", "BF+BEY+VF", "BF+BEY+VL+VF",
    # each project's whole offer (comments + its own speed figure)
    "VFALL", "BF+VFALL", "BF+VFALL+SPB+VL",
    # like for like: VarLab speed_par in VF's forms
    "SPF", "SPF+BEY", "BF+SPF", "BF+SPF+BEY", "SPF+VL", "SPF+VF", "SPF+VL+VF", "BF+SPF+VL", "BF+SPF+VF",
    "BF+SPF+VL+VF", "SPF+VL+BEY", "BF+SPF+VL+BEY",
    # where VF's comment advantage comes from
    "BEY+VFNET", "BEY+VFRATE", "BF+BEY+VFNET", "BF+BEY+VFRATE", "BF+SPB+VFNET", "BF+SPB+VFRATE",
    "BF+BEY+VL+VFNET", "BF+BEY+VL+VFRATE",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--models", nargs="+", default=["clogit", "lgbm"])
    ap.add_argument("--cells", nargs="+", default=CELLS)
    a = ap.parse_args()
    if not PANEL.exists():
        build_panel()
    P = _load()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    jobs = [(c, m, y, a.threads) for m in a.models for c in a.cells for y in YEARS if f"{m}|{c}|{y}" not in res]
    jobs.sort(key=lambda j: j[1] == "clogit")                 # LightGBM first (longest)
    print(f"{len(jobs)} fits", flush=True)
    t0 = time.time()
    gains = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for cell, model, y, g, info in ex.map(run_cell, jobs):
            res[f"{model}|{cell}|{y}"] = {"gain": float(g.mean()), "races": len(g), **info}
            np.save(ROOT / "outputs" / "reports" / "compare_vf_ll" / f"{model}__{cell}__{y}.npy", g)
            OUT.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {model:6s} {cell:18s} {y}  {g.mean():.4f}  {info}", flush=True)


if __name__ == "__main__":
    (ROOT / "outputs" / "reports" / "compare_vf_ll").mkdir(parents=True, exist_ok=True)
    main()
