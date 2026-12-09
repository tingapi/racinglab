import pytest

from varlab import config, contract, source
from conftest import make_source


def _con(tmp_path, **kw):
    src = make_source(tmp_path / "src.duckdb", **kw)
    return source.connect(varlab_db=tmp_path / "vl.duckdb", src_db=src, retries=0)


def test_synthetic_source_passes(tmp_path):
    con = _con(tmp_path)
    info = contract.check(con, log=lambda *a: None)
    assert info["contract_version"] == "1.0" and info["build_id"] == 7


def test_unsupported_major_version_fails(tmp_path):
    con = _con(tmp_path, version="3.0")
    with pytest.raises(contract.ContractError, match="not supported"):
        contract.check(con, log=lambda *a: None)


def test_major_2_is_accepted(tmp_path):
    con = _con(tmp_path, version="2.0")
    contract.check(con, log=lambda *a: None)


def test_minor_version_is_accepted(tmp_path):
    con = _con(tmp_path, version="1.4")
    contract.check(con, log=lambda *a: None)


def test_missing_column_fails(tmp_path):
    con = _con(tmp_path, drop=("run", "trainer_source"))
    with pytest.raises(contract.ContractError, match="model.run.trainer_source missing"):
        contract.check(con, log=lambda *a: None)


def test_rule_violation_fails(tmp_path):
    from conftest import race, run
    r = run(1, 1, 1, 1)
    r["trainer_source"] = "mystery"
    con = _con(tmp_path, races=[race(1, off="19:00")], runs=[r])
    with pytest.raises(contract.ContractError, match="S6"):
        contract.check(con, log=lambda *a: None)


def test_missing_source_is_reported(tmp_path):
    with pytest.raises(source.SourceUnavailable, match="not found"):
        source.connect(varlab_db=tmp_path / "vl.duckdb", src_db=tmp_path / "nope.duckdb", retries=0)


def test_source_is_read_only(tmp_path):
    con = _con(tmp_path)
    with pytest.raises(Exception):
        con.execute("CREATE TABLE src.model.x (a INT)")


def test_live_dblab_contract():
    """Integration: the real DBLab database passes (skipped if missing or locked by its update)."""
    if not config.SRC_DB.exists():
        pytest.skip("DBLab database not found")
    try:
        con = source.connect(retries=0, log=lambda *a: None)
    except source.SourceUnavailable as e:
        pytest.skip(str(e))
    try:
        contract.check(con, log=lambda *a: None)
    finally:
        con.close()
