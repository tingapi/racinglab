"""Trouble-corrected ("net") speed figure from VarLab's own comment parse (COMMENTS_COMPARISON verdict, step 3).

  fig = a[dog x quarter] + trap x track + sum_L b_L x_L + breaks + line + e      clean runs, 2014-2016 only
x_L = severity-weighted count of trouble tokens of type L in the run's comment (VarLab cmt.token: weight 1, 2 if
"badly", 3 if "very badly"). The dog x quarter effect (ability at the time) is removed exactly by demeaning. Only
the trouble terms make up the time lost: lost = -sum_L b_L x_L; net = fig + lost. Breaks and running line are
controls (how a dog leaves the traps is part of its ability). Coefficients fitted once on 2014-2016, so 2017 on
is out of sample.
Writes cmp.net_feat (v_net__* five forms, v_lost__hl30d / hl120d) and outputs/reports/speed_v2_net.json.
Usage: python tools/speed_v2/net.py [figure variant, default from argv: base]
"""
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
import variants as V  # noqa: E402

TROUBLE = ("crowded", "crowded_mild", "bumped", "checked", "baulked", "stumbled", "impeded", "struck_rail",
           "knocked_over", "forced_wide", "awkward", "interfered")
BREAKS = ("slow", "vslow", "missed", "quick", "vquick", "moderate")
FIT = ("2014-01-01", "2016-12-31")


def events(con):
    return con.execute(f"""
        WITH u AS (SELECT race_id, runner_id, trim(unnest(string_split(comment_raw, ','))) AS token
                   FROM canon.event WHERE comment_raw IS NOT NULL AND race_date <= DATE '{V.TO}')
        SELECT u.race_id, u.runner_id,
               {", ".join(f"sum(CASE WHEN k.cat = 'trouble' AND k.label = '{L}' THEN 1 + coalesce(k.badly::INT, 0)"
                          f" + coalesce((k.badly AND k.very)::INT, 0) ELSE 0 END) AS tr_{L}" for L in TROUBLE)},
               {", ".join(f"max(CASE WHEN k.cat = 'break' AND k.label = '{B}' THEN 1 ELSE 0 END) AS brk_{B}"
                          for B in BREAKS)},
               avg(CASE k.line_end WHEN 'rails' THEN 0.0 WHEN 'middle' THEN 1.0 WHEN 'wide' THEN 2.0 END)
                   FILTER (WHERE k.cat = 'line') AS line_end
        FROM u JOIN cmt.token k USING (token) GROUP BY 1, 2""").df()


def main():
    variant = sys.argv[1] if len(sys.argv) > 1 else "base"
    t0 = time.time()
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"))
    d = V.load(con)
    fig = con.execute(f"SELECT race_id, runner_id, fig_{variant} AS fig, fig_clean IS NOT NULL AS clean "
                      "FROM cmp.spv_run").df()
    ev = events(con)
    st = con.execute(f"SELECT race_id, runner_id, start_pos FROM canon.event WHERE race_date <= DATE '{V.TO}'").df()
    d = d.merge(fig, on=["race_id", "runner_id"], how="left").merge(ev, on=["race_id", "runner_id"], how="left") \
         .merge(st, on=["race_id", "runner_id"], how="left")
    d = d.sort_values(["runner_id", "day", "race_id"]).reset_index(drop=True)
    trc = [f"tr_{L}" for L in TROUBLE]
    brc = [f"brk_{B}" for B in BREAKS]
    d[trc + brc] = d[trc + brc].fillna(0.0)
    # ---- fit on clean runs of 2014-2016
    x = d[(d.race_date >= FIT[0]) & (d.race_date <= FIT[1]) & d.clean.fillna(False) & d.fig.notna()
          & d.start_pos.between(1, 8)].copy()
    x["line_wide"] = (x.line_end >= 1.5).astype(float)
    x["line_none"] = x.line_end.isna().astype(float)
    x["grp"] = x.runner_id.astype(np.int64) * 100 + (x.race_date.dt.year - 2000) * 4 + (x.race_date.dt.month - 1) // 3
    x = x[x.groupby("grp").grp.transform("size") >= 2]
    cols = trc + brc + ["line_wide", "line_none"]
    tt = pd.get_dummies(x.venue_id.astype(np.int64) * 10 + x.start_pos.astype(np.int64), prefix="tt",
                        drop_first=True, dtype=float)
    X = pd.concat([x[cols].astype(float), tt], axis=1)
    g = x.grp.to_numpy()
    Xd = (X - X.groupby(g).transform("mean")).to_numpy()
    yd = (x.fig - x.fig.groupby(g).transform("mean")).to_numpy()
    b, *_ = np.linalg.lstsq(Xd, yd, rcond=None)
    coef = {c: float(v) for c, v in zip(cols, b[:len(cols)])}
    print(f"fit on {len(x):,} clean runs ({time.time() - t0:.0f} s): "
          + ", ".join(f"{k} {v:+.2f}" for k, v in coef.items()), flush=True)
    # ---- net figure and its forms
    lost = -sum(coef[c] * d[c].to_numpy(float) for c in trc)
    figv = d.fig.where(d.clean.fillna(False)).to_numpy(float)
    net = figv + lost
    lost = np.where(np.isfinite(figv), lost, np.nan)
    dog, day = d.runner_id.to_numpy(), d.day.to_numpy()
    out = {"race_id": d.race_id.to_numpy(), "runner_id": dog,
           "v_net__hl30d": V.day_mean(dog, day, net, 30)[0], "v_net__hl120d": V.day_mean(dog, day, net, 120)[0],
           "v_net__hl2r": V.run_mean(dog, day, net, 2)}
    out["v_net__lst1"], out["v_net__best6"] = V.prev_last_best(dog, day, net)
    out["v_lost__hl30d"] = V.day_mean(dog, day, lost, 30)[0]
    out["v_lost__hl120d"] = V.day_mean(dog, day, lost, 120)[0]
    o = pd.DataFrame(out)[((d.race_kind == "race") & (d.race_date >= "2017-01-01")).to_numpy()]
    con.register("o", o)
    con.execute("CREATE OR REPLACE TABLE cmp.net_feat AS SELECT * FROM o")
    (ROOT / "outputs" / "reports" / "speed_v2_net.json").write_text(json.dumps(
        {"variant": variant, "fit_runs": int(len(x)), "coef": coef,
         "lost_share_runs": float(np.mean(np.nan_to_num(lost) > 0))}, indent=1))
    print(f"cmp.net_feat {len(o):,} rows ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
