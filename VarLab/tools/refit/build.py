"""Fresher stacked indices (the optimal report's refit point): PLW, SEG and REC refitted on later years, so that every
2017-2019 row's index comes from a fit on years strictly before its own year.
  EXP (expanding)   year y from a fit on 2015 .. y-1   (2017: 2015-2016, as now; 2018: 2015-2017; 2019: 2015-2018)
  ROL (rolling 2)   year y from a fit on y-2, y-1      (2017: 2015-2016; 2018: 2016-2017; 2019: 2017-2018)
Per window: PLW = tools/place's k = 1 win logit on the 374 stacked inputs (tools/place/years X.npy, standardised on the
window's fit rows); SEG = tools/stack2 seg_index with that PLW as the offset (tercile cuts from the window, the ridge
fitted on all but the window's last year and scored on its last year); REC = tools/stack2 rec_index on the window.
The 2015-2016 window is checked against PLW (cmp.place) and SEG / REC (tools/stack2) within races, then the
stored indices are used for it (so 2017 rows equal the base).
Writes outputs/reports/refit/{refit.parquet, refit.json} and scores/E.npy + ecols.json (the panel rows), columns
plwE__eta, plwE__p, segE__eta, segE__p, segE__dev, recE__eta, recE__p and the same with R for ROL.
  python tools/refit/build.py [--workers 4]"""
import argparse
import importlib.util
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools" / "place"))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import build as BD  # noqa: E402  (tools/place/build.py)
import place as PL  # noqa: E402

_s = importlib.util.spec_from_file_location("stack2_build", ROOT / "tools" / "stack2" / "build.py")
S2 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(S2)

DB = ROOT / "outputs" / "varlab.duckdb"
PLACE = ROOT / "outputs" / "reports" / "place"
OUTD = ROOT / "outputs" / "reports" / "refit"
YEARS = (2017, 2018, 2019)
SCHEMES = {"E": {y: tuple(range(2015, y)) for y in YEARS},
           "R": {y: (y - 2, y - 1) for y in YEARS}}
WINDOWS = sorted({w for sc in SCHEMES.values() for w in sc.values()})


def wname(w):
    return "_".join(map(str, w))


def windows_before(scheme):
    """Assert the as-at rule: every row year's window lies strictly before it."""
    for y, w in SCHEMES[scheme].items():
        assert max(w) < y and len(w) >= 2, (scheme, y, w)
    return True


def fit_plw(w):
    """PLW on window w: (b, mu, sd, info); eta for every entry is std(X) @ b."""
    K = np.load(PLACE / "years" / "keys.npz")
    X = np.load(PLACE / "years" / "X.npy", mmap_mode="r")
    m = K["fit"] & np.isin(K["year"], w)
    Xf = np.asarray(X[m], np.float64)
    mu, sd = np.nanmean(Xf, 0), np.nanstd(Xf, 0)
    sd = np.where(sd > 0, sd, 1.0)
    std = BD.standardiser(mu, sd)
    yw, _, _ = PL.shares(K["race"][m], K["key"][m])
    b, info = PL.fit(std(Xf), yw, K["race"][m], 1, maxiter=BD.MAXITER)
    np.savez(OUTD / "work" / f"plw_{wname(w)}.npz", b=b, mu=mu, sd=sd)
    return w, info


def apply_std(X, std, b, n, chunk=200_000):
    out = np.empty(n)
    for lo in range(0, n, chunk):
        out[lo:lo + chunk] = std(np.asarray(X[lo:lo + chunk], np.float64)) @ b
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    assert windows_before("E") and windows_before("R")
    (OUTD / "work").mkdir(parents=True, exist_ok=True)
    (OUTD / "scores").mkdir(exist_ok=True)
    t0 = time.time()
    log = lambda q: print(f"{time.time() - t0:6.0f} s  {q}", flush=True)  # noqa: E731
    res = {"schemes": {k: {str(y): list(w) for y, w in v.items()} for k, v in SCHEMES.items()}, "windows": {}}

    # ---- PLW per window (in parallel; cached)
    todo = [w for w in WINDOWS if not (OUTD / "work" / f"plw_{wname(w)}.npz").exists()]
    with ProcessPoolExecutor(a.workers) as ex:
        for w, info in ex.map(fit_plw, todo):
            res["windows"][wname(w)] = {"plw": info}
            log(f"PLW {wname(w)}: {info}")

    K = dict(np.load(PLACE / "years" / "keys.npz"))
    race, year, key = K["race"], K["year"], K["key"]
    X = np.load(PLACE / "years" / "X.npy", mmap_mode="r")
    cols = [str(c) for c in np.load(PLACE / "coef.npz")["cols"]]
    con = duckdb.connect(str(DB), read_only=True)
    kk = pd.DataFrame({"race_id": race, "runner_id": K["runner"]})
    band = con.execute("""SELECT race_id, any_value(dist_band) AS b FROM meas.feat WHERE race_kind = 'race'
                          GROUP BY 1""").df()
    bnd = kk.merge(band, on="race_id", how="left")["b"].fillna("standard").to_numpy()
    mu9 = np.asarray(X[:, cols.index("bys__mu")], np.float64)
    lp = OUTD / "work" / "lags.npy"
    if lp.exists():
        A = np.load(lp)
    else:
        A, _ = S2.lags(con, K)
        np.save(lp, A)
    log(f"lags {A.shape}")

    # ---- SEG and REC per window (offset = that window's PLW)
    idx = {}
    for w in WINDOWS:
        z = np.load(OUTD / "work" / f"plw_{wname(w)}.npz")
        std = BD.standardiser(z["mu"], z["sd"])
        plw = apply_std(X, std, z["b"], len(race))
        fitm = K["fit"] & np.isin(year, w)
        seg, sinfo = S2.seg_index(X, std, race, year, key, bnd, mu9, plw, fitm, w[:-1], w[-1:], log)
        rec, _, rinfo = S2.rec_index(A, race, key, fitm)
        idx[w] = {"plw": plw, "seg": seg, "rec": rec}
        res["windows"].setdefault(wname(w), {}).update({"seg": sinfo, "rec": rinfo})
        log(f"window {wname(w)}: SEG and REC done")

    # ---- check: the 2015-2016 window reproduces PLW, SEG and REC. The win logit's optimum is flat: a refit reaches the
    # same in-window log-likelihood (to ~1e-5) with coefficients that differ mostly by amounts constant within a race
    # (no effect on a race softmax), so the check is on within-race differences; then the stored indices are used for
    # that window, so 2017 rows equal the base exactly and only 2018-2019 differ.
    ref = kk.merge(pd.read_parquet(PLACE / "place.parquet", columns=["race_id", "runner_id", "plc__win_eta"]),
                   on=["race_id", "runner_id"], how="left")
    ref = ref.merge(pd.read_parquet(ROOT / "outputs" / "reports" / "stack2" / "stack2.parquet",
                                    columns=["race_id", "runner_id", "seg__eta", "rec__eta"]),
                    on=["race_id", "runner_id"], how="left")
    o = np.isin(year, YEARS)
    chk = {}
    for n, c in (("plw", "plc__win_eta"), ("seg", "seg__eta"), ("rec", "rec__eta")):
        d = (idx[(2015, 2016)][n] - ref[c].to_numpy())[o]
        dm = d - pd.Series(d).groupby(race[o]).transform("mean").to_numpy()
        chk[n] = {"max_abs": float(np.abs(d).max()), "within_race_sd": float(dm.std()),
                  "corr": float(np.corrcoef(idx[(2015, 2016)][n][o], ref[c].to_numpy()[o])[0, 1])}
    stored_ll = json.loads((PLACE / "place.json").read_text())["fits"]["win"]["ll"]
    chk["plw_in_window_ll"] = {"refit": res["windows"].get("2015_2016", {}).get("plw", {}).get("ll"), "stored": stored_ll}
    res["check_2015_2016"] = chk
    log(f"2015-2016 window against the stored indices, 2017-2019: {chk}")
    assert all(chk[n]["within_race_sd"] < 0.01 and chk[n]["corr"] > 0.99 for n in ("plw", "seg", "rec")), chk
    idx[(2015, 2016)] = {n: ref[c].to_numpy(np.float64) for n, c in
                         (("plw", "plc__win_eta"), ("seg", "seg__eta"), ("rec", "rec__eta"))}

    # ---- assemble the schemes: each row from its year's window
    out = {"race_id": race, "runner_id": K["runner"], "year": year}
    for sc, wy in SCHEMES.items():
        e = {n: np.full(len(race), np.nan) for n in ("plw", "seg", "rec")}
        for y, w in wy.items():
            r = year == y
            for n in e:
                e[n][r] = idx[w][n][r]
        p = lambda v: np.where(o, PL.predict(np.where(o, v, 0.0), race, 1), np.nan)  # noqa: E731
        out.update({f"plw{sc}__eta": e["plw"], f"plw{sc}__p": p(e["plw"]), f"seg{sc}__eta": e["seg"],
                    f"seg{sc}__p": p(e["seg"]), f"seg{sc}__dev": e["seg"] - e["plw"], f"rec{sc}__eta": e["rec"],
                    f"rec{sc}__p": p(e["rec"])})
    df = pd.DataFrame(out)
    df = df[o].reset_index(drop=True)
    df.to_parquet(OUTD / "refit.parquet", index=False)
    # direct check: log P(winner) per race, 2017-2019 resulted races
    ev = K["fit"] & o
    ye, _, _ = PL.shares(race[ev], key[ev])
    res["direct"] = {}
    for yy in YEARS:
        q = ev & (year == yy)
        yq = ye[(year[ev] == yy)]
        res["direct"][str(yy)] = {
            n: S2.race_ll(v[q], yq, race[q]) for n, v in
            (("plw_2015_2016", idx[(2015, 2016)]["plw"]), ("plwE", out["plwE__eta"]), ("plwR", out["plwR__eta"]),
             ("seg_2015_2016", idx[(2015, 2016)]["seg"]), ("segE", out["segE__eta"]), ("segR", out["segR__eta"]))}
        log(f"direct {yy}: " + ", ".join(f"{k} {v:.5f}" for k, v in res["direct"][str(yy)].items()))

    # ---- panel columns
    _c = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
    CP = importlib.util.module_from_spec(_c)
    _c.loader.exec_module(CP)
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").df()
    con.close()
    ecols = [c for c in df.columns if "__" in c]
    m = pk.merge(df, on=["race_id", "runner_id"], how="left")
    assert len(m) == len(pk) and m[ecols].notna().all().all()
    np.save(OUTD / "scores" / "E.npy", m[ecols].to_numpy(np.float32))
    (OUTD / "scores" / "ecols.json").write_text(json.dumps(ecols))
    res["seconds"] = round(time.time() - t0)
    (OUTD / "refit.json").write_text(json.dumps(res, indent=1, default=float))
    log(f"E {len(m):,} x {len(ecols)}; done")


if __name__ == "__main__":
    main()
