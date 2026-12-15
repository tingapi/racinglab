"""Live as-at check of the event rates and trainer form (varlab.asat.check): each set for a race, from all data and from
only earlier days plus the blanked race card, must agree; and the full-data values must equal cmp.bayes_form.
Settings as fitted (outputs/reports/bayes_form/form.json). Usage: python tools/bayes_form/asat_live.py [race_id ...]"""
import json
import sys
import time
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import form as F  # noqa: E402
from varlab import asat, config  # noqa: E402


def fns(info):
    def rates(con, inp, race_ids):
        d = F.load_rates(con, inp.runs, inp.events, race_ids)
        ids, f = F.rate_features(d, info["rates"], race_ids)
        return _rows(ids, f)

    def trainer(con, inp, race_ids):
        d = F.load_trainer(con, inp.runs, inp.events, race_ids)
        ids, f = F.trainer_features(d, info["trainer"], race_ids)
        return _rows(ids, f)
    return {"rates": rates, "trainer": trainer}


def _rows(ids, f):
    names = sorted(f)
    return [(int(ids["race_id"][i]), int(ids["runner_id"][i]), *[round(float(f[n][i]), 6) for n in names])
            for i in range(len(ids["race_id"]))], names


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    races = [int(x) for x in sys.argv[1:]] or [450338, 597291]
    info = json.loads((ROOT / "outputs" / "reports" / "bayes_form" / "form.json").read_text())
    for k, fn in fns(info).items():
        t0 = time.time()
        bad = asat.check(con, lambda c, i, r: fn(c, i, r)[0], "canon.event", races, runs="meas.feat")
        print(f"{k} races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)",
              flush=True)
        for _, f, tr in bad[:1]:
            print("full ", f[:2]); print("trunc", tr[:2])
        rows, names = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
        tab = {(r[0], r[1]): r[2:] for r in con.execute(
            f"SELECT race_id, runner_id, {', '.join(names)} FROM cmp.bayes_form WHERE race_id IN "
            f"({', '.join(map(str, races))})").fetchall()}
        dif = max(abs(a - b) / max(1.0, abs(b)) for r in rows for a, b in zip(r[2:], tab[(r[0], r[1])]))
        print(f"  {len(rows)} entries x {len(names)}, max relative diff to cmp.bayes_form {dif:.2e}", flush=True)


if __name__ == "__main__":
    main()
