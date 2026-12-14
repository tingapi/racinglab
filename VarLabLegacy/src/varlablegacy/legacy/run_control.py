"""Stage 0: static-required run control (``RacesToDo``) and the empty-cell contract (E06).

Legacy: ``legacy/Python Projects/PyRacingModel/PyRacingModel/wcfInterface.py``: ``performStaticUpdate`` (lines 234-253,
262-264) and ``isStaticRequired`` (lines 383-433). Spec: ``docs/migration/build/B1.md`` §4; ARCHITECTURE §5.
Not ported: the ``checkByRace=False`` branch (no caller) and the ``verbose`` CSV dumps to ``C:\\DELL\\`` (debug I/O).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.runconfig import UpdateCellColumnGroups


@dataclass(frozen=True)
class StaticDecision:
    """Result of the static-required check: ``required`` and the races to recompute (legacy ``RacesToDo``)."""

    required: bool
    races: tuple


def empty_global_data() -> pd.DataFrame:
    """A fresh instance's ``globalData`` (``wcfInterface.py:43-44``): default columns, float32, no rows."""
    return pd.DataFrame(columns=list(k.GLOBAL_DATA_DEFAULT_COLUMNS), dtype="float32")


def line_up_columns(cell_columns: Sequence[str], groups: UpdateCellColumnGroups) -> list[str]:
    """``isStaticRequired`` line 387: cell columns except the configured price and timing columns, in cell order."""
    excluded = set(groups.price) | set(groups.timing)
    return [c for c in cell_columns if c not in excluded]


def _null_like(x) -> bool:
    """pandas 1.1.5 ``lib.array_equivalent_object``: ``x is None or util.is_nan(x)`` (float/complex NaN only)."""
    return x is None or (isinstance(x, float | complex | np.floating | np.complexfloating) and x != x)


def _object_equivalent(a: np.ndarray, b: np.ndarray) -> bool:
    """pandas 1.1.5 ``array_equivalent(strict_nan=False)`` for object arrays (what ``Block.equals`` uses).

    Per element: equal if ``PyObject_RichCompareBool(x, y, Py_EQ)`` (identity short-circuits, so the NaT singleton
    equals itself) or both are null-like (``None`` and float NaN count as the same). Synthetic reference
    ``object_none_vs_nan``.
    """
    for x, y in zip(a.tolist(), b.tolist(), strict=True):
        if x is y or (_null_like(x) and _null_like(y)):
            continue
        try:
            if not bool(x == y):
                return False
        except (TypeError, ValueError):
            return False
    return True


def legacy_frame_equals(left: pd.DataFrame, right: pd.DataFrame) -> bool:
    """pandas 1.1.5 ``DataFrame.equals`` for two frames with the same columns selected in the same order.

    ``BlockManager.equals``: equal axes, then blocks canonicalised by dtype and position, each compared with
    ``array_equivalent`` (non-strict NaN). For frames with identical column labels and RangeIndex rows this is: same
    shape, per-column dtype equal, values equal with NaN == NaN in the same positions (object: see
    :func:`_object_equivalent`).
    """
    if left.shape != right.shape or not left.columns.equals(right.columns) or not left.index.equals(right.index):
        return False
    ldt, rdt = left.dtypes.tolist(), right.dtypes.tolist()
    for i in range(left.shape[1]):
        dt = ldt[i]
        if dt != rdt[i]:
            return False
        if isinstance(dt, np.dtype):
            # T3 L2: the column's numpy array directly (pandas 3.1.1 ``_get_column_array``; the same values as
            # ``iloc[:, i].to_numpy()`` without building a Series per column, ~50x faster on a live line-up)
            av, bv = left._get_column_array(i), right._get_column_array(i)
        else:
            av, bv = left.iloc[:, i].to_numpy(), right.iloc[:, i].to_numpy()
        if dt == np.dtype(object):
            if not _object_equivalent(av, bv):
                return False
        elif dt.kind in "fc":
            if not np.all((av == bv) | (np.isnan(av) & np.isnan(bv))):
                return False
        elif dt.kind == "M" or dt.kind == "m":
            if not np.all((av == bv) | (np.isnat(av) & np.isnat(bv))):
                return False
        elif not np.array_equal(av, bv):
            return False
    return True


def is_static_required(local: pd.DataFrame, cell: pd.DataFrame, groups: UpdateCellColumnGroups,
                       race_column: str = k.RACE_ID, run_column: str = k.RUN_ID) -> StaticDecision:
    """Legacy ``wcfInterface.isStaticRequired(localData, updateData, priceCols, timingCols, checkByRace=True)``.

    - Empty ``local`` and non-empty ``cell``: every cell race, in ``unique()`` (first-appearance) order.
    - Empty ``cell``: not required.
    - Else per race of the cell, in groupby (sorted) order: both sides sorted by ``run_column`` with a fresh index; the
      race needs a static unless the line-up columns are equal under pandas 1.1.5 ``DataFrame.equals``. A line-up
      column missing from ``local`` raises ``KeyError``, as in legacy.
    """
    cols = line_up_columns(list(cell.columns), groups)
    if local.empty and not cell.empty:
        return StaticDecision(True, tuple(pd.unique(cell[race_column].to_numpy())))
    if cell.empty:
        return StaticDecision(False, ())
    races = []
    for race, upd in cell.groupby(race_column, sort=True):
        loc = local[local[race_column] == race].sort_values(by=[run_column]).reset_index(drop=True)
        upd = upd.sort_values(by=[run_column]).reset_index(drop=True)
        if not legacy_frame_equals(loc[cols], upd[cols]):
            races.append(race)
    return StaticDecision(bool(races), tuple(races))


def races_to_do(global_data: pd.DataFrame, cell: pd.DataFrame, groups: UpdateCellColumnGroups,
                race_column: str = k.RACE_ID) -> StaticDecision:
    """``performStaticUpdate`` lines 242-243: ``localData = globalData[race in cell races]``, then the check."""
    local = global_data[global_data[race_column].isin(cell[race_column].unique())]
    return is_static_required(local, cell, groups, race_column=race_column)


def cut_to_races(cell: pd.DataFrame, races: Sequence, race_column: str = k.RACE_ID) -> pd.DataFrame:
    """``performStaticUpdate`` line 253: ``updateCellToUse = myUpdateCell[myUpdateCell[race].isin(RacesToDo)]``."""
    return cell[cell[race_column].isin(list(races))]


def static_list(mapping: dict[str, str], groups: UpdateCellColumnGroups, is_resulter: bool) -> list[str]:
    """``wcfInterface._GetLiveAndStaticLists(returnKeys=False)`` static list (lines 446-457): mapped cell columns except
    the string columns (and the timing columns for the resulter), in mapping order."""
    excluded = set(groups.string) | (set(groups.timing) if is_resulter else set())
    return [c for c in mapping.values() if c not in excluded]


def merge_live_prices(local: pd.DataFrame, cell: pd.DataFrame, groups: UpdateCellColumnGroups,
                      run_column: str = k.RUN_ID) -> pd.DataFrame:
    """``performLiveUpdate`` line 147: the race's static rows with their price and timing columns replaced by the live
    cell's (inner merge on the run id; legacy avoids ``update`` so NaN live values replace real ones). A configured
    price/timing column missing from the cell raises ``KeyError``, as in legacy."""
    cols = list(groups.price) + list(groups.timing)
    left = local.drop(columns=[c for c in local.columns if c in cols])
    return pd.merge(left, cell[[run_column] + cols], how="inner", on=run_column)


def update_global_data(global_data: pd.DataFrame, output: pd.DataFrame, race_column: str = k.RACE_ID) -> pd.DataFrame:
    """``performStaticUpdate`` lines 263-264 (non-resulter): drop the output's races, then append the output rows."""
    from varlablegacy.legacy.kernels.all_time import concat_rows_legacy_dtypes

    kept = global_data[~global_data[race_column].isin(output[race_column])]
    return concat_rows_legacy_dtypes([kept, output])
