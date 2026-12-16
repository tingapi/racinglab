"""Checks the src move of E13 (feat.circumstance): every entry's values against the prototype's cmp.circumstance (per
column: max relative difference and missing-value mismatches), and the live as-at check through e13.harness_fn.
Usage: python tools/change/check_src.py [race_id ...]"""
import sys
import time
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
from varlab import asat, canonical, config  # noqa: E402
from varlab.features import e13  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    names = list(e13.FEATURES)
    n = con.execute("SELECT count(*), count(DISTINCT (race_id, runner_id)) FROM feat.circumstance").fetchone()
    miss = con.execute("""SELECT count(*) FROM cmp.circumstance c ANTI JOIN feat.circumstance f
                          USING (race_id, runner_id)""").fetchone()[0]
    print(f"feat.circumstance: {n[0]:,} rows ({n[1]:,} distinct entries), {miss} prototype entries missing", flush=True)
    sel = ", ".join(f"max(abs(f.{c} - c.{c}) / greatest(1, abs(c.{c}))), "
                    f"count(*) FILTER (WHERE (f.{c} IS NULL OR isnan(f.{c})) <> (c.{c} IS NULL OR isnan(c.{c})))"
                    for c in names)
    row = con.execute(f"SELECT {sel} FROM feat.circumstance f JOIN cmp.circumstance c USING (race_id, runner_id)"
                      ).fetchone()
    for j, c in enumerate(names):
        d, m = row[2 * j], row[2 * j + 1]
        flag = "" if (d or 0) < 1e-5 and m == 0 else "   <-- differs"
        print(f"  {c:22s} max rel diff {d or 0:.2e}  missing mismatches {m:,}{flag}", flush=True)
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    caps = frozenset(canonical.supplied(con))
    t0 = time.time()
    bad = asat.check(con, e13.harness_fn(e13.TBL, caps), "canon.event", races, runs="meas.feat")
    print(f"as-at feat.circumstance races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} "
          f"({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
