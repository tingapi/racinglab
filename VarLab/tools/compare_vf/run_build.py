"""Build the VariableFilter rebuild on DBLab data: cmp.vf_cmt (cm_ variables of every declared runner of the
selection-year races) and cmp.vf_run (per-run figure, trouble cost, parse) in outputs/varlab.duckdb.

Reads canon.event up to 2019-12-31 only (2020 on is ModelLab's). Usage: python tools/compare_vf/run_build.py
"""
import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import vf_build as B  # noqa: E402

TO = "2019-12-31"
TARGETS = ("SELECT DISTINCT race_id FROM canon.event WHERE race_kind = 'race' "
           "AND race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31'")


def main():
    t0 = time.time()
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"))
    d = B.prepare(con, "canon.event", to_date=TO, targets=TARGETS)
    print(f"runs {len(d):,} ({time.time() - t0:.0f} s); with a figure {d.fig_ok.mean():.1%}", flush=True)
    tp = d[d.took_part]
    parse = {"runs": int(len(tp)), "with_comment": float(tp.comment_raw.notna().mean()),
             "fully_parsed": float((tp.unparsed == 0).mean()),
             "fully_parsed_with_comment": float((tp.unparsed[tp.comment_raw.notna()] == 0).mean()),
             "fig_ok_by_year": {int(y): float(v) for y, v in tp.groupby("year").fig_ok.mean().items()}}
    coef, n_fit = B.fit_impact(d)
    pop = B.population(d)
    print(f"impact fit on {n_fit:,} runs; parse {parse}", flush=True)
    tr = [int(r[0]) for r in con.execute(TARGETS).fetchall()]
    f = B.build(con, "canon.event", tr, coef, pop, d=d)
    print(f"cm_ variables: {len(f):,} rows x {f.shape[1] - 2} ({time.time() - t0:.0f} s)", flush=True)
    con.execute("CREATE SCHEMA IF NOT EXISTS cmp")
    con.register("f", f)
    con.execute("CREATE OR REPLACE TABLE cmp.vf_cmt AS SELECT * FROM f")
    con.unregister("f")
    run = d.loc[d.took_part, ["race_id", "runner_id", "race_date", "race_kind", "par", "r", "g", "variant", "fig",
                              "fig_ok", "fig_len", "lost", "unparsed", "if_any", "n_events"]]
    con.register("r", run)
    con.execute("CREATE OR REPLACE TABLE cmp.vf_run AS SELECT * FROM r")
    con.unregister("r")
    out = ROOT / "outputs" / "reports" / "compare_vf_build.json"
    out.write_text(json.dumps({"coef": coef, "impact_runs": n_fit, "pop": pop, "parse": parse,
                               "rows": int(len(f)), "seconds": round(time.time() - t0)}, indent=1))
    print(f"done in {time.time() - t0:.0f} s -> cmp.vf_cmt, cmp.vf_run, {out.name}")


if __name__ == "__main__":
    main()
