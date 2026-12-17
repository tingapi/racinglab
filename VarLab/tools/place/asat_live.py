"""Live as-at check of E17 place strength (varlab.asat.check): the plc__ / thu__ features of a race from all data and
from only earlier days plus the blanked race card must agree, and equal cmp.place. Inputs are the stored as-at
features of the runners; the coefficients are fixed (coef.npz, fitted on 2015-2016).
Usage: python tools/place/asat_live.py [race_id ...]"""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import build as BD  # noqa: E402
from varlab import asat, config  # noqa: E402


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    c = np.load(BD.OUTD / "coef.npz")
    used = set(c["cols"].tolist())
    cols = [x for x in BD.inputs(con) if x[0] in used]
    assert [x[0] for x in cols] == c["cols"].tolist()
    std = BD.standardiser(c["raw_mu"], c["raw_sd"])
    B = {n: c[f"b_{n}"] for n in ("win", "top3", "bot2")}
    names = None

    def fn(con, inp, race_ids):
        nonlocal names
        ids = ", ".join(str(int(r)) for r in race_ids)
        k = con.execute(f"CREATE OR REPLACE TEMP TABLE k AS " + BD.KEYS.format(
            nf=BD.NF, where=f"e.race_id IN ({ids})").replace("canon.event", inp.events) +
            "; SELECT race_id, runner_id, year, key, coalesce(took, FALSE) AS took FROM k ORDER BY i").fetchnumpy()
        out = BD.features(k, BD.design(con, cols).astype(np.float64), cols, std, B, c["v"], c["s_mu"], c["s_sd"])
        names = [n for n in out.columns if n.startswith(("plc__", "thu__"))]
        return [(int(r.race_id), int(r.runner_id), *[None if not np.isfinite(getattr(r, n)) else
                                                      round(float(getattr(r, n)), 5) for n in names])
                for r in out.itertuples(index=False)]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
    print(f"E17 races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        f"SELECT race_id, runner_id, {', '.join(names)} FROM cmp.place WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max((abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])])
               if a is not None and b is not None and np.isfinite(b)), default=0.0)
    print(f"  {len(rows)} entries x {len(names)}, max relative diff to cmp.place {dif:.2e} (float32 store)")


if __name__ == "__main__":
    main()
