"""The store has VarLab's structure (plan V4): feature tables keyed (source, race_id, runner_id) with REAL values,
feat.catalog and feat.skipped with VarLab's columns. Checked against fixed expectations, never by reading VarLab."""
import numpy as np

from varlablegacy import store

KEY = [("source", "VARCHAR"), ("race_id", "BIGINT"), ("runner_id", "BIGINT")]
CATALOG = [("name", "VARCHAR"), ("family", "VARCHAR"), ("tbl", "VARCHAR"), ("key", "VARCHAR"),
           ("measure", "VARCHAR"), ("agg", "VARCHAR"), ("decay", "VARCHAR"), ("capabilities", "VARCHAR"),
           ("since_2014", "BOOLEAN"), ("description", "VARCHAR"), ("built_at", "TIMESTAMP"), ("rows", "BIGINT"),
           ("coverage", "DOUBLE"), ("coverage_sel", "DOUBLE"), ("mean_sel", "DOUBLE")]
SKIPPED = [("name", "VARCHAR"), ("tbl", "VARCHAR"), ("missing", "VARCHAR"), ("source", "VARCHAR")]


def _cols(con, t):
    return [(r[0], r[1]) for r in con.execute(f"DESCRIBE {t}").fetchall()]


def test_feature_table_catalog_and_skipped_layout(synthetic):
    from conftest import build_gbgb
    build_gbgb(synthetic)
    ids = {"source": np.array(["dblab_gbgb"] * 2), "race_id": np.array([2, 2], dtype=np.int64),
           "runner_id": np.array([1, 2], dtype=np.int64)}
    w = store.TableWriter(synthetic, "lg_test")
    w.write(ids, {"some_var": np.array([1.5, np.nan])})
    assert _cols(synthetic, "feat.lg_test") == KEY + [("some_var", "FLOAT")]
    store.record(synthetic, "lg_test", [{"name": "some_var", "family": "test"}], skipped=[("other_var", {"x"})],
                 source="dblab_gbgb")
    assert _cols(synthetic, "feat.catalog") == CATALOG
    assert _cols(synthetic, "feat.skipped") == SKIPPED
    assert synthetic.execute("SELECT rows, coverage FROM feat.catalog").fetchone() == (2, 0.5)
