"""Features from the walk-forward predictions (tools/nn): per head (win, top half, bottom two, lead) the
probability, its log, z-score within the race, rank (1 = the highest) and gap to the race's top dog; the dog vector's
top PCs as z-scores within the race. Every 2017-2019 row comes from a fold that saw only earlier dates.
Writes outputs/reports/nn/nn.parquet, cmp.nn and scores/E.npy (panel rows; tools/place/compare.py's B.npy and
stack2's SEG / REC columns appended so BEST can be scored here). Then the direct check: log P(winner) per race of the
NN's P(win) against PLW, E9's p_win and Betfair m060, on races where all four are set.
  python tools/nn/features.py [--seed 0]
  variants: --tag notrn --suffix _notrn (every fold from fold_*_seed0_notrn); --tag seed1 --seeds 0 0 1 (2019 from
  seed 1); outputs nn_{tag}.parquet, cmp.nn_{tag}, scores_{tag}/, direct_{tag}.json
  --avg-seeds 0 1   the head probabilities averaged over those seeds per row (the PCs from the first seed)
  --folds 2019      only those folds: nn_{tag}.parquet and the direct check on their rows (no panel scores)"""
import argparse
import importlib.util
import json
import shutil
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTD = ROOT / "outputs" / "reports" / "nn"
DB = ROOT / "outputs" / "varlab.duckdb"
HEADS = ["win", "top_half", "bot2", "lead"]


def within(x, race):
    """z-score within the race, rank (1 = highest, average for ties) and gap to the race's maximum."""
    s = pd.Series(x).groupby(np.asarray(race))
    mu, sd = s.transform("mean").to_numpy(), s.transform(lambda v: v.std(ddof=0)).to_numpy()
    z = np.where(sd > 0, (x - mu) / np.where(sd > 0, sd, 1), 0.0)
    rank = s.rank(ascending=False, method="average").to_numpy()
    gap = x - s.transform("max").to_numpy()
    return z, rank, gap


def build_features(T, probs, pcs):
    race = T["race_id"].to_numpy()
    f = {}
    for j, h in enumerate(HEADS):
        p = probs[:, j].astype(np.float64)
        z, rank, gap = within(p, race)
        f.update({f"nn__{h}_p": p, f"nn__{h}_logp": np.log(np.clip(p, 1e-6, 1)), f"nn__{h}_z": z,
                  f"nn__{h}_rank": rank, f"nn__{h}_gap": gap})
    for j in range(pcs.shape[1]):
        f[f"nn__pc{j + 1}_z"] = within(pcs[:, j].astype(np.float64), race)[0]
    return pd.DataFrame({"race_id": race, "runner_id": T["runner_id"].to_numpy(), **f})


def _mod(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--seeds", nargs=3, type=int, help="per fold 2017 2018 2019 (overrides --seed)")
    ap.add_argument("--suffix", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--avg-seeds", nargs="+", type=int)
    ap.add_argument("--folds", nargs="+", type=int, default=[2017, 2018, 2019])
    a = ap.parse_args()
    seeds = a.seeds or [a.seed] * 3
    t = f"_{a.tag}" if a.tag else ""
    T = pd.read_parquet(OUTD / "data" / "targets.parquet")
    parts = []
    for fy, sd in zip((2017, 2018, 2019), seeds):
        if fy not in a.folds:
            continue
        zs = [np.load(OUTD / f"fold_{fy}_seed{q}{a.suffix}.npz") for q in (a.avg_seeds or [sd])]
        rows = zs[0]["rows"]
        assert all((z["rows"] == rows).all() for z in zs)
        assert (T["year"].to_numpy()[rows] == fy).all()
        probs = np.mean([z["probs"] for z in zs], 0)
        parts.append(build_features(T.iloc[rows].reset_index(drop=True), probs, zs[0]["pcs"]))
    out = pd.concat(parts, ignore_index=True)
    pq = OUTD / f"nn{t}.parquet"
    out.to_parquet(pq, index=False)
    cols = [c for c in out.columns if c.startswith("nn__")]
    if sorted(a.folds) != [2017, 2018, 2019]:
        con = duckdb.connect(str(DB), read_only=True)
        direct(out, T, con, t)
        return
    con = duckdb.connect(str(DB))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.execute(f"CREATE OR REPLACE TABLE cmp.nn{t} AS SELECT * FROM read_parquet('{pq.as_posix()}')")
    print(f"cmp.nn{t} {len(out):,} rows x {len(cols)} features", flush=True)
    # panel columns: NN, then stack2's SEG / REC (for BEST)
    CP = _mod("place_compare", ROOT / "tools" / "place" / "compare.py")
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").df()
    m = pk.merge(out, on=["race_id", "runner_id"], how="left")
    assert len(m) == len(pk) and m[cols].notna().all().all()
    s2 = ROOT / "outputs" / "reports" / "stack2" / "scores"
    E2, c2 = np.load(s2 / "E.npy"), json.loads((s2 / "ecols.json").read_text())
    keep = [i for i, n in enumerate(c2) if n.startswith(("seg__", "rec__"))]
    sc = OUTD / f"scores{t}"
    sc.mkdir(exist_ok=True)
    if t:   # the cells without NN are the same as the base run's: copied, so the pairs are exact
        for g in (OUTD / "scores").glob("*.npy"):
            if g.name.count("__") == 3 and not any(q.startswith("NN") for q in g.name.split("__")[1].split("+")):
                shutil.copy(g, sc / g.name)
    for n in ("B.npy", "cols.json"):
        shutil.copy(ROOT / "outputs" / "reports" / "place" / "scores" / n, sc / n)
    blocks, names = [m[cols].to_numpy(np.float32), E2[:, keep]], cols + [c2[i] for i in keep]
    rf = ROOT / "outputs" / "reports" / "refit" / "scores"
    if (rf / "E.npy").exists():     # tools/refit's fresher PLW / SEG / REC (same panel rows)
        blocks.append(np.load(rf / "E.npy"))
        names += json.loads((rf / "ecols.json").read_text())
    np.save(sc / "E.npy", np.hstack(blocks))
    (sc / "ecols.json").write_text(json.dumps(names))
    direct(out, T, con, t)


def direct(out, T, con, t):
    """log P(winner) per race of the NN's P(win) against PLW, E9 and Betfair m060 (races where all four are set)."""
    d = out.merge(T[["race_id", "runner_id", "year"]], on=["race_id", "runner_id"])
    y = pd.read_parquet(OUTD / "data" / "targets.parquet", columns=["race_id", "runner_id"]).assign(
        y=np.load(OUTD / "data" / "outcomes.npy")[:, 0])
    d = d.merge(y, on=["race_id", "runner_id"])
    d = d.merge(con.execute("SELECT race_id, runner_id, plc__win_p FROM cmp.place").df(), on=["race_id", "runner_id"],
                how="left")
    d = d.merge(con.execute("SELECT race_id, runner_id, bys__p_win FROM feat.bayes_speed").df(),
                on=["race_id", "runner_id"], how="left")
    d = d.merge(con.execute("SELECT race_id, runner_id, mkt__p_mid FROM feat.mkt_m060").df(),
                on=["race_id", "runner_id"], how="left")
    con.close()
    took = d["y"].notna()
    srcs = {"NN": "nn__win_p", "PLW": "plc__win_p", "E9": "bys__p_win", "Betfair m060": "mkt__p_mid"}
    g = d[took].groupby("race_id")
    okr = g.apply(lambda q: bool(q["y"].sum() > 0 and all(q[c].notna().all() and (q[c] > 0).all()
                                                          for c in srcs.values())), include_groups=False)
    dd = d[took & d["race_id"].isin(okr[okr].index)]
    res = {"races": int(dd["race_id"].nunique())}
    for n, c in srcs.items():
        p = dd[c] / dd.groupby("race_id")[c].transform("sum")          # renormalised over those who took part
        res[n] = float((dd["y"] * np.log(p.clip(1e-9))).groupby(dd["race_id"]).sum().mean())
    by_year = {}
    for yr, q in dd.groupby("year"):
        by_year[int(yr)] = {n: float((q["y"] * np.log((q[c] / q.groupby("race_id")[c].transform("sum")).clip(1e-9)))
                                     .groupby(q["race_id"]).sum().mean()) for n, c in srcs.items()}
    res["by_year"] = by_year
    (OUTD / f"direct{t}.json").write_text(json.dumps(res, indent=1))
    print(f"direct, {res['races']:,} races (2017-2019, all four set): log P(winner) per race " +
          ", ".join(f"{n} {res[n]:.5f}" for n in srcs), flush=True)
    for yr, v in by_year.items():
        print(f"  {yr}: " + ", ".join(f"{n} {x:.5f}" for n, x in v.items()), flush=True)


if __name__ == "__main__":
    main()
