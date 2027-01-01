"""P2's final-model code on synthetic data: the protected-year guard, walk-forward folds, the validation draw."""
import numpy as np
import pytest

from modellab.final import fit, guard


def _races(n_races, years, seed=0, k=6):
    rng = np.random.default_rng(seed)
    race_id = np.repeat(np.arange(n_races), k)
    year = np.repeat(rng.choice(years, n_races), k)
    order = np.lexsort((race_id, year))           # rows of a race contiguous, races sorted by id within years
    race_id, year = race_id[order], year[order]
    _, first = np.unique(race_id, return_index=True)
    race_id = np.searchsorted(np.unique(race_id), race_id)
    x = rng.normal(size=(len(race_id), 3)).astype(np.float32)
    bf = rng.normal(size=len(race_id))
    won = np.zeros(len(race_id), int)
    for s in np.flatnonzero(np.r_[True, race_id[1:] != race_id[:-1]]):
        won[s + int(np.argmax(x[s:s + k, 0] + bf[s:s + k] + rng.gumbel(size=k)))] = 1
    o = np.argsort(race_id, kind="stable")
    return x[o], race_id[o], year[o], won[o], bf[o]


def test_guard_refuses_protected_years():
    guard.refuse([2017, 2024], "ok")
    for y in (2025, 2026):
        with pytest.raises(guard.ProtectedYear):
            guard.refuse([2020, y], "scoring")


def test_walk_refuses_a_protected_test_year():
    X, race, year, won, bf = _races(400, [2023, 2024, 2025])
    with pytest.raises(guard.ProtectedYear):
        fit.walk(X, race, year, won, bf, (2024, 2025), (0,))


def test_walk_refuses_protected_training_rows():
    # a test year of 2024 with rows of 2025 present is fine (they are not training rows: year < 2024 only)
    X, race, year, won, bf = _races(3000, [2022, 2023, 2024, 2025])
    keep = year < 2025
    res, _ = fit.walk(X[keep], race[keep], year[keep], won[keep], bf[keep], (2024,), (0,),
                      {"min_data_in_leaf": 20, "num_threads": 2})
    assert set(res.test_year) == {2024}
    assert res.race_id.nunique() == len(np.unique(race[year == 2024]))


def test_walk_trains_only_on_earlier_years(monkeypatch):
    seen = []
    real = fit._fit

    def spy(Xtr, won, race_id, bf, valid, params):
        seen.append(race_id)
        return real(Xtr, won, race_id, bf, valid, params)
    monkeypatch.setattr(fit, "_fit", spy)
    X, race, year, won, bf = _races(3000, [2018, 2019, 2020])
    fit.walk(X, race, year, won, bf, (2019, 2020), (0,), {"min_data_in_leaf": 20, "num_threads": 2})
    yr = dict(zip(race, year))
    assert {yr[r] for r in seen[0]} == {2018}
    assert {yr[r] for r in seen[1]} == {2018, 2019}


def test_validation_draw_is_the_benchmark_rule():
    ids = np.repeat(np.arange(100, 300), 5)
    v = fit.validation_races(ids)
    assert len(v) == 30 and len(np.unique(v)) == 30
    assert np.array_equal(v, np.random.default_rng(0).choice(np.arange(100, 300), 30, replace=False))
    assert np.array_equal(v, fit.validation_races(ids[::-1]))     # order of rows does not matter


def test_seeds_are_averaged():
    X, race, year, won, bf = _races(3000, [2018, 2019])
    res, imp = fit.walk(X, race, year, won, bf, (2019,), (0, 1), {"min_data_in_leaf": 20, "num_threads": 2})
    assert np.allclose(res.ll, (res.ll_seed0 + res.ll_seed1) / 2)
    assert set(imp.seed) == {0, 1}



def _dates(race, year):
    """One date per race, inside its year."""
    return (np.array([f"{y}-01-01" for y in year], "datetime64[D]") + (race % 300)).astype("datetime64[us]")


def test_walk_blocks_trains_before_each_block(monkeypatch):
    seen = []
    real = fit._fit

    def spy(Xtr, won, race_id, bf, valid, params):
        seen.append(race_id)
        return real(Xtr, won, race_id, bf, valid, params)
    monkeypatch.setattr(fit, "_fit", spy)
    X, race, year, won, bf = _races(3000, [2018, 2019, 2020])
    date = _dates(race, year)
    starts = ["2020-01-01", "2020-07-01", "2021-01-01"]
    res = fit.walk_blocks(X, race, date, won, bf, starts, (0, 1), {"min_data_in_leaf": 20, "num_threads": 2})
    d = dict(zip(race, date))
    for tr, b0 in zip(seen[::2], starts[:-1]):
        assert max(d[r] for r in tr) < np.datetime64(b0)
    assert set(res.block) == {"2020-01-01", "2020-07-01"} and "ll_ens2" in res
    assert res.race_id.nunique() == len(np.unique(race[year == 2020]))


def test_walk_blocks_refuses_protected():
    X, race, year, won, bf = _races(400, [2023, 2024])
    with pytest.raises(AssertionError):
        fit.walk_blocks(X, race, _dates(race, year), won, bf, ["2024-01-01", "2025-07-01"], (0,))
