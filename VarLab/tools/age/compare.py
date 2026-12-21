"""Do age and sex add to the finish (E19 cheap test, tools/age)? Neither is a feature in the store. Plain columns
scored over the full set + E13 on the 112,002 benchmark races of 2017-2019, leave one year out, conditional logit and
LightGBM, through tools/place/compare.py (its B.npy copied here, these columns appended as E.npy). LightGBM is left
to find any interaction (distance, grade, days since the last run, form).
Columns (born_month and sex are fixed pedigree attributes; the first race is on or before the race day):
  age__months      age in months at the race (from the birth month)
  age__bitch       1 for a bitch
  age__debut       age in months at the dog's first race
  age__career      days since the dog's first race
  age__vs_field    age less the mean of the declared field
  age__rank        rank of age in the field (0 = youngest, 1 = oldest)
Sets: AGE (all six), SEX (age__bitch only).
Refinement (--refine, open question 7; scores in scores_refine/, the base cells copied from scores/):
  age__past_peak   months past 36 (0 before)
  age__sq          (months - 36)^2 / 100: the curve around the peak
  age__layoff      ln(1 + days since the dog's last run, race or trial, on an earlier day); NULL for a first run
  age__x_layoff    (months - 36) / 12 x age__layoff: does a break cost an older dog more?
  age__x_dist      (months - 36) / 12 x (distance_m - 480) / 100: do older dogs stay, younger ones sprint?
  Sets AGE2 = AGE + all five, AGEL = AGE + age__layoff (the layoff alone, to separate the interactions).
  python tools/age/compare.py [--refine] [--workers 6 --threads 4]"""
import argparse
import importlib.util
import json
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DB = ROOT / "outputs" / "varlab.duckdb"
_s = importlib.util.spec_from_file_location("place_compare", ROOT / "tools" / "place" / "compare.py")
CP = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CP)
OUTD = ROOT / "outputs" / "reports" / "age" / "scores"
CP.OUTD = OUTD
AGE = ["age__months", "age__bitch", "age__debut", "age__career", "age__vs_field", "age__rank"]
REF = ["age__past_peak", "age__sq", "age__layoff", "age__x_layoff", "age__x_dist"]
CP.BSETS.update({"AGE": AGE, "SEX": ["age__bitch"], "AGE2": AGE + REF, "AGEL": AGE + ["age__layoff"]})
FULL = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
CELLS = [(c, m) for m in ("clogit", "lgbm") for c in (FULL, f"{FULL}+SEX", f"{FULL}+AGE")]
REF_CELLS = [(c, m) for m in ("clogit", "lgbm") for c in (f"{FULL}+AGEL", f"{FULL}+AGE2")]
BASE_DIR = OUTD
LAST = """
WITH d AS (SELECT DISTINCT runner_id, race_date FROM canon.event WHERE entry_status IN ('ran', 'dnf', 'disqualified')),
     l AS (SELECT runner_id, race_date, lag(race_date) OVER (PARTITION BY runner_id ORDER BY race_date) AS prev FROM d)
SELECT e.race_id, e.runner_id, e.distance_m, date_diff('day', l.prev, e.race_date)::DOUBLE AS days_last
FROM canon.event e LEFT JOIN l USING (runner_id, race_date)
WHERE e.race_kind = 'race' AND year(e.race_date) BETWEEN 2017 AND 2019"""

SQL = """
WITH f AS (SELECT runner_id, min(race_date) AS first_race FROM canon.event WHERE race_kind = 'race' GROUP BY 1)
SELECT e.race_id, e.runner_id,
       date_diff('day', e.born_month, e.race_date) / 30.4375 AS age__months,
       (e.sex = 'b')::DOUBLE AS age__bitch,
       date_diff('day', e.born_month, f.first_race) / 30.4375 AS age__debut,
       date_diff('day', f.first_race, e.race_date)::DOUBLE AS age__career
FROM canon.event e JOIN f USING (runner_id)
WHERE e.race_kind = 'race' AND year(e.race_date) BETWEEN 2017 AND 2019
ORDER BY e.race_id, e.runner_id"""


def columns():
    con = duckdb.connect(str(DB), read_only=True)
    d = con.execute(SQL).df()
    g = d.groupby("race_id")["age__months"]
    d["age__vs_field"] = d["age__months"] - g.transform("mean")
    d["age__rank"] = (g.rank(method="average") - 1) / (g.transform("count") - 1).clip(lower=1)
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").df()
    m = pk.merge(d, on=["race_id", "runner_id"], how="left")
    assert len(m) == len(pk)
    cols = AGE
    if OUTD != BASE_DIR:                        # the refinement: the five extra columns
        x = pk.merge(con.execute(LAST).df(), on=["race_id", "runner_id"], how="left")
        assert len(x) == len(pk)
        a = (m["age__months"] - 36) / 12
        m["age__past_peak"] = (m["age__months"] - 36).clip(lower=0)
        m["age__sq"] = (m["age__months"] - 36) ** 2 / 100
        m["age__layoff"] = np.log1p(x["days_last"])
        m["age__x_layoff"] = a * m["age__layoff"]
        m["age__x_dist"] = a * (x["distance_m"] - 480) / 100
        cols = AGE + REF
    E = m[cols].to_numpy(np.float32)
    print("missing share: " + ", ".join(f"{c} {x:.3%}" for c, x in zip(cols, np.isnan(E).mean(0))), flush=True)
    print(m[cols].describe().round(2).to_string(), flush=True)
    OUTD.mkdir(parents=True, exist_ok=True)
    for n in ("B.npy", "cols.json"):
        shutil.copy(ROOT / "outputs" / "reports" / "place" / "scores" / n, OUTD / n)
    np.save(OUTD / "E.npy", E)
    (OUTD / "ecols.json").write_text(json.dumps(cols))


def run(job, outd=None):
    CP.OUTD = outd or OUTD
    return CP.run(job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--refine", action="store_true", help="the refinement sets (scores_refine/)")
    ap.add_argument("--serial", action="store_true", help="one fit at a time in this process (no pool)")
    a = ap.parse_args()
    global OUTD
    cells = CELLS
    if a.refine:
        OUTD = BASE_DIR.parent / "scores_refine"
        cells = REF_CELLS
        OUTD.mkdir(parents=True, exist_ok=True)
        base = json.loads((BASE_DIR / "results.json").read_text())
        for c, m in CELLS:                      # the base cells, unchanged (same panel, same seeds)
            for y in CP.YEARS:
                if c in (FULL, f"{FULL}+AGE"):
                    shutil.copy(BASE_DIR / f"{c}__{m}__{y}.npy", OUTD / f"{c}__{m}__{y}.npy")
        out = OUTD / "results.json"
        if not out.exists():
            out.write_text(json.dumps({k: v for k, v in base.items() if k.split("|")[0] in (FULL, f"{FULL}+AGE")},
                                      indent=1))
    CP.OUTD = OUTD
    if not (OUTD / "E.npy").exists():
        columns()
    out = OUTD / "results.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = [(c, m, y, a.threads) for c, m in cells for y in CP.YEARS if f"{c}|{m}|{y}" not in res]
    J.sort(key=lambda j: j[1] == "clogit")
    print(f"{len(J)} fits", flush=True)
    t0 = time.time()
    ex = None if a.serial else ProcessPoolExecutor(a.workers)
    it = (run(j, OUTD) for j in J) if a.serial else ex.map(run, J, [OUTD] * len(J))
    try:
        for c, m, y, g, info in it:
            res[f"{c}|{m}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{c}__{m}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {m:6s} {c:34s} {y} {g.mean():.4f} {info}", flush=True)
    finally:
        if ex is not None:
            ex.shutdown()


if __name__ == "__main__":
    main()
