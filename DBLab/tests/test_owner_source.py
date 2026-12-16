"""model.run.owner_source follows the same 8-day rule as trainer_source (DATA_NOTES S6).

Reads the live database read-only; skipped when it is missing, locked or not yet rebuilt.
"""
import duckdb
import pytest

from gbgb import config


def _con():
    if not config.DB_PATH.exists():
        pytest.skip("no database")
    try:
        return duckdb.connect(str(config.DB_PATH), read_only=True)
    except duckdb.Error as e:
        pytest.skip(f"database not readable: {e}")


def test_owner_source_matches_trainer_rule():
    con = _con()
    try:
        cols = {r[0] for r in con.execute("SELECT column_name FROM information_schema.columns "
                                          "WHERE table_schema = 'model' AND table_name = 'run'").fetchall()}
        if "owner_source" not in cols:
            pytest.skip("model views not rebuilt yet")
        values = {r[0] for r in con.execute("SELECT DISTINCT owner_source FROM model.run").fetchall()}
        assert values <= {"gbgb", "gbgb_late"}
        n = con.execute("""SELECT count(*) FROM model.run
                           WHERE trainer_source <> 'thedogs' AND owner_source <> trainer_source""").fetchone()[0]
        assert n == 0
        # thedogs is only used where GBGB's copy is late, so those runs are gbgb_late owners
        n = con.execute("""SELECT count(*) FROM model.run
                           WHERE trainer_source = 'thedogs' AND owner_source <> 'gbgb_late'""").fetchone()[0]
        assert n == 0
    finally:
        con.close()
