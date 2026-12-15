"""Live as-at check of the Bayesian speed features (varlab.asat.check): the state and race probabilities for a race
built from all runs, and from only the runs of earlier days plus the race card with results blanked, must agree.
Parameters from outputs/reports/bayes_build.json. Usage: python tools/bayes_speed/asat_live.py [race_id ...]"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import kalman as K  # noqa: E402
import race_prob as RP  # noqa: E402
from varlab import asat, config  # noqa: E402


def make_fn(p):
    def fn(con, inputs, race_ids):
        ids = ", ".join(str(int(r)) for r in race_ids)
        dogs = f"SELECT runner_id FROM {inputs.events} WHERE race_id IN ({ids})"
        runs = f"(SELECT * FROM {inputs.runs} WHERE runner_id IN ({dogs}))"
        d = K.with_kappa(K.load(con, runs, f"(SELECT * FROM {inputs.events} WHERE race_id IN ({ids}))"), p["k_trl"])
        r = K.run(d, p)
        i = np.flatnonzero(d["target"])
        i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
        pr = RP.probabilities(d["race_id"][i], r["mu"][i], r["sd_pred"][i])
        return [(int(d["race_id"][k]), int(d["runner_id"][k]), round(float(r["mu"][k]), 9),
                 round(float(r["sd_pred"][k]), 9), round(float(pr["p_win"][n]), 9), round(float(pr["p_top3"][n]), 9))
                for n, k in enumerate(i)]
    return fn


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")   # exchange views (unused here)
    p = json.loads((ROOT / "outputs" / "reports" / "bayes_build.json").read_text())["bz"]["params"]
    races = [int(x) for x in sys.argv[1:]] or [r[0] for r in con.execute("""
        SELECT (SELECT race_id FROM canon.event WHERE race_kind = 'race' AND race_date = DATE '2018-06-14' LIMIT 1)
        UNION ALL
        SELECT (SELECT race_id FROM canon.event WHERE race_kind = 'race' AND race_date = DATE '2019-11-20' LIMIT 1)
    """).fetchall()]
    t0 = time.time()
    bad = asat.check(con, make_fn(p), "canon.event", races, runs="meas.speed_par")
    print(f"races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    for rid, f, t in bad[:1]:
        print("full ", f[:3]); print("trunc", t[:3])
    rows = make_fn(p)(con, asat.full_inputs(con, "canon.event", "meas.speed_par"), races[:1])
    print(f"{len(rows)} declared entries, p_win sum {sum(r[4] for r in rows):.6f}")


if __name__ == "__main__":
    main()
