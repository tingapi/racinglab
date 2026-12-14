"""V035: all-time data extension (legacy ``PyUtils/Utils.py:ExtendAllTimeData``).

Spec card: docs/migration/variables/V035.md.

Legacy ran on pandas 1.1.5. Its row-wise ``pd.concat`` chose a column's dtype while ignoring pieces that are entirely
NA (``pandas/core/internals/concat.py:_get_empty_dtype_and_na`` with ``JoinUnit.is_na``). pandas 3 does not, so that
rule is applied explicitly here (``concat_rows_legacy_dtypes``).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import date

import numpy as np
import pandas as pd

from varlablegacy.legacy.kernels.date_limits import date_id


class NonUniqueResultIndexError(ValueError):
    """A joined result has repeated join keys; legacy would silently duplicate runs (V035 S3, DISC-004)."""


def _can_hold_na(dtype: np.dtype) -> bool:
    """pandas 1.1.5 ``Block._can_hold_na``: False for integer and bool blocks."""
    return dtype.kind not in "iub"


def _legacy_concat_dtype(pieces: Sequence[pd.Series | None]) -> np.dtype:
    """pandas 1.1.5 ``_get_empty_dtype_and_na`` for one column (``None`` = column missing from that frame).

    Applied per column. Legacy applied it per join unit, which can span adjacent columns (spec card S1, recorded only).
    """
    has_none = any(p is None for p in pieces)
    upcast: list[np.dtype] = []
    null_upcast: list[np.dtype] = []
    for p in pieces:
        if p is None:
            continue
        dtype = p.dtype
        if not isinstance(dtype, np.dtype) or dtype.kind not in "biufO":
            raise TypeError(f"V035: concat dtype rule not verified for dtype {dtype!r} (column {p.name!r})")
        is_na = _can_hold_na(dtype) and bool(p.isna().all())   # a 0-row piece counts as NA, as in legacy
        (null_upcast if is_na else upcast).append(dtype)
    classes = upcast or null_upcast
    kinds = {d.kind for d in classes}
    if "O" in kinds:
        return np.dtype(object)
    if "b" in kinds:
        return np.dtype(object) if has_none else np.dtype(bool)
    common = np.result_type(*classes)          # = np.find_common_type(classes, []) for these numeric dtypes
    if common.kind == "f":
        return common
    return np.dtype(np.float64) if has_none else common


def concat_rows_legacy_dtypes(frames: Sequence[pd.DataFrame]) -> pd.DataFrame:
    """``pd.concat(frames, axis=0, ignore_index=True)`` with pandas 1.1.5 column dtypes and values.

    Columns: those of the first frame, then each later frame's new columns in its order (legacy ``sort=False``).
    A column missing from a frame is NaN for its rows. Result has a fresh ``RangeIndex``. Frames with duplicate
    column names are rejected (legacy behaviour not verified).
    """
    columns: list = []
    seen: set = set()
    for f in frames:
        if not f.columns.is_unique:
            raise ValueError("V035: duplicate column names are not supported")
        for c in f.columns:
            if c not in seen:
                seen.add(c)
                columns.append(c)

    data = {}
    for c in columns:
        pieces = [f[c] if c in f.columns else None for f in frames]
        dtype = _legacy_concat_dtype(pieces)
        parts = []
        for f, p in zip(frames, pieces, strict=True):
            if p is None:
                parts.append(np.full(len(f), np.nan, dtype=dtype))
            else:
                parts.append(p.to_numpy().astype(dtype, copy=False))
        data[c] = np.concatenate(parts) if parts else np.array([], dtype=dtype)
    return pd.DataFrame(data, columns=pd.Index(columns), index=pd.RangeIndex(sum(len(f) for f in frames)))


def extend_all_time_data(
    prior: pd.DataFrame,
    this_period: pd.DataFrame,
    results: Sequence[pd.DataFrame],
    run_start_date: date,
    run_end_date: date,
    all_time_columns: Collection[str],
    date_column: str,
) -> pd.DataFrame:
    """V035: prior all-time state minus the period's rows, plus this period's rows with joined result columns.

    Legacy: ``legacy/Python Projects/PyUtils/Utils.py:ExtendAllTimeData`` (lines 501-514). Units: ``date_column``
    holds date ids (days, ``date_id``). DISC ids: DISC-004 (guard only).

    1. Keep prior rows with ``d < date_id(start)`` or ``d > date_id(end)`` (NaN dates are dropped); reset the index.
    2. For each result frame in order, left-join onto ``this_period`` (on the result's index names) those of its
       columns that are columns of the prior state. A joined column already present raises ``ValueError`` (pandas
       overlap error, as legacy).
    3. Keep the columns of ``this_period`` that are in ``all_time_columns`` (in its column order).
    4. Append them below the kept prior rows (pandas 1.1.5 dtype rule), then drop columns that are entirely NA.

    Deviation from legacy, approved 2026-11-26 (spec card S3, DISC-004): a joined result whose index is not unique
    raises ``NonUniqueResultIndexError``; legacy would duplicate this period's runs. Inputs are not modified.
    """
    d = prior[date_column]
    kept = prior.loc[(d < date_id(run_start_date)) | (d > date_id(run_end_date)), :].reset_index(drop=True)

    wanted = set(all_time_columns)
    joins: list[tuple[pd.DataFrame, list[str]]] = []
    keys: set = set()
    for res in results:
        add = [c for c in res.columns if c in kept.columns]
        if add:
            joins.append((res, add))
            keys.update(res.index.names)

    # Only the columns legacy could select (or join on) are carried; the overlap check still uses all columns.
    work = this_period.loc[:, [c for c in this_period.columns if c in wanted or c in keys]]
    present = set(this_period.columns)
    for res, add in joins:
        overlap = [c for c in add if c in present]
        if overlap:
            raise ValueError(f"V035: columns overlap but no suffix specified: {overlap}")
        if not res.index.is_unique:
            raise NonUniqueResultIndexError(
                f"V035: result indexed by {list(res.index.names)} has repeated keys; legacy would duplicate runs")
        work = work.join(res[add], on=list(res.index.names), how="left")
        present.update(add)

    selected = work.loc[:, [c for c in work.columns if c in wanted]]
    out = concat_rows_legacy_dtypes([kept, selected])
    from varlablegacy.legacy.constants import RETAIN_EMPTY_COLUMNS   # VarLabLegacy (V4): see constants

    return out if RETAIN_EMPTY_COLUMNS else out.dropna(how="all", axis=1)
