"""Walk-forward fits and scores for P2's selection (docs/PLAN_FINAL_MODEL.md sections 3-5).

Each test year Y from 2018 to 2024 is fitted on 2017 to Y-1 with LightGBM as the benchmark's (`modellab.lgbm`: the
race softmax, the Betfair start, early stopping on validation races), on several seeds. The validation races are 15%
of the fit's training races, drawn as the benchmark draws them (BENCHMARK.md section 9.3). Each race's log P(winner)
is averaged over the seeds. Protected years are refused (`guard`).

    from modellab.final import fit
    fit.run("S0", fit.columns("S0"))           -> outputs/final_model/runs/S0.parquet (+ importance)
"""
import json
import time
from datetime import datetime

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

from .. import clogit, lgbm, scoring
from ..bench import ladder, varlab as bv
from ..config import OUTPUTS
from . import guard, rows as R

RUNS = R.OUT / "runs"
COMPLEX_DB = OUTPUTS / "complex.duckdb"
SEEDS = (0, 1, 2)
TEST_YEARS = tuple(range(2018, 2025))
COMPLEX = {"plw": ladder.PLW, "seg_rec": ladder.SEG + ladder.REC, "nnh": ladder.NNH}


def validation_races(train_race_ids):
    """15% of the training races, without replacement, by numpy default_rng(0) over the sorted race ids."""
    races = np.unique(train_race_ids)
    return np.random.default_rng(0).choice(races, int(0.15 * len(races)), replace=False)


def complex_block(keys):
    """The 27 complex columns (PLW, SEG, REC, the network's 20 heads) on the rows of `keys`, NaN where absent."""
    con = duckdb.connect(str(COMPLEX_DB), read_only=True)
    try:
        out = keys[["race_id", "runner_id"]].copy()
        for t, cols in COMPLEX.items():
            out = out.merge(con.execute(f"SELECT race_id, runner_id, {', '.join(cols)} FROM complex.complex.{t}").df(),
                            on=["race_id", "runner_id"], how="left")
    finally:
        con.close()
    assert len(out) == len(keys) and (out.race_id.to_numpy() == keys.race_id.to_numpy()).all()
    names = [c for cols in COMPLEX.values() for c in cols]
    return names, out[names].to_numpy(np.float32)


def _fit(X, won, race_id, bf, valid, params):
    """modellab.lgbm.fit without the float64 copies (LightGBM bins float32 the same)."""
    params = {**lgbm.PARAMS, **params}
    coef = lgbm.bf_start(bf, won, race_id)
    init = coef * bf.astype(np.float64)
    ft = ~valid
    st_f, st_v = clogit.starts_of(race_id[ft]), clogit.starts_of(race_id[valid])
    dfit = lgb.Dataset(X[ft], label=won[ft].astype(np.float64), init_score=init[ft],
                       params={"max_bin": params["max_bin"], "verbose": -1}, free_raw_data=True)
    dval = lgb.Dataset(X[valid], label=won[valid].astype(np.float64), init_score=init[valid], reference=dfit)
    hist = {}
    b = lgb.train({**params, "objective": lgbm.objective(st_f)}, dfit, num_boost_round=lgbm.MAX_ROUNDS,
                  valid_sets=[dval], valid_names=["valid"], feval=lgbm.feval(st_v, won[valid]),
                  callbacks=[lgb.early_stopping(lgbm.EARLY_STOP, verbose=False), lgb.record_evaluation(hist)])
    return lgbm.Fit(b, coef, int(b.best_iteration), len(hist["valid"]["race_ll"]), len(st_f), len(st_v))


def walk(X, race_id, year, won, bf, test_years, seeds, params=None, log=print):
    """Walk-forward over `test_years` (each trained on every earlier year in the rows) on in-memory arrays.
    Returns (per-race results, importance). Refuses a protected test year, and any protected training row."""
    guard.refuse(test_years, "scoring a test year")
    res, imp = [], []
    for ty in test_years:
        tr, te = year < ty, year == ty
        guard.refuse(year[tr], "training rows for a scored fold")
        assert tr.any() and te.any(), ty
        tri, tei = np.flatnonzero(tr), np.flatnonzero(te)
        valid = np.isin(race_id[tri], validation_races(race_id[tri]))
        st_te = clogit.starts_of(race_id[tei])
        n_te, _ = clogit.races(st_te, len(tei))
        Xtr, Xte = np.ascontiguousarray(X[tri]), np.ascontiguousarray(X[tei])
        lls, its, Fs = [], [], []
        for s in seeds:
            t0 = time.time()
            f = _fit(Xtr, won[tri], race_id[tri], bf[tri], valid, {**(params or {}), "seed": s})
            F = f.bf_coef * bf[tei].astype(np.float64) + f.booster.predict(Xte, raw_score=True,
                                                                         num_iteration=f.best_iteration)
            lls.append(lgbm.race_ll(F, won[tei], st_te))
            Fs.append(F)
            its.append(f.best_iteration)
            imp.append(pd.DataFrame({"test_year": ty, "seed": s, "col": np.arange(X.shape[1]),
                                     "gain": f.booster.feature_importance("gain", iteration=f.best_iteration)}))
            log(f"  {ty} seed {s}: best {f.best_iteration}, {scoring.score(scoring.gain(lls[-1], n_te)):.5f} "
                f"({time.time() - t0:.0f} s)")
        ll = np.mean(lls, 0)
        # C6: the seed ensemble of the first k seeds, the race softmax of their mean score (the log-space average
        # of the seeds' probabilities, renormalised in each race)
        ens = {f"ll_ens{k}": lgbm.race_ll(np.mean(Fs[:k], 0), won[tei], st_te) for k in range(2, len(seeds) + 1)}
        res.append(pd.DataFrame({"test_year": ty, "race_id": race_id[tei][st_te], "n": n_te, "ll": ll,
                                 "gain": scoring.gain(ll, n_te),
                                 **{f"ll_seed{s}": v for s, v in zip(seeds, lls)}, **ens,
                                 "best_iterations": ",".join(map(str, its))}))
    return pd.concat(res, ignore_index=True), pd.concat(imp, ignore_index=True)



def walk_blocks(X, race_id, date, won, bf, starts, seeds, params=None, log=print):
    """C7: refit by calendar block. Block i tests the races dated starts[i] <= d < starts[i + 1], fitted on every
    race dated before starts[i]. The last start is the end of the scored period (at most 2025-01-01). Per-race
    results with each block's seed ensemble (`ll_ens<k>`) as in `walk`; no importance."""
    starts = pd.to_datetime(list(starts)).to_numpy("datetime64[us]")
    assert (np.diff(starts) > np.timedelta64(0)).all() and starts[-1] <= np.datetime64(f"{guard.PROTECTED_FROM}-01-01")
    year = pd.DatetimeIndex(date).year.to_numpy()
    res = []
    for b0, b1 in zip(starts[:-1], starts[1:]):
        tr, te = date < b0, (date >= b0) & (date < b1)
        guard.refuse(year[tr | te], "rows of a scored block")
        assert tr.any() and te.any(), b0
        tri, tei = np.flatnonzero(tr), np.flatnonzero(te)
        valid = np.isin(race_id[tri], validation_races(race_id[tri]))
        st_te = clogit.starts_of(race_id[tei])
        n_te, _ = clogit.races(st_te, len(tei))
        Xtr, Xte = np.ascontiguousarray(X[tri]), np.ascontiguousarray(X[tei])
        lls, its, Fs = [], [], []
        for s in seeds:
            t0 = time.time()
            f = _fit(Xtr, won[tri], race_id[tri], bf[tri], valid, {**(params or {}), "seed": s})
            F = f.bf_coef * bf[tei].astype(np.float64) + f.booster.predict(Xte, raw_score=True,
                                                                         num_iteration=f.best_iteration)
            lls.append(lgbm.race_ll(F, won[tei], st_te))
            Fs.append(F)
            its.append(f.best_iteration)
            log(f"  {str(b0)[:10]} seed {s}: best {f.best_iteration}, "
                f"{scoring.score(scoring.gain(lls[-1], n_te)):.5f} ({time.time() - t0:.0f} s)")
        ll = np.mean(lls, 0)
        ens = {f"ll_ens{k}": lgbm.race_ll(np.mean(Fs[:k], 0), won[tei], st_te) for k in range(2, len(seeds) + 1)}
        res.append(pd.DataFrame({"block": str(b0)[:10], "test_year": year[tei][st_te], "race_id": race_id[tei][st_te],
                                 "n": n_te, "ll": ll, "gain": scoring.gain(ll, n_te),
                                 **{f"ll_seed{s}": v for s, v in zip(seeds, lls)}, **ens,
                                 "best_iterations": ",".join(map(str, its))}))
    return pd.concat(res, ignore_index=True)


def run_blocks(name, names, freq, first="2020-01-01", end="2025-01-01", seeds=SEEDS, params=None, threads=32,
               log=print):
    """C7: `freq` "QS" (quarterly) or "MS" (monthly) blocks from `first` to `end`, the C3c columns plus the 27
    complex ones; writes RUNS/<name>.parquet and .json."""
    starts = list(pd.date_range(first, end, freq=freq))
    assert str(starts[-1].date()) == end
    keys, cols, X = R.read()
    t0 = time.time()
    m = keys.year.to_numpy() < guard.PROTECTED_FROM
    idx = [int(i) for i in cols.index[cols.name.isin(names)]]
    assert len(idx) == len(set(names)), "unknown column"
    rows_m = np.flatnonzero(m)
    k = keys.iloc[rows_m]
    cn, C = complex_block(k)
    A = np.hstack([np.asarray(X[rows_m][:, idx]), C])
    bf = np.asarray(X[rows_m, int(cols.index[cols.name == "bf"][0])], np.float64)
    log(f"{name}: {A.shape[0]:,} rows x {A.shape[1]} columns, {len(starts) - 1} blocks ({time.time() - t0:.0f} s)")
    res = walk_blocks(A, k.race_id.to_numpy(), k.race_date.to_numpy(), k.won.to_numpy(), bf, starts, seeds,
                      {"num_threads": threads, **(params or {})}, log)
    RUNS.mkdir(parents=True, exist_ok=True)
    res.to_parquet(RUNS / f"{name}.parquet", index=False)
    info = {"name": name, "made_at": datetime.now().isoformat(timespec="seconds"), "freq": freq, "first": first,
            "end": end, "columns": A.shape[1], "seeds": list(seeds),
            "params": {**lgbm.PARAMS, **(params or {}), "num_threads": threads}, "score": scoring.score(res.gain),
            "seconds": round(time.time() - t0)}
    (RUNS / f"{name}.json").write_text(json.dumps(info, indent=1, default=float), encoding="utf-8", newline="")
    return info

def phase_c_fills():
    """The benchmark's E9-E13 all-years fill (a look-ahead), only to compare step 0 with phase C on 2018-2019."""
    d, meta = bv.read_data()
    return {c: float(v["fill"]) for c, v in bv.e_fills(d["X"], meta["columns"], bv.ref_columns()).items()}


def check_validation():
    """The draw equals VarLab's published walk-forward validation races for 2018 and 2019 (same rows, same rule)."""
    from ..bench import varlab_lgbm as vg
    keys, _, _ = R.read()
    out = {}
    for ty in (2018, 2019):
        tr = keys.race_id[(keys.year >= 2017) & (keys.year < ty)].to_numpy()
        out[ty] = bool(np.array_equal(np.sort(validation_races(tr)), np.sort(vg.validation("walkforward", ty))))
    return out


def run(name, names, complex_cols=True, test_years=TEST_YEARS, seeds=SEEDS, params=None, threads=32, fills=None,
        log=print):
    """Fit and score one candidate; writes RUNS/<name>.parquet, <name>_importance.parquet and <name>.json."""
    guard.refuse(test_years, "scoring a test year")
    keys, cols, X = R.read()
    t0 = time.time()
    m = keys.year.to_numpy() < max(test_years) + 1        # rows to the last test year: never a protected one
    guard.refuse(keys.year[m], "rows of a scored run")
    idx = [int(i) for i in cols.index[cols.name.isin(names)]]
    assert len(idx) == len(set(names)), "unknown column"
    rows_m = np.flatnonzero(m)
    A = np.asarray(X[rows_m][:, idx])
    all_names = list(cols.name[idx])
    for c, v in (fills or {}).items():          # phase C comparison only (phase_c_fills)
        assert max(test_years) <= 2019, "the all-years fill is a look-ahead: phase C comparison only"
        j = all_names.index(c)
        A[np.isnan(A[:, j]), j] = v
    if complex_cols:                            # True: all 27; or a list of complex column names (C4)
        cn, C = complex_block(keys.iloc[rows_m])
        if complex_cols is not True:
            assert set(complex_cols) <= set(cn), "unknown complex column"
            j = [cn.index(c) for c in complex_cols]
            cn, C = [cn[i] for i in j], C[:, j]
        A = np.hstack([A, C])
        all_names += cn
    k = keys.iloc[rows_m]
    bf = np.asarray(X[rows_m, int(cols.index[cols.name == "bf"][0])], np.float64)
    log(f"{name}: {A.shape[0]:,} rows x {A.shape[1]} columns ({time.time() - t0:.0f} s)")
    res, imp = walk(A, k.race_id.to_numpy(), k.year.to_numpy(), k.won.to_numpy(), bf, test_years, seeds,
                    {"num_threads": threads, **(params or {})}, log)
    imp["name"] = np.asarray(all_names)[imp.col.to_numpy()]
    RUNS.mkdir(parents=True, exist_ok=True)
    res.to_parquet(RUNS / f"{name}.parquet", index=False)
    imp.to_parquet(RUNS / f"{name}_importance.parquet", index=False)
    info = {"name": name, "made_at": datetime.now().isoformat(timespec="seconds"), "columns": len(all_names),
            "complex": complex_cols, "fills": sorted(fills or {}), "test_years": list(test_years), "seeds": list(seeds),
            "params": {**lgbm.PARAMS, **(params or {}), "num_threads": threads}, "score": scoring.score(res.gain),
            "by_year": res.groupby("test_year").gain.mean().to_dict(), "seconds": round(time.time() - t0)}
    (RUNS / f"{name}.json").write_text(json.dumps(info, indent=1, default=float), encoding="utf-8", newline="")
    return info


def compare(new, base, test_years=None):
    """Paired gain of run `new` over run `base`, pooled over the races of `test_years` (default: all common)."""
    a, b = pd.read_parquet(RUNS / f"{new}.parquet"), pd.read_parquet(RUNS / f"{base}.parquet")
    d = a.merge(b, on=["test_year", "race_id"], suffixes=("_n", "_b"))
    if test_years is not None:
        d = d[d.test_year.isin(test_years)]
    guard.refuse(d.test_year, "comparing runs")
    return scoring.compare(d.gain_n, d.gain_b, d.test_year)
