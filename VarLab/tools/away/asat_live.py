"""Live as-at check of E16 away par v2 (varlab.asat.check): the bea__ features of a race from all data and from
only earlier days plus the blanked race card must agree, and equal cmp.bayes_away. The day allowance and the rating
are recomputed from the harness's runs; settings and lam from away.json.
Usage: python tools/away/asat_live.py [race_id ...]"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import away_par as A  # noqa: E402
from varlab import asat, config  # noqa: E402
from varlab.features import e10  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    st = json.loads((ROOT / "outputs" / "reports" / "away" / "away.json").read_text())["ratings"]["bea"]

    def fn(con, inp, race_ids):
        d = A.load(con, A.runs_v2(con, inp.runs), inp.events, race_ids)
        i = e10._targets(d)
        ids, f = A.features(d, A.run(d, st["params"]), st["lam"], A.bend(con, d["race_id"][i]))
        return [(int(ids["race_id"][k]), int(ids["runner_id"][k]),
                 *[None if not np.isfinite(f[c][k]) else round(float(f[c][k]), 6) for c in A.FEATURES])
                for k in range(len(ids["race_id"]))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
    print(f"E16 races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        f"SELECT race_id, runner_id, {', '.join(A.FEATURES)} FROM cmp.bayes_away WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max((abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])])
               if a is not None and b is not None and np.isfinite(b)), default=0.0)
    print(f"  {len(rows)} entries x {len(A.FEATURES)}, max relative diff to cmp.bayes_away {dif:.2e} (float32 store)")


if __name__ == "__main__":
    main()
