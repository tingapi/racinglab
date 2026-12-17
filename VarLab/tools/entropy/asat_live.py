"""Live as-at check of E15 field concentration (varlab.asat.check): the ent__ features of a race from all data and from only
earlier days plus the blanked race card must agree, and equal cmp.entropy. The inputs are the stored as-at
features of the runners (feat.bayes_speed, feat.bayes_early, feat.mkt_m060: as-at by their own harness).
Usage: python tools/entropy/asat_live.py [race_id ...]"""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import entropy as EN  # noqa: E402
from varlab import asat, config  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]

    def fn(con, inp, race_ids):
        ids, f = EN.features(EN.load(con, inp.events, race_ids))
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if np.isnan(f[k][i]) else round(float(f[k][i]), 6) for k in EN.FEATURES])
                for i in range(len(ids["race_id"]))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
    print(f"E15 races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        f"SELECT race_id, runner_id, {', '.join(EN.FEATURES)} FROM cmp.entropy WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max((abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])])
               if a is not None and b is not None and np.isfinite(b)), default=0.0)
    print(f"  {len(rows)} entries x {len(EN.FEATURES)}, max relative diff to cmp.entropy {dif:.2e} (float32 store)")


if __name__ == "__main__":
    main()
