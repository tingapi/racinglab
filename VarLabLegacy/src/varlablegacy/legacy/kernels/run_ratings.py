"""Run ratings (V030): recency-weighted additive least-squares ratings per run date (special-routine kernel).

Legacy ``PyVarCalculator/PyVarCalculatorRatings.py``: ``_CalcRunRatings`` (136-179, row filter),
``_CalcRunRatingsProcesses`` (181-195, one fit per date), ``_PrepRunRatingsInputs`` (206-279, system per date),
``_ProcessRunRatingsInputs`` (281-305, solve, shrink, assign), ``RunRatingsFitParams`` (895-943). Spec card
``docs/migration/variables/V030.md``.

For a base variable ``y`` and a run date ``D``:

- history = rows with ``0 < D - date <= max_days_hist`` and ``y`` not NaN; today = rows with ``date == D``;
- weight ``w = exp(-(D - date) * ln2 / half_life)`` in float32 (legacy's numpy 1.19 casts the float64 scalar to
  float32; ``legacy_exp`` reproduces its float32 ``exp``);
- one column block per dimension (unique keys over history, sorted, numbered after the previous block); row i holds
  ``w_i`` in each of its dimension columns; with centering, one extra row per dimension holds 1.0 in every column of
  that block (rhs 0); rhs = y * w in the wider of the two dtypes (float32 for a float32 base column, float64 when
  the all-time frame holds it as float64, e.g. resulter periods), then float64;
- ``x = lsmr(A, rhs)`` (``lsmr_legacy``: scipy 1.7.3 algorithm, exactly-rounded norm, Gate A option B), shrunk by
  ``1 - exp(-min(n_runs, shrink_cap))`` where ``n_runs`` = history rows per column;
- today's rows whose every dimension is in history get the dimension's rating; the others are dropped (legacy inner
  merge).

Kernels are generic: dimension key columns, labels, half-life, history cap, tolerance and shrink cap are parameters
(``config/run_ratings_calls.csv``). No I/O. ``solve_map`` lets the caller run the per-date solves in parallel.
Units: those of ``y`` (ratings are additive effects on ``y``). Deviations from legacy: DISC-011 (the solve's norm).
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

RUNRATE_TAG = "_runrate_"


@dataclass(frozen=True)
class RunRatingsSpec:
    """One run-ratings fit configuration (legacy ``RunRatingsFitParams`` as set in ``_CalcRunRatings``)."""

    dimensions: tuple[tuple[str, ...], ...]     # key columns per dimension, legacy order
    labels: tuple[str, ...]                     # historic label per dimension, e.g. 'hr', 'hdkp'
    join_fields: tuple[str, ...]                # (date id, race id, runner id)
    half_life: int
    max_days_hist: int
    tolerance: float = 1e-6
    shrink_cap: float = 16.0
    center: bool = True
    recency_weight_obs: bool = True

    def output_name(self, label: str, base: str) -> str:
        """Legacy ``getOutputVarName``."""
        mid = f"_rw{self.half_life}" if self.half_life > 0 else ""
        return f"{label}{mid}{RUNRATE_TAG}{base}"

    def required_fields(self, base: str) -> list[str]:
        """Legacy ``getRequiredFields``: join fields, then dimension keys not already listed, then the base var."""
        keys = [c for dim in self.dimensions for c in dim]
        return list(self.join_fields) + [c for c in keys if c not in self.join_fields] + [base]


def base_variable(name: str) -> str:
    """The base variable of a ``..._runrate_<base>`` name (legacy ``x.split('_runrate_')[1]``)."""
    return name.split(RUNRATE_TAG)[1]


def current_run_date_id(run_start_id: int, run_end_id: int) -> int:
    """Legacy ``_CalcRunRatings:162``: the run date whose null base values are tolerated. VarLabLegacy
    (constants.EVERY_PERIOD_DATE_IS_CURRENT): the first such date; every later date is current too (``rating_rows``)."""
    from varlablegacy.legacy.constants import EVERY_PERIOD_DATE_IS_CURRENT
    if EVERY_PERIOD_DATE_IS_CURRENT:
        return run_start_id
    return run_end_id if run_start_id == run_end_id else run_end_id + 1


def rating_rows(frame: pd.DataFrame, base: str, spec: RunRatingsSpec, current_date_id: int) -> pd.DataFrame:
    """Legacy ``_CalcRunRatings:160-163``: required fields; rows with every non-base field present and (on the current
    run date or with the base var present)."""
    cols = spec.required_fields(base)
    data = frame.loc[:, cols]
    others = [c for c in cols if c != base]
    date = data[spec.join_fields[0]].to_numpy()
    from varlablegacy.legacy.constants import EVERY_PERIOD_DATE_IS_CURRENT

    current = (date >= current_date_id) if EVERY_PERIOD_DATE_IS_CURRENT else (date == current_date_id)
    keep = data[others].notna().all(axis=1).to_numpy() & (current | data[base].notna().to_numpy())
    return data.loc[keep]


@dataclass
class DateSystem:
    """The least-squares system of one run date (legacy ``RunRatingsDataForDate``)."""

    date_id: int
    A: sp.csr_matrix
    rhs: np.ndarray
    histcount: np.ndarray
    today_pos: np.ndarray            # positions (in the rating frame) of today's rows
    today_index: np.ndarray          # (n_today, n_dims) column index per dimension, -1 = not in history


def _block(hist_keys: np.ndarray, today_keys: np.ndarray, offset: int) -> tuple[np.ndarray, np.ndarray, int]:
    """Sorted unique history keys numbered from ``offset``; today's index (-1 if unseen). Keys are (rows, fields)."""
    nh = len(hist_keys)
    both = np.concatenate([hist_keys, today_keys])
    if both.shape[1] == 1:
        _, inv = np.unique(both[:, 0], return_inverse=True)
    else:
        _, inv = np.unique(both, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    present = np.zeros(int(inv.max()) + 1 if len(inv) else 0, dtype=bool)
    present[inv[:nh]] = True
    rank = np.cumsum(present) - 1
    hist_idx = rank[inv[:nh]] + offset
    t = inv[nh:]
    today_idx = np.where(present[t], rank[t] + offset, -1)
    return hist_idx.astype(np.int64), today_idx.astype(np.int64), int(present.sum())


def sorted_key_codes(keys: np.ndarray) -> np.ndarray:
    """T3 R2: codes of a dimension's keys (rows, fields) numbered in ``np.unique`` sorted order, once per rating frame.
    Rating rows have every key field present (``rating_rows``), so the equality classes and their order on any subset
    of rows are those of the whole frame."""
    if keys.shape[1] == 1:
        _, inv = np.unique(keys[:, 0], return_inverse=True)
        return inv.reshape(-1).astype(np.int64)
    # several fields: lexicographic numeric order by ``lexsort`` (first field primary) and a new code wherever a row
    # differs from the previous one; the same order and equality classes as ``np.unique(axis=0)`` (-0.0 == 0.0), which
    # took ~2.5 s per dimension on the 1.15M-row frame (T3 re-timing, C02)
    order = np.lexsort(keys.T[::-1])
    s = keys[order]
    new = np.ones(len(s), dtype=bool)
    if len(s) > 1:
        new[1:] = np.any(s[1:] != s[:-1], axis=1)
    codes = np.empty(len(s), dtype=np.int64)
    codes[order] = np.cumsum(new) - 1
    return codes


def _block_codes(hist_codes: np.ndarray, today_codes: np.ndarray, n_codes: int,
                 offset: int) -> tuple[np.ndarray, np.ndarray, int]:
    """``_block`` on frame-level sorted codes (T3 R2): history keys numbered from ``offset`` in sorted order, today's
    index (-1 if unseen). Same numbering as ``_block``: both rank the present history keys in sorted key order."""
    present = np.zeros(n_codes, dtype=bool)
    present[hist_codes] = True
    rank = np.cumsum(present) - 1
    hist_idx = rank[hist_codes] + offset
    today_idx = np.where(present[today_codes], rank[today_codes] + offset, -1)
    return hist_idx.astype(np.int64), today_idx.astype(np.int64), int(present.sum())


class RatingFrame:
    """A base var's rating rows as arrays, with a date index for window slicing (keeps legacy row order)."""

    def __init__(self, rows: pd.DataFrame, base: str, spec: RunRatingsSpec) -> None:
        self.spec = spec
        self.base = base
        self.join = rows.loc[:, list(spec.join_fields)].reset_index(drop=True)
        self.dates = rows[spec.join_fields[0]].to_numpy(dtype=np.float32)
        self.y = rows[base].to_numpy()             # own dtype: float32 (statics) or float64 (resulter periods)
        self.keys = [np.stack([rows[c].to_numpy(dtype=np.float64) for c in dim], axis=1) for dim in spec.dimensions]
        self._order = np.argsort(self.dates, kind="stable")
        self._sorted = self.dates[self._order]
        self.codes = [sorted_key_codes(keys) for keys in self.keys]               # T3 R2
        self.n_codes = [int(c.max()) + 1 if len(c) else 0 for c in self.codes]

    def arrays(self) -> dict[str, np.ndarray]:
        """The frame's arrays (T3 R1: shared with pool workers; ``from_arrays`` rebuilds the frame)."""
        out = {"dates": self.dates, "y": self.y, "order": self._order, "sorted": self._sorted}
        out.update({f"join{i}": self.join[c].to_numpy() for i, c in enumerate(self.spec.join_fields)})
        out.update({f"keys{i}": a for i, a in enumerate(self.keys)})
        out.update({f"codes{i}": a for i, a in enumerate(self.codes)})
        return out

    @classmethod
    def from_arrays(cls, spec: RunRatingsSpec, base: str, arrays: dict[str, np.ndarray],
                    n_codes: Sequence[int]) -> RatingFrame:
        """The frame ``arrays`` came from (same arrays, same dtypes; ``join`` with a fresh RangeIndex)."""
        rf = cls.__new__(cls)
        rf.spec, rf.base = spec, base
        rf.join = pd.DataFrame({c: arrays[f"join{i}"] for i, c in enumerate(spec.join_fields)})
        rf.dates, rf.y = arrays["dates"], arrays["y"]
        rf.keys = [arrays[f"keys{i}"] for i in range(len(spec.dimensions))]
        rf._order, rf._sorted = arrays["order"], arrays["sorted"]
        rf.codes = [arrays[f"codes{i}"] for i in range(len(spec.dimensions))]
        rf.n_codes = list(n_codes)
        return rf

    def window(self, date_id: int) -> np.ndarray:
        """Positions with ``date_id - max_days_hist <= date <= date_id``, in frame order."""
        lo = np.searchsorted(self._sorted, np.float32(date_id - self.spec.max_days_hist), side="left")
        hi = np.searchsorted(self._sorted, np.float32(date_id), side="right")
        return np.sort(self._order[lo:hi])


def prepare_date(rf: RatingFrame, date_id: int) -> DateSystem | None:
    """Legacy ``_PrepRunRatingsInputs``; ``None`` when there is no history or no runner on the date (``isValid``)."""
    spec = rf.spec
    pos = rf.window(date_id)
    diff = np.float32(date_id) - rf.dates[pos]                           # float32, as legacy
    today = pos[diff == 0]
    hmask = (diff > 0) & (diff <= spec.max_days_hist) & ~np.isnan(rf.y[pos])
    hist = pos[hmask]
    if len(today) == 0 or len(hist) == 0:
        return None
    rcy = np.float32(math.log(2) / spec.half_life) if spec.half_life > 0 else np.float32(0)
    w = legacy_exp(-diff[hmask] * rcy)                                   # float32
    nh, nd = len(hist), len(spec.dimensions)
    hist_cols, today_cols, sizes = [], [], []
    offset = 0
    for codes, n_codes in zip(rf.codes, rf.n_codes, strict=True):
        h, t, size = _block_codes(codes[hist], codes[today], n_codes, offset)
        hist_cols.append(h)
        today_cols.append(t)
        sizes.append(size)
        offset += size
    K = offset
    idx = np.stack(hist_cols, axis=1)                                    # (nh, nd): row entries in dimension order
    obs = w.astype(np.float64) if spec.recency_weight_obs else np.ones(nh)
    y = rf.y[hist]
    rhs = (y * w).astype(np.float64) if spec.recency_weight_obs else y.astype(np.float64)
    histcount = np.bincount(idx.ravel(), minlength=K)
    if spec.center:
        indices = np.concatenate([idx.ravel(), np.arange(K)])
        data = np.concatenate([np.repeat(obs, nd), np.ones(K)])
        indptr = np.concatenate([np.arange(nh + 1) * nd, nh * nd + np.cumsum(sizes)])
        A = sp.csr_matrix((data, indices, indptr), shape=(nh + nd, K))
        rhs = np.concatenate([rhs, np.zeros(nd)])
    else:
        A = sp.csr_matrix((np.repeat(obs, nd), idx.ravel(), np.arange(nh + 1) * nd), shape=(nh, K))
    return DateSystem(date_id, A, rhs, histcount, today, np.stack(today_cols, axis=1))


def solve_date(system: DateSystem, tolerance: float, shrink_cap: float) -> np.ndarray:
    """Legacy ``_ProcessRunRatingsInputs`` steps 1-2: the shrunk solution per column."""
    x = lsmr_legacy(system.A, system.rhs, atol=tolerance, btol=tolerance).x
    return x * (1 - (1 / np.exp(np.clip(system.histcount, 0, shrink_cap))))


def assign_date(rf: RatingFrame, system: DateSystem, beta: np.ndarray, base: str) -> pd.DataFrame:
    """Legacy ``_ProcessRunRatingsInputs`` step 3: today's rows seen in every dimension, one column per dimension."""
    keep = (system.today_index >= 0).all(axis=1)
    out = rf.join.iloc[system.today_pos[keep]].reset_index(drop=True)
    ti = system.today_index[keep]
    for d, label in enumerate(rf.spec.labels):
        out[rf.spec.output_name(label, base)] = beta[ti[:, d]]
    return out


def solve_task(args: tuple[DateSystem, float, float]) -> np.ndarray:
    """``solve_date`` on one task tuple (picklable for process pools)."""
    return solve_date(*args)


def prepare_systems(rows: pd.DataFrame, base: str, spec: RunRatingsSpec,
                    date_ids: Iterable[int]) -> tuple[RatingFrame, list[DateSystem]]:
    """The valid date systems of one base var (``rows`` = ``rating_rows``)."""
    rf = RatingFrame(rows, base, spec)
    return rf, [s for s in (prepare_date(rf, int(d)) for d in date_ids) if s is not None]


def solve_tasks(systems: Sequence[DateSystem], spec: RunRatingsSpec) -> list[tuple[DateSystem, float, float]]:
    return [(s, spec.tolerance, spec.shrink_cap) for s in systems]


def assemble(rf: RatingFrame, systems: Sequence[DateSystem], betas: Sequence[np.ndarray], base: str) -> pd.DataFrame:
    """Legacy ``_CalcRunRatings`` formatting: the dates' frames concatenated, indexed by the join fields (empty frame
    when no date is valid). Row order follows the dates, then frame order (legacy's inner merges may order rows
    differently; values are joined by key, so the order does not reach any variable)."""
    return assemble_frames([assign_date(rf, s, b, base) for s, b in zip(systems, betas, strict=True)], rf.spec)


def assemble_frames(frames: Sequence[pd.DataFrame], spec: RunRatingsSpec) -> pd.DataFrame:
    """``assemble`` from the valid dates' ``assign_date`` frames in date order (T3 R1: frames built in pool workers)."""
    if not frames:
        return pd.DataFrame()
    return pd.concat(list(frames), ignore_index=True).set_index(list(spec.join_fields))


def run_ratings(rows: pd.DataFrame, base: str, spec: RunRatingsSpec, date_ids: Iterable[int],
                solve_map: Callable = map) -> pd.DataFrame:
    """Legacy ``_CalcRunRatingsProcesses`` + formatting: all run dates of one base var, one float64 column per
    dimension. ``solve_map`` runs the per-date solves (e.g. a process pool's ``map``)."""
    rf, systems = prepare_systems(rows, base, spec, date_ids)
    betas = list(solve_map(solve_task, solve_tasks(systems, spec)))
    return assemble(rf, systems, betas, base)


def period_date_ids(run_start_id: int, run_end_id: int) -> Sequence[int]:
    """One fit per calendar day of the period (legacy ``daysToCalculate``)."""
    return range(run_start_id, run_end_id + 1)
