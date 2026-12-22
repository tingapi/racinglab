"""Collateral form (tools/collateral/model.py): settings grid on 2016, then daily solves for every race of 2017-2019.
Reads the live store read-only (meas.feat: E9's clean-run figure, races only; canon.event: the target entries).
  python -u tools/collateral/build.py time [--days 30]     time daily solves (warm-started) from 2017-01-01
  python -u tools/collateral/build.py grid                 q / s2 and P0 / s2 by the 2016 one-week-ahead error
  python -u tools/collateral/build.py build                daily 2017-2019 -> outputs/reports/collateral/cf.parquet
Settings (grid, 2016 only: the project rule fits once before the evaluation years) are written to settings.json."""
import argparse
import itertools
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
sys.path.insert(0, str(HERE))
import model as M  # noqa: E402
from varlab.features import e1, e9  # noqa: E402

DB = ROOT / "outputs" / "varlab.duckdb"
OUTD = ROOT / "outputs" / "reports" / "collateral"
DATA_FROM, DATA_TO = "2014-01-01", "2019-12-31"
GRID_YEAR = ("2016-01-04", "2016-12-31")          # Mondays of 2016
Q0, P00 = e9.PARAMS["q"] / e9.PARAMS["s2"], e9.PARAMS["P0"] / e9.PARAMS["s2"]   # E9's ratios as the centre
DAY = lambda s: int((np.datetime64(s) - np.datetime64("2000-01-01")).astype(int))  # noqa: E731  (e1.DAY0 = 2000-01-01)


def load():
    con = duckdb.connect(str(DB), read_only=True)
    assert "DATE '2000-01-01'" in e1.DAY0
    runs = con.execute(f"""
        SELECT runner_id, (race_date - {e1.DAY0})::BIGINT AS day, race_id, x FROM (
            SELECT runner_id, race_date, race_id, race_kind, {e9._x_sql()} AS x FROM meas.feat
            WHERE race_date BETWEEN DATE '{DATA_FROM}' AND DATE '{DATA_TO}')
        WHERE race_kind = 'race' AND x IS NOT NULL""").fetchnumpy()
    tg = con.execute(f"""
        SELECT race_id, runner_id, (race_date - {e1.DAY0})::BIGINT AS day FROM canon.event
        WHERE race_kind = 'race' AND race_date BETWEEN DATE '2017-01-01' AND DATE '{DATA_TO}'
        ORDER BY day, race_id, runner_id""").df()
    con.close()
    D = M.Data(np.asarray(runs["runner_id"]), np.asarray(runs["day"]), np.asarray(runs["race_id"]),
               np.asarray(runs["x"]))
    print(f"runs {len(D.y):,}, states {D.n_states:,}, races {D.n_races:,}, dogs {len(D.dogs):,}; "
          f"targets {len(tg):,}", flush=True)
    return D, tg


def grid(D, q_mults=(0.25, 0.5, 1, 2, 4), p0_mults=(0.5, 1, 2)):
    """One-week-ahead error of within-race-centred figures, 2016: solve on runs before Monday, rate every clean runner
    of that week as at the Monday. Returns rows (q_r, p0_r, mse, s2 estimate)."""
    mondays = np.arange(DAY(GRID_YEAR[0]), DAY(GRID_YEAR[1]) + 1, 7)
    cnt = M.state_counts(D)
    out = []
    for qm, pm in itertools.product(q_mults, p0_mults):
        q_r, p0_r = Q0 * qm, P00 * pm
        D.a[:] = 0.0
        D.b[:] = M.B_MEAN
        se, n, vsum, t0, its = 0.0, 0, 0.0, time.time(), 0
        for mo in mondays:
            it, _ = M.solve(D, mo - M.WINDOW, mo, q_r, p0_r, rtol=1e-6)
            its += it
            o = np.nonzero((D.day >= mo) & (D.day < mo + 7))[0]
            mu, sd, _, _, _ = M.targets(D, cnt, D.dog[o], mo, q_r, p0_r, 1.0)
            df = pd.DataFrame({"r": D.race[o], "y": D.y[o], "mu": mu, "v": sd ** 2})
            g = df.groupby("r")
            k = g["y"].transform("size")
            df = df[k >= 2]
            k = k[k >= 2]
            e = (df.y - g["y"].transform("mean")[df.index]) - (df.mu - g["mu"].transform("mean")[df.index])
            se += float((e ** 2 * k / (k - 1)).sum())
            n += len(e)
            vsum += float(df.v.sum())
        mse, V = se / n, vsum / n
        s2 = mse / (1 + V)        # E[e^2 n/(n-1)] ~ s2 (1 + state variance at s2 = 1)
        out.append({"q_mult": qm, "p0_mult": pm, "q_r": q_r, "p0_r": p0_r, "mse": mse, "s2": s2, "obs": n,
                    "cg_iters": its})
        print(f"q x{qm:<4} P0 x{pm:<3}: mse {mse:.5f}, s2 {s2:.4f} over {n:,} runs ({its} CG iterations, "
              f"{time.time() - t0:.0f}s)", flush=True)
    return out


def daily(D, tg, q_r, p0_r, s2, days=None, log_every=30):
    """Daily solves; per target the CF columns. With `days`, only that many days (timing)."""
    cnt = M.state_counts(D)
    tday = tg["day"].to_numpy()
    udays = np.unique(tday)
    if days:
        udays = udays[:days]
    # warm up: one solve the day before the first target day
    t0 = time.time()
    it0, _ = M.solve(D, udays[0] - 1 - M.WINDOW, udays[0] - 1, q_r, p0_r)
    print(f"warm-up solve: {it0} CG iterations ({time.time() - t0:.1f}s)", flush=True)
    res, t0, its = [], time.time(), []
    for k, d in enumerate(udays):
        it, _ = M.solve(D, d - M.WINDOW, d, q_r, p0_r)
        its.append(it)
        sl = tg.iloc[np.searchsorted(tday, d):np.searchsorted(tday, d, "right")]
        mu, sd, nrun, nmeet, dd = M.targets(D, cnt, sl["runner_id"].to_numpy(), d, q_r, p0_r, s2)
        res.append(pd.DataFrame({"race_id": sl["race_id"].to_numpy(), "runner_id": sl["runner_id"].to_numpy(),
                                 "cf__mu": mu, "cf__sd": sd, "cf__n_runs": nrun, "cf__n_meet": nmeet,
                                 "cf__days": dd}))
        if (k + 1) % log_every == 0 or k + 1 == len(udays):
            el = time.time() - t0
            print(f"{k + 1}/{len(udays)} days, {np.mean(its[-log_every:]):.0f} CG iterations a day, {el:.0f}s "
                  f"(about {el / (k + 1) * (len(udays) - k - 1) / 60:.0f} min left)", flush=True)
    f = pd.concat(res, ignore_index=True).sort_values(["race_id", "runner_id"], ignore_index=True)
    race = f["race_id"].to_numpy()
    g = f.groupby("race_id")["cf__mu"]
    sdw = g.transform(lambda v: v.std(ddof=0)).to_numpy()
    f["cf__z"] = np.where(sdw > 0, (f["cf__mu"] - g.transform("mean")) / np.where(sdw > 0, sdw, 1), 0.0)
    f["cf__gap"] = f["cf__mu"] - g.transform("max")
    f["cf__p_best"] = M.p_best(race, f["cf__mu"].to_numpy(), f["cf__sd"].to_numpy(), s2)
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["time", "grid", "build"])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--q", nargs="*", type=float, help="grid: multiples of E9's q / s2")
    ap.add_argument("--p0", nargs="*", type=float, help="grid: multiples of E9's P0 / s2")
    a = ap.parse_args()
    OUTD.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    D, tg = load()
    print(f"loaded ({time.time() - t0:.0f}s)", flush=True)
    if a.cmd == "time":
        daily(D, tg, Q0, P00, e9.PARAMS["s2"], days=a.days, log_every=5)
    elif a.cmd == "grid":
        old = json.loads((OUTD / "settings.json").read_text())["grid"] if (OUTD / "settings.json").exists() else []
        rows = old + grid(D, *([a.q] if a.q else []), *([a.p0] if a.p0 else []))
        best = min(rows, key=lambda r: r["mse"])
        (OUTD / "settings.json").write_text(json.dumps({"best": best, "grid": rows}, indent=1))
        print(f"best: q / s2 {best['q_r']:.5f} (x{best['q_mult']}), P0 / s2 {best['p0_r']:.3f} (x{best['p0_mult']}), "
              f"s2 {best['s2']:.4f}", flush=True)
    else:
        s = json.loads((OUTD / "settings.json").read_text())["best"]
        f = daily(D, tg, s["q_r"], s["p0_r"], s["s2"])
        f.to_parquet(OUTD / "cf.parquet", index=False)
        print(f"cf.parquet: {len(f):,} rows; missing mu (no run in the window) {np.isnan(f['cf__days']).mean():.2%}",
              flush=True)
        print(f.describe().round(3).to_string(), flush=True)
    print(f"done in {time.time() - t0:,.0f}s", flush=True)


if __name__ == "__main__":
    main()
