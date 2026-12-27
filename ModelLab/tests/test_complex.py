"""Phase C (modellab.complex): the copied likelihoods, and the as-at rule of the lag builders on synthetic tables
(never the real store): a target's inputs must not change when runs on its own day or later change."""
import duckdb
import numpy as np
import pandas as pd
import pytest

from modellab.complex import nn_data as DA, place as PL, place2 as P2, stack as S2


def test_shares_dead_heat():
    race = np.array([1, 1, 1, 1, 2, 2, 2])
    key = np.array([1, 1, 3, 999, 2, 1, 3], float)       # race 1: dead heat for first, one dnf
    w, t, b = PL.shares(race, key)
    assert np.allclose(w[:4], [0.5, 0.5, 0, 0]) and np.allclose(w[4:], [0, 1, 0])
    assert np.isclose(t[:4].sum(), 3) and np.isnan(t[4:]).all()       # race 2 has 3 runners: no top-3 share
    assert np.isclose(b[:4].sum(), 2) and b[3] == 1


def test_fit_recovers_coefficients():
    rng = np.random.default_rng(0)
    R, K = 4000, 6
    race = np.repeat(np.arange(R), K)
    Z = rng.normal(size=(R * K, 2))
    beta = np.array([1.0, -0.5])
    eta = Z @ beta + rng.gumbel(size=R * K)
    key = np.empty(R * K)
    for r in range(R):
        s = slice(r * K, (r + 1) * K)
        key[s] = np.argsort(np.argsort(-eta[s])) + 1
    yw, _, _ = PL.shares(race, key)
    b, info = PL.fit(Z, yw, race, 1, ridge=0.0, log=lambda s: None)
    assert info["converged"] and np.allclose(b, beta, atol=0.06)
    p = PL.predict(Z @ b, race, 1)
    assert np.allclose(pd.Series(p).groupby(race).sum(), 1)
    # the offset logit agrees with the plain one at offset 0
    b2 = S2.fit_offset(Z, np.zeros(len(race)), yw, race, 0.0)
    assert np.allclose(b, b2, atol=1e-3)


def test_p_second_sums_to_one():
    rng = np.random.default_rng(1)
    race = np.repeat(np.arange(50), 6)
    e1, e2 = rng.normal(size=300), rng.normal(size=300)
    p1 = P2.softmax(e1, race)
    p2 = P2.p_second(p1, e2, race)
    assert np.allclose(pd.Series(p2).groupby(race).sum(), 1)
    assert np.allclose(pd.Series(p1 + p2).groupby(race).sum(), 2)


# ---------------------------------------------------------------- as-at on synthetic tables

DAYS = pd.to_datetime(["2015-01-01", "2015-02-01", "2015-03-01", "2015-03-01", "2015-04-01"])


def _tables(seed=0, perturb_from=None):
    """Two dogs, five race days (one dog runs twice on 2015-03-01: a trial and a race); values random. With
    perturb_from, every run on or after that date gets other values."""
    rng = np.random.default_rng(seed)
    rows = []
    for d, day in enumerate(DAYS):
        for dog in (1, 2):
            rows.append({"race_id": 100 + d, "runner_id": dog, "race_date": day.date(), "event_seq": d,
                         "venue_id": 1 + d % 2, "distance_m": 480, "race_kind": "trial" if d == 2 else "race"})
    m = pd.DataFrame(rows)
    n = len(m)
    rnd = lambda: rng.normal(size=n)  # noqa: E731
    m = m.assign(entry_status="ran", speed_par_net=rnd(), speed_par=rnd(), early_speed_par=rnd(), late_speed_par=rnd(),
                 nfp=rnd(), place=np.tile([1, 2], n // 2), n_took_part=2, behind_s=np.abs(rnd()), led_early=1.0,
                 break_quick=0.0, break_slow=0.0, break_missed=0.0, line_pos=0.0, tr_any=0.0, tr_early=0.0,
                 tr_late=0.0, tr_severe=0.0, start_pos=np.tile([1, 2], n // 2), early_rank=np.tile([1, 2], n // 2))
    if perturb_from is not None:
        late = pd.to_datetime(m.race_date) >= pd.Timestamp(perturb_from)
        for c in ("speed_par_net", "speed_par", "early_speed_par", "late_speed_par", "nfp", "behind_s"):
            m.loc[late, c] = rng.normal(size=late.sum()) * 10
    e = m[["race_id", "runner_id", "race_date", "venue_id", "distance_m", "race_kind", "start_pos",
           "entry_status", "event_seq"]].assign(trainer_id=7, finish_pos=m.place, race_status="resulted")
    return e, m


def _con(e, m):
    con = duckdb.connect()
    con.register("e_df", e)
    con.register("m_df", m)
    con.execute("CREATE TABLE ev AS SELECT * FROM e_df")
    con.execute("CREATE TABLE mf AS SELECT * FROM m_df")
    return con


@pytest.mark.parametrize("day", ["2015-03-01", "2015-04-01"])
def test_lags_use_earlier_days_only(day):
    """REC's lags and the network's arrays for the targets on `day` are unchanged when every run on or after `day`
    changes (the trial on 2015-03-01 is a same-day run: it must not count either)."""
    out = []
    for pf in (None, day):
        e, m = _tables(perturb_from=pf)
        con = _con(e, m)
        tg = e[(e.race_kind == "race") & (pd.to_datetime(e.race_date) == pd.Timestamp(day))]
        A, _ = S2.lags(con, tg.race_id.to_numpy(), tg.runner_id.to_numpy(), "ev", "mf")
        T, A8, V, E, Y, G = DA.build(con, "ev", "mf", where="year(race_date) = 2015", log=lambda s: None)
        sel = (pd.to_datetime(T.race_date) == pd.Timestamp(day)).to_numpy()
        out.append((A, A8[sel], E[sel], G[sel]))
    for a, b in zip(*out):
        assert np.array_equal(np.nan_to_num(a, nan=-7), np.nan_to_num(b, nan=-7))


def test_lags_see_the_past():
    """The 2015-04-01 targets do see the earlier runs (the test above is not vacuous)."""
    e, m = _tables()
    con = _con(e, m)
    T, A8, V, E, Y, G = DA.build(con, "ev", "mf", where="year(race_date) = 2015", log=lambda s: None)
    last = (pd.to_datetime(T.race_date) == pd.Timestamp("2015-04-01")).to_numpy()
    # 3 earlier race days + the trial; VarLab's ASOF join matches either run of a day with two (the trial and the
    # race of 2015-03-01), so the count is 3 or 4: kept as VarLab's (rare in the data)
    assert np.isin(A8[last][:, :, DA.RUNF.index("present")].sum(1), (3, 4)).all()
    assert np.isin(G[last][:, :, DA.GRUF.index("present")].sum(1), (3, 4)).all()
    assert (A8[last][:, :, DA.RUNF.index("present")].sum(1) >= 3).all()
    assert (T.n_field == 2).all()
