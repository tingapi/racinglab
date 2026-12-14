# Forked from VarLab/tests/test_contract.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
import pytest

from varlablegacy import config, contract, source
from conftest import make_source


def _con(tmp_path, **kw):
    src = make_source(tmp_path / "src.duckdb", **kw)
    return source.connect(db=tmp_path / "vl.duckdb", src_db=src, retries=0)


def test_synthetic_source_passes(tmp_path):
    con = _con(tmp_path)
    info = contract.check(con, log=lambda *a: None)
    assert info["contract_version"] == "2.0" and info["build_id"] == 7


def test_unsupported_major_version_fails(tmp_path):
    con = _con(tmp_path, version="3.0")
    with pytest.raises(contract.ContractError, match="not supported"):
        contract.check(con, log=lambda *a: None)


def test_major_1_is_refused(tmp_path):
    """1.x has no exchange views, which VarLabLegacy now reads."""
    con = _con(tmp_path, version="1.4")
    with pytest.raises(contract.ContractError, match="not supported"):
        contract.check(con, log=lambda *a: None)


def test_minor_version_is_accepted(tmp_path):
    con = _con(tmp_path, version="2.4")
    contract.check(con, log=lambda *a: None)


def test_missing_exchange_column_fails(tmp_path):
    con = _con(tmp_path, drop=("bf_price", "loop_secs"))
    with pytest.raises(contract.ContractError, match="model.bf_price.loop_secs missing"):
        contract.check(con, log=lambda *a: None)


def _market_con(tmp_path, **price_kw):
    from conftest import price, race, run
    p = price(1, 1, 1, **price_kw)
    return _con(tmp_path, races=[race(1, off="19:00")], runs=[run(1, 1, 1, 1)], tables={"bf_price": [p]})


def test_exchange_rows_pass(tmp_path):
    for i, point in enumerate(["m120", "m060", "sched", "off"]):
        d = tmp_path / str(i)
        d.mkdir()
        contract.check(_market_con(d, point=point, back0=3.0), log=lambda *a: None)


def test_snapshot_from_a_later_loop_fails(tmp_path):
    """The no-future guarantee: an m060 row built from a loop 45 s before the off must stop the build."""
    con = _market_con(tmp_path, point="m060", back0=3.0, loop_secs=45)
    with pytest.raises(contract.ContractError, match="no snapshot uses a loop after its point"):
        contract.check(con, log=lambda *a: None)


def test_unknown_point_fails(tmp_path):
    from conftest import race, run
    p = {"race_id": 1, "dog_id": 1, "exchange": "BF", "market": "WIN", "point": "m010", "offset_s": -10,
         "loop_secs": 10}
    con = _con(tmp_path, races=[race(1, off="19:00")], runs=[run(1, 1, 1, 1)], tables={"bf_price": [p]})
    with pytest.raises(contract.ContractError, match="every point is known"):
        contract.check(con, log=lambda *a: None)


def test_price_for_unknown_runner_fails(tmp_path):
    from conftest import price, race, run
    con = _con(tmp_path, races=[race(1, off="19:00")], runs=[run(1, 1, 1, 1)],
               tables={"bf_price": [price(1, 2, 2, "m060", 3.0)]})
    with pytest.raises(contract.ContractError, match="every priced runner is in model.run"):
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
        source.connect(db=tmp_path / "vl.duckdb", src_db=tmp_path / "nope.duckdb", retries=0)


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
