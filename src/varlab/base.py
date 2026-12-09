"""Build base.event (one row per runner) from DBLab's model.run + model.race. See sql/base.sql."""
from importlib import resources


def _sql():
    return resources.files("varlab").joinpath("sql/base.sql").read_text(encoding="utf-8")


def build(con, table="base.event", before_ts=None, build_id=None, log=print):
    """Create `table`. before_ts: keep only results known before this UTC timestamp (as-at harness).

    event_seq is ranked before the filter, so a truncated table has the same event_seq values
    as the full table for the rows it keeps.
    """
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    if build_id is None:
        build_id = con.execute("SELECT build_id FROM src.model.contract").fetchone()[0]
    where = f"WHERE event_ts < TIMESTAMP '{before_ts}'" if before_ts is not None else ""
    con.execute(_sql().format(table=table, where=where, build_id=int(build_id)))
    n = con.execute(f"SELECT count(*), count(DISTINCT race_id) FROM {table}").fetchone()
    log(f"{table}: {n[0]:,} runner rows, {n[1]:,} races" + (f" (before {before_ts})" if before_ts else ""))
    return n[0]
