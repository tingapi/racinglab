"""Input layer: read-only attach and contract checks, on dummy stores only (never the real files)."""
import subprocess
import sys

import duckdb
import pytest

from modellab.config import STORES
from modellab.inputs import ContractError, InputError, StoreBusy, StoreMissing, major, open_stores

CONTRACTS = {
    "dblab": ("model", "CREATE VIEW model.contract AS SELECT '2.2' AS contract_version, 37 AS build_id, "
                       "DATE '2026-12-18' AS data_to"),     # a view, as in DBLab
    "varlab": ("feat", "CREATE TABLE feat.contract AS SELECT '0.1' AS store_version, DATE '2026-12-18' AS data_to"),
    "varlablegacy": ("legacy", "CREATE TABLE legacy.contract AS SELECT '0.1' AS store_version, 818 AS variables"),
}


def make_store(path, schema, ddl, extra=()):
    con = duckdb.connect(str(path))
    for s in {schema, "feat", "canon", "core", "cmp"}:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {s}")
    if ddl:
        con.execute(ddl)
    con.execute("CREATE TABLE feat.catalog AS SELECT 'x' AS name")
    for q in extra:
        con.execute(q)
    con.close()


@pytest.fixture
def stores(tmp_path, monkeypatch):
    """Three valid dummy stores; the env vars point ModelLab at them. Returns {alias: path}."""
    paths = {}
    for alias, (schema, ddl) in CONTRACTS.items():
        p = tmp_path / f"{alias}.duckdb"
        make_store(p, schema, ddl)
        monkeypatch.setenv(f"MODELLAB_{alias.upper()}_PATH", str(p))
        paths[alias] = p
    return paths


def test_real_paths_not_used(stores):
    for alias, p in stores.items():
        assert STORES[alias].resolved_path() == p


def test_all_stores_ok(stores):
    with open_stores() as inp:
        assert {a: c.version for a, c in inp.contracts.items()} == {"dblab": "2.2", "varlab": "0.1",
                                                                    "varlablegacy": "0.1"}
        prov = inp.provenance()
        assert prov["dblab"]["build_id"] == 37 and prov["dblab"]["data_to"] == "2026-12-18"
        assert inp.con.execute(f"SELECT count(*) FROM {inp.table('varlab', 'feat.catalog')}").fetchone()[0] == 1


@pytest.mark.parametrize("alias,ddl", [
    ("dblab", "CREATE TABLE model.contract AS SELECT '3.0' AS contract_version"),
    ("dblab", "CREATE TABLE model.contract AS SELECT '1.1' AS contract_version"),
    ("varlab", "CREATE TABLE feat.contract AS SELECT '1.0' AS store_version"),
    ("varlablegacy", "CREATE TABLE legacy.contract AS SELECT '1.0' AS store_version"),
])
def test_unsupported_major_refused(tmp_path, monkeypatch, alias, ddl):
    p = tmp_path / "s.duckdb"
    make_store(p, CONTRACTS[alias][0], ddl)
    monkeypatch.setenv(f"MODELLAB_{alias.upper()}_PATH", str(p))
    with pytest.raises(ContractError, match="not supported"):
        with open_stores(alias):
            pass


def test_missing_contract_refused(tmp_path, monkeypatch):
    """VarLab's state today: a store with feat.* but no contract table."""
    p = tmp_path / "varlab.duckdb"
    make_store(p, "feat", None)
    monkeypatch.setenv("MODELLAB_VARLAB_PATH", str(p))
    with pytest.raises(ContractError, match="no contract table feat.contract"):
        with open_stores("varlab"):
            pass


@pytest.mark.parametrize("ddl,msg", [
    ("CREATE TABLE legacy.contract AS SELECT * FROM (VALUES ('0.1'), ('0.2')) t(store_version)", "2 rows"),
    ("CREATE TABLE legacy.contract (store_version VARCHAR)", "0 rows"),
    ("CREATE TABLE legacy.contract AS SELECT '0.1' AS version", "no store_version"),
    ("CREATE TABLE legacy.contract AS SELECT 'x.1' AS store_version", "unreadable"),
])
def test_malformed_contract_refused(tmp_path, monkeypatch, ddl, msg):
    p = tmp_path / "s.duckdb"
    make_store(p, "legacy", ddl)
    monkeypatch.setenv("MODELLAB_VARLABLEGACY_PATH", str(p))
    with pytest.raises(ContractError, match=msg):
        with open_stores("varlablegacy"):
            pass


def test_missing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELLAB_DBLAB_PATH", str(tmp_path / "none.duckdb"))
    with pytest.raises(StoreMissing):
        with open_stores("dblab"):
            pass


def test_unknown_store(stores):
    with pytest.raises(InputError, match="unknown store"):
        with open_stores("dblab", "nope"):
            pass


def test_read_only(stores):
    with open_stores("dblab") as inp:
        with pytest.raises(duckdb.Error):
            inp.con.execute("CREATE TABLE dblab.model.x AS SELECT 1")


@pytest.mark.parametrize("alias,name", [("dblab", "core.run"), ("varlab", "cmp.place"), ("varlablegacy", "core.x")])
def test_internals_refused(stores, alias, name):
    with open_stores() as inp:
        with pytest.raises(InputError, match="not published"):
            inp.table(alias, name)


def test_published_tables_in_internal_schema(stores):
    """meas.feat and meas.speed_par are published; the rest of meas (meas.run, meas.cmt) is not."""
    with open_stores("varlab") as inp:
        assert inp.table("varlab", "meas.feat") == "varlab.meas.feat"
        assert inp.table("varlab", "meas.speed_par") == "varlab.meas.speed_par"
        for name in ("meas.run", "meas.cmt", "cmp.nn_head"):
            with pytest.raises(InputError, match="not published"):
                inp.table("varlab", name)


def test_contract_table_always_readable(stores):
    with open_stores("varlablegacy") as inp:
        assert inp.table("varlablegacy", "legacy.contract") == "varlablegacy.legacy.contract"


def test_busy_store(stores):
    """Another process holds the write lock (a build is running): StoreBusy, and the writer is not disturbed."""
    code = ("import duckdb, sys, time; c = duckdb.connect(sys.argv[1]); print('ready', flush=True); "
            "sys.stdin.readline(); c.execute('CREATE TABLE feat.after AS SELECT 1'); c.close(); print('done')")
    w = subprocess.Popen([sys.executable, "-c", code, str(stores["varlab"])], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
    try:
        assert w.stdout.readline().strip() == "ready"
        with pytest.raises(StoreBusy):
            with open_stores("varlab"):
                pass
        out, _ = w.communicate("\n", timeout=60)
        assert out.strip() == "done" and w.returncode == 0
    finally:
        if w.poll() is None:
            w.kill()


def test_lock_released_on_exit(stores):
    """After the block, the owner can open the file for writing again."""
    with open_stores("varlab"):
        pass
    con = duckdb.connect(str(stores["varlab"]))
    con.execute("CREATE TABLE feat.after AS SELECT 1")
    con.close()


def test_major():
    assert [major(v) for v in ("2.2", "0.1", 2.2, 2, " 10.0 ")] == [2, 0, 2, 2, 10]
