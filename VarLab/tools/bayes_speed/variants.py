"""Two trouble-aware variants of the Bayesian speed rating (varlab.features.e9), built into cmp.bayes_var:
  bn  the filter reads the trouble-corrected figure speed_par_net (= speed_par + trouble_lost) instead of speed_par
  bt  the raw figure, but a run's noise variance is scaled by (1 + gamma x trouble_lost): troubled runs move the
      rating less (gamma fitted with the other settings)
Each variant's filter settings are fitted on 2015-2016 clean runs (predictive likelihood, as e9.fit) and its outcome
spread lam on 2015-2016 winners (as e9.fit_outcome, tau 0). Settings to outputs/reports/bayes_variants.json.
Usage: python tools/bayes_speed/variants.py"""
import json
import math
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab.features import e1, e9  # noqa: E402

OUT = ROOT / "outputs" / "reports" / "bayes_variants.json"


def load(con):
    off = " ".join(f"WHEN {k} THEN {v}" for k, v in e1.TRIAL_SPEED_PAR_OFFSET.items())
    adj = f"CASE WHEN race_kind = 'race' THEN 0 ELSE CASE least(n_took_part, 3) {off} ELSE 0 END END"
    d = con.execute(f"""
        SELECT source, race_id, runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_date, x_raw, x_net, lost,
               trial, target
        FROM (SELECT source, race_id, runner_id, race_date, event_seq,
                     CASE WHEN coalesce(clean_run, FALSE) AND speed_par IS NOT NULL THEN speed_par + {adj} END AS x_raw,
                     CASE WHEN coalesce(clean_run, FALSE) AND speed_par IS NOT NULL
                          THEN coalesce(speed_par_net, speed_par) + {adj} END AS x_net,
                     greatest(coalesce(trouble_lost, 0), 0) AS lost, (race_kind <> 'race') AS trial, FALSE AS target
              FROM meas.feat
              UNION ALL
              SELECT source, race_id, runner_id, race_date, event_seq, NULL, NULL, 0.0, FALSE, TRUE
              FROM canon.event WHERE race_kind = 'race')
        ORDER BY runner_id, race_date, event_seq, race_id, target""").fetchnumpy()
    out = {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.filled(0)) if np.ma.isMaskedArray(v) else v
           for k, v in d.items()}
    for k in ("x_raw", "x_net", "lost"):
        out[k] = np.asarray(out[k], np.float64)
    out["dog"], out["day"] = np.asarray(out["runner_id"], np.int64), np.asarray(out["day"], np.int64)
    out["trial"], out["target"] = np.asarray(out["trial"], bool), np.asarray(out["target"], bool)
    return out


def filt(d, x, p, gamma=0.0, fit=None):
    kappa = np.where(d["trial"], p["k_trl"], 1.0) * (1.0 + gamma * d["lost"])
    f = np.zeros(len(x), np.bool_) if fit is None else fit
    m, P, phi, n, ll, nf = e9._filter(d["dog"], d["day"], x, kappa, f, p["m0"], p["P0"], p["q"], p["s2"], p["nu0"])
    noise = phi * p["s2"]
    return {"mu": m, "sd_post": np.sqrt(P), "sd_noise": np.sqrt(noise), "sd_pred": np.sqrt(P + noise), "n_runs": n,
            "ll": ll, "n_fit": nf}


def fit(d, x, with_gamma):
    from scipy.optimize import minimize
    dates = d["race_date"].astype("datetime64[D]")
    mask = (dates >= np.datetime64(e9.FIT[0])) & (dates <= np.datetime64(e9.FIT[1]))
    names = list(e9.PARAMS) + (["gamma"] if with_gamma else [])
    start = dict(e9.PARAMS, gamma=0.5)

    def unpack(v):
        return {k: (v[i] if k == "m0" else math.exp(v[i])) for i, k in enumerate(names)}

    def nll(v):
        p = unpack(v)
        r = filt(d, x, p, p.get("gamma", 0.0), mask)
        return -r["ll"] / r["n_fit"]

    v0 = np.array([start[k] if k == "m0" else math.log(start[k]) for k in names])
    res = minimize(nll, v0, method="Nelder-Mead", options={"maxiter": 3000, "xatol": 1e-4, "fatol": 1e-7})
    return unpack(res.x), -res.fun


def fit_lam(con, d, r):
    """Outcome scale lam (tau 0) on 2015-2016 winners, as e9.fit_outcome."""
    from scipy.optimize import minimize_scalar
    i = np.flatnonzero(d["target"])
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    dates = d["race_date"][i].astype("datetime64[D]")
    i = i[(dates >= np.datetime64(e9.FIT[0])) & (dates <= np.datetime64(e9.FIT[1]))]
    res_ = con.execute(f"""SELECT race_id, entry_status IN ('ran', 'dnf', 'disqualified') AS took,
                           coalesce(entry_status = 'ran' AND finish_pos = 1, FALSE) AS won
                           FROM canon.event WHERE race_kind = 'race' AND race_date BETWEEN DATE '{e9.FIT[0]}'
                           AND DATE '{e9.FIT[1]}' ORDER BY race_id, runner_id""").fetchnumpy()
    assert (np.asarray(res_["race_id"]) == d["race_id"][i]).all()
    race, mu, sp = d["race_id"][i], r["mu"][i], r["sd_pred"][i]
    took, won = np.asarray(res_["took"], bool), np.asarray(res_["won"], float)
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    ok = np.repeat(np.add.reduceat(won, st) == 1, np.diff(np.append(st, len(race))))
    race, mu, sp, took, won = race[ok], mu[ok], sp[ok], took[ok], won[ok]
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])

    def nscore(lam):
        pw = e9.probabilities(race, mu, lam * sp)["bys__p_win"] * took
        return -float(np.mean(np.log(np.maximum(np.add.reduceat(pw * won, st), 1e-300) / np.add.reduceat(pw, st))))

    res = minimize_scalar(nscore, bounds=(1.0, 3.5), method="bounded", options={"xatol": 1e-3})
    return float(res.x), -float(res.fun)


def features(d, r, lam, prefix):
    i = np.flatnonzero(d["target"])
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    cols = {"race_id": d["race_id"][i], "runner_id": d["runner_id"][i]}
    for k in ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs"):
        cols[f"{prefix}__{k}"] = r[k][i]
    pr = e9.probabilities(cols["race_id"], cols[f"{prefix}__mu"], lam * cols[f"{prefix}__sd_pred"])
    cols.update({k.replace("bys__", f"{prefix}__"): v for k, v in pr.items()})
    return cols


def main():
    t0 = time.time()
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"))
    d = load(con)
    print(f"{len(d['x_raw']):,} rows", flush=True)
    info, table = {}, None
    for prefix, x, g in (("bn", d["x_net"], False), ("bt", d["x_raw"], True)):
        p, ll = fit(d, x, g)
        r = filt(d, x, p, p.get("gamma", 0.0))
        lam, lw = fit_lam(con, d, r)
        info[prefix] = {"params": p, "fit_loglik": ll, "lam": lam, "winner_loglik": lw}
        print(f"  {prefix}: loglik {ll:.5f}; " + ", ".join(f"{k} {v:.4g}" for k, v in p.items())
              + f"; lam {lam:.3f}, winner loglik {lw:.5f} ({time.time() - t0:.0f} s)", flush=True)
        cols = features(d, r, lam, prefix)
        if table is None:
            table = cols
        else:
            assert (table["race_id"] == cols["race_id"]).all()
            table.update({k: v for k, v in cols.items() if k.startswith(prefix)})
    con.register("bv", pa.table(table))
    con.execute("CREATE OR REPLACE TABLE cmp.bayes_var AS SELECT * FROM bv")
    info["seconds"] = round(time.time() - t0)
    OUT.write_text(json.dumps(info, indent=1))
    print(f"cmp.bayes_var {len(table['race_id']):,} rows ({info['seconds']} s)")


if __name__ == "__main__":
    main()
