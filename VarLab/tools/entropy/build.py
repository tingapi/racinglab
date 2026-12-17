"""Builds cmp.entropy: E15 prototype field concentration (ent__*) for every declared race entry (tools/entropy).
  python tools/entropy/build.py fit     (read-only store) -> outputs/reports/entropy/{entropy.parquet, entropy.json}
  python tools/entropy/build.py load    -> cmp.entropy
fit: the features (no settings to fit) and the direct check on 2017-2019 races with one winner: by decile of each
source's normalised entropy, the realised log-loss of the winner, -ln p(winner), against the entropy (they agree when
the source is calibrated: entropy is then the expected log-loss), and the market's log-loss edge over E9 by decile of
KL(market || E9)."""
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
import entropy as E  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "entropy"
DB = ROOT / "outputs" / "varlab.duckdb"


def fit():
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    d = E.load(con)
    print(f"{len(d['race_id']):,} entries ({time.time() - t0:.0f} s)", flush=True)
    ids, f = E.features(d)
    out = pd.DataFrame({**ids, **{k: np.asarray(v, np.float32) for k, v in f.items()}})
    out.to_parquet(OUTD / "entropy.parquet", index=False)
    cover = {k: round(float(np.isfinite(v).mean()), 4) for k, v in f.items()}
    for k, v in f.items():
        print(f"  {k:20s} cover {cover[k]:.3f}  mean {np.nanmean(v):9.4f}  sd {np.nanstd(v):8.4f}", flush=True)
    direct = check(con, d, f)
    (OUTD / "entropy.json").write_text(json.dumps({"coverage": cover, "direct": direct,
                                                   "seconds": round(time.time() - t0)}, indent=1))
    print(f"done ({time.time() - t0:.0f} s)", flush=True)


def check(con, d, f):
    """2017-2019 races with exactly one winner that ran: realised log-loss vs entropy by decile."""
    w = con.execute("""SELECT race_id, runner_id, 1 AS won FROM canon.event
                       WHERE race_kind = 'race' AND race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31'
                         AND entry_status = 'ran' AND finish_pos = 1
                         AND race_id IN (SELECT race_id FROM canon.event WHERE entry_status = 'ran' AND finish_pos = 1
                                         GROUP BY 1 HAVING count(*) = 1)""").df()
    k = pd.DataFrame({"race_id": d["race_id"], "runner_id": d["runner_id"]})
    won = k.merge(w, on=["race_id", "runner_id"], how="left")["won"].fillna(0).to_numpy() == 1
    res = {}
    for x, name in (("s", "E9 P(fastest)"), ("e", "E10 P(leads)"), ("m", "Betfair m060")):
        # the winner's normalised p = ratio x pmax
        p = f[f"ent__{x}_ratio"] * f[f"ent__{x}_pmax"]
        m = won & np.isfinite(p) & np.isfinite(f[f"ent__{x}_hn"])
        ll, h, hn = -np.log(np.maximum(p[m], E.TINY)), f[f"ent__{x}_h"][m], f[f"ent__{x}_hn"][m]
        q = pd.qcut(pd.Series(hn).rank(method="first"), 10, labels=False).to_numpy()
        rows = [{"decile": int(i), "hn": float(hn[q == i].mean()), "entropy": float(h[q == i].mean()),
                 "logloss": float(ll[q == i].mean())} for i in range(10)]
        res[x] = {"source": name, "races": int(m.sum()), "entropy": float(h.mean()), "logloss": float(ll.mean()),
                  "corr_h_ll": float(np.corrcoef(h, ll)[0, 1]), "deciles": rows}
        print(f"{name}: {m.sum():,} races, mean entropy {h.mean():.4f}, mean winner log-loss {ll.mean():.4f}",
              flush=True)
        print("  by decile of normalised entropy, entropy / log-loss: " +
              ", ".join(f"{r['entropy']:.3f}/{r['logloss']:.3f}" for r in rows), flush=True)
    # where the market and E9 disagree: the market's edge (E9 log-loss - market log-loss) by decile of KL
    ps = f["ent__s_ratio"] * f["ent__s_pmax"]
    pm = f["ent__m_ratio"] * f["ent__m_pmax"]
    kl = f["ent__ms_kl"]
    m = won & np.isfinite(ps) & np.isfinite(pm) & np.isfinite(kl)
    edge = np.log(np.maximum(pm[m], E.TINY)) - np.log(np.maximum(ps[m], E.TINY))
    q = pd.qcut(pd.Series(kl[m]).rank(method="first"), 10, labels=False).to_numpy()
    rows = [{"decile": int(i), "kl": float(kl[m][q == i].mean()), "edge": float(edge[q == i].mean())}
            for i in range(10)]
    res["ms"] = {"races": int(m.sum()), "deciles": rows}
    print(f"market edge over E9 (ln p_m - ln p_s of the winner; E9 on all declared) by decile of KL, "
          f"{m.sum():,} races: " + ", ".join(f"{r['kl']:.3f}:{r['edge']:+.3f}" for r in rows), flush=True)
    return res


def load():
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"CREATE OR REPLACE TABLE cmp.entropy AS SELECT * FROM "
                f"read_parquet('{(OUTD / 'entropy.parquet').as_posix()}')")
    print(f"cmp.entropy {con.execute('SELECT count(*) FROM cmp.entropy').fetchall()[0][0]:,} rows")


if __name__ == "__main__":
    fit() if sys.argv[1] == "fit" else load()
