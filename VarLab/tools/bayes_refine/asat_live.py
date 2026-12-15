"""Live as-at check of the refinements (varlab.asat.check): each variant's state, prior and race features for a race,
from all data and from only earlier days plus the blanked race card, must agree. The prior's beta and the settings
are taken as fitted (outputs/reports/bayes_refine/<v>.json); the sire / trainer debut means are recomputed from the
inputs. Usage: python tools/bayes_refine/asat_live.py [race_id ...]"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "bayes_early"))
import early as EA  # noqa: E402
import refine as R  # noqa: E402
from varlab import asat, config  # noqa: E402
from varlab.features import e9, e10  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes_refine"


def make_fn(v, info):
    kind, t, prior = R.VARIANTS[v]
    p = info["params"]
    base = dict(e9.PARAMS) if kind == "speed" else dict(e10.PARAMS)

    def fn(con, inputs, race_ids):
        d, A = R.load(con, kind, runs=inputs.runs, events=inputs.events)
        if prior:
            X, names, _, _ = R.prior_design(con, d, A, base, kind, inputs.events)
            beta = np.array([info["prior"]["beta"].get(n, 0.0) for n in names])
            m0row = (X @ beta)[np.searchsorted(A["runner_id"], d["dog"])] + p["c"]
        else:
            m0row = np.full(len(d["x"]), p["m0"])
        r = R.run(d, p, m0row, p.get("nut", 0.0), kind)
        i = np.flatnonzero(d["target"] & np.isin(d["race_id"], race_ids))
        i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
        mu, s = r["mu"][i], info["lam"] * r["sd_pred"][i]
        pr = (e9.probabilities(d["race_id"][i], mu, s)["bys__p_win"] if kind == "speed"
              else EA.probabilities(d["race_id"][i], mu, s, d["trap"][i])["p_lead"])
        return [(int(d["race_id"][k]), int(d["runner_id"][k]), round(float(mu[n]), 9), round(float(pr[n]), 9))
                for n, k in enumerate(i)]
    return fn


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")   # exchange views (unused here)
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    for v in R.VARIANTS:
        t0 = time.time()
        fn = make_fn(v, json.loads((OUTD / f"{v}.json").read_text()))
        bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
        print(f"{v} races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)",
              flush=True)
        for rid, f, tr in bad[:1]:
            print("full ", f[:3]); print("trunc", tr[:3])
        rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races[:1])
        col = f"{v}__p_win" if R.VARIANTS[v][0] == "speed" else f"{v}__p_lead"
        t = dict(((a, b), (m, q)) for a, b, m, q in con.execute(
            f"SELECT race_id, runner_id, {v}__mu, {col} FROM cmp.bayes_refine WHERE race_id = {races[0]}").fetchall())
        dif = max(max(abs(r[2] - t[(r[0], r[1])][0]), abs(r[3] - t[(r[0], r[1])][1])) for r in rows)
        print(f"  {len(rows)} entries, max diff to cmp.bayes_refine {dif:.2e}")


if __name__ == "__main__":
    main()
