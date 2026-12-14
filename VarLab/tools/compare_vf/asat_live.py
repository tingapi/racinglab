"""Live as-at check of the VariableFilter rebuild (varlab.asat.check) on real races: the whole method run on all data
to 2019-12-31 and on only what the as-at rules allow must give the same cm_ values.
Usage: python tools/compare_vf/asat_live.py [race_id ...]   (default: one 2018 and one 2019 race)"""
import json
import sys
import time
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import vf_build as B  # noqa: E402
from test_vf import _fn  # noqa: E402
from varlab import asat, config  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")   # exchange views (unused here)
    meta = json.loads((ROOT / "outputs" / "reports" / "compare_vf_build.json").read_text())
    races = [int(x) for x in sys.argv[1:]] or [r[0] for r in con.execute("""
        SELECT (SELECT race_id FROM canon.event WHERE race_kind = 'race' AND race_date = DATE '2018-06-14' LIMIT 1)
        UNION ALL
        SELECT (SELECT race_id FROM canon.event WHERE race_kind = 'race' AND race_date = DATE '2019-11-20' LIMIT 1)
    """).fetchall()]
    base_fn = _fn(meta["coef"], meta["pop"])
    orig = B.load
    B.load = lambda con, events, targets=None, to_date=None: orig(con, events, targets, "2019-12-31")
    t0 = time.time()
    bad = asat.check(con, base_fn, "canon.event", races)
    print(f"races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    if bad:
        rid, f, t = bad[0]
        for a, b in zip(f, t):
            if a != b:
                print("full ", a[:12]); print("trunc", b[:12]); break


if __name__ == "__main__":
    main()
