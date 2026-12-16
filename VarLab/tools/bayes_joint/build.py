"""Builds cmp.bayes_joint: the joint pace + finish rating and simulated race features for every race entry
(tools/bayes_joint). Variants of the race features (jp_{v}__*):
  ind   the joint rating (correlations fitted), no first-bend interaction;
  int   the joint rating with the interaction (delta, pen fitted on 2015-2016);
  int0  E9 and E10 as they are (correlations 0) with the same interaction: what the correlations add.
Rating features (jp__*): mu_e, mu_s, sd_e, sd_s, corr (predictive), post_corr, style (early less whole-run, each
against the declared field's mean).
  python tools/bayes_joint/build.py fit     (read-only store) -> outputs/reports/bayes_joint/{joint.parquet, joint.json}
  python tools/bayes_joint/build.py load    -> cmp.bayes_joint"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import joint as J  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes_joint"
DB = ROOT / "outputs" / "varlab.duckdb"
RACE = ("p_win", "log_p_win", "p_top3", "p_lead", "p_crowded", "e_early_pos", "e_fin_pos", "trouble_cost")


def _dev(race, x):
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    return x - np.repeat(np.add.reduceat(x, st) / sz, sz)


def race_features(race, sub, trap, inter, v, draws=J.DRAWS):
    o = J.simulate(race, sub, trap, inter, draws)
    o["log_p_win"] = np.log(np.maximum(o["p_win"], 0.5 / draws))
    o["trouble_cost"] = o["p_win_clean"] - o["p_win"]
    return {f"jp_{v}__{k}": o[k] for k in RACE}


def features(d, rho, inter, race_ids=None, draws=J.DRAWS):
    i = J.targets(d)
    if race_ids is not None:
        i = i[np.isin(d["race_id"][i], race_ids)]
    race, trap = d["race_id"][i], d["trap"][i]
    r = J.run(d, rho)
    sub = {k: v[i] for k, v in r.items() if isinstance(v, np.ndarray)}
    out = {f"jp__{k}": sub[k] for k in ("mu_e", "mu_s", "sd_e", "sd_s", "corr", "post_corr")}
    out["jp__style"] = _dev(race, sub["mu_e"]) - _dev(race, sub["mu_s"])
    out.update(race_features(race, sub, trap, {"delta": 0.0, "pen": 0.0, "pc": 0.0}, "ind", draws))
    out.update(race_features(race, sub, trap, inter, "int", draws))
    r0 = J.run(d, (0.0, 0.0, 0.0))
    sub0 = {k: v[i] for k, v in r0.items() if isinstance(v, np.ndarray)}
    out.update(race_features(race, sub0, trap, inter, "int0", draws))
    return {"race_id": race, "runner_id": d["runner_id"][i]}, out


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    d = J.load(con)
    print(f"{len(d['dog']):,} rows ({time.time() - t0:.0f} s)", flush=True)
    rho, info = J.fit(d)
    print(f"  ({time.time() - t0:.0f} s)", flush=True)
    r = J.run(d, rho)
    inter, iinfo = J.fit_inter(con, d, r)
    print(f"  ({time.time() - t0:.0f} s)", flush=True)
    ids, feats = features(d, rho, inter)
    out = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in feats.items()}})
    out.to_parquet(OUTD / "joint.parquet", index=False)
    # sanity: comment trouble early (tr_early) by simulated P(crowded), 2015-2016
    tr = con.execute(f"""SELECT race_id, runner_id, tr_early::DOUBLE AS tr FROM meas.feat WHERE race_kind = 'race'
                         AND n_tokens > 0 AND race_date BETWEEN DATE '{J.FIT[0]}' AND DATE '{J.FIT[1]}'""").df()
    s = out.merge(tr, on=["race_id", "runner_id"])
    s["dec"] = pd.qcut(s["jp_int__p_crowded"].rank(method="first"), 10, labels=False)
    by = s.groupby("dec").agg(p_crowded=("jp_int__p_crowded", "mean"), tr_early=("tr", "mean")).round(4)
    print("tr_early by P(crowded) decile, 2015-2016:\n" + by.to_string(), flush=True)
    (OUTD / "joint.json").write_text(json.dumps({"rho": rho, "rating_fit": info, "inter": inter, "inter_fit": iinfo,
                                                 "tr_early_by_decile": by.reset_index().to_dict("records"),
                                                 "seconds": round(time.time() - t0)}, indent=1))
    print(f"{len(out):,} entries, {out.shape[1] - 2} features ({time.time() - t0:.0f} s)", flush=True)


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"CREATE OR REPLACE TABLE cmp.bayes_joint AS SELECT * FROM "
                f"read_parquet('{(OUTD / 'joint.parquet').as_posix()}')")
    print(f"cmp.bayes_joint {con.execute('SELECT count(*) FROM cmp.bayes_joint').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
