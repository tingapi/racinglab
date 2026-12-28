"""Prior weight (shrinkage) and half-lives (docs/PLAN_GROUPS.md, part d).

Shrinkage: every decayed mean is (sum + k x prior) / (weight + k), the prior being the parent key's mean (or a fixed
warm-up value for the runner key), k = e1.SHRINK_K = 3 runs for every measure. The 30 history columns of the step-6
base (E1 hist_rnr 24, hist_speed_par 6) are rebuilt at other k with E1's own groups and swapped in:
  K0 K1 K3 (control: equals the store) K6 K10, and KEB: k per measure fitted on 2015-2016 (empirical Bayes, method of
  moments over dogs with 5+ races: k = within-dog run variance / between-dog variance of the true means), each
  measure taking the grid value nearest its fit.
Half-lives: on the runner key, NFP and speed vs par at a short and a long half-life with their difference (6 columns,
k 3), added to K3: HL_7_365, HL_14_120, HL_30_365, HL_60_ALL, HL_4R_ALL.
The combination (the best k with the best pair) is a second step, once these are scored: KEB_HL_60_ALL.
As-at: E1's own groups and stream (days < D); k and the fitted values are constants (2015-2016).

  python -u tools/groups/shrink.py fit | features | asat | panel | run | summary
"""
import argparse
import dataclasses
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

sys.path.insert(0, str(H.ROOT / "src"))
from varlab import asat, canonical, config  # noqa: E402
from varlab.features import e1  # noqa: E402

OUT = H.ROOT / "outputs" / "reports" / "groups" / "shrink"
HIST_TO = "2020-01-01"
FIT_FROM, FIT_TO = "2015-01-01", "2016-12-31"
KS = (0.0, 1.0, 3.0, 6.0, 10.0)
EB_GRID = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 15.0, 20.0, 30.0, 50.0, 100.0)
TBLS = ("hist_rnr", "hist_speed_par")
PAIRS = {"HL_7_365": ("hl7d", "hl365d"), "HL_14_120": ("hl14d", "hl120d"), "HL_30_365": ("hl30d", "hl365d"),
         "HL_60_ALL": ("hl60d", "all"), "HL_4R_ALL": ("hl4r", "all")}
CELLS = ("K3", "K0", "K1", "K6", "K10", "KEB") + tuple(PAIRS) + ("KEB_HL_60_ALL",)
SEEDS = (0, 1, 2)
CAPS = frozenset()


def base_hist():
    """The 30 base history columns: {tbl: [names]} from the benchmark's column list."""
    out = {t: [] for t in TBLS}
    for line in (H.ROOT / "outputs" / "benchmark" / "columns.csv").read_text().splitlines()[1:]:
        f = line.split(",")
        if f[0] == "6" and f[3] in (f"feat.{t}" for t in TBLS):
            out[f[3][5:]].append(f[2])
    assert sum(map(len, out.values())) == 30
    return out


def measures_of(names):
    return sorted({n.split("__")[1] for n in names} - {"run"})


def _group(tbl, names):
    """E1's group restricted to the keys (and their parents) and measures the names use; no sd / delta / sums."""
    g = e1.GROUP_BY_TBL[tbl]
    need = {n.split("__")[0] for n in names}
    by = {k.name: k for k in g.keys}
    for k in list(need):
        while by[k].parent:
            k = by[k].parent
            need.add(k)
    return dataclasses.replace(g, keys=tuple(k for k in g.keys if k.name in need),
                               measures=("run", *[m for m in g.measures if m in measures_of(names)]),
                               sd=(), deltas=(), gaps=(), sums=())


def fit_eb():
    """k per measure: sigma_w^2 / tau^2 over the dogs' 2015-2016 races (5 or more with a value)."""
    import duckdb
    con = duckdb.connect(str(H.DB), read_only=True)
    out = {}
    for m in sorted({m for ns in base_hist().values() for m in measures_of(ns)}):
        x = con.execute(f"""
            WITH r AS (SELECT runner_id, {e1.MEASURES[m][0]} AS v FROM meas.feat
                       WHERE race_kind = 'race' AND race_date BETWEEN DATE '{FIT_FROM}' AND DATE '{FIT_TO}'),
                 d AS (SELECT runner_id, count(v) AS n, avg(v) AS mu, var_samp(v) AS s2 FROM r WHERE v IS NOT NULL
                       GROUP BY runner_id HAVING count(v) >= 5)
            SELECT sum((n - 1) * s2) / sum(n - 1) AS sw2, var_samp(mu) AS vmu, avg(1.0 / n) AS inv_n, count(*) FROM d
            """).fetchone()
        sw2, vmu, inv_n, nd = x
        tau2 = vmu - sw2 * inv_n
        k = sw2 / tau2 if tau2 > 0 else float("inf")
        grid = min(EB_GRID, key=lambda g: abs(np.log(g) - np.log(k))) if np.isfinite(k) else EB_GRID[-1]
        out[m] = {"sigma_w2": sw2, "tau2": tau2, "k": k, "k_grid": grid, "dogs": nd}
        print(f"  {m:16s} sigma_w^2 {sw2:.5g}  tau^2 {tau2:.5g}  k {k:7.2f}  -> {grid}  ({nd:,} dogs)")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "eb.json").write_text(json.dumps(out, indent=1), newline="\n")


def make_views(con, events, runs, tag=""):
    con.execute(f"CREATE OR REPLACE TEMP VIEW rn{tag} AS SELECT * FROM {runs} WHERE race_date < DATE '{HIST_TO}'")
    return events, f"rn{tag}"


def _sorted(ids, f, names, ref):
    o = np.lexsort((ids["runner_id"], ids["race_id"]))
    if ref is not None:
        assert (ids["race_id"][o] == ref[0]).all() and (ids["runner_id"][o] == ref[1]).all()
    return (ids["race_id"][o], ids["runner_id"][o]), {n: np.asarray(f[n][o], np.float64) for n in names}


def compute(con, ev, rn, race_ids, ks, log=print):
    """{k: {base name: values}} for the 30 base columns at each k, and the half-life pair columns at k 3."""
    hist, ref, out = base_hist(), None, {}
    try:
        for k in ks:
            e1.SHRINK_K = float(k)
            t0 = time.time()
            out[k] = {}
            for tbl, names in hist.items():
                ids, f, _ = e1.compute_group(con, _group(tbl, names), ev, rn, race_ids, CAPS)
                ref, vals = _sorted(ids, f, names, ref)
                out[k].update(vals)
            log(f"  k {k}: {time.time() - t0:,.0f}s")
        e1.SHRINK_K = 3.0
        decs = sorted({d for p in PAIRS.values() for d in p}, key=list(e1.DECAYS).index)
        g = e1.Group("hp", "historic", e1.RNR, e1.RACE, keys=(e1.Key("rnr_hp", (e1.RNR,)),),
                     measures=("run", "nfp", "speed_par"), decays=tuple(decs), chunks=8, counts=False)
        ids, f, _ = e1.compute_group(con, g, ev, rn, race_ids, CAPS)
        names = [f"rnr_hp__{m}__mean__{d}" for m in ("nfp", "speed_par") for d in decs]
        ref, hp = _sorted(ids, f, names, ref)
        for s, l in PAIRS.values():
            for m in ("nfp", "speed_par"):
                hp[f"rnr_hp__{m}__delta__{s}_{l}"] = hp[f"rnr_hp__{m}__mean__{s}"] - hp[f"rnr_hp__{m}__mean__{l}"]
    finally:
        e1.SHRINK_K = 3.0
    return ref[0], ref[1], out, hp


def _ks():
    eb = json.loads((OUT / "eb.json").read_text())
    return sorted(set(KS) | {v["k_grid"] for v in eb.values()}), eb


def _kname(k):
    return f"{k:g}".replace(".", "p")


def features():
    import duckdb
    import pandas as pd
    global CAPS
    con = duckdb.connect(str(H.DB), read_only=True)
    CAPS = frozenset(canonical.supplied(con))
    ks, eb = _ks()
    t0 = time.time()
    con.execute(f"CREATE TEMP TABLE bench AS {H.BM.RACES}")
    ids = [r[0] for r in con.execute("SELECT race_id FROM bench").fetchall()]
    ev, rn = make_views(con, "canon.event", "meas.feat")
    r, n, out, hp = compute(con, ev, rn, ids, ks)
    cols = {f"k{_kname(k)}__{nm}": v for k, d in out.items() for nm, v in d.items()}
    cols.update(hp)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"race_id": r, "runner_id": n, **{k: v.astype(np.float32) for k, v in cols.items()}}).to_parquet(
        OUT / "cols.parquet", index=False)
    con.execute(f"CREATE TEMP TABLE gc AS SELECT * FROM read_parquet('{(OUT / 'cols.parquet').as_posix()}')")
    for tbl, names in base_hist().items():
        for nm in names:
            x = con.execute(f"""SELECT max(abs(g."k3__{nm}" - f.{nm})), count(*) FILTER ((g."k3__{nm}" IS NULL) <> (f.{nm} IS NULL))
                                FROM gc g JOIN feat.{tbl} f USING (race_id, runner_id)""").fetchone()
            if x[0] or x[1]:
                print(f"  k3 vs store {nm}: max |diff| {x[0]:.2e}, NULL mismatches {x[1]}")
    print(f"  k 3 vs store: 30 columns compared (only differences printed above)")
    print(f"{len(r):,} rows, {len(cols)} columns ({time.time() - t0:,.0f}s)")


def asat_check(race_ids=(450338, 597291)):
    import duckdb
    global CAPS
    con = duckdb.connect(str(H.DB), read_only=True)
    con.execute(f"ATTACH '{Path(config.SRC_DB).as_posix()}' AS src (READ_ONLY)")   # the market views (asat.full_inputs)
    CAPS = frozenset(canonical.supplied(con))
    ks, _ = _ks()

    def fn(con, inp, rids):
        ev, rn = make_views(con, inp.events, inp.runs, tag="_a")
        r, n, out, hp = compute(con, ev, rn, list(rids), ks, log=lambda *_: None)
        vals = [v for k in sorted(out) for _, v in sorted(out[k].items())] + [v for _, v in sorted(hp.items())]
        return [(int(r[i]), int(n[i]), *[None if v[i] != v[i] else round(float(v[i]), 9) for v in vals])
                for i in range(len(r))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", list(race_ids), runs="meas.feat")
    print(f"as-at: {len(race_ids)} races, {len(bad)} mismatches ({time.time() - t0:,.0f}s)")
    for rid, f, t in bad:
        print(" ", rid, f[:2], t[:2])


def cells():
    c = H.columns(OUT)
    hist = [n for ns in base_hist().values() for n in ns]
    rest = [n for n in c["base"] + c["ports"] if n not in hist]
    _, eb = _ks()
    sw = lambda f: rest + [f(n) for n in hist]   # noqa: E731
    out = {f"K{_kname(k)}": sw(lambda n, k=k: f"k{_kname(k)}__{n}") for k in KS}
    out["KEB"] = sw(lambda n: f"k{_kname(eb[n.split('__')[1]]['k_grid'] if n.split('__')[1] in eb else 3.0)}__{n}")
    for cell, (s, l) in PAIRS.items():
        out[cell] = out["K3"] + [f"rnr_hp__{m}__{a}" for m in ("nfp", "speed_par")
                                 for a in (f"mean__{s}", f"mean__{l}", f"delta__{s}_{l}")]
    # the combination step: the best k with the best pair (after the first scoring, 2026-12-28)
    out["KEB_HL_60_ALL"] = out["KEB"] + out["HL_60_ALL"][len(out["K3"]):]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("fit", "features", "asat", "panel", "run", "summary"))
    ap.add_argument("--cells", nargs="+", default=list(CELLS))
    ap.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "fit":
        fit_eb()
    elif a.cmd == "features":
        features()
    elif a.cmd == "asat":
        asat_check()
    elif a.cmd == "panel":
        H.panel(OUT, OUT / "cols.parquet")
        H.write_cells(OUT, cells())
    elif a.cmd == "run":
        H.run(OUT, a.cells, a.seeds, a.workers, a.threads)
    else:
        H.summary(OUT, a.cells, a.seeds, "K3")


if __name__ == "__main__":
    main()
