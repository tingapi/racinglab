"""GPR ratings (V032): regularised, recency-weighted Rank Centrality per run date (special-routine kernel).

**Not a faithful port** (DISC-013, approved 2026-11-29, option C). Legacy ``PyVarCalculator/PyVarCalculatorRatings.py``
(``_CalcGPRRatings`` 478-551, ``_PrepGPRRatingsInputs(RelativeProbs)`` 586-795, ``_ProcessGPRRatingsInputs`` 797-840)
ran a damped PageRank (alpha 0.2, win-rate teleport, a broken placer mask). This module keeps legacy's pair frame,
history window, recency weights, today's runners and NaN rule (so the rated rows are legacy's), and replaces the scoring
by Rank Centrality (Negahban, Oh & Shah, Operations Research 2017). Spec card ``docs/migration/variables/V032.md``.

For one call (entity id, base variable ``y``, function ``f``, half-life, mode) and a run date ``D``:

- **pairs** (``gpr_pairs``, legacy ``_CalcGPRRatings:516-539``): the all-time frame self-joined on race (shared
  ``PairIndex``); rows with date, race, ids, ``y``, ``y_c`` and the competitor's finishing position (``nfp_c``) all
  present; for a 1-day period the day's rows are appended again when the day has no finishing position (a static);
  then ``y <- f(y)``;
- **history** (legacy ``_Prep…:613-617``): pairs with different ids, ``0 < D - date <= max_days_hist``, both ``y``
  present; ``w = exp(-(D - date) ln2 / hl)`` (float32, ``legacy_exp``) kept when ``w > weight_floor``; today's runners
  = unique ids of pair rows dated ``D``; no history or no runner -> no result for ``D``;
- **win share** ``s_ij`` (i beat j) per history row (i, j): *beaten* with ``tau == 0``: 1 / 0.5 / 0 by quality order;
  *beaten* with ``tau > 0``: ``expit((q_i - q_j) / tau)``; *relprob*: ``p_i / (p_i + p_j)`` with ``p = f(y)``. Quality
  ``q = f(y)`` if ``increases_with_quality`` else ``-f(y)``. Row (j, i) holds the reverse comparison, so each
  comparison enters once per direction;
- **evidence**: ``B_ji`` = sum of ``w (1 - s_ij)`` over rows (i, j) (weighted wins of j over i); ``losses_i`` = its
  row sum over j;
- **anchor**: a virtual average runner 0 with ``prior_lambda`` pseudo-comparisons (half won, half lost) per runner;
- **strengths** ``x``: the stationary distribution of the Rank Centrality walk (``P_ij`` proportional to the evidence
  that j beat i, made lazy per node) is ``pi_i = c_i x_i``, where ``x`` solves the flow balance
  ``x_j (losses_j + lambda/2) - sum_i B_ji x_i = (lambda/2) x_0`` with ``x_0 = 1``. The matrix is strictly column
  diagonally dominant (column sums = lambda/2), so ``x`` is unique and positive; solved by preconditioned BiCGSTAB to
  a relative residual of 1e-12 (a direct sparse solve fills in badly on 20k-runner graphs);
- **rating** = ``ln x_i`` (0 = the average runner; a difference is the log-odds of a head-to-head win under
  Bradley-Terry), float32; NaN for today's runners without history.

Generic: fields, label, base var, function, mode, windows, ``tau`` and ``prior_lambda`` are parameters
(``config/gpr_ratings_calls.csv``). No I/O.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.special import expit

from varlablegacy.legacy.kernels.matchup_ratings import SUFFIX, PairIndex
from varlablegacy.legacy.kernels.numerics import legacy_exp

GPRRATE_TAG = "_gprrate_"
MODES = ("beaten", "relprob")
FUNCTIONS: dict[str, Callable[[np.ndarray], np.ndarray]] = {"": lambda v: v, "exp": np.exp}


@dataclass(frozen=True)
class GPRRatingsSpec:
    """One GPR fit (legacy ``GPRRatingsFitParams`` as set in ``_CalcGPRRatings``, plus the DISC-013 parameters)."""

    date_field: str
    race_field: str
    id_field: str
    label: str                       # historic label of the element, e.g. 'hr'
    base: str
    half_life: int
    mode: str                        # 'beaten' | 'relprob'
    function: str                    # '' | 'exp' (legacy variableFunctionDescription)
    increases_with_quality: bool
    nfp_field: str                   # legacy's fixed 'ru_nfp' (row filter, static-day rule)
    max_days_hist: int
    weight_floor: float = 0.005
    tau: float = 0.0
    prior_lambda: float = 1.0

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"unknown GPR mode {self.mode!r}")
        if self.function not in FUNCTIONS:
            raise ValueError(f"unknown GPR function {self.function!r}")
        if self.tau < 0 or self.prior_lambda <= 0:
            raise ValueError("GPR needs tau >= 0 and prior_lambda > 0")

    @property
    def output_name(self) -> str:
        """Legacy ``GPRRatingsFitParams.getOutputVarName`` (names kept, DISC-013)."""
        fn = f"{self.function}_" if self.function else ""
        return f"{self.label}_rw{max(self.half_life, 0)}{GPRRATE_TAG}{self.mode}_{fn}{self.base}"


@dataclass
class GPRPairs:
    """One call's pair rows (legacy ``RatingData`` passed to ``_CalcGPRRatingsProcesses``) as arrays, ``f`` applied."""

    spec: GPRRatingsSpec
    dates: np.ndarray            # float32
    races: np.ndarray
    ids: np.ndarray
    ids_c: np.ndarray
    y: np.ndarray
    y_c: np.ndarray
    nfp: np.ndarray
    nfp_c: np.ndarray

    def __post_init__(self) -> None:
        # date-sorted copies (stable: pair order kept within a date), so a date's window is a contiguous slice; ids as
        # codes into the sorted unique ids, so a date's uniques come from a bincount instead of a sort
        if not np.array_equal(self.dates, np.round(self.dates)):
            raise ValueError("GPR expects integral date ids")
        order = np.argsort(self.dates, kind="stable")
        self._dates = self.dates[order]
        self._ids = self.ids[order]
        self._all_ids, codes = np.unique(np.concatenate([self.ids, self.ids_c]), return_inverse=True)
        n = len(self.ids)
        self._code, self._code_c = codes[:n][order], codes[n:][order]
        self._y, self._y_c = self.y[order], self.y_c[order]
        spec = self.spec
        rcy = np.float32(math.log(2) / spec.half_life) if spec.half_life > 0 else np.float32(0)
        days = np.arange(spec.max_days_hist + 1, dtype=np.float32)
        self._weights = legacy_exp(-days * rcy)              # w per whole-day gap, float32 as legacy (exp(-diff*rcy))

    def frame(self) -> pd.DataFrame:
        """Legacy's columns (``ThisRatingData``: ``ru_nfp`` renamed / copied to ``_fixed``). Legacy's column order
        comes from ``list(set([base, 'ru_nfp']))``, which follows the per-process string hash seed: not reproduced."""
        s = self.spec
        nf, nfc = s.nfp_field + "_fixed", s.nfp_field + "_fixed" + SUFFIX
        cols = {s.date_field: self.dates, s.race_field: self.races, s.id_field: self.ids, s.base: self.y,
                s.id_field + SUFFIX: self.ids_c, s.base + SUFFIX: self.y_c}
        cols.update({nf: self.nfp, nfc: self.nfp_c})
        return pd.DataFrame(cols)

    def window(self, date_id: int) -> slice:
        """Sorted-row slice with ``date_id - max_days_hist <= date <= date_id``."""
        lo = np.searchsorted(self._dates, np.float32(date_id - self.spec.max_days_hist), side="left")
        hi = np.searchsorted(self._dates, np.float32(date_id), side="right")
        return slice(int(lo), int(hi))


def gpr_pairs(frame: pd.DataFrame, pairs: PairIndex, spec: GPRRatingsSpec, run_start_id: int,
              run_end_id: int) -> GPRPairs:
    """Legacy ``_CalcGPRRatings:516-539``."""
    date = frame[spec.date_field].to_numpy()
    race = frame[spec.race_field].to_numpy()
    ids = frame[spec.id_field].to_numpy()
    y = frame[spec.base].to_numpy()
    nfp = frame[spec.nfp_field].to_numpy()
    L, R = pairs.left, pairs.right
    ok = ~pd.isna(date[L]) & ~pd.isna(ids[L]) & ~pd.isna(ids[R]) & ~pd.isna(y[L]) & ~pd.isna(y[R]) & ~pd.isna(nfp[R])
    keep = np.flatnonzero(ok)
    if run_start_id == run_end_id:                       # static day: re-add the day's rows when it has no result
        today = np.flatnonzero(date[L] == run_start_id)
        if len(today) and not (~pd.isna(nfp[L[today]])).any():
            keep = np.concatenate([keep, today])
    Lk, Rk = L[keep], R[keep]
    fn = FUNCTIONS[spec.function]
    return GPRPairs(spec, date[Lk], race[Lk], ids[Lk], ids[Rk], fn(y[Lk]), fn(y[Rk]), nfp[Lk], nfp[Rk])


@dataclass
class GPRSystem:
    """The comparison graph of one run date, summed per runner pair."""

    date_id: int
    uniques: np.ndarray          # sorted ids
    B: sp.csr_matrix             # B[j, i] = weighted wins of j over i
    losses: np.ndarray           # weighted losses per runner (row sums of B over j)
    today: np.ndarray            # today's ids, first-appearance order


def win_share(spec: GPRRatingsSpec, y_i: np.ndarray, y_j: np.ndarray) -> np.ndarray:
    """Share of the comparison (i, j) won by i (float64), on ``f``-transformed values."""
    a, b = y_i.astype(np.float64), y_j.astype(np.float64)
    if spec.mode == "relprob":
        return a / (a + b)
    d = (a - b) if spec.increases_with_quality else (b - a)
    if spec.tau == 0:
        return np.where(d > 0, 1.0, np.where(d < 0, 0.0, 0.5))
    return expit(d / spec.tau)


def evidence(n: int, ri: np.ndarray, rj: np.ndarray, w: np.ndarray, s: np.ndarray) -> tuple[sp.csr_matrix, np.ndarray]:
    """From comparison rows (i, j, weight, share of i): ``B[j, i]`` = weighted wins of j over i, losses per runner."""
    lose = w * (1.0 - s)                                     # row (i, j): evidence that j beat i
    B = sp.coo_matrix((lose, (rj, ri)), shape=(n, n)).tocsr()
    B.sum_duplicates()
    return B, np.bincount(ri, weights=lose, minlength=n)


def prepare_date(gp: GPRPairs, date_id: int) -> GPRSystem | None:
    """The history comparisons of ``date_id``; ``None`` when there is no history or no runner on the date (legacy
    ``isValid``)."""
    spec = gp.spec
    win = gp.window(date_id)
    diff = np.float32(date_id) - gp._dates[win]
    today = pd.unique(gp._ids[win][diff == 0])
    ci, cj = gp._code[win], gp._code_c[win]
    hmask = (ci != cj) & (diff > 0) & (diff <= spec.max_days_hist) & ~np.isnan(gp._y[win]) & ~np.isnan(gp._y_c[win])
    w = gp._weights[diff[hmask].astype(np.int64)]
    keep = w > np.float32(spec.weight_floor)
    if not keep.any() or len(today) == 0:
        return None
    ci, cj = ci[hmask][keep], cj[hmask][keep]
    present = np.zeros(len(gp._all_ids), dtype=bool)
    present[ci] = True
    if not present[cj].all():
        raise ValueError("a competitor id has no history row of its own (pair frame not symmetric)")
    remap = np.cumsum(present) - 1
    uniques = gp._all_ids[present]
    s = win_share(spec, gp._y[win][hmask][keep], gp._y_c[win][hmask][keep])
    B, losses = evidence(len(uniques), remap[ci], remap[cj], w[keep].astype(np.float64), s)
    return GPRSystem(date_id, uniques, B, losses, today)


SOLVE_RTOL = 1e-12               # relative residual of the linear solve (log-strengths agree to ~1e-11)


def solve_strengths(B: sp.csr_matrix, losses: np.ndarray, prior_lambda: float) -> np.ndarray:
    """Rank Centrality strengths ``x`` (anchor ``x_0 = 1``): ``(diag(losses + lambda/2) - B) x = lambda/2``.

    BiCGSTAB with a Jacobi preconditioner from ``x = 1`` (the matrix is a strictly column-diagonally dominant
    M-matrix; ~40 iterations on 20k runners), GMRES if it fails; the residual is checked."""
    n = len(losses)
    half = prior_lambda / 2.0
    d = losses + half
    M = (sp.diags(d, format="csr") - B).tocsr()
    b = np.full(n, half)
    pre = spla.LinearOperator((n, n), matvec=lambda v: v / d, dtype=np.float64)
    x, info = spla.bicgstab(M, b, x0=np.ones(n), rtol=SOLVE_RTOL, atol=0.0, M=pre, maxiter=10_000)
    if info != 0:
        x, info = spla.gmres(M, b, x0=np.ones(n), rtol=SOLVE_RTOL, atol=0.0, M=pre, restart=100, maxiter=1_000)
    res = np.abs(M @ x - b).max() if n else 0.0
    scale = (abs(M).sum(axis=1).max() * np.abs(x).max() + half) if n else 1.0
    if info != 0 or not res <= 1e-9 * scale:
        raise FloatingPointError(f"GPR linear solve did not converge (info {info}, residual {res:.3g})")
    return np.asarray(x, dtype=np.float64)


def strengths(n: int, ri: np.ndarray, rj: np.ndarray, w: np.ndarray, s: np.ndarray, prior_lambda: float) -> np.ndarray:
    """Strengths from comparison rows (i, j, weight, share of i); see ``solve_strengths``."""
    B, losses = evidence(n, ri, rj, w, s)
    return solve_strengths(B, losses, prior_lambda)


def solve_date(system: GPRSystem, prior_lambda: float) -> np.ndarray:
    """Log-strengths per unique id."""
    with np.errstate(invalid="ignore"):
        x = solve_strengths(system.B, system.losses, prior_lambda)
    if not (np.isfinite(x).all() and (x > 0).all()):
        raise FloatingPointError(f"GPR solve on date {system.date_id} gave non-positive strengths")
    return np.log(x)


def solve_task(args: tuple[GPRSystem, float]) -> np.ndarray:
    """``solve_date`` on one task tuple (picklable for process pools)."""
    return solve_date(*args)


def assign_date(spec: GPRRatingsSpec, system: GPRSystem, r: np.ndarray) -> pd.DataFrame:
    """Today's runners with their rating (NaN without history), float32 (legacy's output dtype)."""
    n = len(system.uniques)
    pos = np.searchsorted(system.uniques, system.today)
    seen = (pos < n) & (system.uniques[np.minimum(pos, n - 1)] == system.today)
    vals = np.where(seen, r[np.minimum(pos, n - 1)], np.nan).astype(np.float32)
    return pd.DataFrame({spec.id_field: system.today.astype(np.int64),
                         spec.date_field: np.full(len(system.today), system.date_id, dtype=np.float64),
                         spec.output_name: vals})


def prepare_systems(gp: GPRPairs, date_ids: Iterable[int]) -> list[GPRSystem]:
    """The valid date systems of one call."""
    return [s for s in (prepare_date(gp, int(d)) for d in date_ids) if s is not None]


def assemble(spec: GPRRatingsSpec, systems: Sequence[GPRSystem], rs: Sequence[np.ndarray]) -> pd.DataFrame:
    """Dates concatenated, indexed by (id int64, date float64) as legacy's frame; empty frame when no date is valid."""
    if not systems:
        return pd.DataFrame()
    out = pd.concat([assign_date(spec, s, r) for s, r in zip(systems, rs, strict=True)], ignore_index=True)
    return out.set_index([spec.id_field, spec.date_field])


def gpr_ratings(gp: GPRPairs, date_ids: Iterable[int], solve_map: Callable = map) -> pd.DataFrame:
    """One call over its run dates; ``solve_map`` runs the per-date solves."""
    systems = prepare_systems(gp, date_ids)
    rs = list(solve_map(solve_task, [(s, gp.spec.prior_lambda) for s in systems]))
    return assemble(gp.spec, systems, rs)
