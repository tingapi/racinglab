"""Tests of the Bayesian early-pace prototype (tools/bayes_early): neighbour probabilities against Monte Carlo, the
trap allowance from earlier days only, the trial shift and the allowance in the filter.
Run: python -m pytest tools/bayes_early/tests"""
import sys
from pathlib import Path

import duckdb
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import early as E  # noqa: E402

P = {"m0": 99.0, "P0": 4.0, "q": 0.01, "s2": 1.0, "k_trl": 2.0, "nu0": 1e9, "d_trl": -0.5}


def test_neighbours_monte_carlo():
    rng = np.random.default_rng(3)
    mu, s = np.array([100.0, 99.0, 101.0, 100.5]), np.array([1.0, 1.5, 0.8, 1.2])
    trap = np.array([3.0, 1.0, 6.0, 4.0])                     # traps 1, 3, 4, 6: 3's neighbours are 1 and 4
    pr = E.probabilities(np.zeros(4, np.int64), mu, s, trap)
    x = rng.normal(mu, s, size=(400_000, 4))
    assert pr["p_beat_in"][0] == pytest.approx((x[:, 0] > x[:, 1]).mean(), abs=3e-3)
    assert pr["p_beat_out"][0] == pytest.approx((x[:, 0] > x[:, 3]).mean(), abs=3e-3)
    assert pr["p_clear"][0] == pytest.approx(((x[:, 0] > x[:, 1]) & (x[:, 0] > x[:, 3])).mean(), abs=3e-3)
    assert pr["p_beat_in"][1] == 1.0 and pr["gap_in"][1] == 0.0          # trap 1: nobody inside
    assert pr["p_clear"][1] == pytest.approx(pr["p_beat_out"][1])
    assert pr["p_beat_out"][2] == 1.0 and pr["gap_in"][2] == pytest.approx(101.0 - 100.5)
    assert pr["p_lead"].sum() == pytest.approx(1.0, abs=1e-4)


def test_filter_trial_shift_and_allowance():
    d = {"dog": np.array([1, 1], np.int64), "day": np.array([0, 5], np.int64), "x": np.array([100.0, np.nan]),
         "trial": np.array([True, False]), "off": np.array([0.3, -0.2])}
    r = E.filt(d, P)
    V = 4.0 + 2.0                                              # trial noise k_trl x s2 (nu0 huge: phi = 1)
    m = 99.0 + 4.0 / V * (100.0 - 0.3 - 0.5 - 99.0)            # x less its allowance, plus the trial shift
    assert r["mu"][1] == pytest.approx(m - 0.2)                # the race day adds back its trap's allowance
    assert r["mu"][0] == pytest.approx(99.0 + 0.3)


def _con(rows):
    con = duckdb.connect()
    con.execute("""CREATE TABLE runs (race_id INT, venue_id INT, distance_m INT, start_pos INT, race_date DATE,
                   race_kind VARCHAR, early_rank INT, early_speed_par DOUBLE, hand_timed BOOLEAN, handslip BOOLEAN)""")
    con.executemany("INSERT INTO runs VALUES (?, 1, 480, ?, ?, 'race', 1, ?, FALSE, FALSE)", rows)
    con.execute("CREATE TABLE ev (venue_id INT, distance_m INT, start_pos INT, race_date DATE)")
    con.execute("INSERT INTO ev VALUES (1, 480, 1, DATE '2020-01-10'), (1, 480, 2, DATE '2020-01-10')")
    return con


def _offs(con):
    return {(r[0], str(r[1])): r[2] for r in con.execute(
        f"SELECT start_pos, race_date, off FROM ({E.offsets_sql('runs', 'ev')})").fetchall()}


def test_trap_allowance_earlier_days_only():
    rows = [(1, 1, "2020-01-01", 101.0), (1, 2, "2020-01-01", 99.0),      # race 1: trap 1 +1, trap 2 -1
            (2, 1, "2020-01-10", 90.0), (2, 2, "2020-01-10", 110.0)]      # the day itself: must not count
    o = _offs(_con(rows))
    assert o[(1, "2020-01-10")] == pytest.approx(1.0 / (1 + E.K0))
    assert o[(2, "2020-01-10")] == pytest.approx(-1.0 / (1 + E.K0))
    assert o[(1, "2020-01-01")] == 0.0
    old = rows + [(3, 1, "2018-12-01", 120.0), (3, 2, "2018-12-01", 80.0)]  # over 365 days before: drops out
    assert _offs(_con(old))[(1, "2020-01-10")] == pytest.approx(1.0 / (1 + E.K0))
