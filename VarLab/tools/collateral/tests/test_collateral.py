"""Collateral form (tools/collateral/model.py) on synthetic races: abilities are recovered, a dog that has not run
moves when a past rival runs again, nothing of the target day is used, and a warm start equals a cold solve."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import model as M  # noqa: E402

Q, P0, S2 = 0.01, 4.0, 1.0


def _data(rows):
    dog, day, race, y = (np.array(v) for v in zip(*rows))
    return M.Data(dog, day, race, y.astype(float))


def _random_races(seed=0, n_dogs=120, n_days=200, per_day=6, size=6):
    rng = np.random.default_rng(seed)
    ability = rng.normal(0, 1.5, n_dogs)
    rows, rid = [], 0
    for d in range(n_days):
        for _ in range(per_day):
            dogs = rng.choice(n_dogs, size, replace=False)
            going = rng.normal(99, 2)                      # race effect: cancels within the race
            for g in dogs:
                rows.append((int(g), d, rid, going + ability[g] + rng.normal(0, 1)))
            rid += 1
    return _data(rows), ability


def test_abilities_recovered_race_effects_cancel():
    D, ability = _random_races()
    M.solve(D, 200 - M.WINDOW, 200, Q, P0)
    cnt = M.state_counts(D)
    mu, sd, n, _, _ = M.targets(D, cnt, np.arange(120), 200, Q, P0, S2)
    assert np.corrcoef(mu, ability)[0, 1] > 0.95
    assert (n > 0).all() and np.isfinite(sd).all()


def test_unrun_dog_moves_when_its_rival_runs_again():
    # day 0: A (1) and B (2) meet; day 5: B meets C (3), a much better dog, and is beaten by far.
    base = [(1, 0, 10, 100.0), (2, 0, 10, 99.0)]
    later = [(2, 5, 11, 95.0), (3, 5, 11, 101.0)]
    D0, D1 = _data(base), _data(base + later)
    for D in (D0, D1):
        M.solve(D, -1000, 6, Q, P0)
    a0 = M.targets(D0, M.state_counts(D0), [1, 2], 6, Q, P0, S2)[0]
    a1 = M.targets(D1, M.state_counts(D1), [1, 2], 6, Q, P0, S2)[0]
    # B looks worse after day 5, so A (who beat B by 1) is rated lower too, though A has not run since day 0
    assert a1[1] < a0[1]
    assert a1[0] < a0[0] - 1e-3
    assert a1[0] > a1[1]                                           # A still rated above B, whom it beat


def test_target_day_not_used():
    D, _ = _random_races(seed=1, n_days=50)
    day = 30
    M.solve(D, day - M.WINDOW, day, Q, P0)
    cnt = M.state_counts(D)
    mu, sd, n, nm, days = M.targets(D, cnt, np.arange(120), day, Q, P0, S2)
    # change every run on the target day and later: the values for that day must not move
    y2 = D.y.copy()
    y2[D.day >= day] += 50
    D2 = M.Data(D.dog, D.day, D.race_ids[D.race], y2)
    M.solve(D2, day - M.WINDOW, day, Q, P0)
    mu2, sd2, n2, _, days2 = M.targets(D2, M.state_counts(D2), np.arange(120), day, Q, P0, S2)
    assert np.allclose(mu, mu2, atol=1e-6) and np.allclose(sd, sd2) and (n == n2).all()
    assert np.nanmin(days) >= 1                                    # the last state is before the day


def test_warm_start_equals_cold():
    D, _ = _random_races(seed=2, n_days=80)
    for day in range(40, 80):                                      # day by day, warm-started
        M.solve(D, day - M.WINDOW, day, Q, P0)
    warm = D.a.copy()
    Dc, _ = _random_races(seed=2, n_days=80)
    M.solve(Dc, 79 - M.WINDOW, 79, Q, P0)                          # one cold solve on the same window
    m = Dc.s_day < 79
    assert np.allclose(warm[m], Dc.a[m], atol=1e-5)


def test_p_best_sums_to_one_and_orders():
    race = np.array([0, 0, 0, 1, 1])
    p = M.p_best(race, np.array([1.0, 0.0, -1.0, 0.0, 0.0]), np.full(5, 0.5), 1.0)
    assert np.isclose(p[:3].sum(), 1) and np.isclose(p[3:].sum(), 1)
    assert p[0] > p[1] > p[2]
