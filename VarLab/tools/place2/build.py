"""Builds the E17b prototype exact second place (tools/place2). Stage 2 of Plackett-Luce: who finishes 2nd given the
winner, over the runners who took part less the winner (resulted races, one winner, one 2nd, 3+ runners).
Models, all fitted on 2015-2016 (rows asserted), the inputs PLW's 374 (tools/place/years X.npy, coef.npz):
  H0  Harville: PLW's win index (plc__win_eta), no fit
  H1  temperature: lambda x PLW
  H2  offset: lambda x PLW + a ridge-shrunk deviation on the 374 inputs (ridge chosen on 2015 -> 2016)
  H3  free: its own conditional logit on the 374 inputs (ridge 1, as PLW)
Features per declared race entry 2015-2019 (cmp.place2, s2__): eta_off (H2), dev (H2 less lambda x PLW: the
"placer" signal), eta_free (H3), p_second (P(2nd) over the declared field: P1 from PLW, stage 2 from H2), p_top2.
Direct check on 2017-2019: log P(2nd | winner) per race, the pair (1st and 2nd in order), calibration by win band, and
the market (Betfair m060 mid as Harville strengths; lambda and the dev weight fitted on 2017, scored on 2018-2019).
Writes outputs/reports/place2/{place2.parquet, place2.json}, cmp.place2 and scores/E.npy for compare.py.
  python tools/place2/build.py"""
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import place2 as P2  # noqa: E402


def _mod(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


PB = _mod("place_build", ROOT / "tools" / "place" / "build.py")
PL = _mod("place_place", ROOT / "tools" / "place" / "place.py")
S2 = _mod("stack2_build", ROOT / "tools" / "stack2" / "build.py")
DB = ROOT / "outputs" / "varlab.duckdb"
PLACE = ROOT / "outputs" / "reports" / "place"
OUTD = ROOT / "outputs" / "reports" / "place2"
RIDGES = (0.01, 0.03, 0.1, 0.3, 1.0, 3.0)
FEATS = ["s2__eta_off", "s2__dev", "s2__eta_free", "s2__p_second", "s2__p_top2"]


def paired(a, b):
    d = np.asarray(a) - np.asarray(b)
    se = d.std(ddof=1) / np.sqrt(len(d))
    return {"gain": float(d.mean()), "lo": float(d.mean() - 1.96 * se), "hi": float(d.mean() + 1.96 * se)}


def features(K, X, std, w, lam, b2, b3, chunk=200_000):
    race = K["race"]
    e_off, e_free = np.empty(len(race)), np.empty(len(race))
    for lo in range(0, len(race), chunk):
        Z = std(np.asarray(X[lo:lo + chunk], np.float64))
        e_off[lo:lo + chunk] = lam * w[lo:lo + chunk] + Z @ b2
        e_free[lo:lo + chunk] = Z @ b3
    p1 = PL.predict(w, race, 1)
    p2 = P2.p_second(p1, e_off, race)
    return {"s2__eta_off": e_off, "s2__dev": e_off - lam * w, "s2__eta_free": e_free, "s2__p_second": p2,
            "s2__p_top2": p1 + p2}, p1


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "scores").mkdir(exist_ok=True)
    t0 = time.time()
    con = duckdb.connect(str(DB), read_only=True)
    K = dict(np.load(PLACE / "years" / "keys.npz"))
    race, year, key = K["race"], K["year"], K["key"]
    X = np.load(PLACE / "years" / "X.npy", mmap_mode="r")
    cf = np.load(PLACE / "coef.npz")
    std = PB.standardiser(cf["raw_mu"], np.where(cf["raw_sd"] > 0, cf["raw_sd"], 1.0))
    kk = pd.DataFrame({"race_id": race, "runner_id": K["runner"]})
    pl = pd.read_parquet(PLACE / "place.parquet", columns=["race_id", "runner_id", "plc__win_eta"])
    w = kk.merge(pl, on=["race_id", "runner_id"], how="left")["plc__win_eta"].to_numpy(np.float64)
    assert np.isfinite(w).all()
    ok, field, y2 = P2.stage2_rows(race, key, K["took"], K["fit"])
    F = field & (year <= 2016)
    assert (year[F] <= 2016).all() and (year[F] >= 2015).all()
    res = {"fit_races": int(len(np.unique(race[F]))), "fit_rows": int(F.sum())}
    print(f"stage 2: {res['fit_races']:,} fit races 2015-2016, {F.sum():,} rows ({time.time() - t0:.0f} s)",
          flush=True)

    # H1: temperature
    lam = float(S2.fit_offset(w[F][:, None], np.zeros(F.sum()), y2[F], race[F], 0.0)[0])
    # H2: offset, ridge on 2015 -> 2016
    Z = std(np.asarray(X[F], np.float64))
    rF, yF, oF = race[F], y2[F], lam * w[F]
    a15, a16 = year[F] == 2015, year[F] == 2016
    sc = {}
    for rg in RIDGES:
        bb = S2.fit_offset(Z[a15], oF[a15], yF[a15], rF[a15], rg)
        sc[rg] = float((P2.ll_per_race(oF[a16] + Z[a16] @ bb, yF[a16], rF[a16]) -
                        P2.ll_per_race(oF[a16], yF[a16], rF[a16])).mean())
    rg = max(sc, key=sc.get)
    b2 = S2.fit_offset(Z, oF, yF, rF, rg)
    # H3: free
    b3, info3 = PL.fit(Z, yF, rF, 1, maxiter=PB.MAXITER)
    del Z
    res.update({"lambda": lam, "ridge": rg, "gain_2016_by_ridge": {str(k): v for k, v in sc.items()}, "h3": info3})
    print(f"lambda {lam:.4f}; offset ridge {rg} (2016 gain {sc[rg]:+.5f}); H3 {info3['iterations']} iterations "
          f"({time.time() - t0:.0f} s)", flush=True)

    f, p1 = features(K, X, std, w, lam, b2, b3)
    print(f"features ({time.time() - t0:.0f} s)", flush=True)

    # ---- direct check 2017-2019
    E = field & (year >= 2017)
    rE, yE = race[E], y2[E]
    L = {"H0 Harville": P2.ll_per_race(w[E], yE, rE), "H1 temperature": P2.ll_per_race(lam * w[E], yE, rE),
         "H2 offset": P2.ll_per_race(f["s2__eta_off"][E], yE, rE),
         "H3 free": P2.ll_per_race(f["s2__eta_free"][E], yE, rE)}
    W = ok & K["took"].astype(bool) & (year >= 2017)              # the winner among those who took part
    l1 = P2.ll_per_race(w[W], (key[W] == 1).astype(float), race[W])
    assert len(l1) == len(L["H0 Harville"])
    d = {"races": int(len(l1)), "ll2": {k: float(v.mean()) for k, v in L.items()}, "ll_win": float(l1.mean()),
         "gains": {k: paired(v, L["H0 Harville"]) for k, v in L.items() if k != "H0 Harville"}}
    d["gains"]["H2 offset vs H1"] = paired(L["H2 offset"], L["H1 temperature"])
    d["gains"]["H3 free vs H2"] = paired(L["H3 free"], L["H2 offset"])
    d["pair"] = {k: float((l1 + v).mean()) for k, v in L.items()}
    print(f"direct 2017-2019, {len(l1):,} races; log P(2nd | winner): " + ", ".join(
        f"{k} {v:.5f}" for k, v in d["ll2"].items()), flush=True)
    for k, v in d["gains"].items():
        print(f"  {k:22s} {v['gain']:+.5f} ({v['lo']:+.5f} to {v['hi']:+.5f})", flush=True)
    # calibration of P(2nd) by win band (rows who took part in usable races)
    p2h0 = P2.p_second(p1, w, race)
    bands = pd.cut(p1[W], [0, 0.1, 0.2, 0.3, 0.4, 0.5, 1.0])
    cal = pd.DataFrame({"band": bands, "obs": (key[W] == 2).astype(float), "h0": p2h0[W],
                        "h2": f["s2__p_second"][W]}).groupby("band", observed=True).agg(
        n=("obs", "size"), obs=("obs", "mean"), h0=("h0", "mean"), h2=("h2", "mean"))
    d["calibration"] = [[str(i), int(r.n), float(r.obs), float(r.h0), float(r.h2)] for i, r in cal.iterrows()]
    print("  P(2nd) by P(win) band (n, observed, Harville, H2):\n" + cal.round(4).to_string(), flush=True)

    # ---- market reference: Betfair m060 mid as Harville strengths; fitted on 2017, scored on 2018-2019
    mk = kk.merge(con.execute("SELECT race_id, runner_id, mkt__p_mid, mkt__exa_p_top2 FROM feat.mkt_m060").df(),
                  on=["race_id", "runner_id"], how="left")
    pm, pex = mk["mkt__p_mid"].to_numpy(np.float64), mk["mkt__exa_p_top2"].to_numpy(np.float64)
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
                   "gains": {"temperature vs Harville": paired(LM["market temperature"], LM["market Harville"]),
                             "+ H2 dev vs temperature": paired(LM["market temperature + H2 dev"],
                                                               LM["market temperature"])}}
    print(f"market 2018-2019, {d['market']['races']:,} priced races; lambda_m {lm:.4f}, dev weight {bd[1]:+.4f}: " +
          ", ".join(f"{k} {v:.5f}" for k, v in d["market"]["ll2"].items()), flush=True)
    for k, v in d["market"]["gains"].items():
        print(f"  {k:26s} {v['gain']:+.5f} ({v['lo']:+.5f} to {v['hi']:+.5f})", flush=True)
    # P(top 2): Bernoulli log-loss, ours (H0, H2) against the forecast market, rows with an exacta price
    T = W & np.isfinite(pex) & (pex > 0) & (pex < 1)
    yt = (key[T] <= 2).astype(float)
    bern = lambda p: float(np.mean(yt * np.log(np.clip(p, 1e-9, 1)) + (1 - yt) * np.log(np.clip(1 - p, 1e-9, 1))))  # noqa: E731
    d["top2_bernoulli"] = {"rows": int(T.sum()), "H0": bern(p1[T] + p2h0[T]), "H2": bern(f["s2__p_top2"][T]),
                           "exacta market": bern(pex[T])}
    print(f"  P(top 2) Bernoulli ll on {T.sum():,} rows with an exacta price: " + ", ".join(
        f"{k} {v:.5f}" for k, v in d["top2_bernoulli"].items() if k != "rows"), flush=True)
    res["direct"] = d

    out = pd.DataFrame({"race_id": race, "runner_id": K["runner"], **{c: f[c].astype(np.float32) for c in FEATS}})
    out.to_parquet(OUTD / "place2.parquet", index=False)
    np.savez(OUTD / "coef.npz", lam=lam, b2=b2, b3=b3)
    sp = _mod("place_compare", ROOT / "tools" / "place" / "compare.py")
    pk = con.execute(sp.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").df()
    m = pk.merge(out, on=["race_id", "runner_id"], how="left")
    assert len(m) == len(pk) and m[FEATS].notna().all().all()
    for n in ("B.npy", "cols.json"):
        shutil.copy(PLACE / "scores" / n, OUTD / "scores" / n)
    np.save(OUTD / "scores" / "E.npy", m[FEATS].to_numpy(np.float32))
    (OUTD / "scores" / "ecols.json").write_text(json.dumps(FEATS))
    con.close()
    rw = duckdb.connect(str(DB))
    rw.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    rw.execute(f"CREATE OR REPLACE TABLE cmp.place2 AS SELECT * FROM read_parquet('{(OUTD / 'place2.parquet').as_posix()}')")
    rw.close()
    res["seconds"] = round(time.time() - t0)
    (OUTD / "place2.json").write_text(json.dumps(res, indent=1, default=float))
    print(f"cmp.place2 {len(out):,} rows; done ({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
