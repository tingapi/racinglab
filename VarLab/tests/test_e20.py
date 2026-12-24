"""E20 legacy ports: the race-relative run measures and age rank by hand, the 2% per-runner book check, names that
repeat no other feature, and the as-at harness (synthetic and live)."""
import datetime as dt

import duckdb
import numpy as np
import pytest

from conftest import build_gbgb
from test_e1 import _prepare

from varlab import asat, canonical, config
from varlab.features import build, e20


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    _prepare(synthetic)
    return synthetic


def test_run_measures_by_hand():
    con = duckdb.connect()
    con.execute("""CREATE TABLE r AS SELECT * FROM (VALUES
        (1, 1, 480.0, 5.00, 28.0, 23.00), (1, 2, 480.0, 5.10, 28.5, 23.40), (1, 3, 480.0, 5.10, 29.0, 23.90),
        (1, 4, 480.0, NULL, 29.5, NULL), (2, 1, 480.0, 5.0, 28.0, 23.0))
        t(race_id, runner_id, distance_m, cap_early_s, cap_time_s, late_s)""")
    d = {r[1]: r[2:] for r in con.execute(f"""SELECT race_id, runner_id, early_nr, late_nr, behind_lnc
                                              FROM {e20.runs_sql('r')} WHERE race_id = 1""").fetchall()}
    assert d[1][0] == pytest.approx(0.5) and d[2][0] == pytest.approx(-0.25) and d[3][0] == pytest.approx(-0.25)
    assert d[4][0] is None and d[4][1] is None                    # no early time: no rank, n = 3 runners with one
    assert [d[i][1] for i in (1, 2, 3)] == pytest.approx([0.5, 0.0, -0.5])
    bl = np.log1p(480 * (1 - 28.0 / np.array([28.0, 28.5, 29.0, 29.5])))
    assert [d[i][2] for i in (1, 2, 3, 4)] == pytest.approx(bl - bl.mean())
    solo = con.execute(f"SELECT early_nr, behind_lnc FROM {e20.runs_sql('r')} WHERE race_id = 2").fetchone()
    assert solo == (None, None)                                    # one runner: nothing to rank against


def test_race_rank_ties_and_missing():
    v = np.array([3.0, 1.0, 3.0, np.nan, 2.0])
    r, n = e20._race_rank(v, np.array([0]), np.array([5]))
    assert r[[1, 4]].tolist() == [1, 2] and r[0] == r[2] == 3.5 and np.isnan(r[3]) and n[0] == 4


def _market_case(con, backs, lays, n_ran, tbl=None):
    """One past race (day 0, 3 or more runners) and one target race on day 1 for runner 1."""
    d0, d1 = dt.date(2018, 1, 1), dt.date(2018, 1, 2)
    con.execute("CREATE OR REPLACE TABLE ev (source VARCHAR, race_id BIGINT, runner_id BIGINT, race_date DATE, "
                "race_kind VARCHAR, trainer_id BIGINT, venue_id BIGINT, distance_m DOUBLE, start_pos INTEGER, "
                "event_seq BIGINT)")
    con.execute("CREATE OR REPLACE TABLE rn (race_id BIGINT, runner_id BIGINT, race_date DATE, race_kind VARCHAR, "
                "place DOUBLE, event_seq BIGINT, venue_id BIGINT, distance_m DOUBLE, start_pos INTEGER)")
    con.execute("CREATE OR REPLACE TABLE pr (race_id BIGINT, dog_id BIGINT, exchange VARCHAR, market VARCHAR, "
                "point VARCHAR, back0 DOUBLE, lay0 DOUBLE)")
    for i in range(n_ran):
        con.execute("INSERT INTO ev VALUES ('s', 1, ?, ?, 'race', 7, 1, 480, ?, 1)", [i + 1, d0, i + 1])
        con.execute("INSERT INTO rn VALUES (1, ?, ?, 'race', ?, 1, 1, 480, ?)", [i + 1, d0, i + 1, i + 1])
    for i, (b, la) in enumerate(zip(backs, lays)):
        con.execute("INSERT INTO pr VALUES (1, ?, 'BF', 'WIN', 'off', ?, ?)", [i + 1, b, la])
        con.execute("INSERT INTO pr VALUES (1, ?, 'BF', 'WIN', 'm060', 9.0, 9.5)", [i + 1])   # never the reference
    con.execute("INSERT INTO ev VALUES ('s', 2, 1, ?, 'race', 7, 1, 480, 1, 2)", [d1])
    _, f = e20.compute_vsm(con, "ev", "rn", [2], views={"price": "pr"}, tbl=tbl or e20.VSM_TBL)
    return f


def test_book_check_per_runner():
    con = duckdb.connect()
    ok = _market_case(con, [2.0, 3.0, 5.8], [2.1, 3.2, 6.2], 3)       # back book 1.006 <= 1.06, lay 0.950 in [0.94, 1)
    assert ok["vsmv__rnr__n__all"][0] == 1.0
    p = (2 / 4.1) / sum(2 / (b + la) for b, la in zip([2.0, 3.0, 5.8], [2.1, 3.2, 6.2]))
    assert ok["vsmv__rnr__res_win__all"][0] == pytest.approx((1 - p) / (1 + e20.VSM_K["rnr"]), rel=1e-5)
    wide = _market_case(con, [1.8, 2.6, 5.0], [2.1, 3.2, 6.2], 3)     # back book 1.140 > 1 + 0.06: rejected
    assert wide["vsmv__rnr__n__all"][0] == 0.0
    part = _market_case(con, [2.0, 3.0], [2.1, 3.2], 3)               # a runner unpriced: rejected
    assert part["vsmv__rnr__n__all"][0] == 0.0
    # the 60 s set reads the past race's m060 prices (9.0 / 9.5 for all three: back book 0.33, rejected)
    m60 = _market_case(con, [2.0, 3.0, 5.8], [2.1, 3.2, 6.2], 3, tbl=e20.VSM60_TBL)
    assert m60["vsmv60__rnr__n__all"][0] == 0.0 and "vsmv__rnr__n__all" not in m60


def test_names_are_new(gbgb):
    build.build(gbgb, log=lambda *a: None)
    cat = gbgb.execute("SELECT tbl, name FROM feat.catalog").fetchall()
    assert len({n for _, n in cat}) == len(cat)
    for tbl in e20.tables():
        cols = {r[0] for r in gbgb.execute(f"DESCRIBE feat.{tbl}").fetchall()} - {"source", "race_id", "runner_id"}
        assert cols == {n for t, n in cat if t == tbl}, tbl


@pytest.mark.parametrize("tbl", e20.tables())
def test_as_at_on_synthetic_gbgb(gbgb, tbl):
    fn = e20.harness_fn(tbl, frozenset(canonical.supplied(gbgb)))
    lead = 60 if tbl in e20.VSM_REFS else None
    assert asat.check(gbgb, fn, "canon.event", [2, 3, 4, 5], lead_s=lead, runs="meas.feat") == []


@pytest.mark.parametrize("tbl", e20.tables())
def test_as_at_on_live(tbl):
    """Integration: one real race on a selection-year day (needs the store built)."""
    if not (config.VARLAB_DB.exists() and config.SRC_DB.exists()):
        pytest.skip("not built")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    except duckdb.Error as e:
        con.close()
        pytest.skip(str(e))
    try:
        rid = con.execute("""SELECT race_id FROM canon.event WHERE race_date = DATE '2018-06-14' AND race_kind = 'race'
                             ORDER BY event_seq DESC LIMIT 1""").fetchone()[0]
        fn = e20.harness_fn(tbl, frozenset(canonical.supplied(con)))
        lead = 60 if tbl in e20.VSM_REFS else None
        rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), [rid])
        assert rows and any(any(v is not None for v in r[2:]) for r in rows)
        assert asat.check(con, fn, "canon.event", [rid], lead_s=lead, runs="meas.feat") == []
    finally:
        con.close()
