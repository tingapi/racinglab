"""Live as-at check of E17b exact second place (varlab.asat.check): the s2__ features of a race from all data and from
only earlier days plus the blanked race card must agree, and equal cmp.place2. Inputs are the runners' stored as-at
features (PLW's 374); the coefficients are fixed (tools/place/coef.npz for PLW, place2/coef.npz, fitted on 2015-2016).
Usage: python tools/place2/asat_live.py [race_id ...]"""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import build as B2  # noqa: E402
from varlab import asat, config  # noqa: E402

BD = B2.PB


def main():
    con = duckdb.connect(str(B2.DB), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    c = np.load(B2.PLACE / "coef.npz")
    c2 = np.load(B2.OUTD / "coef.npz")
    used = set(c["cols"].tolist())
    cols = [x for x in BD.inputs(con) if x[0] in used]
    assert [x[0] for x in cols] == c["cols"].tolist()
    std = BD.standardiser(c["raw_mu"], np.where(c["raw_sd"] > 0, c["raw_sd"], 1.0))

    def fn(con, inp, race_ids):
        ids = ", ".join(str(int(r)) for r in race_ids)
        k = con.execute("CREATE OR REPLACE TEMP TABLE k AS " + BD.KEYS.format(
            nf=BD.NF, where=f"e.race_id IN ({ids})").replace("canon.event", inp.events) +
            "; SELECT race_id, runner_id FROM k ORDER BY i").fetchnumpy()
        X = BD.design(con, cols).astype(np.float64)
        w = std(X) @ c["b_win"]
        K = {"race": np.asarray(k["race_id"])}
        f, _ = B2.features(K, X, std, w, float(c2["lam"]), c2["b2"], c2["b3"])
        return [(int(r), int(u), *[round(float(f[n][j]), 5) for n in B2.FEATS])
                for j, (r, u) in enumerate(zip(k["race_id"], k["runner_id"]))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
    print(f"E17b races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        f"SELECT race_id, runner_id, {', '.join(B2.FEATS)} FROM cmp.place2 WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max(abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])]))
    print(f"  {len(rows)} entries x {len(B2.FEATS)}, max relative diff to cmp.place2 {dif:.2e} (float32 store)")


if __name__ == "__main__":
    main()
