"""The VariableFilter rebuild: parser hand values, the decayed history, and the as-at harness on a two-year synthetic
source (VarLab's own harness, varlab.asat.check)."""
import datetime as dt
import sys
from pathlib import Path

import duckdb
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vf_build as B  # noqa: E402
import vf_parse as P  # noqa: E402
from varlab import asat  # noqa: E402


def test_parse_hand_values():
    r = P.parse("BBmp1,VSAw,RlsToMid,ALd")
    assert r["if_bmp"] == 2.0 and r["if_ph2"] == 2.0 and r["if_any"] == 1.0
    assert r["brk_saw"] == 2.0
    assert r["line_start"] == 0.0 and r["line_end"] == 1.0
    assert r["sh_ald"] == 1.0 and r["led_early"] == 1.0 and r["led_late"] == 1.0
    assert r["unparsed"] == 0.0
    r = P.parse("Crd1&3,(HndTm)")
    assert r["if_crd"] == 1.0 and r["if_ph2"] == 0.5 and r["if_ph3"] == 0.5 and r["fl_handtime"] == 1.0
    r = P.parse("StbStt,SlightlyCrd2")
    assert r["if_stb"] == 1.0 and r["if_ph1"] == 1.0 and r["if_crd"] == 0.5
    r = P.parse("VWide")
    assert r["line_end"] == 3.0
    assert P.parse("Qq")["unparsed"] > 0
    assert P.parse("")["unparsed"] == 0.0


def test_decayed_previous_days_only():
    dog = np.array([1, 1, 1, 2, 2])
    day = np.array([0, 0, 7, 0, 7])
    x = np.array([1.0, 3.0, 5.0, np.nan, 2.0])
    o = B._decayed_prev(dog, day, {"x": x}, 7)
    assert np.allclose(o["x_w"][:2], 0) and np.isclose(o["x_w"][2], 1.0)     # same day never counts; one half-life
    assert np.isclose(o["x_s"][2] / o["x_w"][2], 2.0)
    assert o["x_w"][3] == 0 and o["x_w"][4] == 0                             # NaN carries no weight


COMMENTS = ["Crd1", "SAw,RanOn", "QAw,ALd", "Bmp1,Wide", "ClrRun", "Rls-Mid", "EvCh", "BCrd2,Mid", "(HndTm)", "",
            "VSAw,Crd1&3", "EP,Led1"]


@pytest.fixture
def syn():
    """Two years (2015 warm-up, 2016), one track, 480 m, a meeting a week of three races, 18 dogs, 6 a race."""
    rng = np.random.default_rng(1)
    con = duckdb.connect()
    con.execute("CREATE SCHEMA syn")
    rows, rid = [], 0
    ability = rng.normal(0, 0.3, 18)
    for w in range(104):
        day = dt.date(2015, 1, 5) + dt.timedelta(days=7 * w)
        going = float(rng.choice([-0.1, 0.0, 0.1]))
        for k in range(3):
            rid += 1
            dogs = rng.choice(18, 6, replace=False)
            t = 29.0 - ability[dogs] + rng.normal(0, 0.15, 6) + 0.3 * going
            pos = np.argsort(np.argsort(t)) + 1
            for j, g in enumerate(dogs):
                rows.append((rid, int(g) + 1, 1000 + w, day, "race", 1, 480.0, f"A{k + 1}", going, j + 1,
                             int(pos[j]), float(t[j]), str(rng.choice(COMMENTS)), "ran", "resulted"))
    con.execute("""CREATE TABLE syn.event (race_id BIGINT, runner_id BIGINT, meeting_id BIGINT, race_date DATE,
                   race_kind VARCHAR, venue_id BIGINT, distance_m DOUBLE, grade_raw VARCHAR, going_value DOUBLE,
                   start_pos INT, finish_pos INT, finish_time_s DOUBLE, comment_raw VARCHAR, entry_status VARCHAR,
                   race_status VARCHAR)""")
    con.executemany("INSERT INTO syn.event VALUES (" + ", ".join("?" * 15) + ")", rows)
    return con


def _fn(coef, pop):
    def fn(con, inp, race_ids):
        f = B.build(con, inp.events, race_ids, coef, pop)
        cols = [c for c in f.columns if c.startswith("cm_")]
        return [tuple([int(r.race_id), int(r.runner_id)] + [None if np.isnan(v) else round(float(v), 9) for v in
                       r[cols]]) for _, r in f.iterrows()]
    return fn


def test_build_has_values(syn):
    d = B.prepare(syn, "syn.event")
    assert d.fig[d.race_date.dt.year == 2016].notna().mean() > 0.8
    coef, n = B.fit_impact(d, years=(2015, 2016))
    assert n > 100 and set(coef) == set(B.IMPACT_INTERF + B.IMPACT_BREAK + B.IMPACT_LINE)
    pop = B.population(d, years=(2015,))
    f = B.build(syn, "syn.event", [300, 301], coef, pop, d=d)
    assert len(f) == 12 and f.cm_fig_hl30.notna().all() and f.cm_if_any_hl30.between(0, 1).all()
    assert np.allclose(f.groupby("race_id").cm_fig_hl30_rc.sum(), 0, atol=1e-9)


def test_as_at_on_two_year_synthetic(syn):
    """Races late in 2016: every cm_ value is the same from all data and from the data the as-at rules allow."""
    coef = {k: -0.1 for k in B.IMPACT_INTERF + B.IMPACT_BREAK + B.IMPACT_LINE}
    pop = {k: 0.2 for k in B.RATES}
    assert asat.check(syn, _fn(coef, pop), "syn.event", [250, 290, 312]) == []


def test_leaky_variant_is_caught(syn, monkeypatch):
    """A figure that used the whole year's par (VF's rule for a new track x distance) must fail the harness."""
    orig = B.speed

    def leaky(d, warmup_own_par=True):
        d = orig(d, warmup_own_par)
        yr = d.race_date.dt.year
        d["fig"] = d.fig + d.groupby(yr).lnt.transform("mean") * 100     # depends on the year's later runs
        return d
    monkeypatch.setattr(B, "speed", leaky)
    coef = {k: -0.1 for k in B.IMPACT_INTERF + B.IMPACT_BREAK + B.IMPACT_LINE}
    pop = {k: 0.2 for k in B.RATES}
    assert asat.check(syn, _fn(coef, pop), "syn.event", [290]) != []
