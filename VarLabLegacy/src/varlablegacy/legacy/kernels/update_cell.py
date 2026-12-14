"""V036: raw input assembly (update cell / DB update-cell data -> ``thisPeriodData``).

Renames, casts, row filters and row concatenation only. The SQL text, the connection and the DB-result cache stay in
the adapter / state store; these kernels start from the frame ``pd.read_sql`` returned, or from the update cell.
Spec card: ``docs/migration/variables/V036.md``.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from datetime import date, timedelta

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.all_time import concat_rows_legacy_dtypes
from varlablegacy.legacy.kernels.dtypes import optimise_dataframe

_STRING_ONLY = frozenset({"string", "empty"})  # pandas infer_dtype(skipna=True) results with no non-string values


def _upper_values(s: pd.Series) -> tuple[pd.Series, bool]:
    """Legacy ``x.str.upper()`` on (distinct) object values; also returns whether all non-NA values are strings.

    A column with no string at all raises ``AttributeError``, as in legacy.
    """
    out = s.str.upper()
    return out, pd.api.types.infer_dtype(s, skipna=True) in _STRING_ONLY


def _upper_object_column(s: pd.Series) -> pd.Series:
    """Legacy ``x.str.upper()`` on an object column, with pandas 1.1.5 NA handling.

    pandas 1.1.5 keeps each NA as it was (``None`` / NaN) when every non-NA value is a string, but turns every NA into
    NaN once the column holds any non-string value (pandas 3 keeps ``None`` there). Upper-cases the distinct values only
    (track names, flags: a handful per month) and maps them back.
    """
    vals = s.to_numpy(dtype=object)
    na = pd.isna(vals)
    if na.all():
        return s.copy()                                   # .str.upper() leaves an all-NA column as it is
    codes, uniques = pd.factorize(vals[~na])
    upper, strings_only = _upper_values(pd.Series(uniques, dtype=object))
    out = vals.copy()
    out[~na] = upper.to_numpy(dtype=object)[codes]
    if not strings_only:
        out[na] = np.nan
    return pd.Series(out, index=s.index, name=s.name, dtype=object)


def postprocess_update_cell_sql(
    raw: pd.DataFrame,
    retain_empty_columns: bool,
    date_column: str = k.MEETING_DATE,
    date_id_column: str = k.MEETING_DATE_ID,
    date_alias: str = k.UPDATE_CELL_SQL_DATE_ALIAS,
    index_fields: Collection[str] = k.ELEMENT_KEYS,
) -> pd.DataFrame:
    """V036 step 1: post-process one month's raw update-cell SQL result.

    Legacy: ``legacy/Python Projects/PyDatabaseConnector/PyDatabaseConnectorMySql.py:GetUpdateCellData`` (lines 51-58).
    Units: ``date_id_column`` in date ids (days since 1899-12-30), ``date_column`` as ``datetime.date``. DISC ids: none.

    1. Rename ``date_column -> date_id_column`` and ``date_alias -> date_column``. The table has its own date-id column,
       so this makes a duplicate ``date_id_column`` (card Q2); V173 keeps the first.
    2. If not empty: upper-case every object column (pandas ``str`` columns are treated as object, which is what
       legacy's pandas 1.1.5 returns for strings); convert ``date_column`` to ``datetime.date`` objects.
    3. V173 ``optimise_dataframe(retain_empty_columns)`` (legacy passes ``country == OZ``).
    """
    df = raw.rename(columns={date_column: date_id_column, date_alias: date_column})
    if not df.empty:
        cols = {}
        for i, (_, s) in enumerate(df.items()):
            if isinstance(s.dtype, pd.StringDtype):
                s = s.astype(object)
            if s.dtype == object:
                cols[i] = _upper_object_column(s)
        if cols:
            df = df.copy()
            for i, s in cols.items():
                df.isetitem(i, s)
        pos = [i for i, c in enumerate(df.columns) if c == date_column]
        for i in pos:
            df.isetitem(i, df.iloc[:, i].dt.date.astype(object))
    return optimise_dataframe(df, retain_empty_columns=retain_empty_columns, index_fields=index_fields)


def assemble_update_cell_months(
    months: Sequence[pd.DataFrame],
    run_start: date,
    run_end: date,
    fill_value: float = np.nan,
    columns_to_return: Sequence[str] = (),
    date_column: str = k.MEETING_DATE,
    drop_columns: Collection[str] = k.UPDATE_CELL_DROPPED_COLUMNS,
) -> pd.DataFrame:
    """V036 step 2: join the calendar months covering ``[run_start, run_end]`` and cut them to the run.

    Legacy: ``legacy/Python Projects/PyDatabaseConnector/PyDatabaseConnectorService.py:GetUpdateCellData``
    (lines 31-46; the per-month DB pulls themselves are the adapter's). DISC ids: none.

    Row concat with pandas 1.1.5 dtypes. If the result is empty: ``reindex`` to ``columns_to_return`` (or its own
    columns) with ``fill_value`` and cast to float32. Else keep rows with ``run_start <= date_column <= run_end``,
    reset the index, drop ``drop_columns`` and, if ``columns_to_return`` is given, select those present (in that order).
    ``fill_value`` is legacy config ``NanToUse``.
    """
    # One month (every run of up to a calendar month): no concat needed; a single piece keeps its dtypes under the
    # pandas 1.1.5 rule, so only the index is renewed.
    df = months[0].reset_index(drop=True) if len(months) == 1 else concat_rows_legacy_dtypes(list(months))
    if df.empty:
        cols = list(columns_to_return) if columns_to_return else list(df.columns)
        return df.reindex(columns=cols, fill_value=fill_value).astype(k.UPDATE_CELL_DTYPE)
    d = df[date_column]  # object of datetime.date; pandas skips nulls in object comparisons (False), as 1.1.5 does
    keep = ((d >= run_start) & (d <= run_end)).to_numpy()
    df = df.loc[keep].reset_index(drop=True)
    df = df.drop(columns=[c for c in drop_columns if c in df.columns])
    if columns_to_return:
        df = df[[c for c in columns_to_return if c in df.columns]]
    return df


def rename_update_cell(df: pd.DataFrame, mapping: Mapping[str, str]) -> pd.DataFrame:
    """V036 step 3: ``rename(columns=UpdateCellColumnDictionary)``.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (lines 181,
    185). ``mapping`` comes from ``varlablegacy.legacy.context.update_cell_column_mapping``. Columns not in it are kept.
    """
    return df.rename(columns=dict(mapping))


def convert_update_cell(
    cell: pd.DataFrame,
    mapping: Mapping[str, str],
    date_column: str = k.MEETING_DATE,
    date_id_column: str = k.MEETING_DATE_ID,
) -> pd.DataFrame:
    """V036 step 4: convert a live/static update cell.

    Legacy: ``legacy/Python Projects/PyRacingModel/PyRacingModel/wcfInterface.py:convertUpdateCell`` (lines 587-592).
    DISC ids: none.

    If ``date_id_column`` is absent, rename ``date_column`` to it; then rename by ``mapping`` and cast every column to
    float32 (a non-numeric column raises, as in legacy). Legacy does the first rename in place on the caller's frame
    (card S4); this returns a new frame and leaves ``cell`` unchanged.
    """
    names = dict(mapping)
    if date_id_column not in cell.columns:          # the two legacy renames, composed into one
        names[date_column] = names.get(date_id_column, date_id_column)
    return cell.rename(columns=names).astype(k.UPDATE_CELL_DTYPE)


def plug_data_range(run_start: date, run_end: date, run_period: timedelta) -> tuple[date, date] | None:
    """V036 step 5 (decision): the plug-data date range, or ``None`` if no plug is pulled.

    Legacy: ``PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (lines 184-185), for a non-empty this-period frame:
    pull ``[run_start, run_end - run_period - 1 day]`` when ``run_start < run_end - run_period``. Resulter calls pass
    ``run_start`` = month start and ``run_period = run_end - original start``; static calls have
    ``run_start == run_end``.
    """
    if run_start < run_end - run_period:
        return run_start, run_end - run_period - timedelta(days=1)
    return None


def prepend_plug_data(plug: pd.DataFrame, this_period: pd.DataFrame) -> pd.DataFrame:
    """V036 step 5: prepend the (renamed) plug rows to this period's frame.

    Legacy: ``PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (line 186):
    ``concat([plug[[c for c in plug.columns if c in this.columns]], this], axis=0, ignore_index=True)``, with pandas
    1.1.5 dtypes. Plug columns first (plug order), then this period's other columns; those are NaN on plug rows. The
    meeting-date column becomes mixed ``datetime.date`` / float (card Q3).
    """
    present = set(this_period.columns)
    return concat_rows_legacy_dtypes([plug[[c for c in plug.columns if c in present]], this_period])
