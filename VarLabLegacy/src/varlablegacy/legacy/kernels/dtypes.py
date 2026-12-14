"""V173: DataFrame dtype down-casting (legacy ``OptimiseDataFrame(s)``).

Spec card: docs/migration/variables/V173.md.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from varlablegacy.legacy.constants import ELEMENT_KEYS, V173_BOOLEAN_MAX, V173_TINY_INT_MAX


class NonUniqueIndexError(ValueError):
    """Raised where legacy's index join would silently multiply rows (V173 S3, human decision 2026-11-26)."""


def optimise_dataframe(df: pd.DataFrame, retain_empty_columns: bool = False,
                       index_fields: Iterable[str] = ELEMENT_KEYS) -> pd.DataFrame:
    """V173: down-cast a DataFrame exactly as legacy does.

    Legacy: ``legacy/Python Projects/PyUtils/Utils.py:OptimiseDataFrame`` (lines 396-440). Units: unchanged.
    DISC ids: none.

    1. Keep the first of any duplicated column names.
    2. Empty frame (0 rows): returned as is (no down-cast).
    3. float64 columns -> float32, moved after all other columns (legacy drop + join).
    4. Integral (judged on the float32 values), no-NaN columns in [0, 1] or [0, 255] -> uint8.
    5. All-null columns (any dtype): dropped unless in ``index_fields``, or, if ``retain_empty_columns`` (legacy:
       country is OZ), set to float64 NaN.

    The legacy ``df.loc[:, cols] = df[cols].astype('uint8')`` replaced the dtype in pandas 1.1.5 but keeps it in
    pandas >= 2, so columns are assigned directly here.

    Deviation from legacy, approved 2026-11-26 (spec card S3): with float64 columns and a non-unique index, legacy's
    join multiplies rows. This raises ``NonUniqueIndexError`` instead. Every other input gives legacy's result.
    The input frame is not modified.
    """
    out = df.loc[:, ~df.columns.duplicated()].copy()
    if len(out) == 0:
        return out

    float_cols = list(out.select_dtypes(include=["float64"]).columns)
    if float_cols:
        if not out.index.is_unique:
            raise NonUniqueIndexError(
                f"V173: non-unique index with {len(float_cols)} float64 columns; legacy would multiply rows")
        other_cols = [c for c in out.columns if c not in set(float_cols)]
        out = out[other_cols + float_cols].astype({c: "float32" for c in float_cols})

    integer_cols = [c for c in float_cols if bool((out[c] % 1 == 0).all())]
    # integer_cols cannot contain NaN (NaN % 1 != 0), so legacy's null checks always pass for them.
    boolean_cols = [c for c in integer_cols if out[c].min() >= 0 and out[c].max() <= V173_BOOLEAN_MAX]
    tiny_cols = [c for c in integer_cols
                 if c not in boolean_cols and out[c].min() >= 0 and out[c].max() <= V173_TINY_INT_MAX]
    for c in boolean_cols + tiny_cols:
        out[c] = out[c].astype("uint8")

    empty_cols = list(out.columns[out.isnull().all()])
    if empty_cols:
        if retain_empty_columns:
            for c in empty_cols:
                out[c] = np.nan          # float64, position kept (legacy .loc[:, cols] = np.nan in pandas 1.1.5)
        else:
            keep = set(index_fields)
            out = out.drop(columns=[c for c in empty_cols if c not in keep])
    return out


def optimise_dataframes(frames: list[pd.DataFrame], retain_empty_columns: bool = False,
                        index_fields: Iterable[str] = ELEMENT_KEYS) -> list[pd.DataFrame]:
    """V173: apply :func:`optimise_dataframe` to each frame, **replacing the list's elements in place**.

    Legacy: ``legacy/Python Projects/PyUtils/Utils.py:OptimiseDataFrames`` (lines 389-394). Returns the same list
    object, as legacy does. Callers that rely on the mutation (``PyVarCalculatorService.py:253-261``, returned at 266)
    must keep the same list. DISC ids: none.
    """
    fields = tuple(index_fields)
    for i in range(len(frames)):
        frames[i] = optimise_dataframe(frames[i], retain_empty_columns, fields)
    return frames
