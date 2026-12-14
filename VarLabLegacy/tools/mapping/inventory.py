"""V3 input inventory: which raw legacy input columns the 818 UK variables need.

Feeds one legacy month (from mysql_probe.py `month`) through the copied stage-1 code (post-process, assemble, rename,
batch-row step), plans the UK master variable list on that schema with the copied planner, and walks each variable's
closure back to stage-1 source columns. No DB access here. Outputs in outputs/mapping/:

    inputs_used.csv      one row per stage-1 column: raw source name, renamed name, dtype, null share, #variables using it
    variable_inputs.csv  one row per variable: produced?, the source columns its closure needs

    python tools/mapping/inventory.py 2019-06
"""
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from varlablegacy.legacy import api
from varlablegacy.legacy.context import Country, RunContext, RunMode, Sport
from varlablegacy.legacy.families.base import apply_batch_rows
from varlablegacy.legacy.families.inputs import schema_of
from varlablegacy.legacy.kernels.update_cell import (assemble_update_cell_months, postprocess_update_cell_sql,
                                                    rename_update_cell)
from varlablegacy.legacy.plan.planner import closure_nodes, make_plan
from varlablegacy.legacy.runconfig import Config

OUT = Path(__file__).resolve().parents[2] / "outputs" / "mapping"


def main(ym):
    y, m = map(int, ym.split("-"))
    start = date(y, m, 1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    ctx = RunContext(Country.UK, Sport.GreyhoundRacing, RunMode.STATIC, end, is_post_race=True)
    cfg = Config(ctx)
    raw = pd.read_parquet(OUT / f"month_{y}{m:02d}.parquet")
    frame = rename_update_cell(assemble_update_cell_months([postprocess_update_cell_sql(raw, retain_empty_columns=False)],
                                                           start, end), cfg.update_cell_mapping)
    rows = apply_batch_rows(frame, ctx)
    schema = schema_of(rows)
    registry = api.default_registry()
    variables = list(cfg.variable_list)
    plan = make_plan(registry, ctx, cfg, variables, schema)
    table = plan.table
    print(f"stage-1 columns {len(frame.columns)}, batch rows {len(rows):,} of {len(frame):,}; "
          f"variables {len(variables)}: produced {sum(v in table.nodes for v in variables)}, "
          f"missing {len(plan.missing)}, not yet ported {len(plan.not_yet_ported)}")

    back = {dst: src for src, dst in cfg.update_cell_mapping.items()}
    per_var, uses = [], Counter()
    for v in variables:
        if v not in table.nodes:
            per_var.append({"variable": v, "produced": False, "n_inputs": None, "inputs": ""})
            continue
        src = sorted({nd.name for nd in closure_nodes(table, [v]) if nd.family == "inputs"})
        uses.update(src)
        per_var.append({"variable": v, "produced": True, "n_inputs": len(src), "inputs": " ".join(src)})
    pd.DataFrame(per_var).to_csv(OUT / "variable_inputs.csv", index=False, lineterminator="\n")

    cols = []
    for c in rows.columns:
        cols.append({"column": c, "raw_name": back.get(c, c), "renamed": c in back, "dtype": str(rows[c].dtype),
                     "null_share": round(float(rows[c].isna().mean()), 4), "n_variables": uses.get(c, 0),
                     "example": None if rows[c].dropna().empty else str(rows[c].dropna().iloc[0])[:40]})
    used = pd.DataFrame(cols).sort_values(["n_variables", "column"], ascending=[False, True])
    used.to_csv(OUT / "inputs_used.csv", index=False, lineterminator="\n")
    print(f"source columns used by at least one variable: {(used.n_variables > 0).sum()} of {len(used)}")
    print(used[used.n_variables > 0].to_string(index=False))
    if plan.missing:
        print("missing (first 20):", plan.missing[:20])


if __name__ == "__main__":
    main(sys.argv[1])
