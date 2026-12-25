"""The field rule (root CLAUDE.md; store 0.8): a race's field is the dogs that took part. A declared non-runner, a void
entry and a void race leave no trace: the store built with them equals the store built without them, row for row,
and they have no rows (screen Q0, varlab.quality)."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from conftest import D, SYNTHETIC_MARKET, build_gbgb, make_source, price, race, run
from test_e1 import _prepare
from varlab import source
from varlab.features import build

D1 = D + dt.timedelta(days=1)
BASE_RACES = [race(1, "trial"), race(2, off="19:00", no=1), race(3, off="19:15", no=2),
              race(4, no=1, track=2), race(5, off="19:00", day=D1)]
BASE_RUNS = [run(1, 1, 1, 1, "trial"), run(1, 2, 2, 2, "trial"),
             run(2, 1, 1, 2), run(2, 2, 2, 1), run(2, 3, 3, 3),
             run(3, 3, 1, 1),
             run(4, 1, 1, 1, track=2), run(4, 2, 2, 2, track=2),
             run(5, 1, 1, 3, day=D1), run(5, 3, 2, 1, day=D1)]


def _nr(rid, dog, trap, day=D, status="non_runner", **kw):
    r = run(rid, dog, trap, None, day=day, **kw)
    r.update(status=status, position=None, run_time=None, sp_decimal=None)
    return r


EXTRA_RACES = [{**race(6, off="20:00", no=3), "status": "void"}]
EXTRA_RUNS = [_nr(2, 4, 4),                                     # a non-runner in a past race
              _nr(5, 4, 3, day=D1), _nr(5, 2, 4, day=D1),       # two non-runners in today's race
              _nr(6, 1, 1, status="no_race"), _nr(6, 2, 2, status="no_race")]   # a void race


# a price for today's non-runner (DBLab keeps none, B6; the field rule must not depend on that)
EXTRA_MARKET = {**SYNTHETIC_MARKET, "bf_price": SYNTHETIC_MARKET["bf_price"] + [price(5, 4, 3, "m060", 3.0, D1),
                                                                               price(2, 4, 4, "off", 4.0)]}


def _store(tmp_path, name, races, runs, screen=True, market=SYNTHETIC_MARKET):
    src = make_source(tmp_path / f"{name}_src.duckdb", races=races, runs=runs, tables=market)
    con = source.connect(varlab_db=tmp_path / f"{name}.duckdb", src_db=src, retries=0)
    build_gbgb(con, screen=screen)
    _prepare(con)
    build.build(con, log=lambda *a: None)
    return con


@pytest.fixture(scope="module")
def stores(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("field")
    a = _store(tmp, "without", BASE_RACES, BASE_RUNS)
    b = _store(tmp, "with", BASE_RACES + EXTRA_RACES, BASE_RUNS + EXTRA_RUNS, market=EXTRA_MARKET)
    yield a, b
    a.close()
    b.close()


def test_entries_that_did_not_take_part_have_no_rows(stores):
    _, b = stores
    assert b.execute("SELECT count(*) FROM canon.event WHERE entry_status NOT IN ('ran', 'dnf', 'disqualified') "
                     "OR race_status IN ('void', 'no_result') OR race_id = 6").fetchone()[0] == 0
    assert b.execute("SELECT count(*) FROM canon.event_raw").fetchone()[0] == len(BASE_RUNS) + len(EXTRA_RUNS)
    assert b.execute("SELECT count(*) FROM qa.flag WHERE rule = 'Q0'").fetchone()[0] == len(EXTRA_RUNS)
    for (tbl,) in b.execute("SELECT DISTINCT tbl FROM feat.catalog").fetchall():
        assert b.execute(f"""SELECT count(*) FROM feat.{tbl} WHERE race_id = 6
                             OR (race_id, runner_id) IN ((2, 4), (5, 4), (5, 2))""").fetchone()[0] == 0, tbl


def test_field_counts_are_the_runners_that_took_part(stores):
    _, b = stores
    got = dict(b.execute("SELECT race_id, count(*) FROM canon.event WHERE race_kind = 'race' GROUP BY 1").fetchall())
    assert got == {2: 3, 3: 1, 4: 2, 5: 2}


def test_features_equal_the_store_without_them(stores):
    a, b = stores
    tables = [t for (t,) in a.execute("SELECT DISTINCT tbl FROM feat.catalog ORDER BY 1").fetchall()]
    assert tables == [t for (t,) in b.execute("SELECT DISTINCT tbl FROM feat.catalog ORDER BY 1").fetchall()]
    for tbl in tables:
        x = a.execute(f"SELECT * FROM feat.{tbl} ORDER BY race_id, runner_id").df()
        y = b.execute(f"SELECT * FROM feat.{tbl} ORDER BY race_id, runner_id").df()
        assert list(x.columns) == list(y.columns), tbl
        assert len(x) == len(y), tbl
        for c in x.columns:
            if c == "source":
                continue
            u, v = x[c].to_numpy(np.float64), y[c].to_numpy(np.float64)
            assert np.array_equal(np.isnan(u), np.isnan(v)) and np.allclose(u, v, equal_nan=True, atol=1e-9), \
                f"{tbl}.{c}: {pd.DataFrame({'without': u, 'with': v}).T.to_dict()}"


def test_without_the_screen_the_non_runners_change_the_features(stores, tmp_path):
    """Sanity check of the test above: unscreened, the declared entries are rows and move field features."""
    a, _ = stores
    c = _store(tmp_path, "unscreened", BASE_RACES + EXTRA_RACES, BASE_RUNS + EXTRA_RUNS, screen=False)
    try:
        assert c.execute("SELECT count(*) FROM feat.shp WHERE (race_id, runner_id) IN ((5, 4), (5, 2))").fetchone()[0] == 2
        x = a.execute("SELECT * FROM feat.shp WHERE race_id = 5 AND runner_id IN (1, 3) ORDER BY runner_id").df()
        y = c.execute("SELECT * FROM feat.shp WHERE race_id = 5 AND runner_id IN (1, 3) ORDER BY runner_id").df()
        assert not x.drop(columns="source").equals(y.drop(columns="source"))
    finally:
        c.close()
