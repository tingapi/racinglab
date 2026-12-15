"""E2: geometry fit, pars / day allowance / speed_par by hand, and the as-at property of meas.speed_par."""
import datetime as dt

import duckdb
import numpy as np
import pytest

from varlab import config, speed_par, geometry, measures

COLS = ("source VARCHAR, race_id BIGINT, runner_id BIGINT, race_date DATE, event_seq BIGINT, race_kind VARCHAR, "
        "venue_id BIGINT, distance_m DOUBLE, grade_raw VARCHAR, start_pos INTEGER, race_status VARCHAR, "
        "entry_status VARCHAR, finish_pos INTEGER, finish_time_s DOUBLE, early_time_s DOUBLE, going_value DOUBLE")
D0 = dt.date(2024, 1, 1)


def _con(rows):
    con = duckdb.connect()
    con.execute(f"CREATE TABLE ev ({COLS})")
    con.executemany("INSERT INTO ev VALUES ('s', ?, ?, ?, ?, ?, ?, ?, 'A1', ?, 'resulted', 'ran', ?, ?, ?, NULL)", rows)
    return con


def _race(rid, day, times, venue=1, dist=480.0, kind="race", early=None):
    """Rows for one race: runners 1..n with the given finish times (and early times)."""
    out = []
    for i, t in enumerate(times):
        e = None if early is None else early[i]
        out.append((rid, 100 * rid + i, D0 + dt.timedelta(days=day), rid, kind, venue, dist, i + 1, i + 1, t, e))
    return out


def _build(con, monkeypatch, pmin=3):
    monkeypatch.setattr(speed_par, "PAR_MIN", pmin)
    monkeypatch.setattr(speed_par, "GRADE_MIN", 1000)   # no grade adjustment in the hand case
    measures.build(con, events="ev", log=lambda *a: None)
    geometry.build(con, events="ev", log=lambda *a: None)
    speed_par.build(con, events="ev", log=lambda *a: None)


def test_par_allowance_and_speed_par_by_hand(monkeypatch):
    # days 0-4: one race a day, median 30.0; day 10: two races with medians 30.3 and 30.6; a trial on day 11
    rows = [r for d in range(5) for r in _race(d + 1, d, [29.8, 30.0, 30.2])]
    rows += _race(10, 10, [30.1, 30.3, 30.5]) + _race(11, 10, [30.4, 30.6, 30.8])
    rows += _race(12, 11, [29.5], kind="trial")
    con = _con(rows)
    _build(con, monkeypatch)
    f = {r[0]: r[1:] for r in con.execute(
        "SELECT runner_id, par_s, allowance, speed_par, allowance_known FROM meas.speed_par").fetchall()}
    assert f[100][0] is None                            # day 0: no earlier races, no par
    assert f[401][0] == 30.0 and f[401][1] == 0.0       # day 3: par from days 0-2 (3 races); median = par
    par, allow = 30.0, np.median([30.3 / 30.0, 30.6 / 30.0]) - 1
    assert f[1001][0] == pytest.approx(par) and f[1001][1] == pytest.approx(allow)
    assert f[1001][2] == pytest.approx(100 * par * (1 + allow) / 30.3)
    # the trial: race par (days 0-10 races: medians 30.0 x5, 30.3, 30.6 -> 30.0), no race that day -> allowance 0
    assert f[1200][0] == pytest.approx(30.0) and f[1200][3] is False
    assert f[1200][2] == pytest.approx(100 * 30.0 / 29.5)


def test_geometry_recovers_lap_from_away_times(monkeypatch):
    """Three distances on a 400 m lap: away times t = 1.0 + (d - 400) / 17; plus a second track, lap 350."""
    monkeypatch.setattr(geometry, "MIN_RACES", 2)
    rows, rid = [], 0
    for venue, lap, dists in ((1, 400.0, (450.0, 480.0, 640.0)), (2, 350.0, (400.0, 575.0))):
        for d in dists:
            for day in range(3):
                rid += 1
                t_e = 1.0 + (d - lap) / 17.0
                rows += _race(rid, day, [d / 16.5, d / 16.4, d / 16.3], venue, d, early=[t_e - 0.05, t_e, t_e + 0.05])
    con = _con(rows)
    measures.build(con, events="ev", log=lambda *a: None)
    geometry.build(con, events="ev", log=lambda *a: None)
    laps = dict(con.execute("SELECT venue_id, lap_fit FROM geo.period").fetchall())
    # without published laps the start lag defaults to 0.94 s (true 1.0): both laps are off by 0.06 x 17 m
    assert laps[1] - laps[2] == pytest.approx(50.0, abs=0.5)
    v = con.execute("SELECT cruise_mps FROM geo.fit").fetchone()[0]
    assert v == pytest.approx(17.0, rel=1e-3)
    g = con.execute("SELECT x_early_m, n_bends, dist_band FROM geo.race r JOIN (SELECT DISTINCT race_id, distance_m, "
                    "venue_id FROM ev) e USING (race_id) WHERE venue_id = 1 AND distance_m = 640 LIMIT 1").fetchone()
    assert g[0] == pytest.approx(640 - laps[1]) and g[2] == "middle"


def test_speed_par_never_change_when_later_days_arrive(monkeypatch):
    rows = [r for d in range(12) for r in _race(d + 1, d, [29.8 + 0.05 * d, 30.0, 30.2 + 0.03 * d])]
    con = _con(rows)
    _build(con, monkeypatch)
    con.execute("CREATE TABLE ev_full AS SELECT * FROM ev")
    con.execute("CREATE OR REPLACE TABLE ev AS SELECT * FROM ev_full WHERE race_date < DATE '2024-01-08'")
    con.execute("CREATE TABLE speed_par_full AS SELECT * FROM meas.speed_par")
    measures.build(con, events="ev", log=lambda *a: None)
    speed_par.build(con, events="ev", log=lambda *a: None)
    diff = con.execute("""SELECT count(*) FROM (
        (SELECT race_id, runner_id, par_s, allowance, speed_par FROM speed_par_full WHERE race_date < DATE '2024-01-08'
         EXCEPT SELECT race_id, runner_id, par_s, allowance, speed_par FROM meas.speed_par)
        UNION ALL (SELECT race_id, runner_id, par_s, allowance, speed_par FROM meas.speed_par
         EXCEPT SELECT race_id, runner_id, par_s, allowance, speed_par FROM speed_par_full WHERE race_date < DATE '2024-01-08'))
        """).fetchone()[0]
    assert diff == 0


def test_live_speed_par_never_change_when_later_days_arrive():
    """Integration: rebuild meas.speed_par (version 2, all venues: ratings follow dogs between tracks) on data cut at
    2018-07-01 and compare with the full build."""
    if not config.VARLAB_DB.exists():
        pytest.skip("not built")
    con = duckdb.connect()
    try:
        con.execute(f"ATTACH '{config.VARLAB_DB.as_posix()}' AS v (READ_ONLY)")
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        if con.execute("SELECT count(*) FROM duckdb_columns() WHERE database_name = 'v' AND schema_name = 'meas' "
                       "AND table_name = 'speed_par' AND column_name = 'allowance_proj'").fetchone()[0] == 0:
            pytest.skip("meas.speed_par version 2 not built yet (build-speed-par)")
        con.execute("USE v")                                   # geo.race in speed_par.SQL resolves in the store
        con.execute("CREATE TABLE memory.main.ev AS SELECT * FROM canon.event WHERE race_date < DATE '2018-07-01'")
        con.execute("CREATE TABLE memory.main.r AS SELECT * FROM meas.run WHERE race_date < DATE '2018-07-01'")
        sql = speed_par.SQL.format(table="memory.main.f", runs="memory.main.r", events="memory.main.ev",
                                   days=speed_par.PAR_DAYS, pmin=speed_par.PAR_MIN, pmin_all=speed_par.PAR_MIN_ALL,
                                   gmin=speed_par.GRADE_MIN)
        con.execute(sql)
        speed_par._version2(con, "memory.main.f", "meas.cmt", log=lambda *a: None)
        cols = ("race_id, runner_id, par_s, grade_adj, allowance, round(allowance_proj, 9), clean_run, "
                "round(speed_par, 9), early_speed_par, round(late_speed_par, 9)")
        diff = con.execute(f"""SELECT count(*) FROM (
            SELECT {cols} FROM memory.main.f
            EXCEPT SELECT {cols} FROM meas.speed_par WHERE race_date < DATE '2018-07-01')""").fetchone()[0]
        assert diff == 0
    finally:
        con.close()


def test_prev_days_mean_matches_brute_force():
    """Decayed mean over each row's earlier days of the same dog (the projection allowance's ratings); long careers
    (thousands of days at a 30-day half-life) and many dogs, where a cumulative-sum shortcut loses precision."""
    rng = np.random.default_rng(3)
    dog = np.sort(rng.integers(0, 15, 300))
    day = np.zeros(300, np.int64)
    for g in np.unique(dog):
        m = dog == g
        day[m] = np.sort(rng.integers(0, 3000, m.sum())) + int(rng.integers(0, 5000))  # dogs start on different days
    x = rng.normal(100, 2, 300)
    x[rng.random(300) < 0.2] = np.nan
    got, cnt = speed_par._prev_days_mean(dog, day, x, 30.0)
    for i in range(300):
        m = (dog == dog[i]) & (day < day[i]) & ~np.isnan(x)
        w = 0.5 ** ((day[i] - day[m]) / 30.0)
        if w.sum() == 0:
            assert np.isnan(got[i])
        else:
            assert got[i] == pytest.approx((w * x[m]).sum() / w.sum(), rel=1e-9)
            assert cnt[i] == pytest.approx(w.sum(), rel=1e-9)            # effective runs at the row's day
