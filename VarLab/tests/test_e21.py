"""E21 weight: per-run measures by hand, the field kernel and the running min / max kernel by hand, a synthetic
build (names, a value by hand) and the as-at harness on the synthetic GBGB source and on the live store (today's
weight never changes a feature)."""
import duckdb
import numpy as np
import pytest

from conftest import build_gbgb
from test_e1 import _prepare
from varlab import asat, canonical, config
from varlab.engine import kernels as K
from varlab.features import build, e21

WEIGHTS = "UPDATE canon.event SET weight_kg = 30 + runner_id / 10 + race_id / 100"


@pytest.fixture
def gbgb(synthetic):
    build_gbgb(synthetic)
    synthetic.execute(WEIGHTS)
    _prepare(synthetic)
    return synthetic


def test_run_measures_by_hand():
    con = duckdb.connect()
    con.execute("""CREATE TABLE e AS SELECT * FROM (VALUES
        (1, 1, DATE '2020-01-01', 1, 'race', 30.0), (1, 2, DATE '2020-01-01', 2, 'race', 32.0),
        (1, 3, DATE '2020-01-01', 3, 'race', 34.0), (1, 4, DATE '2020-01-01', 4, 'race', NULL),
        (2, 1, DATE '2020-01-05', 5, 'trial', 31.0), (3, 1, DATE '2020-01-09', 6, 'race', 30.5),
        (3, 2, DATE '2020-01-09', 7, 'race', NULL))
        t(race_id, runner_id, race_date, event_seq, race_kind, weight_kg)""")
    con.execute("CREATE TABLE m AS SELECT race_id, runner_id, race_date, event_seq, race_kind FROM e")
    d = {(r[0], r[1]): r[2:] for r in con.execute(f"""SELECT race_id, runner_id, wt, wt_delta, wt_rel, fld_wt
                                                      FROM {e21.runs_sql('m', 'e')}""").fetchall()}
    assert d[(1, 1)] == (30.0, None, pytest.approx(30 / 32 - 1), 32.0)    # median of 30, 32, 34; no earlier weighing
    assert d[(1, 4)] == (None, None, None, None)                          # not weighed
    assert d[(2, 1)][:2] == (31.0, 1.0) and d[(2, 1)][2:] == (None, None)  # a trial: change, no race-relative values
    assert d[(3, 1)] == (30.5, -0.5, None, None)                          # one weighed runner: nothing to compare


def test_field_kernel_by_hand():
    x = np.array([30.0, 32.0, 34.0, np.nan, 31.0, 31.0])
    trap = np.array([1, 2, 4, 3, 1, -1], np.int64)
    o = [np.empty(6) for _ in range(5)]
    e21._field(np.array([0, 4], np.int64), np.array([4, 2], np.int64), x, trap, *o)
    vs, ratio, nbr, rank, med = o
    assert vs[:3] == pytest.approx([30 - 33, 32 - 32, 34 - 31])
    assert ratio[:3] == pytest.approx([30 / 32 - 1, 0, 34 / 32 - 1])
    w = np.array([1.0, 1 / 3])                                           # trap 1 against traps 2 and 4
    assert nbr[0] == pytest.approx(30 - (w @ [32.0, 34.0]) / w.sum())
    assert rank[:3] == pytest.approx([-0.5, 0.0, 0.5])                    # 0.5 heaviest
    assert np.isnan(vs[3]) and np.isnan(rank[3]) and med[3] == 32.0       # no weight: no value
    assert rank[4] == rank[5] == pytest.approx(0.0) and np.isnan(nbr[5])  # a tie; no trap: no neighbour form


def test_running_min_max_last_reads_earlier_days_only():
    hk, hd, hs = np.array([7, 7, 7]), np.array([1, 3, 5]), np.array([1, 2, 3])
    hv = np.array([0.1, -0.2, 0.3])
    ev = K.stream(hk, hd, hs, np.array([7, 7, 7, 8]), np.array([3, 4, 9, 9]))
    mn, mx, last = (np.full(4, np.nan) for _ in range(3))
    e21._minmax_last(ev[0], ev[2], ev[3], hv, mn, mx, last)
    assert list(last[:3]) == pytest.approx([0.1, -0.2, 0.3])           # day 3 does not see its own day
    assert list(mn[:3]) == pytest.approx([0.1, -0.2, -0.2]) and list(mx[:3]) == pytest.approx([0.1, 0.1, 0.3])
    assert np.isnan(mn[3]) and np.isnan(last[3])                          # an unknown key


def test_last_weight_on_synthetic(gbgb):
    t, f = e21.compute_field(gbgb, "canon.event")
    exp = dict(gbgb.execute("""SELECT t.race_id || '-' || t.runner_id, arg_max(h.weight_kg, h.event_seq)
        FROM canon.event t LEFT JOIN canon.event h ON h.runner_id = t.runner_id AND h.race_date < t.race_date
        WHERE t.race_kind = 'race' GROUP BY 1""").fetchall())
    got = {f"{r}-{d}": v for r, d, v in zip(t["race_id"], t["runner_id"], f["wtf__last_kg"])}
    assert got.keys() == exp.keys()
    for k, v in exp.items():
        assert (v is None and np.isnan(got[k])) or got[k] == pytest.approx(v)


def test_names_are_new(gbgb):
    build.build(gbgb, log=lambda *a: None)
    cat = gbgb.execute("SELECT tbl, name FROM feat.catalog").fetchall()
    assert len({n for _, n in cat}) == len(cat)
    for tbl in e21.tables():
        cols = {r[0] for r in gbgb.execute(f"DESCRIBE feat.{tbl}").fetchall()} - {"source", "race_id", "runner_id"}
        assert cols and cols == {n for t, n in cat if t == tbl}, tbl
    n_race = gbgb.execute("SELECT count(*) FROM canon.event WHERE race_kind = 'race'").fetchone()[0]
    for tbl in e21.tables():
        assert gbgb.execute(f"SELECT count(*) FROM feat.{tbl}").fetchone()[0] == n_race


@pytest.mark.parametrize("tbl", e21.tables())
def test_as_at_on_synthetic_gbgb(gbgb, tbl):
    fn = e21.harness_fn(tbl, frozenset(canonical.supplied(gbgb)))
    rows = fn(gbgb, asat.full_inputs(gbgb, "canon.event", "meas.feat"), [2, 3, 4, 5])
    assert rows and any(any(v is not None for v in r[2:]) for r in rows)
    assert asat.check(gbgb, fn, "canon.event", [2, 3, 4, 5], runs="meas.feat") == []


@pytest.mark.parametrize("tbl", e21.tables())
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
        fn = e21.harness_fn(tbl, frozenset(canonical.supplied(con)))
        rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), [rid])
        assert rows and any(any(v is not None for v in r[2:]) for r in rows)
        assert asat.check(con, fn, "canon.event", [rid], runs="meas.feat") == []
    finally:
        con.close()
