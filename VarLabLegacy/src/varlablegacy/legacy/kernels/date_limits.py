"""V034: historic date limits (legacy ``ApplyDateLimitsToDataFrame(s)``).

Spec card: docs/migration/variables/V034.md.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import pandas as pd

from varlablegacy.legacy.constants import EXCEL_DATE_EPOCH


class CullDropsRecentRowsError(ValueError):
    """Raised where legacy's label-based drop would also remove recent rows (V034 S1, human decision 2026-11-26)."""


def date_id(day: date) -> float:
    """Excel-serial date id as a float (legacy ``PyUtils/Utils.py:ChangeSingleDateToId``)."""
    return (day - EXCEL_DATE_EPOCH) / timedelta(days=1)


def apply_date_limits(df: pd.DataFrame, run_start_date: date, max_hist_days: float, date_column: str) -> pd.DataFrame:
    """V034: drop rows whose ``date_column`` is older than ``date_id(run_start_date) - max_hist_days``.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:ApplyDateLimitsToDataFrame``
    (lines 95-105). Units: ``date_column`` holds date ids (days); ``max_hist_days`` in days (``np.inf`` = keep all).
    DISC ids: DISC-003 (guard only).

    A row is kept unless ``d < cut-off``: rows on the cut-off and rows with a NaN date are kept. The comparison is
    the column against a Python float, as in legacy (so a float32 column compares in float32). Row order, columns,
    dtypes and values are unchanged. A non-``MultiIndex`` result is renumbered ``0..n-1``; ``MultiIndex`` labels are
    kept. ``df.empty`` (no rows *or* no columns) returns ``df`` itself, as legacy.

    Deviation from legacy, approved 2026-11-26 (spec card S1): legacy drops by index label, so with a non-unique
    index a recent row sharing a label with a culled row is dropped too. This raises ``CullDropsRecentRowsError``
    exactly then; every other input gives legacy's result. The input frame is not modified.
    """
    if df.empty:
        return df

    cutoff = date_id(run_start_date) - max_hist_days
    culled = (df[date_column] < cutoff).to_numpy()

    if not df.index.is_unique and culled.any():
        culled_labels = df.index[culled]
        if df.index[~culled].isin(culled_labels).any():
            raise CullDropsRecentRowsError(
                f"V034: non-unique index; legacy would also drop recent rows sharing a label with rows older than "
                f"{cutoff} in '{date_column}'")

    out = df[~culled]
    if not isinstance(out.index, pd.MultiIndex):
        out = out.reset_index(drop=True)
    return out


def apply_date_limits_list(frames: Iterable[pd.DataFrame], run_start_date: date, max_hist_days: float,
                           date_column: str) -> list[pd.DataFrame]:
    """V034: ``apply_date_limits`` on each frame (legacy ``ApplyDateLimitsToDataFrames``, lines 88-93).

    Legacy overwrites the caller's list in place and returns it. Here a new list is returned and the input list is
    left alone (legacy's only caller reassigns the result, ``PyVarCalculatorService.py:247``). DISC ids: DISC-003.
    """
    return [apply_date_limits(f, run_start_date, max_hist_days, date_column) for f in frames]
