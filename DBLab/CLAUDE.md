# CLAUDE.md — DBLab

DBLab turns raw sources into one cleaned DuckDB: GBGB results now (since 2014), exchange prices from Betfair and
tracker LiveData next. It is the `DBLab/` component folder of the monorepo `tingapi/racinglab` (`E:\Claude\RacingLab`).
The repo-root `CLAUDE.md` (component map, isolation, contracts, git safety) applies too. Open DBLab chats in this
folder.

## What it publishes

- The `model.*` views and `model.contract`, read by VarLab (and later ModelLab for market data). This is DBLab's
  only interface; downstream components never read `raw`, `core` or `res` directly.
- **Field (hard rule, root `CLAUDE.md`):** a race's field is the dogs that took part (ran / dnf / disqualified);
  a declaration means nothing. Docs and views must never present `n_declared` as a field size (2026-12-23).
- The rules those views enforce are in `docs/DATA_NOTES.md` (entries by ID: D3, S6 …). Keep it current.
- The contract version is `MODEL_CONTRACT_VERSION` in `gbgb/config.py`; `tests/model_contract_columns.csv` pins its
  columns. Bump the minor version for additions and the major version for anything that breaks a reader, and record
  the change in `docs/DATA_NOTES.md`. VarLab checks the major version before it reads.

## Live data and the daily job

- `data/gbgb.duckdb` is the live database (not in git). The scheduled task "GBGB daily update" runs
  `scripts/daily_update.cmd` at 06:00. Do not write to the database, or hold it open, between 05:45 and 06:30.
- DuckDB allows one writer: readers attach read-only, and a long load blocks the daily job.
- Test on a copy (`--db path`), e.g. `data/test.duckdb`, before changing the live file.
- The scheduled task runs `E:\Claude\RacingLab\DBLab\scripts\daily_update.cmd`, starting in this folder. The old
  path `E:\Claude\DBLab` is gone (P0 part D, 2026-12-11).
- `.venv` is rebuilt from `requirements.txt` (pinned): `python -m venv .venv`, then
  `.venv\Scripts\python -m pip install -r requirements.txt`. Update `requirements.txt` when a package changes.

## Rules

- `raw` is never edited; every cleaned value in `core` sits next to its raw text. See `README.md` for the layers,
  commands and the review workflow (`review/`, `ref/*.csv`).
- Source archives are read-only (`config.READ_ONLY_DIRS`); the fetcher writes only to its fetch folder.
- Run commands from this folder with `.venv\Scripts\python -m gbgb.cli ...`; tests with
  `.venv\Scripts\python -m pytest tests`.
- Git: run git from `E:\Claude\RacingLab\DBLab` (not through the junction). Never `git clean`, `git checkout -- .`,
  `git reset --hard` or `git stash`: they act on live files.
- Never write outside this folder (except the fetch folder named in `README.md`).
