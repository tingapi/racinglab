"""The model.* interface must not change silently.

tests/model_contract_columns.csv is a snapshot of every model.* view column and type.
If this test fails, a model.* column was added, removed, renamed or retyped:
  1. bump MODEL_CONTRACT_VERSION in gbgb/config.py (minor = added, major = anything else),
  2. refresh the snapshot:  .venv/Scripts/python tests/test_model_contract.py --update
  3. add a row to the DATA_NOTES change log.
The test is skipped when the database is missing or locked by a running update.
"""
import csv
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gbgb import config  # noqa: E402

SNAPSHOT = Path(__file__).with_name("model_contract_columns.csv")


def _current():
    con = duckdb.connect(str(config.DB_PATH), read_only=True)
    try:
        rows = con.execute("""
            SELECT table_name, column_name, data_type FROM information_schema.columns
            WHERE table_schema = 'model' ORDER BY table_name, ordinal_position""").fetchall()
        version = con.execute("SELECT contract_version FROM model.contract").fetchone()[0]
    finally:
        con.close()
    return [list(r) for r in rows], version


def _snapshot():
    with open(SNAPSHOT, encoding="utf-8") as f:
        r = list(csv.reader(f))
    return r[0][1], [x for x in r[2:]]


def test_model_columns_match_snapshot():
    if not config.DB_PATH.exists():
        pytest.skip("no database")
    try:
        cols, version = _current()
    except duckdb.Error as e:  # locked by a running update, or not built yet
        pytest.skip(f"database not readable: {e}")
    snap_version, snap_cols = _snapshot()
    assert version == config.MODEL_CONTRACT_VERSION, "model.contract is stale: run build-core"
    assert snap_version == config.MODEL_CONTRACT_VERSION, (
        "MODEL_CONTRACT_VERSION changed but the snapshot was not refreshed (see module docstring)")
    added = [c for c in cols if c not in snap_cols]
    removed = [c for c in snap_cols if c not in cols]
    assert not added and not removed, (
        f"model.* columns changed without a contract update. added={added[:10]} removed={removed[:10]} "
        "(see module docstring)")


if __name__ == "__main__" and "--update" in sys.argv:
    cols, version = _current()
    with open(SNAPSHOT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["contract_version", version])
        w.writerow(["view", "column", "type"])
        w.writerows(cols)
    print(f"snapshot written: {len(cols)} columns, contract {version}")
