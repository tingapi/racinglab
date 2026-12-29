"""The final model's rows and inputs, 2017-2024 (opens the VarLab store, read-only).

A race is in the set by the benchmark's rule (VarLab docs/BENCHMARK.md section 1): resulted, one winner, at least 2
runners that took part, and every one of them with an SP and a 60 s Betfair back and lay. For 2017-2019 this must give
the benchmark's races and rows; `build` checks it. The columns: every `feat.catalog` feature, raw (NULL = NaN, no
fill), and `bf` (the 60 s Betfair log mid-price, the start). The complex variables are joined at fit time (`data`).

    python -m modellab.final.rows            -> outputs/final_model/data
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from ..bench import varlab as bv
from ..config import OUTPUTS
from ..inputs import open_stores
from . import guard

OUT = OUTPUTS / "final_model"
DATA = OUT / "data"
FIRST, LAST = 2017, 2024

ROWS_SQL = bv.ROWS_SQL.replace("DATE '2017-01-01' AND DATE '2019-12-31'", "DATE '{d0}' AND DATE '{d1}'")
assert ROWS_SQL != bv.ROWS_SQL

# dogs with a 60 s Betfair price that did not take part (the field mismatch a simulation sees: plan section 2)
PRICED_NOT_RAN_SQL = """
SELECT year(e.race_date) AS year, count(*) AS priced_not_ran, count(DISTINCT m.race_id) AS races
FROM {mk} m JOIN (SELECT DISTINCT race_id, race_date FROM {ev} WHERE race_kind = 'race' AND race_status = 'resulted'
                  AND race_date BETWEEN DATE '{d0}' AND DATE '{d1}') e USING (race_id)
WHERE m.bf_win_back0 IS NOT NULL AND m.bf_win_lay0 IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM {ev} x WHERE x.race_id = m.race_id AND x.runner_id = m.runner_id)
GROUP BY 1 ORDER BY 1
"""


def build(first=FIRST, last=LAST, log=print):
    guard.refuse([first, last], "building rows with outcomes")
    t0 = time.time()
    d0, d1 = f"{first}-01-01", f"{last}-12-31"
    DATA.mkdir(parents=True, exist_ok=True)
    with open_stores("varlab") as inp:
        con, T = inp.con, lambda n: inp.table("varlab", n)
        prov = inp.provenance()
        con.execute(ROWS_SQL.format(ev=T("canon.event"), mk=T("canon.market_m060"), d0=d0, d1=d1))
        keys = con.execute(f"""SELECT r.race_id, r.runner_id, r.year, e.race_date, r.won, r.bf FROM bench_rows r
                               JOIN {T('canon.event')} e USING (source, race_id, runner_id)
                               ORDER BY r.race_id, r.runner_id""").df()
        n = len(keys)
        log(f"rows: {n:,}, races {keys.race_id.nunique():,} ({time.time() - t0:.0f} s)")
        cat = con.execute(f"SELECT name, family, tbl FROM {T('feat.catalog')} ORDER BY tbl, name").df()
        assert not cat.name.duplicated().any() and "bf" not in set(cat.name)
        X = np.lib.format.open_memmap(DATA / "X.npy", "w+", np.float32, (n, len(cat) + 1))
        X[:, 0] = keys["bf"].to_numpy(np.float32)
        con.register("rows_df", keys[["race_id", "runner_id"]])
        for tbl, g in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in g.name)
            x = con.execute(f"SELECT r.race_id, r.runner_id, {sel} FROM rows_df r LEFT JOIN {T('feat.' + tbl)} t "
                            f"ON t.source = 'dblab_gbgb' AND t.race_id = r.race_id AND t.runner_id = r.runner_id "
                            f"ORDER BY r.race_id, r.runner_id").fetchnumpy()
            if not (np.array_equal(x["race_id"], keys.race_id) and np.array_equal(x["runner_id"], keys.runner_id)):
                raise RuntimeError(f"{tbl}: rows out of order")
            for c in g.name:
                X[:, 1 + int(g.index[g.name == c][0])] = bv._f32(x[c])
        X.flush()
        log(f"X {X.shape} from {cat.tbl.nunique()} tables ({time.time() - t0:.0f} s)")
        priced = con.execute(PRICED_NOT_RAN_SQL.format(ev=T("canon.event"), mk=T("canon.market_m060"), d0=d0,
                                                       d1=d1)).df()
    keys.drop(columns="bf").to_parquet(DATA / "keys.parquet", index=False)
    cols = pd.concat([pd.DataFrame({"name": ["bf"], "family": ["market"], "tbl": ["canon.market_m060"]}), cat],
                     ignore_index=True)
    cols.to_csv(DATA / "columns.csv", index=False)
    # the benchmark's races and rows for 2017-2019
    b = {k: np.load(bv.DATA / f"{k}.npy") for k in ("race_id", "runner_id", "won")}
    m = keys.year.between(2017, 2019).to_numpy()
    same = bool(np.array_equal(keys.race_id[m], b["race_id"]) and np.array_equal(keys.runner_id[m], b["runner_id"])
                and np.array_equal(keys.won[m], b["won"]))
    bfx = np.load(bv.DATA / "X.npy", mmap_mode="r")[:, json.loads((bv.DATA / "meta.json").read_text())["columns"]
                                                     .index(bv.BF)]
    same_bf = bool(np.array_equal(X[np.flatnonzero(m), 0], np.asarray(bfx)))
    per_year = keys.groupby("year").agg(rows=("race_id", "size"), races=("race_id", "nunique"))
    info = {"made_at": datetime.now().isoformat(timespec="seconds"), "years": [first, last], "rows": n,
            "races": int(keys.race_id.nunique()), "columns": len(cols),
            "per_year": {int(k): v for k, v in per_year.to_dict("index").items()},
            "benchmark_2017_2019_same_rows": same, "benchmark_2017_2019_same_bf": same_bf,
            "priced_not_ran": priced.to_dict("records"), "provenance": prov, "seconds": round(time.time() - t0)}
    (DATA / "rows.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8", newline="")
    log(f"2017-2019 the benchmark's rows: {same}, its bf: {same_bf}; per year {info['per_year']}")
    log(f"priced at 60 s but did not take part: {info['priced_not_ran']}")
    if not (same and same_bf):
        raise RuntimeError("2017-2019 differ from the benchmark")
    return info


def read():
    keys = pd.read_parquet(DATA / "keys.parquet")
    cols = pd.read_csv(DATA / "columns.csv")
    X = np.load(DATA / "X.npy", mmap_mode="r")
    assert X.shape == (len(keys), len(cols))
    return keys, cols, X


if __name__ == "__main__":
    build()
