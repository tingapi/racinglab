"""DuckDB connection and schema creation."""
from pathlib import Path

import duckdb

from . import config

SQL_DIR = Path(__file__).resolve().parent / "sql"


def connect(path=None, read_only=False):
    path = Path(path or config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def run_sql_file(con, name):
    con.execute((SQL_DIR / name).read_text(encoding="utf-8"))


def ensure_schema(con):
    """Create all schemas and tables if missing (safe to run repeatedly)."""
    run_sql_file(con, "raw_schema.sql")
