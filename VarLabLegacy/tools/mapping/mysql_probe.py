"""Read-only probe of the legacy MySQL, for the field mapping only (V3; CLAUDE.md "mapping exception").

Never imported by `src/`. Credentials are read from E:\\Claude\\Creds\\local_db.json in memory only and never printed
or logged. Every session runs SET SESSION TRANSACTION READ ONLY, and only single SELECT / SHOW statements are sent
(the legacy guard, `varlablegacy.legacy.adapters.db.check_read_only`). Results go to outputs/mapping/ (not in git).

    python tools/mapping/mysql_probe.py schema              # columns of t_meeting / t_race / t_run / t_updatecell
    python tools/mapping/mysql_probe.py month 2019-06       # one month through the legacy update-cell SQL
    python tools/mapping/mysql_probe.py query NAME "SELECT ..."   # any read-only query -> NAME.parquet
"""
import json
import sys
import warnings
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from varlablegacy.legacy.adapters.db import check_read_only, database_name, update_cell_sql
from varlablegacy.legacy.context import Country, Sport

CREDS = Path(r"E:\Claude\Creds\local_db.json")
OUT = Path(__file__).resolve().parents[2] / "outputs" / "mapping"
DATABASE = database_name(Country.UK, Sport.GreyhoundRacing, "master")
TABLES = ("t_meeting", "t_race", "t_run", "t_updatecell")


class ReadOnlyMySql:
    """Read-only MySQL reader (`DbReader` shape). Errors are raised, not swallowed."""

    def query(self, sql: str, database: str = DATABASE) -> pd.DataFrame:
        check_read_only(sql)
        import mysql.connector

        with open(CREDS, encoding="utf-8") as fh:
            c = json.load(fh)  # in memory only; never printed
        conn = mysql.connector.connect(host=c["host"], port=int(c.get("port", 3306)), user=c["user"],
                                       password=c["password"], database=database)
        try:
            cur = conn.cursor()
            cur.execute("SET SESSION TRANSACTION READ ONLY")
            cur.close()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)  # pandas: DBAPI2 connection, not SQLAlchemy
                return pd.read_sql(sql, conn)
        finally:
            conn.close()


def schema(db: ReadOnlyMySql) -> Path:
    names = ", ".join(f"'{t}'" for t in TABLES)
    df = db.query(f"SELECT table_name, ordinal_position, column_name, column_type, is_nullable "
                  f"FROM information_schema.columns WHERE table_schema = '{DATABASE}' AND table_name IN ({names}) "
                  f"ORDER BY table_name, ordinal_position")
    df.columns = df.columns.str.lower()
    path = OUT / "schema.csv"
    df.to_csv(path, index=False, lineterminator="\n")
    print(df.groupby("table_name").size().to_string())
    return path


def month(db: ReadOnlyMySql, ym: str) -> Path:
    y, m = map(int, ym.split("-"))
    start = date(y, m, 1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    df = db.query(update_cell_sql(start, end))
    path = OUT / f"month_{y}{m:02d}.parquet"
    df.to_parquet(path)
    print(f"{ym}: {len(df):,} rows x {df.shape[1]} columns -> {path.name}")
    return path


def main(argv):
    OUT.mkdir(parents=True, exist_ok=True)
    db = ReadOnlyMySql()
    if argv[0] == "schema":
        schema(db)
    elif argv[0] == "month":
        month(db, argv[1])
    elif argv[0] == "query":
        df = db.query(argv[2])
        df.to_parquet(OUT / f"{argv[1]}.parquet")
        print(df.head(20).to_string())
        print(f"{len(df):,} rows -> {argv[1]}.parquet")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
