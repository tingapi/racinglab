"""Live as-at check of E13 (varlab.asat.check): the cc__ features of a race, from all data and from only earlier days
plus the blanked race card, must agree; and the full-data values must equal cmp.circumstance. Settings (track x
distance bands, slopes per class) as fitted, from outputs/reports/change/change.json.
Usage: python tools/change/asat_live.py [race_id ...]"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import change as CH  # noqa: E402
from varlab import asat, config  # noqa: E402


def settings():
    info = json.loads((ROOT / "outputs" / "reports" / "change" / "change.json").read_text())
    bmap = {(int(k.split("|")[0]), float(k.split("|")[1])): b for k, b in info["bands"].items()}
    return bmap, info["slopes"]


def fn(bmap, slopes):
    def run(con, inp, race_ids):
        d, races, venue = CH.load(con, inp.events, inp.runs, race_ids)
        ids, f = CH.features(d, races, venue, bmap, slopes)
        names = sorted(f)
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if not np.isfinite(f[n][i]) else round(float(f[n][i]), 5) for n in names])
                for i in range(len(ids["race_id"]))], names
    return run


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    run = fn(*settings())
    t0 = time.time()
    bad = asat.check(con, lambda c, i, r: run(c, i, r)[0], "canon.event", races, runs="meas.feat")
    print(f"E13 races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)", flush=True)
    for _, f, tr in bad[:1]:
        print("full ", f[:2])
        print("trunc", tr[:2])
    rows, names = run(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        f"SELECT race_id, runner_id, {', '.join(names)} FROM cmp.circumstance WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max((abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])])
               if a is not None and b is not None and np.isfinite(b)), default=0.0)
    nan = sum((a is None) != (b is None or not np.isfinite(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])]))
    print(f"  {len(rows)} entries x {len(names)}, max relative diff to cmp.circumstance {dif:.2e} "
          f"(float32 store), missing-value mismatches {nan}", flush=True)


if __name__ == "__main__":
    main()
