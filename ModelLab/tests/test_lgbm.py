import numpy as np

from modellab import clogit, lgbm


def _races(n_races=3000, seed=1):
    rng = np.random.default_rng(seed)
    sizes = rng.integers(4, 7, n_races)
    race_id = np.repeat(np.arange(n_races), sizes)
    n = len(race_id)
    bf = rng.normal(0, 1, n)
    x = rng.normal(0, 1, n)
    util = bf + np.where(x > 0.5, 0.8, 0.0) + rng.gumbel(size=n)
    st = clogit.starts_of(race_id)
    sizes_, race = clogit.races(st, n)
    best = np.maximum.reduceat(util, st)
    won = (util == best[race]).astype(np.int8)
    return race_id, bf, x, won, st


def test_softmax_sums_to_one_per_race():
    race_id, bf, _, _, st = _races(50)
    p = lgbm._softmax(bf * 3, st)
    assert np.allclose(np.add.reduceat(p, st), 1.0)


def test_objective_gradient_and_floor():
    race_id, bf, _, won, st = _races(50)

    class D:
        def get_label(self):
            return won.astype(float)
    g, h = lgbm.objective(st)(bf, D())
    p = lgbm._softmax(bf, st)
    assert np.allclose(g, p - won)
    assert np.allclose(np.add.reduceat(g, st), 0.0)           # one winner per race: gradients sum to zero
    assert (h >= lgbm.HESS_FLOOR).all()


def test_fit_learns_beyond_the_start():
    race_id, bf, x, won, st = _races()
    test = race_id >= 2400
    tr = ~test
    rtr = race_id[tr]
    valid = np.isin(rtr, np.arange(0, 2400, 7))
    f = lgbm.fit(np.column_stack([bf, x])[tr], won[tr], rtr, bf[tr], valid,
                 {"min_data_in_leaf": 200, "num_threads": 1})
    assert 0.8 < f.bf_coef < 1.2
    assert f.rounds == f.best_iteration + lgbm.EARLY_STOP or f.rounds == lgbm.MAX_ROUNDS
    st_te = clogit.starts_of(race_id[test])
    ll_start = lgbm.race_ll(f.bf_coef * bf[test], won[test], st_te)
    ll = lgbm.race_ll(lgbm.predict(f, np.column_stack([bf, x])[test], bf[test]), won[test], st_te)
    assert ll.mean() > ll_start.mean()
