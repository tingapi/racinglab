"""Paths and settings. Override with environment variables if needed."""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

# Source archive of scraped JSON (MeetingPages/<YYYY-MM-DD>/<date>.<TRACK>.<meetingId>.json,
# DatePages/<YYYY-MM-DD>.json). READ ONLY: nothing in this project writes here.
ARCHIVE_DIR = Path(os.environ.get("GBGB_ARCHIVE", r"E:\UK GH FILES\gbgb.org.uk Files"))
MEETING_DIR = ARCHIVE_DIR / "MeetingPages"
DATE_DIR = ARCHIVE_DIR / "DatePages"

# Where the fetcher saves JSON downloaded from the GBGB API (same layout and file names).
FETCH_DIR = Path(os.environ.get("GBGB_FETCH_DIR", r"E:\NeoModelData\UKGH\gbgb.org.uk Files"))

# Folders the loader reads, in order. A file at the same relative path in a later folder
# replaces the earlier one (fetched copies are newer, so corrections become revisions).
MEETING_DIRS = [MEETING_DIR, FETCH_DIR / "MeetingPages"]
DATE_DIRS = [DATE_DIR, FETCH_DIR / "DatePages"]

# Never written to by any code here: the fetcher checks this before every write.
READ_ONLY_DIRS = [ARCHIVE_DIR, Path(r"F:\UK GH FILES\gbgb.org.uk Files"), Path(r"E:\UK GH FILES\gbgb.org.uk Files")]

# thedogs.co.uk meeting results pages (HTML, saved the day after each race, 2008 to 21 May 2019).
# Used as the race-day trainer source where GBGB's copies were scraped late (DATA_NOTES S6). Read only.
THEDOGS_DIR = Path(os.environ.get("GBGB_THEDOGS_DIR", r"F:\UK GH FILES\thedogs.co.uk Files"))
THEDOGS_START = "2014-01-01"   # GBGB data starts 2014-01-06; earlier pages have nothing to attach to
THEDOGS_TRACK_LABELS = {"MONMORE GREEN": "MONMORE"}   # thedogs track name -> ref/track_alias source_name
READ_ONLY_DIRS = READ_ONLY_DIRS + [THEDOGS_DIR]

# Exchange prices (Betfair, Betdaq) from the tracker's LiveData logs, the only price source
# (DATA_NOTES B5). The MATLAB tracker CSV sources (B1-B4) were retired on 2026-12-10. Read only.
# LiveData: one JSON per race per loop, Mar 2017 - now. <root>\0. Archive\<yyyymmdd>.rar
# (RAR to Apr 2019, then ZIP with a .rar name), alternates "<yyyymmdd> (<yyyymmdd>).rar", "1. Unusual",
# and unarchived <root>\<yyyymmdd> day folders. Only allowlisted fields are read (load_livedata).
LIVEDATA_ROOT = Path(os.environ.get("GBGB_LIVEDATA", r"E:\LOGGER\TRACKER\UKGH\LiveData"))
UNRAR_EXE = os.environ.get("GBGB_UNRAR", r"C:\Program Files\WinRAR\UnRAR.exe")
# Snapshot points: seconds before the scheduled off. "off" (last valid loop) is added separately.
BF_POINTS = [0, 15, 30, 45, 60, 75, 90, 105, 120]
BF_MAX_STALE_S = 15     # a point is empty when the nearest earlier loop is older than this
READ_ONLY_DIRS = READ_ONLY_DIRS + [Path(r"E:\LOGGER")]

# GBGB results API used by the fetcher
API_BASE = "https://api.gbgb.org.uk/api"
FETCH_USER_AGENT = "Mozilla/5.0 (compatible; results-archive)"

# File names normally use the JSON trackName in upper case. The source archive uses a
# different label for these tracks; the fetcher follows the archive so names stay the same.
FILE_TRACK_LABELS = {"STAR PELAW": "PELAW GRANGE"}

# The DuckDB database file
DB_PATH = Path(os.environ.get("GBGB_DB", PROJECT_DIR / "data" / "gbgb.duckdb"))

REF_DIR = PROJECT_DIR / "ref"          # hand-curated mappings (CSV, version controlled)
REVIEW_DIR = PROJECT_DIR / "review"    # generated candidate lists for human review

# Known JSON keys. Anything else is kept in extra_json and reported as schema drift.
MEETING_KEYS = ["meetingDate", "meetingId", "trackName"]
RACE_KEYS = ["raceTime", "raceDate", "raceId", "raceTitle", "raceNumber", "raceType",
             "raceHandicap", "raceClass", "raceDistance", "racePrizes", "raceGoing",
             "raceForecast", "raceTricast"]
RUN_KEYS = ["trapNumber", "trapHandicap", "dogId", "dogName", "dogSire", "dogDam", "dogBorn",
            "dogColour", "dogSex", "dogSeason", "trainerName", "ownerName", "SP",
            "resultPosition", "resultMarketPos", "resultMarketCnt", "resultPriceNumerator",
            "resultPriceDenominator", "resultBtnDistance", "resultSectionalTime", "resultComment",
            "resultRunTime", "resultDogWeight", "resultAdjustedTime"]

# Version of the model.* interface that downstream projects (e.g. VarLab, E:\Claude\RacingLab\VarLab) read.
# Minor: a model.* column added. Major: a column renamed, removed or changed in meaning.
# Update tests/model_contract_columns.csv in the same change (tests/test_model_contract.py).
MODEL_CONTRACT_VERSION = "2.3"
# Plausible race-day weight (DATA_NOTES F3): outside it weight_kg is NULL, the text stays in weight_raw.
WEIGHT_KG_MIN, WEIGHT_KG_MAX = 18.0, 45.0
DATA_NOTES_PATH = PROJECT_DIR / "docs" / "DATA_NOTES.md"
