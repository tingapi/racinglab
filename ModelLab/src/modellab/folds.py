"""Time folds. ModelLab's rule is walk-forward only: a fold never trains on dates at or after its test fold.

The one exception is leave-one-year-out for the VarLab replication benchmark (docs/DECISIONS.md, 2026-12-19):
`check(..., benchmark_only=True)` allows it, and nothing else may pass that flag.
"""


def check(folds, benchmark_only=False):
    """folds: {test_year: tuple of train years}. Refuses a fold that trains on its test year, and (unless
    benchmark_only) one that trains on a later year."""
    for test, train in folds.items():
        if test in train:
            raise ValueError(f"fold {test} trains on its own test year")
        if not benchmark_only and max(train) >= test:
            raise ValueError(f"fold {test} trains on {max(train)}: walk-forward only")
    return folds


def walk_forward(years, first_test):
    """Expanding window: each test year from first_test trains on every earlier year in `years`."""
    years = sorted(years)
    return check({y: tuple(x for x in years if x < y) for y in years if y >= first_test})
