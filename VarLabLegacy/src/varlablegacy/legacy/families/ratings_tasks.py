"""Per-date ratings tasks run in the ratings pool (T3 R1, ARCHITECTURE §4.4).

Each task prepares one date's system, solves it and formats the date's result frame inside the worker, from arrays
shared once per call (``plan/ratings_pool.py``). The kernel functions are the ones the in-process path runs
(``prepare_date``, ``solve_date``, ``assign_date``), on the same arrays, so values are identical. Before R1 the main
process prepared every system serially and pickled each one to the pool (T3 H8, H12).
"""

from __future__ import annotations

import pandas as pd

from varlablegacy.legacy.kernels import matchup_ratings as mu
from varlablegacy.legacy.kernels import run_ratings as rr
from varlablegacy.legacy.plan.ratings_pool import ArrayRef, attach_all, cached_object


def rr_date(rf: rr.RatingFrame, date_id: int) -> pd.DataFrame | None:
    """V030, one date: ``None`` when the date has no valid system (legacy ``isValid``)."""
    system = rr.prepare_date(rf, date_id)
    if system is None:
        return None
    beta = rr.solve_date(system, rf.spec.tolerance, rf.spec.shrink_cap)
    return rr.assign_date(rf, system, beta, rf.base)


def rr_date_task(args: tuple[dict[str, ArrayRef], rr.RunRatingsSpec, str, tuple[int, ...], int]) -> pd.DataFrame | None:
    refs, spec, base, n_codes, date_id = args
    group = next(iter(refs.values())).group
    rf = cached_object((group, "rr", base, spec),
                       lambda: rr.RatingFrame.from_arrays(spec, base, attach_all(refs), n_codes))
    return rr_date(rf, date_id)


def mu_date(rp: mu.RatingPairs, date_id: int) -> pd.DataFrame | None:
    """V031, one date: ``None`` when the date has no valid system."""
    system = mu.prepare_date(rp, date_id)
    if system is None:
        return None
    return mu.assign_date(rp.spec, system, mu.solve_date(system, rp.spec.tolerance))


def mu_date_task(args: tuple[dict[str, ArrayRef], mu.MatchupRatingsSpec, int]) -> pd.DataFrame | None:
    refs, spec, date_id = args
    group = next(iter(refs.values())).group
    rp = cached_object((group, "mu", spec), lambda: mu.RatingPairs.from_arrays(spec, attach_all(refs)))
    return mu_date(rp, date_id)
