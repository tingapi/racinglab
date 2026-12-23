"""model.run.weight_kg is 18-45 kg or NULL, never 0; weight_raw keeps the published text (DATA_NOTES F3).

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


def test_weight_range_and_raw():
    con = _con()
    try:
        cols = {r[0] for r in con.execute("SELECT column_name FROM information_schema.columns "
                                          "WHERE table_schema = 'model' AND table_name = 'run'").fetchall()}
        if "weight_raw" not in cols:
            pytest.skip("model views not rebuilt yet")
        bad, zero_kept, lost = con.execute(f"""
            SELECT count(*) FILTER (WHERE weight_kg NOT BETWEEN {config.WEIGHT_KG_MIN} AND {config.WEIGHT_KG_MAX}),
                   count(*) FILTER (WHERE TRY_CAST(weight_raw AS DOUBLE) = 0 AND weight_kg IS NOT NULL),
                   count(*) FILTER (WHERE TRY_CAST(weight_raw AS DOUBLE) BETWEEN {config.WEIGHT_KG_MIN}
                                    AND {config.WEIGHT_KG_MAX} AND weight_kg IS NULL)
            FROM model.run""").fetchone()
        assert (bad, zero_kept, lost) == (0, 0, 0)
    finally:
        con.close()
