"""Live as-at check of the Bayesian early-pace features (varlab.asat.check): the state, trap allowance and race
features for a race built from all runs, and from only the runs of earlier days plus the race card with results
blanked, must agree. Settings from outputs/reports/bayes_early.json.
Usage: python tools/bayes_early/asat_live.py [race_id ...]"""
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
import early as E  # noqa: E402
from varlab import asat, config  # noqa: E402


def make_fn(v, p, lam):
    def fn(con, inputs, race_ids):
        ids = ", ".join(str(int(r)) for r in race_ids)
        dogs = f"SELECT runner_id FROM {inputs.events} WHERE race_id IN ({ids})"
        d = E.load(con, v, runs=inputs.runs, events=inputs.events, race_ids=race_ids,
                   dog_runs=f"(SELECT * FROM {inputs.runs} WHERE runner_id IN ({dogs}))")
        r = E.filt(d, p)
        c = E.features(d, r, lam, v)
        keys = [f"{v}__{k}" for k in ("mu", "sd_pred", "p_lead", "p_clear", "gap_in")]
        return [(int(c["race_id"][n]), int(c["runner_id"][n])) + tuple(round(float(c[k][n]), 9) for k in keys)
                for n in range(len(c["race_id"]))]
    return fn


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")   # exchange views (unused here)
    info = json.loads((ROOT / "outputs" / "reports" / "bayes_early.json").read_text())
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    for v, i in info.items():
        t0 = time.time()
        fn = make_fn(v, i["params"], i["lam"])
        bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
        print(f"{v} races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
        for rid, f, t in bad[:1]:
            print("full ", f[:3]); print("trunc", t[:3])
        rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races[:1])
        print(f"  {len(rows)} declared entries, p_lead sum {sum(r[4] for r in rows):.6f}")


if __name__ == "__main__":
    main()
