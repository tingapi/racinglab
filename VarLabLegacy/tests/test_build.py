"""varlablegacy.build: helpers, and the built store's layout (live; skipped until build-legacy has run)."""
from datetime import date

import duckdb
import pytest

from varlablegacy import build, config
from test_store_structure import CATALOG, KEY, SKIPPED


def test_months_cover_the_range_and_cut_the_last():
    m = list(build.months(date(2019, 11, 1), date(2020, 2, 10)))
    assert m == [(date(2019, 11, 1), date(2019, 11, 30)), (date(2019, 12, 1), date(2019, 12, 31)),
                 (date(2020, 1, 1), date(2020, 1, 31)), (date(2020, 2, 1), date(2020, 2, 10))]


def test_catalog_entry_parses_the_grammar():
    e = build.catalog_entry("hdkp_rw120_mea_ru_logfinishingposition", "historic", False)
    assert (e["key"], e["decay"], e["agg"], e["measure"]) == ("hdkp", "120d", "mea", "ru_logfinishingposition")
    assert build.catalog_entry("hr_rw0_max_ru_weight_kg", "historic", False)["decay"] == "none"
    p = build.catalog_entry("ru_exc_one_inc_liv_win_mid_pri_0_npp", "price_price_final", True)
    assert p["capabilities"] == ("exchange",) and "decision lead" in p["description"] and "key" not in p
    assert build._table_of("price_price_final") == "lg_price_price_final"


def _built():
    if not config.VLL_DB.exists():
        pytest.skip("no outputs/varlablegacy.duckdb")
    try:
        con = duckdb.connect(str(config.VLL_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    if not con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'feat' AND table_name = 'catalog'"
                       ).fetchone()[0]:
        con.close()
        pytest.skip("build-legacy not run yet")
    return con


def test_live_store_layout():
    con = _built()
    try:
        tables = [r[0] for r in con.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name = 'feat' "
                                            "AND table_name LIKE 'lg_%'").fetchall()]
        assert tables
        cat = dict(con.execute("SELECT tbl, count(*) FROM feat.catalog GROUP BY 1").fetchall())
        assert set(cat) == set(tables) and sum(cat.values()) == 818
        assert [(c, t) for c, t, *_ in con.execute("DESCRIBE feat.catalog").fetchall()] == CATALOG
        for t in tables:
            cols = con.execute(f"DESCRIBE feat.{t}").fetchall()
            assert [(c, ty) for c, ty, *_ in cols[:3]] == KEY and all(ty == "FLOAT" for _, ty, *_ in cols[3:])
            dup = con.execute(f"SELECT count(*) - count(DISTINCT (race_id, runner_id)) FROM feat.{t}").fetchone()[0]
            assert dup == 0
        n = {con.execute(f"SELECT count(*) FROM feat.{t}").fetchone()[0] for t in tables}
        assert len(n) == 1                                             # every table has every run
        assert con.execute("SELECT count(*) FROM feat.catalog WHERE rows IS NULL").fetchone()[0] == 0
    finally:
        con.close()


def test_live_contract_matches_the_store():
    con = _built()
    try:
        if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'legacy' "
                           "AND table_name = 'contract'").fetchone()[0]:
            pytest.skip("legacy.contract not published yet")
        from varlablegacy import publish
        c = con.execute("SELECT * FROM legacy.contract").df()
        assert len(c) == 1 and c.store_version[0] == publish.STORE_VERSION
        assert c.variables[0] == con.execute("SELECT count(*) FROM feat.catalog").fetchone()[0]
        assert c.rows[0] == con.execute("SELECT count(*) FROM feat.lg_historic").fetchone()[0]
        assert c.tables[0] == con.execute("SELECT count(DISTINCT tbl) FROM feat.catalog").fetchone()[0]
    finally:
        con.close()
