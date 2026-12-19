"""The overnight run's summary (tools/nn/overnight.sh): paired per-race differences of the final model's log-loss
(nats per race; positive = the variant is better), per test year and pooled, with 95% intervals and years won; the
direct checks (log P(winner), and for the Plackett-Luce variant log P(2nd | winner)). Whatever has not finished is
listed as missing. Writes outputs/reports/nn/overnight/summary.md (and summary.json).
  python tools/nn/overnight_summary.py"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NN = ROOT / "outputs" / "reports" / "nn"
OUT = NN / "overnight"
F = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
BEST = f"{F}+PLW+SEG+REC"
YRS = {"wf": (2018, 2019), "panel": (2017, 2018, 2019)}

# (question, variant (tag dir, cell), base (tag dir, cell))
PAIRS = [
    ("Seed noise: seed 1 - seed 0", ("gru_s1", f"{BEST}+NNH"), ("gru", f"{BEST}+NNH")),
    ("Seed average (0+1) - seed 0", ("gru2s", f"{BEST}+NNH"), ("gru", f"{BEST}+NNH")),
    ("Plackett-Luce top 3 - win cross-entropy", ("gru_pl3", f"{BEST}+NNH"), ("gru", f"{BEST}+NNH")),
    ("Fresher indices, expanding - 2015-16 fit", ("gru", f"{F}+PSRE"), ("gru", BEST)),
    ("Fresher indices, rolling 2 years - 2015-16 fit", ("gru", f"{F}+PSRR"), ("gru", BEST)),
    ("Expanding + NNH - 2015-16 fit + NNH", ("gru", f"{F}+PSRE+NNH"), ("gru", f"{BEST}+NNH")),
    ("Rolling + NNH - 2015-16 fit + NNH", ("gru", f"{F}+PSRR+NNH"), ("gru", f"{BEST}+NNH")),
    ("No dog embedding - seed 0", ("gru_nodog", f"{BEST}+NNH"), ("gru", f"{BEST}+NNH")),
    ("No dog, seed 1 - no dog, seed 0", ("gru_nodog_s1", f"{BEST}+NNH"), ("gru_nodog", f"{BEST}+NNH")),
    ("No dog, 2-seed average - seed 0", ("gru_nodog2s", f"{BEST}+NNH"), ("gru", f"{BEST}+NNH")),
    ("No dog, 2-seed average - 2-seed average", ("gru_nodog2s", f"{BEST}+NNH"), ("gru2s", f"{BEST}+NNH")),
]


def arr(tag, cell, model, kind, y):
    p = NN / f"scores_{tag}" / f"{kind}__{cell}__{model}__{y}.npy"
    return np.load(p) if p.exists() else None


def pair(var, base, model, kind):
    rows, all_d = {}, []
    for y in YRS[kind]:
        a, b = arr(*var, model, kind, y), arr(*base, model, kind, y)
        if a is None or b is None:
            return None
        d = a - b
        all_d.append(d)
        rows[y] = (d.mean(), 1.96 * d.std(ddof=1) / np.sqrt(len(d)))
    d = np.concatenate(all_d)
    won = sum(v[0] > 0 for v in rows.values())
    return {"by_year": rows, "pooled": (d.mean(), 1.96 * d.std(ddof=1) / np.sqrt(len(d))), "won": won,
            "n": len(rows)}


def fmt(r):
    if r is None:
        return "missing"
    m, h = r["pooled"]
    yy = ", ".join(f"{y} {v[0]:+.4f}" for y, v in r["by_year"].items())
    return f"{m:+.4f} ({m - h:+.4f} to {m + h:+.4f}), {r['won']}/{r['n']}; {yy}"


def second_given_winner(tag):
    """log P(2nd | winner) per race from the NN's P(win) (Plackett-Luce / Harville), races with a unique 1st and
    2nd among those who took part; by year."""
    pq = NN / f"nn_{tag}.parquet"
    if not pq.exists():
        return None
    T = pd.read_parquet(NN / "data" / "targets.parquet", columns=["race_id", "runner_id", "year", "key", "took"])
    d = T.merge(pd.read_parquet(pq, columns=["race_id", "runner_id", "nn__win_p"]), on=["race_id", "runner_id"])
    d = d[d["took"].fillna(False).astype(bool)]
    d["p"] = d["nn__win_p"] / d.groupby("race_id")["nn__win_p"].transform("sum")
    c1 = d.groupby("race_id")["key"].transform(lambda k: (k == 1).sum())
    c2 = d.groupby("race_id")["key"].transform(lambda k: (k == 2).sum())
    d = d[(c1 == 1) & (c2 == 1)]
    p1 = d[d["key"] == 1].set_index("race_id")["p"]
    p2 = d[d["key"] == 2].set_index("race_id")["p"]
    yr = d[d["key"] == 1].set_index("race_id")["year"]
    ll = np.log(p2 / (1 - p1).clip(1e-9))
    return {int(y): float(v) for y, v in ll.groupby(yr).mean().items()} | {"all": float(ll.mean())}


def direct(tag):
    p = NN / f"direct_{tag}.json"
    return json.loads(p.read_text()) if p.exists() else None


def main():
    lines = ["# Overnight run: the optimal report's open points", "",
             "Paired per-race gain in nats per race (variant minus base; positive = better), pooled with a 95% "
             "interval, years won, then each year. wf = walk-forward (2018, 2019), panel = leave one year out.", ""]
    res = {}
    for kind in ("wf", "panel"):
        lines += [f"## {'Walk-forward' if kind == 'wf' else 'Panel'}", "", "| Question | clogit | LightGBM |",
                  "|---|---|---|"]
        for q, var, base in PAIRS:
            r = {m: pair(var, base, m, kind) for m in ("clogit", "lgbm")}
            res[f"{kind}|{q}"] = r
            lines.append(f"| {q} | {fmt(r['clogit'])} | {fmt(r['lgbm'])} |")
        lines.append("")
    lines += ["## Direct: log P(winner) per race of the network's P(win)", "",
              "| Variant | 2017 | 2018 | 2019 |", "|---|---|---|---|"]
    for tag, name in (("gru", "GRU seed 0"), ("gru_s1", "GRU seed 1"), ("gru2s", "seed average"),
                      ("gru_pl3", "Plackett-Luce top 3"), ("gru_nodog", "no dog embedding"), ("gru_nodog_s1", "no dog, seed 1"),
                      ("gru_nodog2s", "no dog, seed average"),
                      ("gru_notrn", "no trainer embedding (2019 only)")):
        d = direct(tag)
        res[f"direct|{tag}"] = d
        if d is None:
            lines.append(f"| {name} | missing | | |")
            continue
        by = d["by_year"]
        lines.append(f"| {name} | " + " | ".join(f"{by[str(y)]['NN']:.5f}" if str(y) in by else "" for y in
                                                (2017, 2018, 2019)) + " |")
    lines += ["", "Yardstick for the ablations: the seed 1 - seed 0 gap on 2019 in the same row set.", "",
              "## Direct: log P(2nd | winner) per race (Plackett-Luce from the network's P(win))", ""]
    for tag in ("gru", "gru_pl3"):
        s = second_given_winner(tag)
        res[f"second|{tag}"] = s
        lines.append(f"- {tag}: " + ("missing" if s is None else ", ".join(f"{k} {v:.5f}" for k, v in s.items())))
    rf = ROOT / "outputs" / "reports" / "refit" / "refit.json"
    if rf.exists():
        r = json.loads(rf.read_text())
        lines += ["", "## Refit direct check (log P(winner) per race)", "",
                  f"2015-2016 window against the stored indices: {r['check_2015_2016']}", ""]
        for y, v in r["direct"].items():
            lines.append(f"- {y}: " + ", ".join(f"{k} {x:.5f}" for k, x in v.items()))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, default=float))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
