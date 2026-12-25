"""Feature store: one table per feature group in schema `feat`, keyed (source, race_id, runner_id), REAL values
(NULL = not available), plus feat.catalog (one row per feature), feat.skipped (features a source can't supply) and
feat.contract (one row, the published store contract: docs/STORE.md).
"""
import datetime as dt

import numpy as np
import pyarrow as pa

SCHEMA = "feat"
SELECTION = ("2017-01-01", "2019-12-31")   # docs/PILOT.md "Timeframe"
STORE_VERSION = "0.9"    # docs/STORE.md: while the major is 0 a minor may change meanings; major 1 when they settle
DECISION_LEAD_S = 60     # the current race's exchange prices are those 60 s before the off (feat.mkt_m060)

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
        # two plain columnar passes (whole table; selection-year races) instead of filtered aggregates on a join
        allp = ", ".join(f'count("{n}")' for n in names)
        row = con.execute(f"SELECT count(*), {allp} FROM {SCHEMA}.{tbl}").fetchone()
        n_all, cnt = row[0], row[1:]
        selp = ", ".join(f'count("{n}"), avg("{n}")' for n in names)
        srow = con.execute(f"""SELECT count(*), {selp} FROM {SCHEMA}.{tbl} f WHERE race_id IN
                               (SELECT DISTINCT race_id FROM {events} WHERE race_date BETWEEN DATE '{SELECTION[0]}'
                                AND DATE '{SELECTION[1]}')""").fetchone()
        n_sel = srow[0]
        for i, n in enumerate(names):
            s, m = srow[1 + 2 * i], srow[2 + 2 * i]
            stats[n] = (n_all, cnt[i] / n_all if n_all else None, s / n_sel if n_sel else None, m)
    now = dt.datetime.now()
    if entries:
        con.executemany(f"INSERT INTO {SCHEMA}.catalog VALUES ({', '.join('?' * 15)})", [
        (e["name"], e["family"], tbl, e.get("key"), e.get("measure"), e.get("agg"), e.get("decay"),
         ",".join(e.get("capabilities", ())), e.get("since_2014", False), e.get("description"), now,
             *stats.get(e["name"], (None, None, None, None))) for e in entries])
    if skipped:
        con.executemany(f"INSERT INTO {SCHEMA}.skipped VALUES (?, ?, ?, ?)",
                        [(n, tbl, ",".join(sorted(miss)), source) for n, miss in skipped])
    write_contract(con, events)


def write_contract(con, events="canon.event"):
    """(Re)write feat.contract, the one-row store contract (docs/STORE.md), from canon.contract and feat.catalog."""
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    con.execute(CATALOG_DDL)
    schema = events.split(".")[0]
    has_ver = con.execute("""SELECT count(*) FROM duckdb_columns() WHERE schema_name = ? AND table_name = 'contract'
                             AND column_name = 'src_contract_version'""", [schema]).fetchone()[0]
    ver = "src_contract_version" if has_ver else "NULL::VARCHAR"
    con.execute(f"""CREATE OR REPLACE TABLE {SCHEMA}.contract AS
        SELECT ?::VARCHAR AS store_version,
               (SELECT min(race_date) FROM {events}) AS data_from, (SELECT max(race_date) FROM {events}) AS data_to,
               (SELECT count(*) FROM {SCHEMA}.catalog)::BIGINT AS variables,
               (SELECT count(DISTINCT tbl) FROM {SCHEMA}.catalog)::BIGINT AS tables,
               {ver} AS dblab_contract_version, src_build_id::VARCHAR AS dblab_builds,
               canonical_version, source, ?::INTEGER AS decision_lead_s, now()::TIMESTAMP AS built_at
        FROM {schema}.contract""", [STORE_VERSION, DECISION_LEAD_S])
