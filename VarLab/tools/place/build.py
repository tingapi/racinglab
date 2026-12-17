"""Builds the E17 prototype place strength (tools/place).
  python tools/place/build.py fit     (read-only store) -> outputs/reports/place/{place.parquet, place.json}
  python tools/place/build.py load    -> cmp.place (plc__ and thu__ per declared race entry)
fit:
  1. the fit panel: runners who took part in resulted 2015-2016 races, the full set without Betfair (core 80,
     comments, E9-E13) from the store's feat tables, standardised with these rows' moments (NaN -> the mean)
  2. multi-success conditional logits: win (k = 1, the control), top 3, bottom 2
  3. the Thurstonian on the same rows: mu from the top-3 and bottom-2 indices, ln sigma from E9 / E10 noise and
     posterior s.d., E9 run count and the volatility index
  4. every declared race entry of every year, year by year, the field = the declared entries; the direct check on
     2017-2019 (out of sample): multi-success log-likelihood per race, calibration by band, and bottom-2 rate by
     sigma at the same P(top 3)."""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
sys.path.insert(0, str(HERE))
import before_after as BA  # noqa: E402
import place as PL  # noqa: E402
from varlab.features import e11, e12, e13  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "place"
DB = ROOT / "outputs" / "varlab.duckdb"
NF = 999.0
SPEED = ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs", "p_win", "log_p_win", "p_top2", "p_top3", "p_beat_mean",
         "p_beat_min", "mu_rank", "mu_gap")
EARLY = ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs", "p_lead", "log_p_lead", "p_top2", "p_beat_mean",
         "p_beat_min", "mu_rank", "mu_gap", "p_beat_in", "p_beat_out", "p_clear", "gap_in", "gap_out")
SIGMA_IN = ["bys__sd_noise", "bys__sd_post", "bys__n_runs", "bep__sd_noise"]
MARKET_TABLES = ("vsm", "mkt_m060")          # from Betfair: no prices before 2017, and the models are form only
MIN_COVER = 0.5                              # an input must be set for half the 2015-2016 runs
Z_CLIP = 8.0                                 # standardised inputs clipped (a few run 50-90 s.d. out after 2016)
MAXITER = 2000

KEYS = """
SELECT row_number() OVER (ORDER BY e.race_id, e.runner_id) - 1 AS i, e.race_id, e.runner_id, year(e.race_date) AS year,
       CASE WHEN e.entry_status = 'ran' AND e.finish_pos IS NOT NULL THEN e.finish_pos::DOUBLE ELSE {nf} END AS key,
       e.entry_status IN ('ran', 'dnf', 'disqualified') AS took
FROM canon.event e
WHERE e.race_kind = 'race' AND {where}"""
FIT_WHERE = """e.race_date BETWEEN DATE '2015-01-01' AND DATE '2016-12-31' AND e.entry_status IN ('ran', 'dnf', 'disqualified')
  AND e.race_id IN (SELECT race_id FROM canon.event WHERE race_status = 'resulted' AND race_kind = 'race'
                    GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                       AND count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) >= 1)"""


def inputs(con):
    """(name, table) of the stacked models' inputs, in order."""
    names = [c[2:] for c in BA.columns("A", "CORE") + BA.columns("A", "CMT")]
    names += [f"bys__{c}" for c in SPEED] + [f"bep__{c}" for c in EARLY]
    names += list(e11.FEATURES) + list(e12.FEATURES) + list(e13.FEATURES)
    names = list(dict.fromkeys(names))
    cat = dict(con.execute("SELECT name, tbl FROM feat.catalog").fetchall())
    missing = [n for n in names if n not in cat]
    assert not missing, missing[:10]
    return [(n, cat[n]) for n in names if cat[n] not in MARKET_TABLES]


def standardiser(mu, sd):
    return lambda A: np.clip(np.where(np.isnan(A), 0.0, (A - mu) / sd), -Z_CLIP, Z_CLIP)


def design(con, cols):
    """Matrix (rows of temp table k in order of i) of the given (name, table) columns, float32."""
    n = con.execute("SELECT count(*) FROM k").fetchone()[0]
    X = np.full((n, len(cols)), np.nan, np.float32)
    by = {}
    for j, (nm, t) in enumerate(cols):
        by.setdefault(t, []).append((j, nm))
    for t, items in by.items():
        d = con.execute(f"SELECT {', '.join(f'f.{nm}' for _, nm in items)} FROM k LEFT JOIN feat.{t} f "
                        f"USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
        for j, nm in items:
            v = d[nm]
            X[:, j] = v.filled(np.nan) if np.ma.isMaskedArray(v) else v
    return X


def _keys(con, where):
    con.execute(f"CREATE OR REPLACE TEMP TABLE k AS {KEYS.format(nf=NF, where=where)}")
    return con.execute("SELECT race_id, runner_id, year, key, took FROM k ORDER BY i").fetchnumpy()


def _sigma_inputs(Xs, cols, vol):
    ix = {n: j for j, (n, _) in enumerate(cols)}
    Z = np.column_stack([Xs[:, ix[n]] for n in SIGMA_IN] + [vol])
    Z[:, SIGMA_IN.index("bys__n_runs")] = np.log1p(np.maximum(Z[:, SIGMA_IN.index("bys__n_runs")], 0))
    return Z


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    cols = inputs(con)
    k = _keys(con, FIT_WHERE)
    X = design(con, cols)
    cover = np.isfinite(X).mean(0)
    keep = cover >= MIN_COVER
    print(f"   dropped for cover < {MIN_COVER}: {[c for c, kp in zip(cols, keep) if not kp]}", flush=True)
    cols, X = [c for c, kp in zip(cols, keep) if kp], X[:, keep]
    race = np.asarray(k["race_id"])
    print(f"1. fit panel {X.shape[0]:,} runs x {X.shape[1]} inputs, {len(np.unique(race)):,} races "
          f"({time.time() - t0:.0f} s)", flush=True)
    raw_mu, raw_sd = np.nanmean(X, 0), np.nanstd(X, 0)
    raw_sd = np.where(raw_sd > 0, raw_sd, 1.0)
    std = standardiser(raw_mu, raw_sd)
    Z = std(X.astype(np.float64))
    yw, yt, yb = PL.shares(race, k["key"])
    res = {"inputs": [c for c, _ in cols], "fits": {}}
    B = {}
    for name, y, kk in (("win", yw, 1), ("top3", yt, PL.K_TOP), ("bot2", yb, PL.K_BOT)):
        B[name], res["fits"][name] = PL.fit(Z, y, race, kk, maxiter=MAXITER)
    print(f"2. logits done ({time.time() - t0:.0f} s)", flush=True)
    et, eb = Z @ B["top3"], Z @ B["bot2"]
    S = _sigma_inputs(X.astype(np.float64), cols, et + eb)
    s_mu, s_sd = np.nanmean(S, 0), np.nanstd(S, 0)
    Ss = np.where(np.isnan(S), 0.0, (S - s_mu) / s_sd)
    A = np.column_stack([et, eb])
    v, res["thu"] = PL.thu_fit(race, A, Ss, yw, yt, yb)
    print(f"3. Thurstonian done ({time.time() - t0:.0f} s)", flush=True)
    res["thu"].update(v=v.tolist(), sigma_inputs=SIGMA_IN + ["volatility"], s_mu=s_mu.tolist(), s_sd=s_sd.tolist())
    np.savez(OUTD / "coef.npz", cols=np.array([c for c, _ in cols]), raw_mu=raw_mu, raw_sd=raw_sd, **{f"b_{n}": b for n, b in B.items()}, v=v,
             s_mu=s_mu, s_sd=s_sd)
    del X, Z, S, Ss, A
    parts = []
    for yr in range(2014, 2027):
        kk = _keys(con, f"year(e.race_date) = {yr}")
        if len(kk["race_id"]) == 0:
            continue
        Xy = design(con, cols).astype(np.float64)
        parts.append(features(kk, Xy, cols, std, B, v, s_mu, s_sd))
        print(f"   {yr}: {len(kk['race_id']):,} entries ({time.time() - t0:.0f} s)", flush=True)
    out = pd.concat(parts, ignore_index=True)
    out.to_parquet(OUTD / "place.parquet", index=False)
    res["direct"] = check(out)
    res["seconds"] = round(time.time() - t0)
    (OUTD / "place.json").write_text(json.dumps(res, indent=1, default=float))
    print(f"4. {len(out):,} entries; done ({time.time() - t0:.0f} s)", flush=True)


def features(k, X, cols, std, B, v, s_mu, s_sd):
    race = np.asarray(k["race_id"])
    Z = std(X)
    eta = {n: Z @ b for n, b in B.items()}
    f = {"plc__win_eta": eta["win"], "plc__win_p": PL.predict(eta["win"], race, 1),
         "plc__top3_eta": eta["top3"], "plc__top3_p": PL.predict(eta["top3"], race, PL.K_TOP),
         "plc__bot2_eta": eta["bot2"], "plc__bot2_p": PL.predict(eta["bot2"], race, PL.K_BOT)}
    f["plc__strength"] = eta["top3"] - eta["bot2"]
    f["plc__volatility"] = eta["top3"] + eta["bot2"]
    st = pd.DataFrame({"r": race, "s": f["plc__strength"]})
    f["plc__strength_rank"] = st.groupby("r")["s"].rank(ascending=False, method="average").to_numpy()
    f["plc__strength_gap"] = f["plc__strength"] - st.groupby("r")["s"].transform("max").to_numpy()
    S = _sigma_inputs(X, cols, f["plc__volatility"])
    Ss = np.where(np.isnan(S), 0.0, (S - s_mu) / s_sd)
    mu, sg = PL.thu_params(v, np.column_stack([eta["top3"], eta["bot2"]]), Ss)
    pw, pt, pb = PL.thurstone(race, mu, sg)
    f.update({"thu__mu": mu, "thu__sigma": sg, "thu__p_win": pw, "thu__p_top3": pt, "thu__p_bot2": pb})
    out = pd.DataFrame({"race_id": race, "runner_id": k["runner_id"], "year": k["year"],
                        **{c: np.asarray(x, np.float32) for c, x in f.items()}})
    # outcomes over the runners who took part, for the direct check only (dropped before loading)
    took = np.asarray(k["took"], bool)
    ys = PL.shares(race[took], np.asarray(k["key"])[took])
    for n, y in zip(("_y_win", "_y_top3", "_y_bot2"), ys):
        a = np.full(len(race), np.nan)
        a[took] = y
        out[n] = a
    return out


def check(out):
    """2017-2019 (out of sample): mean log P of the realised outcome per race and calibration by band."""
    d = out[(out.year >= 2017) & (out.year <= 2019)]
    res = {}
    for tag, cols in (("plc", ("plc__win_p", "plc__top3_p", "plc__bot2_p")),
                      ("thu", ("thu__p_win", "thu__p_top3", "thu__p_bot2"))):
        r = {}
        for c, y in zip(cols, ("_y_win", "_y_top3", "_y_bot2")):
            m = d[y].notna() & d[c].notna()
            p, yy = np.clip(d.loc[m, c].to_numpy(np.float64), 1e-9, 1 - 1e-9), d.loc[m, y].to_numpy(np.float64)
            bands = pd.cut(p, np.linspace(0, 1, 11))
            cal = pd.DataFrame({"b": bands, "p": p, "y": yy}).groupby("b", observed=True).agg(
                n=("y", "size"), p=("p", "mean"), y=("y", "mean"))
            r[c] = {"bernoulli_ll": float(np.mean(yy * np.log(p) + (1 - yy) * np.log1p(-p))),
                    "calibration": [[float(a), float(b), int(n)] for n, a, b in cal.itertuples(index=False)]}
            print(f"  {c:16s} mean Bernoulli ll {r[c]['bernoulli_ll']:.5f}; by band p/obs: " +
                  ", ".join(f"{a:.2f}/{b:.2f}" for _, a, b in cal.itertuples(index=False)), flush=True)
        res[tag] = r
    # sigma: at the same P(top 3), is the bottom-2 rate higher for high sigma?
    m = d["_y_bot2"].notna() & d["thu__p_top3"].between(0.4, 0.6)
    q = pd.qcut(d.loc[m, "thu__sigma"], 3, labels=["low", "mid", "high"])
    g = d.loc[m].groupby(q, observed=True).agg(n=("_y_bot2", "size"), sigma=("thu__sigma", "mean"),
                                               p_top3=("thu__p_top3", "mean"), top3=("_y_top3", "mean"),
                                               p_bot2=("thu__p_bot2", "mean"), bot2=("_y_bot2", "mean"),
                                               plc_bot2=("plc__bot2_p", "mean"))
    print("  P(top 3) in 0.4-0.6, by sigma tercile:\n" + g.round(4).to_string(), flush=True)
    res["sigma_terciles"] = g.reset_index().astype({"thu__sigma": str}).to_dict("records")
    return res


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"""CREATE OR REPLACE TABLE cmp.place AS SELECT * EXCLUDE (year, _y_win, _y_top3, _y_bot2)
                    FROM read_parquet('{(OUTD / 'place.parquet').as_posix()}')""")
    print(f"cmp.place {con.execute('SELECT count(*) FROM cmp.place').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
