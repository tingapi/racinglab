"""G3 kernels (stage 5): V015 days-since and V016 last-run variables.

Spec cards: docs/migration/variables/V015.md, V016.md. Legacy:
- ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorService.py:_GetDaysSinceData`` (337-352): pair frame;
- ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py:CalcDaysSinceVariables`` (760-802);
- ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py:CalcLastRunVariables`` (804-854).

The pair frame is built once per period and shared by both variables (legacy builds the all-time frame for it from
scratch each period, PERF-005). Only the columns the requested names need are carried through the merge (legacy merges
all ~31 all-time columns on both sides). Every pandas step that decides values or row order is the one legacy uses
(inner merge, stable multi-key sort, ``groupby.cumsum`` / ``min`` / ``max`` with NaN keys dropped, left merges with
unique right keys), so the values are those of legacy.

Numeric notes (verified in the legacy venv, pandas 1.1.5 / numpy 1.19.5, 2026-11-28):
- ``groupby.cumsum`` of the uint8 ``ru_count`` comes back uint8 only when every value fits, else int64: no wrap-around,
  so ``RunsAgo == 1`` is exact (InDayCount / RunsAgo are internal; their dtype never reaches the output).
- ``np.where(cond, np.nan, x)``: float32 ``x`` stays float32; uint32 / bool ``x`` gives float64 (numpy 1.19 value-based
  casting and NEP 50 agree here).
- float32 ``np.log`` is the CRT ``logf`` (``numerics.legacy_log``).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.numerics import legacy_log
from varlablegacy.legacy.kernels.positions import add_normalised_position

H = k.HIST_SUFFIX
IN_DAY_COUNT, DAYS_AGO, RUNS_AGO = "InDayCount", "DaysAgo", "RunsAgo"


class MissingAllTimeColumnError(KeyError):
    """A name's ``_hist`` column is absent from the all-time frame (all-NaN, so legacy's ``dropna`` removed it).
    Legacy then silently omits the name; the port fails loud instead (unverified edge, spec card V015/V016)."""


def pair_frame(all_time: pd.DataFrame, start_id: float, end_id: float, keys: Sequence[str],
               left_cols: Collection[str], right_cols: Collection[str]) -> pd.DataFrame:
    """V015 pair frame (Service:337-352): each run of the period window joined to every earlier run of the same
    ``keys`` (runner), first earlier run per (runner, date, earlier date), with ``DaysAgo`` and ``RunsAgo``.

    ``left_cols`` / ``right_cols`` are the all-time columns needed from the current / earlier run (the earlier ones get
    the ``_hist`` suffix). Units: ``DaysAgo`` in days (date ids, float32).
    """
    keys = list(keys)
    d, run_id, count = k.MEETING_DATE_ID, k.RUN_ID, k.RUN_COUNT
    dh = d + H
    lset, rset = {*keys, d, run_id, count, *left_cols}, {*keys, d, *right_cols}
    lc = [c for c in all_time.columns if c in lset]                  # all-time column order, as legacy's merge
    rc = [c for c in all_time.columns if c in rset]
    dates = all_time[d]
    window = all_time.loc[(dates >= start_id) & (dates <= end_id), lc]
    right = all_time.loc[:, rc].rename(columns={c: c + H for c in rc if c not in keys})
    pairs = window.merge(right, on=keys, how="inner")
    pairs = pairs.loc[pairs[d] > pairs[dh]]
    pairs = pairs.sort_values([*keys, d, dh, run_id], ascending=[False] * (len(keys) + 2) + [True])
    pairs[IN_DAY_COUNT] = pairs.groupby([*keys, d, dh])[count].cumsum()
    pairs = pairs.loc[pairs[IN_DAY_COUNT] == 1]
    pairs[DAYS_AGO] = pairs[d] - pairs[dh]
    pairs[RUNS_AGO] = pairs.groupby([*keys, d])[count].cumsum()
    return pairs.reset_index(drop=True)


def _min_days_ago(pairs: pd.DataFrame, mask, keys: list[str], name: str) -> pd.Series:
    """``np.log(pairs[mask].groupby(keys + [date]).min())`` of ``DaysAgo`` (float32 log = CRT ``logf``)."""
    g = pairs.loc[mask, [*keys, k.MEETING_DATE_ID, DAYS_AGO]].groupby([*keys, k.MEETING_DATE_ID])[DAYS_AGO].min()
    return pd.Series(legacy_log(g.to_numpy()), index=g.index, name=name)


def days_since_values(pairs: pd.DataFrame, events: Sequence[tuple[str, str, str, float | None]],
                      keys: Sequence[str]) -> pd.DataFrame:
    """V015 (Static:760-802): per (runner, date), ``log(min DaysAgo)`` over the earlier runs where the event held.

    ``events`` are rows of ``constants.DAYS_SINCE_EVENTS`` (legacy order). Returns a frame indexed by
    (keys..., date) with one float32 column per event (outer union of the per-event indexes, as legacy's concat).
    """
    keys = list(keys)
    out = []
    for name, kind, col, value in events:
        hist = col + H
        if hist not in pairs.columns:
            raise MissingAllTimeColumnError(f"{name}: '{hist}' not in the all-time frame")
        if kind == "eq_value":
            mask = pairs[hist] == value
        elif kind == "eq_current":
            mask = pairs[col] == pairs[hist]
        elif kind == "ne_current":
            mask = pairs[col] != pairs[hist]
        elif kind == "personal_best":
            mask = _personal_best_mask(pairs, keys, col)
        else:  # pragma: no cover - constants only
            raise ValueError(kind)
        out.append(_min_days_ago(pairs, mask, keys, name))
    return pd.concat(out, axis=1)


def _personal_best_mask(pairs: pd.DataFrame, keys: list[str], col: str) -> np.ndarray:
    """Static:793-795: best ``col_hist`` per (runner, date, track_hist, distance_hist), merged back on the CURRENT
    run's (track, distance); the event is ``best == col_hist`` (so: an earlier run that set the personal best at the
    track and distance the runner runs today)."""
    d, tr, di = k.MEETING_DATE_ID, k.TRACK_ID, k.DISTANCE
    by = [*keys, d, tr + H, di + H]
    best = (pairs[[*by, col + H]].groupby(by, as_index=False).max()
            .rename(columns={tr + H: tr, di + H: di, col + H: "TrackDistancePersonalBest"}))
    merged = pd.merge(pairs[[*keys, d, tr, di, col + H]], best, on=[*keys, d, tr, di], how="left")
    if len(merged) != len(pairs):  # pragma: no cover - unique right keys
        raise RuntimeError("personal-best merge changed the row count")
    return (merged["TrackDistancePersonalBest"] == merged[col + H]).to_numpy()


def _nan_where(isnan: np.ndarray, values) -> np.ndarray:
    """``np.where(isnan, NanToUse, values)`` (NanToUse = np.nan): float32 stays float32, uint32/bool -> float64."""
    return np.where(isnan, np.nan, values)


def last_run_values(last: pd.DataFrame, rules: Sequence[tuple[str, str, str, float | None]],
                    npp_prices: Sequence[str], want: Collection[str]) -> dict[str, np.ndarray]:
    """V016 (Static:816-840) on ``last`` = pair rows with ``RunsAgo == 1``; returns columns row-aligned with ``last``.

    ``rules`` are rows of ``constants.LAST_RUN_RULES``; ``npp_prices`` the ``<P>`` of the all-time ``<P>_npp`` columns.
    Only names in ``want`` are computed (``ru_lastrun_runnerweight`` also when ``ru_lastrun_nrwp`` is wanted).
    """
    out: dict[str, np.ndarray] = {}
    for name, kind, col, value in rules:
        if name not in want and not (name == k.LAST_RUN_WEIGHT and k.LAST_RUN_NRWP in want):
            continue
        hist = col + H
        if hist not in last.columns:
            raise MissingAllTimeColumnError(f"{name}: '{hist}' not in the all-time frame")
        h = last[hist].to_numpy()
        if kind == "hist":
            out[name] = _nan_where(np.isnan(h), h)
            continue
        c = last[col].to_numpy()
        isnan = np.isnan(c) | np.isnan(h)
        with np.errstate(invalid="ignore", divide="ignore"):
            if kind == "days":
                v = c - h
            elif kind == "logdays":
                v = legacy_log(c - h)
            elif kind == "ne":
                v = (c != h).astype(np.uint32)
            elif kind == "gt":
                v = (c > h).astype(np.uint32)
            elif kind == "lt":
                v = (c < h).astype(np.uint32)
            elif kind == "ratio_le":
                v = (c / h <= value).astype(np.uint32)
            elif kind == "ratio_ge":
                v = (c / h >= value).astype(np.uint32)
            elif kind == "ratio_minus_one":
                v = (c / h) - 1
            else:  # pragma: no cover - constants only
                raise ValueError(kind)
        out[name] = _nan_where(isnan, v)
    if k.LAST_RUN_NRWP in want:
        src = pd.DataFrame({k.RACE_ID: last[k.RACE_ID].to_numpy(), k.LAST_RUN_WEIGHT: out[k.LAST_RUN_WEIGHT]})
        nrwp = add_normalised_position(src, k.LAST_RUN_WEIGHT, k.LAST_RUN_NRWP)
        out[k.LAST_RUN_NRWP] = nrwp[k.LAST_RUN_NRWP].to_numpy()
    for p in npp_prices:
        flag, prod = npp_names(p)
        if flag not in want and prod not in want:
            continue
        h = last[p + k.NPP_SUFFIX + H].to_numpy()
        out[flag] = _nan_where(np.isnan(h), h == k.NPP_EQ_VALUE)
        if prod in want:
            pnl = last[p + k.PROB_NORM_LOG_SUFFIX].to_numpy()
            out[prod] = pnl * out[flag] * (last[p + k.NPP_SUFFIX].to_numpy() == k.NPP_EQ_VALUE)
    return out


def npp_names(price: str) -> tuple[str, str]:
    """Static:837-840: the ``npp == 0.5`` last-run flag of ``price`` and its product with the current run's values."""
    flag = f"{k.LAST_RUN_PREFIX}{price}{k.NPP_SUFFIX}_eq_05"
    return flag, f"{price}{k.PROB_NORM_LOG_SUFFIX}_by_{flag}_by_{price}{k.NPP_SUFFIX}_eq_05"


def left_lookup(rows: pd.DataFrame, values: pd.DataFrame, on: Sequence[str]) -> pd.DataFrame:
    """``pd.merge(rows, values, on=on, how='left')`` with unique keys on the right (legacy Static:799, 843): keeps the
    rows' order and count; unmatched rows get NaN (float columns keep their dtype)."""
    out = pd.merge(rows[list(on)], values, on=list(on), how="left")
    if len(out) != len(rows):
        raise RuntimeError(f"G3: the right side of the merge on {list(on)} has repeated keys")
    return out


def fill_nrwp(nrwp: np.ndarray | None, last_nrwp: np.ndarray) -> np.ndarray:
    """Static:846-847: ``ru_nrwp`` where present, else the last run's weight position (legacy creates an all-NaN
    float64 ``ru_nrwp`` first when it is absent)."""
    if nrwp is None:
        nrwp = np.full(len(last_nrwp), np.nan)
    return np.where(np.isnan(nrwp), last_nrwp, nrwp)
