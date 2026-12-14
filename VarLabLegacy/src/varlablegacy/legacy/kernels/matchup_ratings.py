"""Match-up ratings (V031): recency-weighted pairwise ratings per run date (special-routine kernel).

Legacy ``PyVarCalculator/PyVarCalculatorRatings.py``: ``_CalcMatchUpRatings`` (310-356: pair frame, row filter,
formatting), ``_CalcMatchUpRatingsProcesses`` (358-372: one fit per date), ``_PrepMatchupRatingsInputs`` (383-451:
system per date), ``_ProcessMatchupRatingsInputs`` (453-472: solve, assign), ``_set_row_csr`` (852-878),
``MatchupRatingsFitParams`` (946-965). Spec card ``docs/migration/variables/V031.md``.

For one call (entity id field, base variable ``y``, half-life) and a run date ``D``:

- pairs = the all-time frame self-joined on race (pandas 1.1.5 inner merge order: races by first appearance, then left
  rows x right rows; self-pairs included), filtered as legacy (``rating_pairs``);
- today's runners = unique ids of pair rows dated ``D`` (first appearance); history = pairs with different ids,
  ``0 < D - date <= max_days_hist`` and both ``y`` present, weight ``w = exp(-(D - date) * ln2 / hl)`` in float32
  (``legacy_exp``), kept when ``w > weight_floor``;
- ids sorted -> index; ``A`` = weighted Laplacian (``A_ii`` = sum of i's weights, ``A_ij`` = -sum of the pair's weights,
  float32 values), ``rhs_i`` = sum over i's pairs of ``(sum w*y_i - sum w*y_j)``; the last row of both is replaced by
  the centring constraint ``sum x = 0`` (legacy ``_set_row_csr``). Group sums follow pandas 1.1.5 (float64, naive, row
  order; cast back to the column dtype), so ``rhs`` is float32 in statics and float64 in resulter periods;
- ``x = lsmr(A, rhs)`` (``lsmr_legacy``: scipy 1.7.3 incl. its float32 path, exactly-rounded norm: DISC-011);
- today's runners get ``x`` of their id, NaN without history (legacy left merge).

Generic: id / date / race fields, label, base var, half-life, history cap, weight floor and tolerance are parameters
(``config/matchup_ratings_calls.csv``). No I/O. Units: those of ``y``. Deviations: DISC-011 (norm). DISC-012
(disconnected groups have no common scale) is reproduced as legacy does.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
import scipy.sparse as sp

from varlablegacy.legacy.kernels.lsmr_legacy import lsmr_legacy
from varlablegacy.legacy.kernels.numerics import legacy_exp

MATCHUPRATE_TAG = "_matchuprate_"


@dataclass(frozen=True)
class MatchupRatingsSpec:
    """One match-up fit (legacy ``MatchupRatingsFitParams`` as set in ``_CalcMatchUpRatings``)."""

    date_field: str
    race_field: str
    id_field: str
    label: str                       # historic label of the element, e.g. 'hr'
    base: str
    half_life: int
    max_days_hist: int
    weight_floor: float = 0.005
    tolerance: float = 1e-6

    @property
    def output_name(self) -> str:
        """Legacy ``getOutputVarName``."""
        mid = f"_rw{self.half_life}" if self.half_life > 0 else ""
        return f"{self.label}{mid}{MATCHUPRATE_TAG}{self.base}"


def max_days_hist(half_life: int, short_multiplier: int = 8, long_multiplier: int = 5, switch: int = 30) -> int:
    """Legacy ``_CalcMatchUpRatings:321``: ``hl * 8`` if ``hl <= 30`` else ``hl * halfLifeMultipler`` (5)."""
    return half_life * (short_multiplier if half_life <= switch else long_multiplier)


class PairIndex:
    """Pair rows of a frame self-joined on race, in pandas 1.1.5 inner-merge order (shared by all calls of a period).

    ``left`` / ``right`` are row positions in ``frame``. Rows with a null race are left out (legacy keeps them through
    the merge, NaN matching NaN, and its row filter then drops them)."""

    def __init__(self, frame: pd.DataFrame, race_field: str) -> None:
        race = frame[race_field].to_numpy()
        rows = np.flatnonzero(~pd.isna(race))
        codes, _ = pd.factorize(race[rows])                       # races in first-appearance order
        order = rows[np.argsort(codes, kind="stable")]            # rows grouped by race, frame order inside
        sizes = np.bincount(codes)
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        size_of_row = np.repeat(sizes, sizes)                     # per grouped row: its race size
        start_of_row = np.repeat(starts, sizes)
        self.left = np.repeat(order, size_of_row)
        block = np.repeat(np.cumsum(size_of_row) - size_of_row, size_of_row)
        self.right = order[np.repeat(start_of_row, size_of_row) + (np.arange(len(self.left)) - block)]


@dataclass
class RatingPairs:
    """One call's filtered pair rows (legacy ``RatingData`` after ``_CalcMatchUpRatings:337``) as arrays."""

    spec: MatchupRatingsSpec
    dates: np.ndarray            # float32
    races: np.ndarray
    ids: np.ndarray              # float32
    ids_c: np.ndarray
    y: np.ndarray                # own dtype (float32 statics, float64 resulter periods)
    y_c: np.ndarray

    def __post_init__(self) -> None:
        self._order = np.argsort(self.dates, kind="stable")
        self._sorted = self.dates[self._order]

    def arrays(self) -> dict[str, np.ndarray]:
        """The pair arrays (T3 R1: shared with pool workers; ``from_arrays`` rebuilds the object without re-sorting)."""
        return {"dates": self.dates, "races": self.races, "ids": self.ids, "ids_c": self.ids_c, "y": self.y,
                "y_c": self.y_c, "order": self._order, "sorted": self._sorted}

    @classmethod
    def from_arrays(cls, spec: MatchupRatingsSpec, arrays: dict[str, np.ndarray]) -> RatingPairs:
        rp = cls.__new__(cls)
        rp.spec = spec
        for f in ("dates", "races", "ids", "ids_c", "y", "y_c"):
            setattr(rp, f, arrays[f])
        rp._order, rp._sorted = arrays["order"], arrays["sorted"]
        return rp

    def frame(self) -> pd.DataFrame:
        """Legacy column layout (``ThisRatingData``)."""
        s = self.spec
        return pd.DataFrame({s.date_field: self.dates, s.race_field: self.races, s.id_field: self.ids,
                             s.base: self.y, s.id_field + SUFFIX: self.ids_c, s.base + SUFFIX: self.y_c})

    def window(self, date_id: int) -> np.ndarray:
        """Positions with ``date_id - max_days_hist <= date <= date_id``, in pair order."""
        lo = np.searchsorted(self._sorted, np.float32(date_id - self.spec.max_days_hist), side="left")
        hi = np.searchsorted(self._sorted, np.float32(date_id), side="right")
        return np.sort(self._order[lo:hi])


SUFFIX = "_competitor"


def current_run_date_id(run_start_id: int, run_end_id: int) -> int:
    """Legacy ``_CalcMatchUpRatings:336``: the run date whose null base values are tolerated. VarLabLegacy
    (constants.EVERY_PERIOD_DATE_IS_CURRENT): the first such date; every later date is current too (``rating_pairs``)."""
    from varlablegacy.legacy.constants import EVERY_PERIOD_DATE_IS_CURRENT
    if EVERY_PERIOD_DATE_IS_CURRENT:
        return run_start_id
    return run_end_id if run_start_id == run_end_id else run_end_id + 1


def rating_pairs(frame: pd.DataFrame, pairs: PairIndex, spec: MatchupRatingsSpec, current_date_id: int) -> RatingPairs:
    """Legacy ``_CalcMatchUpRatings:333-337``: the pair frame of ``(date, race, id, y)`` x ``(race, id, y)``; rows with
    every non-y column present and (on the current run date or with both y present)."""
    date = frame[spec.date_field].to_numpy()
    race = frame[spec.race_field].to_numpy()
    ids = frame[spec.id_field].to_numpy()
    y = frame[spec.base].to_numpy()
    L, R = pairs.left, pairs.right
    ok = ~pd.isna(date[L]) & ~pd.isna(ids[L]) & ~pd.isna(ids[R])
    from varlablegacy.legacy.constants import EVERY_PERIOD_DATE_IS_CURRENT

    current = (date[L] >= current_date_id) if EVERY_PERIOD_DATE_IS_CURRENT else (date[L] == current_date_id)
    ok &= current | (~pd.isna(y[L]) & ~pd.isna(y[R]))
    L, R = L[ok], R[ok]
    return RatingPairs(spec, date[L], race[L], ids[L], ids[R], y[L], y[R])


@dataclass
class DateSystem:
    """The system of one run date (legacy ``MatchupRatingsDataForDate``)."""

    date_id: int
    A: sp.csr_matrix
    rhs: np.ndarray
    uniques: np.ndarray          # sorted ids (row / column order)
    diagonals: np.ndarray        # float32
    today: np.ndarray            # today's ids, first-appearance order (float32)


def _group_sum(codes: np.ndarray, values: np.ndarray, n: int) -> np.ndarray:
    """pandas 1.1.5 groupby sum: float64, naive in row order, cast back to the values' dtype."""
    return np.bincount(codes, weights=values.astype(np.float64), minlength=n).astype(values.dtype)


def prepare_date(rp: RatingPairs, date_id: int) -> DateSystem | None:
    """Legacy ``_PrepMatchupRatingsInputs``; ``None`` when there is no history or no runner on the date."""
    spec = rp.spec
    pos = rp.window(date_id)
    diff = np.float32(date_id) - rp.dates[pos]                         # float32, as legacy
    today = pd.unique(rp.ids[pos[diff == 0]])
    hmask = ((rp.ids[pos] != rp.ids_c[pos]) & (diff > 0) & (diff <= spec.max_days_hist)
             & ~np.isnan(rp.y[pos]) & ~np.isnan(rp.y_c[pos]))
    rcy = np.float32(math.log(2) / spec.half_life) if spec.half_life > 0 else np.float32(0)
    w = legacy_exp(-diff[hmask] * rcy)                                 # float32
    keep = w > np.float32(spec.weight_floor)
    hist, w = pos[hmask][keep], w[keep]
    if len(hist) == 0 or len(today) == 0:
        return None
    uniques, ri = np.unique(rp.ids[hist], return_inverse=True)
    n = len(uniques)
    rj = np.searchsorted(uniques, rp.ids_c[hist])
    if not np.array_equal(uniques[np.minimum(rj, n - 1)], rp.ids_c[hist]):
        raise ValueError("a competitor id has no history row of its own (pair frame not symmetric)")
    diagonals = _group_sum(ri, w, n)
    rw_y, rw_yc = rp.y[hist] * w, rp.y_c[hist] * w                     # y's dtype (float32 x float32 stays float32)
    codes, keys = pd.factorize(ri.astype(np.int64) * n + rj)            # (i, j) groups, first appearance (sort=False)
    m = len(keys)
    W = _group_sum(codes, w, m)
    net = _group_sum(codes, rw_y, m) - _group_sum(codes, rw_yc, m)
    gi, gj = keys // n, keys % n
    rhs = _group_sum(gi, net, n)
    rhs[n - 1] = 0
    # A: off-diagonals -W, diagonals +Diagonals (float32), canonical CSR (scipy sorts columns per row), last row = ones
    rows = np.concatenate([gi, np.arange(n)])
    cols = np.concatenate([gj, np.arange(n)])
    vals = np.concatenate([-W, diagonals]).astype(np.float64)
    order = np.lexsort((cols, rows))
    rows, cols, vals = rows[order], cols[order], vals[order]
    keep_rows = rows != n - 1
    rows, cols, vals = rows[keep_rows], cols[keep_rows], vals[keep_rows]
    rows = np.concatenate([rows, np.full(n, n - 1)])
    cols = np.concatenate([cols, np.arange(n)])
    vals = np.concatenate([vals, np.ones(n)])
    indptr = np.concatenate([[0], np.cumsum(np.bincount(rows, minlength=n))])
    A = sp.csr_matrix((vals, cols.astype(np.int32), indptr.astype(np.int32)), shape=(n, n))
    return DateSystem(date_id, A, rhs, uniques, diagonals, today)


def solve_date(system: DateSystem, tolerance: float) -> np.ndarray:
    """Legacy ``_ProcessMatchupRatingsInputs``: the LSMR solution per unique id."""
    return lsmr_legacy(system.A, system.rhs, atol=tolerance, btol=tolerance).x


def assign_date(spec: MatchupRatingsSpec, system: DateSystem, x: np.ndarray) -> pd.DataFrame:
    """Today's runners with their rating (NaN without history): legacy's left merge, columns
    ``[id (int32), date (float32), name]``."""
    n = len(system.uniques)
    pos = np.searchsorted(system.uniques, system.today)
    seen = (pos < n) & (system.uniques[np.minimum(pos, n - 1)] == system.today)
    vals = np.where(seen, x[np.minimum(pos, n - 1)], np.nan)
    return pd.DataFrame({spec.id_field: system.today.astype(np.int32),        # legacy astype(int): int32 on Windows
                         spec.date_field: np.full(len(system.today), system.date_id, dtype=np.float32),
                         spec.output_name: vals})


def solve_task(args: tuple[DateSystem, float]) -> np.ndarray:
    """``solve_date`` on one task tuple (picklable for process pools)."""
    return solve_date(*args)


def prepare_systems(rp: RatingPairs, date_ids: Iterable[int]) -> list[DateSystem]:
    """The valid date systems of one call."""
    return [s for s in (prepare_date(rp, int(d)) for d in date_ids) if s is not None]


def assemble(spec: MatchupRatingsSpec, systems: Sequence[DateSystem], xs: Sequence[np.ndarray]) -> pd.DataFrame:
    """Legacy ``_CalcMatchUpRatings`` formatting: dates concatenated, indexed by (id, date); empty frame when no date
    is valid."""
    return assemble_frames(spec, [assign_date(spec, s, x) for s, x in zip(systems, xs, strict=True)])


def assemble_frames(spec: MatchupRatingsSpec, frames: Sequence[pd.DataFrame]) -> pd.DataFrame:
    """``assemble`` from the valid dates' ``assign_date`` frames in date order (T3 R1: frames built in pool workers)."""
    if not frames:
        return pd.DataFrame()
    out = pd.concat(list(frames), ignore_index=True)
    # pandas 1.1.5 has only Int64Index / Float64Index: legacy's set_index widens the int32 / float32 levels
    out[spec.id_field] = out[spec.id_field].astype(np.int64)
    out[spec.date_field] = out[spec.date_field].astype(np.float64)
    return out.set_index([spec.id_field, spec.date_field])


def matchup_ratings(rp: RatingPairs, date_ids: Iterable[int], solve_map: Callable = map) -> pd.DataFrame:
    """Legacy ``_CalcMatchUpRatingsProcesses`` + formatting for one call; ``solve_map`` runs the per-date solves."""
    systems = prepare_systems(rp, date_ids)
    xs = list(solve_map(solve_task, [(s, rp.spec.tolerance) for s in systems]))
    return assemble(rp.spec, systems, xs)
