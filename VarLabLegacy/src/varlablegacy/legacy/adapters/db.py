"""Database adapters: pure I/O, read-only. No calculation logic (V036 card: the adapter returns the raw SQL frame).

VarLabLegacy copy: the live MySQL reader and the golden replay reader are not copied (docs/COPY_MANIFEST.md); a
DBLab reader implements ``DbReader`` in V3.

The SQL text is legacy's, byte for byte (``PyDatabaseConnectorMySql.py``), so row order matches legacy's per-month
queries. Merging the months into one query (PERF-011) waits until row-order independence is shown (B1.md §5).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from typing import Any, Protocol

import pandas as pd

from varlablegacy.legacy.constants import VAR_RECORDS_LOOP_JOIN, VAR_RECORDS_TRACKER_SUFFIX
from varlablegacy.legacy.context import Country, Sport

_ALLOWED = ("SELECT", "SHOW")


class ReadOnlyViolation(PermissionError):
    """A statement other than SELECT / SHOW was about to be sent."""


def check_read_only(sql: str) -> None:
    head = sql.lstrip().split(None, 1)[0].upper() if sql.strip() else ""
    if head not in _ALLOWED or ";" in sql.strip().rstrip(";"):
        raise ReadOnlyViolation(f"only single SELECT/SHOW statements are allowed, got {head!r}")


def database_name(country: Country, sport: Sport, db_type: str = "master") -> str:
    """``PyDatabaseConnectorService.py:16,28``: ``{country.value}{sport.value}db_{type}``.

    Master, or the last-loop tracker (other tracker loops add ``_{loop}``, not needed yet).
    """
    return f"{country.value}{sport.value}db_{db_type}"


def available_columns_sql(database: str, table: str) -> str:
    """``PyDatabaseConnectorMySql.py:GetAvailableColumnList`` line 564."""
    return ("select column_name from information_schema.columns where table_schema = '" + database
            + "' and table_name = '" + table + "';")


_CONT = " " * 17  # backslash line continuation in the legacy literal keeps the next line's 16-space indent (+1 space)


def update_cell_sql(month_start: date, month_end: date, columns_to_force: Sequence[str] = ()) -> str:
    """``PyDatabaseConnectorMySql.py:GetUpdateCellData`` lines 35-47, byte for byte (incl. continuation whitespace)."""
    select = (["a.me_local_meetingdate as meetingDate", "a.tr_trackname", "a.me_timeofdayflag", "d.*"]
              + [("a." if x.startswith("me_") else "b." if x.startswith("ra_") else "c.") + x
                 for x in columns_to_force])
    tables = ["t_meeting a", "t_race b", "t_run c", "t_updatecell d"]
    joins = ["a.me_csr_meetingid = b.me_csr_meetingid", "b.ra_csr_raceid = c.ra_csr_raceid",
             "c.ru_csr_runid = d.ru_csr_runid"]
    where = ["a.me_local_meetingdate >= '" + month_start.strftime("%Y%m%d") + "'",
             "a.me_local_meetingdate <= '" + month_end.strftime("%Y%m%d") + "'", "c.ru_invalidflag = 0"]
    return ("SELECT " + ",".join(select) + _CONT[:-1] + " FROM " + ",".join(tables) + _CONT[:-1] + " WHERE "
            + " AND ".join(joins) + " AND " + " AND ".join(where) + ";")


def var_records_sql(month_start: date, month_end: date, database: str, table_suffix: str) -> str:
    """``PyDatabaseConnectorMySql.py:GetVarRecordsData`` lines 455-470, byte for byte (V033b)."""
    select = ["a.me_local_meetingdate as meetingDate", "a.tr_trackname", "a.me_timeofdayflag", "e.*"]
    tables = ["t_meeting a", "t_race b", "t_run c", "t_updatecell d", "t_varrecords" + table_suffix + " e"]
    joins = ["a.me_csr_meetingid = b.me_csr_meetingid", "b.ra_csr_raceid = c.ra_csr_raceid",
             "c.ru_csr_runid = d.ru_csr_runid", "d.ru_csr_runid = e.ru_csr_runid"]
    if database.endswith("_master") and table_suffix == VAR_RECORDS_TRACKER_SUFFIX:
        joins.append(VAR_RECORDS_LOOP_JOIN)
    where = ["a.me_local_meetingdate >= '" + month_start.strftime("%Y%m%d") + "'",
             "a.me_local_meetingdate <= '" + month_end.strftime("%Y%m%d") + "'", "c.ru_invalidflag = 0"]
    return ("SELECT " + ",".join(select) + _CONT[:-1] + " FROM " + ",".join(tables) + _CONT[:-1] + " WHERE "
            + " AND ".join(joins) + " AND " + " AND ".join(where) + ";")


class DbReader(Protocol):
    """Read-only query interface. ``query`` returns what legacy's ``_RunSelectSql`` returns (``pd.read_sql`` frame;
    an empty frame on error, as legacy logs and swallows the error)."""

    def query(self, sql: str, database: str) -> pd.DataFrame: ...


def available_columns(db: DbReader, database: str, table: str) -> list[str]:
    """``GetAvailableColumnList``: lower-cased column names of ``table`` (``[]`` if the query returns nothing)."""
    df = db.query(available_columns_sql(database, table), database)
    if df.empty:
        return []
    df.columns = df.columns.str.lower()
    return list(df["column_name"])
