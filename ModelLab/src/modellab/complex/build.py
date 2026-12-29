"""Phase C: VarLab's complex variables rebuilt in ModelLab (docs/PLAN_PHASE_C.md; root docs/DECISIONS.md 2026-12-26).
The fitting code is copied from VarLab's tools at commit a2e1f56 (place.py, place2.py, stack.py, nn_*.py); this module
is the driver, in place of VarLab's build scripts (tools/place/build.py, years.py, tools/stack2/build.py,
tools/place2/build.py, tools/nn/data.py and features.py), whose steps it follows. Inputs: VarLab store 0.9 through
the input layer only (feat.*, canon.event, meas.feat). The field is the runners who took part.

    python -m modellab.complex.build prepare   keys, PLW's inputs, distance bands, REC's lags, market columns
    python -m modellab.complex.build plw       the win logit on 2015-2016 -> PLW for every year (as VarLab)
    python -m modellab.complex.build segrec    SEG and REC, 2015-2019
    python -m modellab.complex.build place2    place2 (H0-H3) and its direct checks, 2015-2019
    python -m modellab.complex.build nndata    the network's arrays, 2015-2019
    python -m modellab.complex.build nndata_all  the same, 2015-2026, in nn/data_all (P2: folds 2020 on)
    python -m modellab.complex.build lags_late segrec_all   P2: REC's lags for 2020 on; SEG and REC for every year
    (python -m modellab.complex.nn_train --seed 0 / --seed 1: the network, folds 2017-2019)
    python -m modellab.complex.build nnfeat    NNH: the 20 head features, the two seeds averaged, 2017-2019
    python -m modellab.complex.build load      outputs/complex.duckdb

Years as VarLab: PLW for every year (one fit on 2015-2016, tools/place/build.py), SEG / REC / place2 for 2015-2019
(tools/place/years.py keys), NNH for 2017-2019 (walk-forward folds).
"""
import json
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..config import OUTPUTS
from ..inputs import open_stores
from . import nn_data as DA, place as PL, place2 as P2, stack as S2

OUT = OUTPUTS / "complex"
WORK = OUT / "work"
NND = OUT / "nn"
DB = OUTPUTS / "complex.duckdb"
VARLAB_COMMIT = "a2e1f56"
NF = 999.0
MARKET_TABLES = ("vsm", "mkt_m060")          # from Betfair: no prices before 2017, and the models are form only
MIN_COVER = 0.5                              # an input must be set for half the 2015-2016 runs
NN_SEEDS = (0, 1)
HEADS = ["win", "top_half", "bot2", "lead"]
TOOK = "('ran', 'dnf', 'disqualified')"

KEYS = f"""
SELECT race_id, runner_id, year(race_date) AS year,
       CASE WHEN entry_status = 'ran' AND finish_pos IS NOT NULL THEN finish_pos::DOUBLE ELSE {NF} END AS key,
       entry_status IN {TOOK} AS took,
       entry_status IN {TOOK} AND race_status = 'resulted'
         AND count(*) FILTER (WHERE entry_status IN {TOOK}) OVER w >= 2
         AND count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) OVER w >= 1 AS fit
FROM {{event}} WHERE race_kind = 'race'
WINDOW w AS (PARTITION BY race_id)
ORDER BY race_id, runner_id"""


def _log(s):
    print(f"{datetime.now():%H:%M:%S} {s}", flush=True)


def _np(v, dtype=np.float64):
    return np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, dtype)


def _save_json(path, obj):
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8", newline="")


def keys():
    return dict(np.load(WORK / "keys.npz"))


def inputs():
    """PLW's candidate inputs: VarLab's benchmark step-6 columns (BF + CORE + CMT + E9-E13, the set VarLab's PLW was
    fitted on) less the Betfair start and the market tables, in the reference order."""
    from ..bench import varlab as bv
    c = bv.ref_columns()
    return [n for n in c[c.step == 6].sort_values("order").column if n != bv.BF]


# ---------------------------------------------------------------- prepare (opens the store)

def prepare():
    WORK.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        con, T = inp.con, lambda n: inp.table("varlab", n)
        prov = inp.provenance()["varlab"]
        cat = dict(con.execute(f"SELECT name, tbl FROM {T('feat.catalog')}").fetchall())
        names = inputs()
        missing = [n for n in names if n not in cat]
        assert not missing, missing[:10]
        cols = [(n, cat[n]) for n in names if cat[n] not in MARKET_TABLES]
        k = con.execute(KEYS.format(event=T("canon.event"))).fetchnumpy()
        n = len(k["race_id"])
        K = {"race": np.asarray(k["race_id"], np.int64), "runner": np.asarray(k["runner_id"], np.int64),
             "year": np.asarray(k["year"], np.int64), "key": _np(k["key"]), "took": np.asarray(k["took"], bool),
             "fit": np.asarray(k["fit"], bool)}
        assert (np.diff(K["race"]) >= 0).all()
        _log(f"keys: {n:,} race entries ({time.time() - t0:.0f} s)")
        con.register("keys_df", pd.DataFrame({"i": np.arange(n), "race_id": K["race"], "runner_id": K["runner"]}))
        con.execute("CREATE OR REPLACE TEMP TABLE k AS SELECT * FROM keys_df")
        X = np.lib.format.open_memmap(WORK / "X.npy", "w+", np.float32, (n, len(cols)))
        by = {}
        for j, (nm, t) in enumerate(cols):
            by.setdefault(t, []).append((j, nm))
        for t, items in by.items():
            d = con.execute(f"SELECT {', '.join(f'f.{nm}' for _, nm in items)} FROM k LEFT JOIN {T('feat.' + t)} f "
                            f"ON f.source = 'dblab_gbgb' AND f.race_id = k.race_id AND f.runner_id = k.runner_id "
                            f"ORDER BY k.i").fetchnumpy()
            for j, nm in items:
                X[:, j] = _np(d[nm], np.float32)
        X.flush()
        _log(f"X {X.shape} from {len(by)} tables ({time.time() - t0:.0f} s)")
        band = con.execute(f"SELECT race_id, any_value(dist_band) AS b FROM {T('meas.feat')} WHERE race_kind = 'race' "
                           "GROUP BY 1").df()
        K["band"] = pd.DataFrame({"race_id": K["race"]}).merge(band, on="race_id", how="left")["b"].fillna(
            "standard").to_numpy().astype(str)
        y5 = np.flatnonzero((K["year"] >= 2015) & (K["year"] <= 2019))
        A, lcols = S2.lags(con, K["race"][y5], K["runner"][y5], T("canon.event"), T("meas.feat"))
        np.save(WORK / "lags.npy", A)
        _log(f"REC lags {A.shape} ({time.time() - t0:.0f} s)")
        mk = pd.DataFrame({"race_id": K["race"][y5], "runner_id": K["runner"][y5]}).merge(con.execute(
            f"SELECT race_id, runner_id, mkt__p_mid, mkt__exa_p_top2 FROM {T('feat.mkt_m060')}").df(),
            on=["race_id", "runner_id"], how="left")
        np.savez(WORK / "market.npz", p_mid=mk["mkt__p_mid"].to_numpy(np.float64),
                 exa_p_top2=mk["mkt__exa_p_top2"].to_numpy(np.float64))
    np.savez(WORK / "keys.npz", **K)
    _save_json(WORK / "prepare.json", {"made_at": datetime.now().isoformat(timespec="seconds"), "rows": n,
                                       "cols": [c for c, _ in cols], "tables": {c: t for c, t in cols},
                                       "lag_cols": lcols, "years_2015_2019_rows": int(len(y5)),
                                       "provenance": prov, "varlab_commit": VARLAB_COMMIT,
                                       "seconds": round(time.time() - t0)})
    _log(f"prepare done ({time.time() - t0:.0f} s)")


def _y5(K):
    return np.flatnonzero((K["year"] >= 2015) & (K["year"] <= 2019))


# ---------------------------------------------------------------- PLW

def plw():
    """tools/place/build.py fit, the win logit only: 2015-2016 fit rows, inputs set for at least half of them,
    standardised with their moments (NaN -> 0, clipped at 8 s.d.), ridge 1, L-BFGS; then every race entry of every
    year. Direct check: log P(winner) per race 2017-2019 (resulted races, 2015-2019 keys as tools/stack2)."""
    t0 = time.time()
    K = keys()
    meta = json.loads((WORK / "prepare.json").read_text())
    cols = meta["cols"]
    X = np.load(WORK / "X.npy", mmap_mode="r")
    fitm = K["fit"] & np.isin(K["year"], (2015, 2016))
    Xf = np.asarray(X[fitm])
    cover = np.isfinite(Xf).mean(0)
    keep = cover >= MIN_COVER
    dropped = [c for c, kp in zip(cols, keep) if not kp]
    _log(f"dropped for cover < {MIN_COVER}: {dropped}")
    Xf = Xf[:, keep]
    race = K["race"][fitm]
    _log(f"fit panel {Xf.shape[0]:,} runs x {Xf.shape[1]} inputs, {len(np.unique(race)):,} races")
    raw_mu, raw_sd = np.nanmean(Xf, 0), np.nanstd(Xf, 0)
    raw_sd = np.where(raw_sd > 0, raw_sd, 1.0)
    std = S2.standardiser(raw_mu, raw_sd)
    Z = std(Xf.astype(np.float64))
    yw, _, _ = PL.shares(race, K["key"][fitm])
    b, info = PL.fit(Z, yw, race, 1, maxiter=S2.MAXITER, log=_log)
    del Xf, Z
    kix = np.flatnonzero(keep)
    eta = np.empty(len(K["race"]))
    for lo in range(0, len(eta), 500_000):
        eta[lo:lo + 500_000] = std(np.asarray(X[lo:lo + 500_000][:, kix], np.float64)) @ b
    p = PL.predict(eta, K["race"], 1)
    used = [c for c, kp in zip(cols, keep) if kp]
    np.savez(WORK / "plw.npz", eta=eta, p=p, b=b, raw_mu=raw_mu, raw_sd=raw_sd, keep=keep, cols=np.array(used))
    y5 = _y5(K)
    ev = y5[K["fit"][y5] & (K["year"][y5] >= 2017)]
    ye, _, _ = PL.shares(K["race"][ev], K["key"][ev])
    direct = S2.race_ll(eta[ev], ye, K["race"][ev])
    _log(f"PLW direct 2017-2019 mean log P(winner) per race {direct:.5f} (VarLab -1.6501)")
    _save_json(OUT / "plw.json", {"inputs": used, "dropped": dropped, "fit": info, "direct_2017_2019": direct,
                                  "rows": int(len(eta)), "seconds": round(time.time() - t0)})


def _plw_std():
    z = np.load(WORK / "plw.npz")
    return z, S2.standardiser(z["raw_mu"], np.where(z["raw_sd"] > 0, z["raw_sd"], 1.0)), np.flatnonzero(z["keep"])


# ---------------------------------------------------------------- SEG, REC

def segrec():
    """tools/stack2/build.py, SEG and REC (PLX not built), on the 2015-2019 race entries."""
    t0 = time.time()
    K = keys()
    y5 = _y5(K)
    z, std, kix = _plw_std()
    cols = [str(c) for c in z["cols"]]
    X = np.asarray(np.load(WORK / "X.npy", mmap_mode="r")[y5][:, kix])
    race, year, key, fit = K["race"][y5], K["year"][y5], K["key"][y5], K["fit"][y5]
    fitm = fit & (year <= 2016)
    w = z["eta"][y5]
    mu9 = np.asarray(X[:, cols.index("bys__mu")], np.float64)
    res = {}
    seg_eta, res["seg"] = S2.seg_index(X, std, race, year, key, K["band"][y5], mu9, w, fitm, (2015,), (2016,), _log)
    A = np.load(WORK / "lags.npy")
    rec, b_rec, info = S2.rec_index(A, race, key, fitm)
    lcols = json.loads((WORK / "prepare.json").read_text())["lag_cols"]
    res["rec"] = {**info, "coef": dict(zip(lcols, np.round(b_rec, 4).tolist()))}
    ev = fit & (year >= 2017)
    ye, _, _ = PL.shares(race[ev], key[ev])
    res["direct"] = {n: S2.race_ll(np.asarray(e)[ev], ye, race[ev]) for n, e in
                     (("plw", w), ("seg", seg_eta), ("rec", rec), ("plw+rec_half", w + 0.5 * rec))}
    _log("direct 2017-2019, mean log P(winner) per race: " + ", ".join(f"{k} {v:.5f}" for k, v in res["direct"].items())
         + " (VarLab: plw -1.6501, seg -1.6464)")
    np.savez(WORK / "segrec.npz", seg_eta=seg_eta, seg_p=PL.predict(seg_eta, race, 1), seg_dev=seg_eta - w,
             rec_eta=rec, rec_p=PL.predict(rec, race, 1))
    res["seconds"] = round(time.time() - t0)
    _save_json(OUT / "segrec.json", res)


# ---------------------------------------------------------------- place2

def _paired(a, b):
    d = np.asarray(a) - np.asarray(b)
    se = d.std(ddof=1) / np.sqrt(len(d))
    return {"gain": float(d.mean()), "lo": float(d.mean() - 1.96 * se), "hi": float(d.mean() + 1.96 * se)}


def place2():
    """tools/place2/build.py: stage 2 of Plackett-Luce, H0-H3 fitted on 2015-2016, features 2015-2019."""
    t0 = time.time()
    K = keys()
    y5 = _y5(K)
    z, std, kix = _plw_std()
    Xm = np.load(WORK / "X.npy", mmap_mode="r")
    race, year, key, took, fit = (K[c][y5] for c in ("race", "year", "key", "took", "fit"))
    w = z["eta"][y5]
    ok, field, y2 = P2.stage2_rows(race, key, took, fit)
    F = field & (year <= 2016)
    assert (year[F] <= 2016).all() and (year[F] >= 2015).all()
    res = {"fit_races": int(len(np.unique(race[F]))), "fit_rows": int(F.sum())}
    _log(f"stage 2: {res['fit_races']:,} fit races 2015-2016, {F.sum():,} rows")
    lam = float(S2.fit_offset(w[F][:, None], np.zeros(F.sum()), y2[F], race[F], 0.0)[0])
    Z = std(np.asarray(Xm[y5[F]][:, kix], np.float64))
    rF, yF, oF = race[F], y2[F], lam * w[F]
    a15, a16 = year[F] == 2015, year[F] == 2016
    sc = {}
    for rg in P2_RIDGES:
        bb = S2.fit_offset(Z[a15], oF[a15], yF[a15], rF[a15], rg)
        sc[rg] = float((P2.ll_per_race(oF[a16] + Z[a16] @ bb, yF[a16], rF[a16]) -
                        P2.ll_per_race(oF[a16], yF[a16], rF[a16])).mean())
    rg = max(sc, key=sc.get)
    b2 = S2.fit_offset(Z, oF, yF, rF, rg)
    b3, info3 = PL.fit(Z, yF, rF, 1, maxiter=S2.MAXITER, log=_log)
    del Z
    res.update({"lambda": lam, "ridge": rg, "gain_2016_by_ridge": {str(k): v for k, v in sc.items()}, "h3": info3})
    _log(f"lambda {lam:.4f}; offset ridge {rg} (2016 gain {sc[rg]:+.5f}); H3 {info3['iterations']} iterations")
    e_off, e_free = np.empty(len(race)), np.empty(len(race))
    for lo in range(0, len(race), 200_000):
        Zc = std(np.asarray(Xm[y5[lo:lo + 200_000]][:, kix], np.float64))
        e_off[lo:lo + 200_000] = lam * w[lo:lo + 200_000] + Zc @ b2
        e_free[lo:lo + 200_000] = Zc @ b3
    p1 = PL.predict(w, race, 1)
    p2 = P2.p_second(p1, e_off, race)
    f = {"s2__eta_off": e_off, "s2__dev": e_off - lam * w, "s2__eta_free": e_free, "s2__p_second": p2,
         "s2__p_top2": p1 + p2}

    # ---- direct check 2017-2019
    E = field & (year >= 2017)
    rE, yE = race[E], y2[E]
    L = {"H0 Harville": P2.ll_per_race(w[E], yE, rE), "H1 temperature": P2.ll_per_race(lam * w[E], yE, rE),
         "H2 offset": P2.ll_per_race(f["s2__eta_off"][E], yE, rE),
         "H3 free": P2.ll_per_race(f["s2__eta_free"][E], yE, rE)}
    W = ok & took & (year >= 2017)
    l1 = P2.ll_per_race(w[W], (key[W] == 1).astype(float), race[W])
    assert len(l1) == len(L["H0 Harville"])
    d = {"races": int(len(l1)), "ll2": {k: float(v.mean()) for k, v in L.items()}, "ll_win": float(l1.mean()),
         "gains": {k: _paired(v, L["H0 Harville"]) for k, v in L.items() if k != "H0 Harville"}}
    d["gains"]["H2 offset vs H1"] = _paired(L["H2 offset"], L["H1 temperature"])
    d["gains"]["H3 free vs H2"] = _paired(L["H3 free"], L["H2 offset"])
    d["pair"] = {k: float((l1 + v).mean()) for k, v in L.items()}
    _log(f"direct 2017-2019, {len(l1):,} races; log P(2nd | winner): " + ", ".join(
        f"{k} {v:.5f}" for k, v in d["ll2"].items()))
    for k, v in d["gains"].items():
        _log(f"  {k:22s} {v['gain']:+.5f} ({v['lo']:+.5f} to {v['hi']:+.5f})")
    p2h0 = P2.p_second(p1, w, race)
    bands = pd.cut(p1[W], [0, 0.1, 0.2, 0.3, 0.4, 0.5, 1.0])
    cal = pd.DataFrame({"band": bands, "obs": (key[W] == 2).astype(float), "h0": p2h0[W],
                        "h2": f["s2__p_second"][W]}).groupby("band", observed=True).agg(
        n=("obs", "size"), obs=("obs", "mean"), h0=("h0", "mean"), h2=("h2", "mean"))
    d["calibration"] = [[str(i), int(r.n), float(r.obs), float(r.h0), float(r.h2)] for i, r in cal.iterrows()]
    # ---- market reference: Betfair m060 mid as Harville strengths; fitted on 2017, scored on 2018-2019
    mk = np.load(WORK / "market.npz")
    pm, pex = mk["p_mid"], mk["exa_p_top2"]
    priced = pd.Series(np.where(field, np.isfinite(pm) & (pm > 0), True)).groupby(race).transform("all").to_numpy()
    lp = np.log(np.where(np.isfinite(pm) & (pm > 0), pm, 1.0))
    M17, M = field & priced & (year == 2017), field & priced & (year >= 2018)
    lm = float(S2.fit_offset(lp[M17][:, None], np.zeros(M17.sum()), y2[M17], race[M17], 0.0)[0])
    bd = S2.fit_offset(np.column_stack([lp[M17], f["s2__dev"][M17]]), np.zeros(M17.sum()), y2[M17], race[M17], 0.0)
    rM, yM = race[M], y2[M]
    LM = {"market Harville": P2.ll_per_race(lp[M], yM, rM), "market temperature": P2.ll_per_race(lm * lp[M], yM, rM),
          "market temperature + H2 dev": P2.ll_per_race(bd[0] * lp[M] + bd[1] * f["s2__dev"][M], yM, rM),
          "H2 offset (no market)": P2.ll_per_race(f["s2__eta_off"][M], yM, rM)}
    d["market"] = {"races": int(len(LM["market Harville"])), "lambda_m": lm, "dev_fit": bd.tolist(),
                   "ll2": {k: float(v.mean()) for k, v in LM.items()},
                   "gains": {"temperature vs Harville": _paired(LM["market temperature"], LM["market Harville"]),
                             "+ H2 dev vs temperature": _paired(LM["market temperature + H2 dev"],
                                                                LM["market temperature"])}}
    _log(f"market 2018-2019, {d['market']['races']:,} priced races; lambda_m {lm:.4f}, dev weight {bd[1]:+.4f}")
    T2 = W & np.isfinite(pex) & (pex > 0) & (pex < 1)
    yt = (key[T2] <= 2).astype(float)
    bern = lambda p: float(np.mean(yt * np.log(np.clip(p, 1e-9, 1)) + (1 - yt) * np.log(np.clip(1 - p, 1e-9, 1))))  # noqa: E731
    d["top2_bernoulli"] = {"rows": int(T2.sum()), "H0": bern(p1[T2] + p2h0[T2]), "H2": bern(f["s2__p_top2"][T2]),
                           "exacta market": bern(pex[T2])}
    res["direct"] = d
    np.savez(WORK / "place2.npz", **f)
    np.savez(OUT / "place2_coef.npz", lam=lam, b2=b2, b3=b3)
    res["seconds"] = round(time.time() - t0)
    _save_json(OUT / "place2.json", res)


P2_RIDGES = (0.01, 0.03, 0.1, 0.3, 1.0, 3.0)


# ---------------------------------------------------------------- the network

def nndata(folder="data", last=2019):
    """tools/nn/data.py with the GRU arrays: every race entry 2015-`last` (opens the store). Every array of a row
    depends on earlier days only, so the rows of 2015-2019 are the same whatever `last` is."""
    d = NND / folder
    d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open_stores("varlab") as inp:
        T, A, V, E, Y, G = DA.build(inp.con, inp.table("varlab", "canon.event"), inp.table("varlab", "meas.feat"),
                                    where=f"year(race_date) BETWEEN 2015 AND {int(last)}", log=_log, gru=True)
        prov = inp.provenance()["varlab"]
    T.to_parquet(d / "targets.parquet", index=False)
    for n, a in (("lags", A), ("lag_venue", V), ("emas", E), ("outcomes", Y), ("glags", G)):
        np.save(d / f"{n}.npy", a)
    n = G[:, :, DA.GRUF.index("present")].sum(1)
    info = {"made_at": datetime.now().isoformat(timespec="seconds"), "targets": len(T),
            "missing_share_emas": float(np.isnan(E).mean()),
            "outcome_cover": {h: float(np.isfinite(Y[:, j]).mean()) for j, h in enumerate(("win", "top_half", "bot2",
                                                                                          "lead"))},
            "glags_runs_median": float(np.median(n)), "glags_full": float((n == DA.LONGL).mean()),
            "provenance": prov, "seconds": round(time.time() - t0)}
    _save_json(d / "data.json", info)
    _log(f"nn data: {info}")


def _within(x, race):
    """z-score within the race, rank (1 = highest, average for ties) and gap to the race's maximum."""
    s = pd.Series(x).groupby(np.asarray(race))
    mu, sd = s.transform("mean").to_numpy(), s.transform(lambda v: v.std(ddof=0)).to_numpy()
    z = np.where(sd > 0, (x - mu) / np.where(sd > 0, sd, 1), 0.0)
    rank = s.rank(ascending=False, method="average").to_numpy()
    gap = x - s.transform("max").to_numpy()
    return z, rank, gap


def nn_folds(seeds=NN_SEEDS):
    """The network's folds with an npz for every seed."""
    return [fy for fy in range(2017, 2027) if all((NND / f"fold_{fy}_seed{q}_nodog_gru.npz").exists() for q in seeds)]


def nnfeat(seeds=NN_SEEDS, folds=None):
    """tools/nn/features.py --avg-seeds 0 1 (the heads only, NNH): per head the probability averaged over the seeds,
    its log, z-score within the race, rank and gap to the race's top dog; then the direct check (log P(winner) per
    race of NN, PLW, E9 and, to 2019, Betfair m060, on races where all are set). Folds 2017-2019 index nn/data;
    later folds carry their race and runner ids (P2). The direct check never covers a protected year (2025 on)."""
    folds = nn_folds(seeds) if folds is None else list(folds)
    T = pd.read_parquet(NND / "data" / "targets.parquet")
    parts = []
    for fy in folds:
        zs = [np.load(NND / f"fold_{fy}_seed{q}_nodog_gru.npz") for q in seeds]
        if "race_id" in zs[0].files:
            race, runner = zs[0]["race_id"], zs[0]["runner_id"]
            assert all((z["race_id"] == race).all() and (z["runner_id"] == runner).all() for z in zs)
        else:
            rows = zs[0]["rows"]
            assert all((z["rows"] == rows).all() for z in zs)
            assert (T["year"].to_numpy()[rows] == fy).all()
            race, runner = T["race_id"].to_numpy()[rows], T["runner_id"].to_numpy()[rows]
        probs = np.mean([z["probs"] for z in zs], 0)
        f = {}
        for j, h in enumerate(HEADS):
            p = probs[:, j].astype(np.float64)
            z, rank, gap = _within(p, race)
            f.update({f"nn__{h}_p": p, f"nn__{h}_logp": np.log(np.clip(p, 1e-6, 1)), f"nn__{h}_z": z,
                      f"nn__{h}_rank": rank, f"nn__{h}_gap": gap})
        parts.append(pd.DataFrame({"race_id": race, "runner_id": runner, "year": fy, **f}))
    out = pd.concat(parts, ignore_index=True).sort_values(["race_id", "runner_id"], ignore_index=True)
    assert not out.duplicated(["race_id", "runner_id"]).any()
    out.to_parquet(OUT / "nnh.parquet", index=False)
    # direct check, never on a protected year
    K = keys()
    z = np.load(WORK / "plw.npz")
    X = np.load(WORK / "X.npy", mmap_mode="r")
    cols = json.loads((WORK / "prepare.json").read_text())["cols"]
    y5 = _y5(K)
    mk = np.load(WORK / "market.npz")
    ref = pd.DataFrame({"race_id": K["race"], "runner_id": K["runner"], "plc__win_p": z["p"],
                        "bys__p_win": np.asarray(X[:, cols.index("bys__p_win")], np.float64)})
    ref["mkt__p_mid"] = np.nan
    ref.loc[y5, "mkt__p_mid"] = mk["p_mid"]
    dirs = [NND / "data"] + ([NND / "data_all"] if (NND / "data_all").exists() else [])
    y = pd.concat([pd.read_parquet(d / "targets.parquet", columns=["race_id", "runner_id", "year"]).assign(
        y=np.load(d / "outcomes.npy", mmap_mode="r")[:, 0]) for d in dirs]).drop_duplicates(["race_id", "runner_id"])
    y = y[y["year"] < PROTECTED_FROM].drop(columns="year")
    d = out[out["year"] < PROTECTED_FROM].merge(y, on=["race_id", "runner_id"]).merge(
        ref, on=["race_id", "runner_id"], how="left")
    took = d["y"].notna()
    res = {"seeds": list(seeds), "folds": folds}

    def ll(q, c):
        p = q[c] / q.groupby("race_id")[c].transform("sum")          # renormalised over those who took part
        return float((q["y"] * np.log(p.clip(1e-9))).groupby(q["race_id"]).sum().mean())

    def complete(q, srcs):
        g = q.groupby("race_id")
        okr = g.apply(lambda r: bool(r["y"].sum() > 0 and all(r[c].notna().all() and (r[c] > 0).all()
                                                              for c in srcs.values())), include_groups=False)
        return q[q["race_id"].isin(okr[okr].index)]
    early = {"NN": "nn__win_p", "PLW": "plc__win_p", "E9": "bys__p_win", "Betfair m060": "mkt__p_mid"}
    late = {k: v for k, v in early.items() if k != "Betfair m060"}      # market.npz covers 2015-2019 only
    dd = complete(d[took & (d["year"] <= 2019)], early)
    res["races"] = int(dd["race_id"].nunique())
    for n, c in early.items():
        res[n] = ll(dd, c)
    res["by_year"] = {int(yr): {n: ll(q, c) for n, c in early.items()} for yr, q in dd.groupby("year")}
    dl = d[took & (d["year"] >= 2020)]
    if len(dl):
        dl = complete(dl, late)
        res["by_year"].update({int(yr): {n: ll(q, c) for n, c in late.items()} for yr, q in dl.groupby("year")})
    tr = {}
    for q in seeds:
        p = NND / f"train_seed{q}.json"
        if p.exists():
            tr[q] = {k: {"best_val_win_ll": v["best_val_win_ll"], "epochs": len(v["curve"]), "seconds": v["seconds"]}
                     for k, v in json.loads(p.read_text()).items()}
    res["training"] = tr
    _save_json(OUT / "nnh.json", res)
    _log(f"NNH {len(out):,} rows, folds {folds}; direct 2017-2019, {res['races']:,} races: "
         + ", ".join(f"{n} {res[n]:.5f}" for n in early))
    for yr, v in res["by_year"].items():
        _log(f"  {yr}: " + ", ".join(f"{n} {x:.5f}" for n, x in v.items()))


# ---------------------------------------------------------------- P2: SEG and REC for every year from 2015

PROTECTED_FROM = 2025        # P2 (docs/PLAN_FINAL_MODEL.md section 2): 2025-2026 never scored


def _y15(K):
    return np.flatnonzero(K["year"] >= 2015)


def lags_late():
    """REC's lags for the race entries of 2020 on (opens the store). 2015-2019 keep phase C's lags, so that the
    2015-2016 fits and the 2015-2019 values stay exactly as phase C made them."""
    t0 = time.time()
    K = keys()
    late = np.flatnonzero(K["year"] >= 2020)
    with open_stores("varlab") as inp:
        prov = inp.provenance()["varlab"]
        assert str(prov["store_version"]) == str(json.loads((WORK / "prepare.json").read_text())["provenance"]
                                                  ["store_version"]), "another store version than prepare's"
        A, lcols = S2.lags(inp.con, K["race"][late], K["runner"][late], inp.table("varlab", "canon.event"),
                           inp.table("varlab", "meas.feat"))
    assert lcols == json.loads((WORK / "prepare.json").read_text())["lag_cols"]
    np.save(WORK / "lags_2020.npy", A)
    _log(f"REC lags 2020 on {A.shape} ({time.time() - t0:.0f} s)")


def segrec_all():
    """SEG and REC on every race entry from 2015: the same 2015-2016 fits as `segrec`, applied to every year. Checks
    that 2015-2019 equal phase C's values; the direct check covers 2017-2024 only."""
    t0 = time.time()
    K = keys()
    y15, y5 = _y15(K), _y5(K)
    z, std, kix = _plw_std()
    cols = [str(c) for c in z["cols"]]
    X = np.asarray(np.load(WORK / "X.npy", mmap_mode="r")[y15][:, kix])
    race, year, key, fit = K["race"][y15], K["year"][y15], K["key"][y15], K["fit"][y15]
    fitm = fit & (year <= 2016)
    w = z["eta"][y15]
    mu9 = np.asarray(X[:, cols.index("bys__mu")], np.float64)
    res = {}
    seg_eta, res["seg"] = S2.seg_index(X, std, race, year, key, K["band"][y15], mu9, w, fitm, (2015,), (2016,), _log)
    A = np.empty((len(y15), 100))
    pos = np.searchsorted(y15, y5)
    A[pos] = np.load(WORK / "lags.npy")
    late = np.flatnonzero(year >= 2020)
    A[late] = np.load(WORK / "lags_2020.npy")
    assert np.array_equal(np.sort(np.concatenate([pos, late])), np.arange(len(y15)))
    rec, b_rec, info = S2.rec_index(A, race, key, fitm)
    res["rec"] = info
    old = np.load(WORK / "segrec.npz")
    res["same_as_phase_c_2015_2019"] = {
        "seg_eta": float(np.abs(seg_eta[pos] - old["seg_eta"]).max()), "rec_eta": float(np.abs(rec[pos] - old["rec_eta"]).max())}
    _log(f"2015-2019 against phase C, largest difference: {res['same_as_phase_c_2015_2019']}")
    assert max(res["same_as_phase_c_2015_2019"].values()) < 1e-9, "SEG / REC 2015-2019 moved"
    ev = fit & (year >= 2017) & (year < PROTECTED_FROM)
    ye, _, _ = PL.shares(race[ev], key[ev])
    res["direct_2017_2024"] = {n: S2.race_ll(np.asarray(e)[ev], ye, race[ev]) for n, e in
                               (("plw", w), ("seg", seg_eta), ("rec", rec))}
    _log("direct 2017-2024, mean log P(winner) per race: " + ", ".join(
        f"{k} {v:.5f}" for k, v in res["direct_2017_2024"].items()))
    np.savez(WORK / "segrec_all.npz", rows=y15, seg_eta=seg_eta, seg_p=PL.predict(seg_eta, race, 1),
             seg_dev=seg_eta - w, rec_eta=rec, rec_p=PL.predict(rec, race, 1))
    res["seconds"] = round(time.time() - t0)
    _save_json(OUT / "segrec_all.json", res)


# ---------------------------------------------------------------- load

def load():
    import duckdb
    K = keys()
    y5 = _y5(K)
    z = np.load(WORK / "plw.npz")
    sr, p2 = np.load(WORK / "segrec.npz"), np.load(WORK / "place2.npz")
    plw_df = pd.DataFrame({"race_id": K["race"], "runner_id": K["runner"], "year": K["year"],
                           "plc__win_eta": z["eta"].astype(np.float32), "plc__win_p": z["p"].astype(np.float32)})
    if (WORK / "segrec_all.npz").exists():          # P2: every year from 2015 (2015-2019 checked equal to phase C)
        sr = np.load(WORK / "segrec_all.npz")
        ys = sr["rows"]
    else:
        ys = y5
    s2_df = pd.DataFrame({"race_id": K["race"][ys], "runner_id": K["runner"][ys], "year": K["year"][ys],
                          **{f"{a}__{b}": sr[f"{a}_{b}"].astype(np.float32) for a, b in
                             (("seg", "eta"), ("seg", "p"), ("seg", "dev"), ("rec", "eta"), ("rec", "p"))}})
    pl2_df = pd.DataFrame({"race_id": K["race"][y5], "runner_id": K["runner"][y5], "year": K["year"][y5],
                           **{c: p2[c].astype(np.float32) for c in p2.files}})
    nn_df = pd.read_parquet(OUT / "nnh.parquet")
    nn_df = nn_df.astype({c: np.float32 for c in nn_df.columns if c.startswith("nn__")})
    prep = json.loads((WORK / "prepare.json").read_text())
    meta = pd.DataFrame([{"built_at": datetime.now().isoformat(timespec="seconds"),
                          "varlab_store_version": prep["provenance"]["store_version"],
                          "varlab_built_at": prep["provenance"]["built_at"],
                          "varlab_dblab_builds": str(prep["provenance"]["dblab_builds"]),
                          "varlab_code_commit": VARLAB_COMMIT, "field": "runners that took part",
                          "fit_window": "2015-2016 (PLW, SEG, REC, place2); NNH walk-forward by year",
                          "nn_seeds": ",".join(map(str, NN_SEEDS)),
                          "years": "plw: every year; seg_rec, place2: 2015-2019; nnh: 2017-2019"}])
    if DB.exists():
        DB.unlink()
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA complex")
    for name, df in (("plw", plw_df), ("seg_rec", s2_df), ("place2", pl2_df), ("nnh", nn_df), ("meta", meta)):
        con.register("df", df)
        con.execute(f"CREATE TABLE complex.complex.{name} AS SELECT * FROM df")
        con.unregister("df")
        _log(f"complex.{name}: {len(df):,} rows")
    con.close()


STEPS = {"prepare": prepare, "plw": plw, "segrec": segrec, "place2": place2, "nndata": nndata,
         "lags_late": lags_late, "segrec_all": segrec_all,
         "nndata_all": lambda: nndata("data_all", 2026), "nnfeat": nnfeat,
         "load": load}

if __name__ == "__main__":
    for s in sys.argv[1:]:
        _log(f"== {s}")
        STEPS[s]()
