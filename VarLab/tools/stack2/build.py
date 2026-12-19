"""Stacked indices for LightGBM, round 2 (tools/stack2, after E17): three ideas, every index fitted on 2015-2016 with
fixed coefficients (E17's PLW way: no cross-fitting mismatch), win target (k = 1, dead heats shared):
  PLX  extras of PLW (plc__win_eta, cmp.place) over the declared field: gap to the best rival, gap to the field mean in
       field s.d., rank, the field's s.d. of the index, the race's gap between first and second best
  SEG  segment indices: per segment (sprint, middle, stayer; standard distances split into weak / middle / strong
       fields by the declared field's mean E9 rating, tercile cuts from 2015-2016), a conditional logit on the same
       374 inputs as PLW with PLW's index as a fixed offset, ridge-shrunk toward it (ridge chosen on 2015 -> 2016)
  REC  a learned recency index: the dog's last 10 runs on earlier days (races and trials, who took part), per lag:
       net speed_par (races; trials apart), early speed_par, finish (nfp), won, any trouble, ln days ago, same track,
       same distance, run present; a conditional logit on these 100 columns alone, so it chooses the lag weights
       that every catalog feature fixes by half-life
Every input is from earlier days or the race card (the as-at rules); the coefficients are fixed from 2015-2016.
Writes outputs/reports/stack2/{stack2.parquet, stack2.json} and scores/E.npy (panel rows; tools/place/compare.py's
B.npy copied) for compare.py.
  python tools/stack2/build.py"""
import json
import shutil
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import minimize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools" / "place"))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import build as BD  # noqa: E402
import place as PL  # noqa: E402

DB = ROOT / "outputs" / "varlab.duckdb"
PLACE = ROOT / "outputs" / "reports" / "place"
OUTD = ROOT / "outputs" / "reports" / "stack2"
NLAG = 10
LAGV = ["spn", "spn_trl", "esp", "nfp", "won", "tr", "ln_days", "same_trk", "same_dst", "present"]
RIDGES = (1e-2, 3e-2, 0.1, 0.3, 1.0, 3.0)

LAG_SQL = """
CREATE OR REPLACE TEMP TABLE hist AS
SELECT runner_id, race_date, venue_id, distance_m,
       row_number() OVER (PARTITION BY runner_id ORDER BY race_date, event_seq, race_id) AS rn,
       CASE WHEN race_kind = 'race' THEN speed_par_net END AS spn,
       CASE WHEN race_kind = 'trial' THEN speed_par END AS spn_trl,
       early_speed_par AS esp, CASE WHEN race_kind = 'race' THEN nfp END AS nfp,
       CASE WHEN race_kind = 'race' THEN (place = 1)::DOUBLE END AS won, tr_any::DOUBLE AS tr
FROM meas.feat WHERE entry_status IN ('ran', 'dnf', 'disqualified');
CREATE OR REPLACE TEMP TABLE tgt AS
SELECT t.i, t.runner_id, e.race_date, e.venue_id, e.distance_m, h.rn AS n_before
FROM keys t JOIN canon.event e ON e.race_id = t.race_id AND e.runner_id = t.runner_id
ASOF LEFT JOIN hist h ON h.runner_id = t.runner_id AND h.race_date < e.race_date;
"""


def lags(con, K):
    """(n x 100) lag matrix in the order of K (keys of every declared race entry 2015-2019)."""
    con.register("keys_df", pd.DataFrame({"i": np.arange(len(K["race"])), "race_id": K["race"],
                                          "runner_id": K["runner"]}))
    con.execute("CREATE OR REPLACE TEMP TABLE keys AS SELECT * FROM keys_df")
    con.execute(LAG_SQL)
    sel, joins = [], []
    for k in range(1, NLAG + 1):
        a = f"l{k}"
        joins.append(f"LEFT JOIN hist {a} ON {a}.runner_id = t.runner_id AND {a}.rn = t.n_before - {k - 1}")
        sel += [f"{a}.spn", f"{a}.spn_trl", f"{a}.esp", f"{a}.nfp", f"{a}.won", f"{a}.tr",
                f"ln(1 + date_diff('day', {a}.race_date, t.race_date))",
                f"({a}.venue_id = t.venue_id)::DOUBLE", f"(abs({a}.distance_m - t.distance_m) <= 20)::DOUBLE",
                f"({a}.rn IS NOT NULL)::DOUBLE"]
    q = f"SELECT {', '.join(f'{s} AS c{j}' for j, s in enumerate(sel))} FROM tgt t {' '.join(joins)} ORDER BY t.i"
    d = con.execute(q).fetchnumpy()
    A = np.column_stack([np.asarray(d[f"c{j}"].filled(np.nan) if np.ma.isMaskedArray(d[f"c{j}"]) else d[f"c{j}"],
                                    np.float64) for j in range(len(sel))])
    A[:, LAGV.index("present")::len(LAGV)] = np.nan_to_num(A[:, LAGV.index("present")::len(LAGV)])
    return A, [f"lag{k}_{v}" for k in range(1, NLAG + 1) for v in LAGV]


def _starts(race):
    return np.flatnonzero(np.r_[True, race[1:] != race[:-1]])


def fit_offset(Z, off, y, race, lam):
    """k = 1 conditional logit with a fixed offset: P(i) ~ exp(off_i + z_i b); ridge lam x |b|^2 per race."""
    st = _starts(race)
    n_r = len(st)
    rid = np.repeat(np.arange(n_r), np.diff(np.append(st, len(race))))

    def f(b):
        eta = off + Z @ b
        m = np.maximum.reduceat(eta, st)
        e = np.exp(eta - m[rid])
        s = np.add.reduceat(e, st)
        p = e / s[rid]
        ll = (y * eta).sum() - (np.add.reduceat(y, st) * (np.log(s) + m)).sum()
        g = Z.T @ (y - p * np.add.reduceat(y, st)[rid])
        return -ll / n_r + lam * b @ b, -g / n_r + 2 * lam * b
    res = minimize(f, np.zeros(Z.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 1000})
    return res.x


def race_ll(eta, y, race):
    """Mean log P of the winner's share per race (k = 1)."""
    st = _starts(race)
    rid = np.repeat(np.arange(len(st)), np.diff(np.append(st, len(race))))
    m = np.maximum.reduceat(eta, st)
    lse = np.log(np.add.reduceat(np.exp(eta - m[rid]), st)) + m
    return float(((np.add.reduceat(y * eta, st)) - np.add.reduceat(y, st) * lse).mean())


def seg_index(X, std, race, year, key, band, mu9, w, fitm, ridge_fit, ridge_score, log=print):
    """SEG: per segment (distance band; standard distances split into weak / middle / strong fields by the declared
    field's mean E9 rating, tercile cuts from the fit rows) a k = 1 conditional logit on X (standardised by std) with
    w as a fixed offset, ridge-shrunk toward it: the ridge chosen by fitting on the fit rows of years ridge_fit and
    scoring on those of ridge_score; refitted on every fit row (zero if no ridge gains). Returns (eta, info)."""
    fld = pd.Series(mu9).groupby(race).transform("mean").to_numpy()
    fm_std = fitm & (band == "standard")
    cuts = np.nanquantile(pd.Series(fld[fm_std]).groupby(race[fm_std]).first().to_numpy(), [1 / 3, 2 / 3])
    tier = np.where(np.isnan(fld), 1, np.searchsorted(cuts, fld))
    seg = np.where(band == "standard", np.array(["std_weak", "std_mid", "std_strong"])[tier], band)
    y_all = np.zeros(len(race))
    y_all[fitm], _, _ = PL.shares(race[fitm], key[fitm])
    seg_eta = w.copy()
    info = {"cuts_field_mu9": cuts.tolist(), "segments": {}}
    for sg in np.unique(seg):
        m = fitm & (seg == sg)
        Zs = std(np.asarray(X[m], np.float64))
        r_s = race[m]
        nr = len(np.unique(r_s))
        a15, a16 = np.isin(year[m], ridge_fit), np.isin(year[m], ridge_score)
        sc = {}
        for lam in RIDGES:
            bb = fit_offset(Zs[a15], w[m][a15], y_all[m][a15], r_s[a15], lam)
            sc[lam] = race_ll(w[m][a16] + Zs[a16] @ bb, y_all[m][a16], r_s[a16]) - race_ll(
                w[m][a16], y_all[m][a16], r_s[a16])
        lam = max(sc, key=sc.get)
        bb = fit_offset(Zs, w[m], y_all[m], r_s, lam) if sc[lam] > 0 else np.zeros(Zs.shape[1])
        a = seg == sg
        for lo in range(0, int(a.sum()), 200_000):          # every entry of the segment, in chunks
            ix = np.flatnonzero(a)[lo:lo + 200_000]
            seg_eta[ix] = w[ix] + std(np.asarray(X[ix], np.float64)) @ bb
        info["segments"][str(sg)] = {"fit_races": nr, "ridge": lam, "gain_by_ridge": {
            str(k): v for k, v in sc.items()}, "used": bool(sc[lam] > 0)}
        log(f"  segment {sg:10s} {nr:7,} fit races, ridge {lam:g}, gain over PLW {sc[lam]:+.5f} per race")
    return seg_eta, info


def rec_index(A, race, key, fitm):
    """REC: a k = 1 conditional logit on the lag matrix alone, standardised on the fit rows. Returns (eta, b, info)."""
    l_mu, l_sd = np.nanmean(A[fitm], 0), np.nanstd(A[fitm], 0)
    lstd = BD.standardiser(l_mu, np.where(l_sd > 0, l_sd, 1.0))
    yw, _, _ = PL.shares(race[fitm], key[fitm])
    b_rec, info = PL.fit(lstd(A[fitm]), yw, race[fitm], 1, maxiter=BD.MAXITER)
    return lstd(A) @ b_rec, b_rec, info


def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "scores").mkdir(exist_ok=True)
    t0 = time.time()
    con = duckdb.connect(str(DB), read_only=True)
    K = dict(np.load(PLACE / "years" / "keys.npz"))           # every declared race entry 2015-2019 (tools/place/years)
    race, year = K["race"], K["year"]
    resulted = K["fit"]                                       # took part in a resulted race (any year)
    fitm = resulted & (year <= 2016)                          # the fit rows: 2015-2016 only
    X = np.load(PLACE / "years" / "X.npy", mmap_mode="r")
    cf = np.load(PLACE / "coef.npz")
    cols = [str(c) for c in cf["cols"]]
    std = BD.standardiser(cf["raw_mu"], np.where(cf["raw_sd"] > 0, cf["raw_sd"], 1.0))
    pl = pd.read_parquet(PLACE / "place.parquet", columns=["race_id", "runner_id", "plc__win_eta"])
    kk = pd.DataFrame({"race_id": race, "runner_id": K["runner"]})
    w = kk.merge(pl, on=["race_id", "runner_id"], how="left")["plc__win_eta"].to_numpy(np.float64)
    assert np.isfinite(w).all()
    out = {"race_id": race, "runner_id": K["runner"], "year": year}
    res = {}

    # ---- PLX: extras of PLW over the declared field
    s = pd.DataFrame({"r": race, "w": w})
    g = s.groupby("r")["w"]
    mx, mn, sd = g.transform("max").to_numpy(), g.transform("mean").to_numpy(), g.transform("std").to_numpy()
    second = g.transform(lambda v: np.sort(v.to_numpy())[-2] if len(v) > 1 else np.nan).to_numpy()
    best_other = np.where(w >= mx, second, mx)
    out.update({"plx__gap_best": w - best_other, "plx__z": (w - mn) / np.where(sd > 0, sd, np.nan),
                "plx__rank": g.rank(ascending=False, method="average").to_numpy(), "plx__field_sd": sd,
                "plx__top_gap": mx - second})
    print(f"PLX done ({time.time() - t0:.0f} s)", flush=True)

    # ---- SEG: segment deviations from PLW
    band = con.execute("""SELECT race_id, any_value(dist_band) AS b FROM meas.feat WHERE race_kind = 'race'
                          GROUP BY 1""").df()
    b = kk.merge(band, on="race_id", how="left")["b"].fillna("standard").to_numpy()
    mu9 = np.asarray(X[:, cols.index("bys__mu")], np.float64)
    seg_eta, res["seg"] = seg_index(X, std, race, year, K["key"], b, mu9, w, fitm, (2015,), (2016,),
                                    lambda q: print(f"{q} ({time.time() - t0:.0f} s)", flush=True))
    out.update({"seg__eta": seg_eta, "seg__p": PL.predict(seg_eta, race, 1), "seg__dev": seg_eta - w})

    # ---- REC: learned recency index
    A, lcols = lags(con, K)
    print(f"lags {A.shape} ({time.time() - t0:.0f} s)", flush=True)
    rec, b_rec, info = rec_index(A, race, K["key"], fitm)
    out.update({"rec__eta": rec, "rec__p": PL.predict(rec, race, 1)})
    res["rec"] = {**info, "coef": dict(zip(lcols, np.round(b_rec, 4).tolist()))}
    print("  REC weights per s.d. by lag (spn, esp, nfp, won): " + "; ".join(
        f"{k}: " + " ".join(f"{b_rec[(k - 1) * len(LAGV) + LAGV.index(v)]:+.3f}" for v in ("spn", "esp", "nfp", "won"))
        for k in range(1, NLAG + 1)), flush=True)

    # ---- direct check, 2017-2019 resulted races (fit rule): log P of the winner per race
    ev = resulted & (year >= 2017)
    ye, _, _ = PL.shares(race[ev], K["key"][ev])
    res["direct"] = {n: race_ll(np.asarray(e)[ev], ye, race[ev]) for n, e in
                     (("plw", w), ("seg", seg_eta), ("rec", rec), ("plw+rec_half", w + 0.5 * rec))}
    print("  direct 2017-2019, mean log P(winner) per race: " + ", ".join(
        f"{k} {v:.5f}" for k, v in res["direct"].items()), flush=True)
    df = pd.DataFrame({k: (np.asarray(v, np.float32) if np.asarray(v).dtype.kind == "f" else v)
                       for k, v in out.items()})
    df.to_parquet(OUTD / "stack2.parquet", index=False)

    # ---- panel columns
    import importlib.util
    sp = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
    CP = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(CP)
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").df()
    ecols = [c for c in df.columns if "__" in c]
    m = pk.merge(df, on=["race_id", "runner_id"], how="left")
    assert len(m) == len(pk) and m["seg__eta"].notna().all()
    E = m[ecols].to_numpy(np.float32)
    for n in ("B.npy", "cols.json"):
        shutil.copy(PLACE / "scores" / n, OUTD / "scores" / n)
    np.save(OUTD / "scores" / "E.npy", E)
    (OUTD / "scores" / "ecols.json").write_text(json.dumps(ecols))
    res["ecols"] = ecols
    res["seconds"] = round(time.time() - t0)
    (OUTD / "stack2.json").write_text(json.dumps(res, indent=1, default=float))
    print(f"E {E.shape}; done ({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
