"""Feature store: one table per feature group in schema `feat`, keyed (source, race_id, runner_id), REAL values
(NULL = not available), plus feat.catalog (one row per feature) and feat.skipped (features a source can't supply).
"""
import datetime as dt

import numpy as np
import pyarrow as pa

SCHEMA = "feat"
SELECTION = ("2017-01-01", "2019-12-31")   # docs/PILOT.md "Timeframe"

CATALOG_DDL = f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.catalog (
    name VARCHAR, family VARCHAR, tbl VARCHAR, key VARCHAR, measure VARCHAR, agg VARCHAR, decay VARCHAR,
    capabilities VARCHAR, since_2014 BOOLEAN, description VARCHAR, built_at TIMESTAMP,
    rows BIGINT, coverage DOUBLE, coverage_sel DOUBLE, mean_sel DOUBLE)"""
SKIPPED_DDL = f"CREATE TABLE IF NOT EXISTS {SCHEMA}.skipped (name VARCHAR, tbl VARCHAR, missing VARCHAR, source VARCHAR)"


def _arrow(ids, feats):
    cols = {"source": pa.array(ids["source"]), "race_id": pa.array(ids["race_id"]),
            "runner_id": pa.array(ids["runner_id"])}
    for name, v in feats.items():
        v = np.asarray(v, dtype=np.float32)
        cols[name] = pa.array(v, mask=np.isnan(v))
    return pa.table(cols)


class TableWriter:
    """Writes a feature table chunk by chunk (the first chunk replaces any earlier table)."""

    def __init__(self, con, tbl):
        self.con, self.tbl, self.started, self.n = con, f"{SCHEMA}.{tbl}", False, 0
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

    def write(self, ids, feats):
        t = _arrow(ids, feats)
        self.con.register("_chunk", t)
        if not self.started:
            self.con.execute(f"CREATE OR REPLACE TABLE {self.tbl} AS SELECT * FROM _chunk")
            self.started = True
        else:
            self.con.execute(f"INSERT INTO {self.tbl} SELECT * FROM _chunk")
        self.con.unregister("_chunk")
        self.n += t.num_rows


def record(con, tbl, entries, skipped=(), source=None, events="canon.event"):
    """Replace tbl's rows in feat.catalog with `entries` (dicts with the catalog's descriptive columns) and fill
    rows, coverage (non-null share), and coverage / mean in the selection years."""
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    con.execute(CATALOG_DDL)
    con.execute(SKIPPED_DDL)
    con.execute(f"DELETE FROM {SCHEMA}.catalog WHERE tbl = ?", [tbl])
    con.execute(f"DELETE FROM {SCHEMA}.skipped WHERE tbl = ?", [tbl])
    names = [e["name"] for e in entries]
    stats = {}
    if names:
        sel = (f"e.race_date BETWEEN DATE '{SELECTION[0]}' AND DATE '{SELECTION[1]}'")
        parts = []
        for i, n in enumerate(names):
            parts.append(f'count(f."{n}") AS c{i}, count(f."{n}") FILTER (WHERE {sel}) AS s{i}, '
                         f'avg(f."{n}") FILTER (WHERE {sel}) AS m{i}')
        row = con.execute(f"""SELECT count(*), count(*) FILTER (WHERE {sel}), {', '.join(parts)}
                              FROM {SCHEMA}.{tbl} f JOIN {events} e USING (race_id, runner_id)""").fetchone()
        n_all, n_sel = row[0], row[1]
        for i, n in enumerate(names):
            c, s, m = row[2 + 3 * i: 5 + 3 * i]
            stats[n] = (n_all, c / n_all if n_all else None, s / n_sel if n_sel else None, m)
    now = dt.datetime.now()
    con.executemany(f"INSERT INTO {SCHEMA}.catalog VALUES ({', '.join('?' * 15)})", [
        (e["name"], e["family"], tbl, e.get("key"), e.get("measure"), e.get("agg"), e.get("decay"),
         ",".join(e.get("capabilities", ())), e.get("since_2014", False), e.get("description"), now,
         *stats.get(e["name"], (None, None, None, None))) for e in entries])
    if skipped:
        con.executemany(f"INSERT INTO {SCHEMA}.skipped VALUES (?, ?, ?, ?)",
                        [(n, tbl, ",".join(sorted(miss)), source) for n, miss in skipped])
