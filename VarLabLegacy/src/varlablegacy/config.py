# Forked from VarLab/src/varlab/config.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
"""Paths and versions. Override paths with environment variables for tests or other machines."""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]

# DBLab's database: the source of truth. Attached READ_ONLY, never copied (docs/DECISIONS.md).
SRC_DB = Path(os.environ.get("VLL_SRC_DB", r"E:\Claude\RacingLab\DBLab\data\gbgb.duckdb"))
DATA_NOTES = Path(os.environ.get("VLL_DATA_NOTES", r"E:\Claude\RacingLab\DBLab\docs\DATA_NOTES.md"))

# VarLabLegacy's own database (derived, rebuildable, not in git)
OUT_DIR = PROJECT_DIR / "outputs"
VLL_DB = Path(os.environ.get("VLL_DB", OUT_DIR / "varlablegacy.duckdb"))

# model.contract major version(s) this code understands (DBLab: DATA_NOTES "Interface for downstream projects")
# 2.x only: this code reads the exchange views added in 2.0 (DATA_NOTES B5-B8; see varlablegacy.market).
SUPPORTED_CONTRACT_MAJOR = {2}

# Exchange snapshot points (DATA_NOTES B7) -> seconds before the ADVERTISED off. A feature set is built for a
# decision lead L (one of these values) and may use the current race's market only at points with seconds >= L.
# 'off' is deliberately absent: it is after the advertised off (B8), so it is never current-race data.
BF_POINTS = {"m120": 120, "m105": 105, "m090": 90, "m075": 75, "m060": 60,
             "m045": 45, "m030": 30, "m015": 15, "sched": 0}

# When DBLab holds the write lock (its 06:00 update), retry this many times, this many seconds apart
ATTACH_RETRIES = 3
ATTACH_RETRY_SECONDS = 20

# Mapping files (legacy -> DBLab, V3): grade groups, comment flags, comment tokens (docs/MAPPING.md)
MAPPING_DIR = Path(os.environ.get("VLL_MAPPING_DIR", PROJECT_DIR / "mapping"))
