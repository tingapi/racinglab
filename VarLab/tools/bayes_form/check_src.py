"""Checks the src move of the event rates (E11, feat.bayes_rates) and trainer form (E12, feat.bayes_trainer): every
entry's values against the prototype's cmp.bayes_form, and the live as-at check through the families' harness_fn.
Usage: python tools/bayes_form/check_src.py [race_id ...]"""
import sys
import time
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
from varlab import asat, canonical, config  # noqa: E402
from varlab.features import e11, e12  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    for mod in (e11, e12):
        names = list(mod.FEATURES)
        n = con.execute(f"SELECT count(*), count(DISTINCT (race_id, runner_id)) FROM feat.{mod.TBL}").fetchone()
        miss = con.execute(f"""SELECT count(*) FROM cmp.bayes_form c ANTI JOIN feat.{mod.TBL} f
                               USING (race_id, runner_id)""").fetchone()[0]
        dif = ", ".join(f"max(abs(f.{c} - c.{c}) / greatest(1, abs(c.{c})))" for c in names)
        row = con.execute(f"""SELECT {dif} FROM feat.{mod.TBL} f JOIN cmp.bayes_form c
                              USING (race_id, runner_id)""").fetchone()
        worst = max(zip(row, names), key=lambda t: t[0] or 0)
        print(f"feat.{mod.TBL}: {n[0]:,} rows ({n[1]:,} distinct entries), {miss} prototype entries missing; "
              f"max relative diff {worst[0]:.2e} ({worst[1]})", flush=True)
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    caps = frozenset(canonical.supplied(con))
    for mod in (e11, e12):
        t0 = time.time()
        bad = asat.check(con, mod.harness_fn(mod.TBL, caps), "canon.event", races, runs="meas.feat")
        print(f"as-at feat.{mod.TBL} races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} "
              f"({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
