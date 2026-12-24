"""V5: the store's published contract, `legacy.contract` (one row), which a consumer (ModelLab) checks first.

`feat.*` keeps VarLab's layout exactly; the contract lives in its own schema so it adds nothing to `feat`. When VarLab
publishes its features contract (its P1), VarLabLegacy follows it (docs/STORE.md).
"""
import datetime as dt

STORE_VERSION = "0.2"   # 0.2: VarLab's data-quality screens on the inputs; Q4 subnormal-count means NaN
LEGACY_CODE = "Cyber ccc6c99"
SCREENS = "VarLab f471289 (varlablegacy.quality; qa.flag, qa.market)"
SCHEMA = "legacy"

CONTRACT_DDL = f"""
CREATE OR REPLACE TABLE {SCHEMA}.contract (
    store_version VARCHAR, built_at TIMESTAMP, source VARCHAR, data_from DATE, data_to DATE,
    variables INTEGER, tables INTEGER, rows BIGINT, decision_lead_s INTEGER,
    dblab_contract_version VARCHAR, dblab_builds VARCHAR, canonical_version VARCHAR, legacy_code VARCHAR,
    screens VARCHAR)"""


def publish(con, dblab_builds, lead_s=60):
    """Write `legacy.contract` from the finished store; raises if the store is incomplete."""
    tables = [r[0] for r in con.execute("SELECT DISTINCT tbl FROM feat.catalog ORDER BY 1").fetchall()]
    if not tables:
        raise RuntimeError("feat.catalog is empty: run build-legacy to the end first")
    counts = {t: con.execute(f"SELECT count(*) FROM feat.{t}").fetchone()[0] for t in tables}
    if len(set(counts.values())) != 1:
        raise RuntimeError(f"feature tables differ in rows: {counts}")
    has_qa = con.execute("""SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'qa' AND table_name = 'flag'
                            AND database_name = current_database()""").fetchone()[0]
    if not has_qa:
        raise RuntimeError("qa.flag is missing: the store was not built from a screened canon.event")
    variables = con.execute("SELECT count(*) FROM feat.catalog").fetchone()[0]
    lo, hi = con.execute(f"""SELECT min(e.race_date), max(e.race_date) FROM (SELECT DISTINCT race_id FROM feat.{tables[0]}) f
                             JOIN (SELECT DISTINCT race_id, race_date FROM canon.event) e USING (race_id)""").fetchone()
    canon_v = con.execute("SELECT canonical_version FROM canon.contract").fetchone()[0]
    dblab_v = con.execute("SELECT contract_version FROM src.model.contract").fetchone()[0]
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    con.execute(CONTRACT_DDL)
    con.execute(f"INSERT INTO {SCHEMA}.contract VALUES (?, ?, 'dblab_gbgb', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [STORE_VERSION, dt.datetime.now(), lo, hi, variables, len(tables), next(iter(counts.values())),
                 lead_s, dblab_v, dblab_builds, canon_v, LEGACY_CODE, SCREENS])
    return con.execute(f"SELECT * FROM {SCHEMA}.contract").df()
