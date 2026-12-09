"""Paths and versions. Override paths with environment variables for tests or other machines."""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]

# DBLab's database: the source of truth. Attached READ_ONLY, never copied (docs/DECISIONS.md).
SRC_DB = Path(os.environ.get("VARLAB_SRC_DB", r"E:\Claude\DBLab\data\gbgb.duckdb"))
DATA_NOTES = Path(os.environ.get("VARLAB_DATA_NOTES", r"E:\Claude\DBLab\docs\DATA_NOTES.md"))

# VarLab's own database (derived, rebuildable, not in git)
OUT_DIR = PROJECT_DIR / "outputs"
VARLAB_DB = Path(os.environ.get("VARLAB_DB", OUT_DIR / "varlab.duckdb"))

# model.contract major version(s) this code understands (DBLab: DATA_NOTES "Interface for downstream projects")
# 2.0 (2026-12-09) changed only the Betfair views (model.race_bf / bf_price), which VarLab does not read.
SUPPORTED_CONTRACT_MAJOR = {1, 2}

# When DBLab holds the write lock (its 06:00 update), retry this many times, this many seconds apart
ATTACH_RETRIES = 3
ATTACH_RETRY_SECONDS = 20
