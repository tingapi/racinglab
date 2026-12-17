"""Live as-at check of E14 race shape v2 (varlab.asat.check): the sh2__ features of a race from all data and from only
earlier days plus the blanked race card must agree, and equal cmp.shape2. The inputs are the stored as-at features of
the runners (feat.bayes_early, feat.bayes_rates: as-at by their own harness); settings from shape2.json.
Usage: python tools/shape2/asat_live.py [race_id ...]"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import shape2 as S2  # noqa: E402
from varlab import asat, config  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    st = json.loads((ROOT / "outputs" / "reports" / "shape2" / "shape2.json").read_text())

    def fn(con, inp, race_ids):
        ids, f = S2.features(S2.load(con, inp.events, race_ids), st["delta"], st["k"])
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if np.isnan(f[k][i]) else round(float(f[k][i]), 6) for k in S2.FEATURES])
                for i in range(len(ids["race_id"]))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
    print(f"E14 races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        f"SELECT race_id, runner_id, {', '.join(S2.FEATURES)} FROM cmp.shape2 WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max((abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])])
               if a is not None and b is not None and np.isfinite(b)), default=0.0)
    print(f"  {len(rows)} entries x {len(S2.FEATURES)}, max relative diff to cmp.shape2 {dif:.2e} (float32 store)")


if __name__ == "__main__":
    main()
