# Forked from VarLab/src/varlab/source.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
"""Connection to VarLabLegacy's own database with DBLab's database attached READ ONLY as `src`.

Never opens the source writable and never copies it. If DBLab's update is running
(DuckDB allows one writer), attaching fails; we retry a few times, then stop with a
clear message.
"""
import time
from pathlib import Path

import duckdb

from . import config


class SourceUnavailable(RuntimeError):
    pass


def connect(db=None, src_db=None, retries=None, wait=None, log=print):
    db = Path(db or config.VLL_DB)
    src_db = Path(src_db or config.SRC_DB)
    retries = config.ATTACH_RETRIES if retries is None else retries
    wait = config.ATTACH_RETRY_SECONDS if wait is None else wait
    if not src_db.exists():
        raise SourceUnavailable(f"DBLab database not found: {src_db}")
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    for attempt in range(retries + 1):
        try:
            con.execute(f"ATTACH '{src_db.as_posix()}' AS src (READ_ONLY)")
            return con
        except duckdb.Error as e:
            if attempt == retries:
                con.close()
                raise SourceUnavailable(
                    f"cannot attach {src_db} read-only (is DBLab's update running?): {e}") from e
            log(f"source busy, retrying in {wait}s ({attempt + 1}/{retries}): {e}")
            time.sleep(wait)
