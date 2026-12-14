# Forked from VarLab/tests/test_market.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
"""varlablegacy.market: the decision-point filter, the runner snapshot, and the 'only market.py reads bf_*' guard."""
import re
from pathlib import Path

import pytest

from varlablegacy import config, market
from conftest import D, D1, build_gbgb


def _rows(con, view, cols="race_id, dog_id, point, loop_secs"):
    return con.execute(f"SELECT {cols} FROM {view} ORDER BY ALL").fetchall()


def test_allowed_points():
    assert market.allowed_points(60) == ["m120", "m105", "m090", "m075", "m060"]
    assert market.allowed_points(0)[-1] == "sched" and "off" not in market.allowed_points(0)
    for bad in (61, -1, None, "60"):
        with pytest.raises(ValueError):
            market.allowed_points(bad)


@pytest.mark.parametrize("lead", sorted(config.BF_POINTS.values()))
def test_current_race_never_sees_past_the_lead(synthetic, lead):
    v = market.current_race(synthetic, lead, [5])
    rows = _rows(synthetic, v["price"]) + _rows(synthetic, v["market"], "race_id, 0, point, loop_secs")
    assert all(r[2] in market.allowed_points(lead) and r[3] >= lead for r in rows)
    assert synthetic.execute(f"SELECT count(*) FROM {v['race']}").fetchone()[0] == 0  # race_bf: past races only


def test_current_race_at_lead_60(synthetic):
    v = market.current_race(synthetic, 60, [5])
    assert _rows(synthetic, v["price"], "dog_id, point, back0") == [
        (1, "m060", 4.0), (1, "m120", 5.0), (3, "m060", 2.0)]
    assert _rows(synthetic, v["market"], "point, matched") == [("m060", 100.0)]


def test_as_at_is_earlier_days_plus_current_race(synthetic):
    v = market.as_at(synthetic, D1, 60, [5])
    assert {(r[0], r[1]) for r in _rows(synthetic, v["price"], "race_id, point")} == {
        (2, "off"), (2, "m060"), (5, "m120"), (5, "m060")}
    assert [r[0] for r in _rows(synthetic, v["race"], "race_id")] == [2]
    # race 3 (day D): race 2 ran earlier that day, so nothing at all
    v = market.as_at(synthetic, D, 60, [3])
    assert _rows(synthetic, v["price"]) == []


def test_runner_snapshot(synthetic):
    build_gbgb(synthetic)
    t = market.runner_snapshot(synthetic, 60, log=lambda *a: None)
    assert t == "canon.market_m060"
    rows = synthetic.execute(f"""SELECT race_id, runner_id, bf_win_back0, bf_win_matched, bf_win_loop_secs
                                FROM {t} ORDER BY race_id, runner_id""").fetchall()
    assert (5, 1, 4.0, 100.0, 60) in rows and (5, 3, 2.0, 100.0, 60) in rows
    assert (2, 3, 6.5, None, 60) in rows and (2, 1, None, None, None) in rows  # race 2 dog 1: 'off' only
    assert all(r[0] != 1 for r in rows)  # trials have no market rows
    assert synthetic.execute(f"SELECT max(bf_win_back0) FROM {t}").fetchone()[0] < 99  # never the m015 sentinel


def test_only_market_module_reads_exchange_views():
    """Guard: VarLabLegacy code reads model.bf_* / race_bf only through varlablegacy.market (contract.py only checks them)."""
    src = Path(market.__file__).parent
    allowed = {"market.py", "contract.py"}
    pat = re.compile(r"bf_(price|market|exacta)\b|race_bf")
    offenders = [p.name for p in src.rglob("*") if p.suffix in (".py", ".sql") and p.name not in allowed
                 and pat.search(p.read_text(encoding="utf-8"))]
    assert offenders == []
