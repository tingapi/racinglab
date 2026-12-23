# GBGB results store

**Modellers: query the `model` schema and read [docs/DATA_NOTES.md](docs/DATA_NOTES.md) first.** It is the register of data quirks and the rules the `model.*` views enforce.


This project builds a single source of truth for UK greyhound results from the JSON scraped from gbgb.org.uk, stored in `E:\UK GH FILES\gbgb.org.uk Files`. It covers every track, meeting, race and runner since January 2014.

The store is a DuckDB file at `data/gbgb.duckdb`, which can be queried with SQL from Python, the DuckDB command line, or DBeaver.

## Layers in the database

| Schema | What it holds | Changed by |
| --- | --- | --- |
| `raw` | The JSON exactly as written, all values as text. One row set per file revision. Older revisions are kept (`raw.source_file.is_current = false`). `raw.revision_log` lists field-level changes when a file changes. | `load-raw` only |
| `ref` | Hand-curated mappings, loaded from `ref/*.csv`: `track`, `track_alias`, `alias_decision`, `track_geometry`, `track_distance`, `track_hare`. | You, by editing the CSVs |
| `res` | `res.entity` is the permanent ID registry for names without a GBGB id (trainers, owner groups, owner people, sires and dams). IDs are never reused or renumbered. | `build-core` (adds new names) |
| `core` | Cleaned and typed tables: `meeting`, `race`, `run`, `dog`, `dog_name_history`, `trainer`, `owner_group`, `owner_person`, `owner_group_member`, `parent_dog`. Also `parse_issue`, `qa_result`, `qa_known`, `meeting_source`, `build_log`. | `build-core` (rebuildable at any time) |

A modelling layer (grade groups, distance bands, comment indicators, crosses) comes later. It goes in its own schema and is built from `core`.

## Commands

All commands run from this folder.

```
.venv\Scripts\python -m gbgb.cli load-raw                 # load new or changed JSON files (skips unchanged ones)
.venv\Scripts\python -m gbgb.cli build-core --mode full   # rebuild core from scratch (about 10 minutes)
.venv\Scripts\python -m gbgb.cli build-core               # incremental: only meetings from new or changed files
.venv\Scripts\python -m gbgb.cli qa                       # quality checks -> core.qa_result
.venv\Scripts\python -m gbgb.cli qa --legacy              # list known QA items (the log shows new items only)
.venv\Scripts\python -m gbgb.cli update --fetch-days 7   # fetch the last 7 days from the GBGB API, then load + build + checks + qa (daily use; --mode lite is the default)
.venv\Scripts\python -m gbgb.cli update --mode all       # occasional: full build and all candidate lists; then verify automatic decisions in review-ui
.venv\Scripts\python -m gbgb.cli fetch --days 7 [--end YYYY-MM-DD] [--dry-run]   # fetch only: writes JSON to the fetch folder
.venv\Scripts\python -m gbgb.cli check-new-names --since 2026-12-08T06:00   # re-run the new-name check by hand
.venv\Scripts\python -m gbgb.cli resolve-candidates       # write review/candidates_*.csv
.venv\Scripts\python -m gbgb.cli review-ui                # browser viewer: filter candidates, mark same/different, record decisions
.venv\Scripts\python -m gbgb.cli resolve-apply            # record your decisions, then run build-core --mode full
.venv\Scripts\python -m pytest tests                      # parser tests
```

Use `--db path` before the command to work on another database file, e.g. a test copy.

## Key rules

- **Nothing in raw is edited.** Every cleaned value in core sits next to its raw text (`*_raw` columns), and `comment_raw` is never altered.
- **Dogs** are keyed by GBGB `dog_id`. A dog's names over time are in `core.dog_name_history`. Each run has:
  - `dog_name_raw`, exactly as in the JSON;
  - `dog_name_clean`, trimmed with single spaces;
  - `dog_name_key`, upper case letters and digits only, for matching other sources.
- **QA** (`qa`, and the last step of `update`) lists each check's problem items. For most WARN checks the log shows only items not seen by an earlier run, plus one line per check for the known ones. Known items are kept in `core.qa_known`, and `qa --legacy` lists them. FAIL checks and review queues always show every item. An item that disappears is reported as resolved.
- **Tracks** are mapped through `ref/track_alias.csv`. Renames of the same venue share a `track_id`, and Perry Barr and Dunstall Park are separate tracks. A track name not in the CSV is reported as a FAIL by QA. See also `gbgb_track_mapping.sql`.
- **Track geometry** (lap length, bends, run to the first bend, hare) is curated by hand from published pages into `ref/track_geometry.csv`, `ref/track_distance.csv` and `ref/track_hare.csv`, with a source URL, retrieval date and confidence per row and validity dates (DATA_NOTES G1–G3). A bad row fails the build. Published as `model.track_geometry`, `model.track_distance` and `model.track_hare`.
- **Trainers, owners, sires and dams** are merged automatically only when their names are identical after removing case, spaces and punctuation. Similar names are never merged automatically:
  1. `resolve-candidates` lists them with evidence from dog history (shared dogs, transfers, littermates, home tracks).
  2. You write `same` or `different` in the `decision` column.
  3. `resolve-apply` records the decisions in `ref/alias_decisions.csv`.
  4. The next full build applies them.
- **New names on `update`:** a new trainer, owner or sire/dam spelling is compared with every existing name of the same kind, using the same evidence. Similar pairs go to `review/candidates_new.csv`, which keeps pending pairs between updates and drops pairs once a person has decided them. In `--mode lite` (the daily run), pairs suggested "likely same" or "likely different" are decided automatically (`decided_by = auto` in `ref/alias_decisions.csv`) and take effect the same morning. "Unclear" pairs, and merges that would move an existing name, wait for a person. Automatic decisions stay listed until you confirm or change them in `review-ui` (filter "Automatic, unverified", Confirm button), then "Record decisions". QA warns while any pairs are pending or unverified; `resolve-apply` and every QA run refresh that list from the CSV files, so recorded decisions drop out of it at once. Decide the others like the other candidate files, run `resolve-apply`, then run `build-core --mode full`. Spellings linked through several `same` pairs form one group, which merges into the member with the most entries. To undo a merge, change `same` to `different` in that CSV row and rebuild.
- **Dogs with two dogIds:** GBGB sometimes gives a dog a new dogId, usually after a break. `ref/dog_alias.csv` maps each confirmed duplicate dogId to the main one, which is the dogId used most recently. `core.run.dog_id` stays exactly as in the source, and `core.run.dog_uid` is the main dogId. `core.dog` is keyed on the main dogId, with the original ids in `source_dog_ids`. Use `dog_uid` for a dog's form. `update` flags new dogIds that match an existing dog's name, sire, dam and birth month, and lists them in `review/dog_duplicates.csv`. Mark them there, run `resolve-apply`, then run `build-core --mode full`.
- **Fetcher:** `fetch` downloads each day's date page from `api.gbgb.org.uk`, then every meeting listed on it, into `E:\NeoModelData\UKGH\gbgb.org.uk Files` (set `GBGB_FETCH_DIR` to change it).
  - It uses the same `DatePages/` and `MeetingPages/<date>/` layout and the same file names, and saves each API response as-is plus CRLF, like the archive.
  - A file is written only when its content differs from the copy already held, so re-fetching the look-back window picks up GBGB's corrections.
  - The loader reads the source archive and then the fetch folder. A fetched copy replaces the archive copy at the same path and becomes a new revision.
  - The source archive is never written to: every write is checked against `config.READ_ONLY_DIRS`.
  - Each run appends to `fetch_log.csv` in the fetch folder, including the HTTP status counts. 401, 403, 429 and 503 mean GBGB refused or throttled requests.
  - `python -m gbgb.cli load-thedogs` loads thedogs.co.uk result pages (2014 to May 2019; read only) as the race-day trainer source; the next build matches them to runs (DATA_NOTES S6). Review spellings in `review/candidates_thedogs_trainer.csv`.
  - `python -m gbgb.cli load-livedata [--start YYYY-MM-DD --end YYYY-MM-DD --workers N]` loads Betfair and Betdaq pre-off price snapshots from the tracker's LiveData logs (`E:\LOGGER\TRACKER\UKGH\LiveData`, read only, the only exchange price source). Only the approved price, volume and mapping fields are read (DATA_NOTES B5). ZIP archives and day folders are read in place, real RARs are streamed through `UnRAR p` with nothing written to disk, and the current day is skipped. Unchanged days are skipped. `update` (mode lite, daily) loads LiveData days from the last 7 days that are not yet loaded, the same window as the GBGB fetch. A day missing for longer, or a day that was archived or re-copied, is picked up by `update --mode all`, which re-checks the last 60 days. `ld-track-map [--write]` derives `ref/ld_track_map.csv` (LiveData track name → GBGB track). The next build links races and fills `model.bf_price`, `model.bf_market`, `model.bf_exacta` and `model.race_bf` (DATA_NOTES B5–B8).
  - When a fetched file changes, the previous copy is moved to `Revisions/` in the fetch folder, so first-published versions are kept on disk too (GBGB rewrites old results with current trainers; see DATA_NOTES S6).
  - Only complete days are fetched: the look-back ends yesterday, and today is refused unless `--allow-today` is given.
  - **Schedule:** the Windows scheduled task "GBGB daily update" runs `scripts\daily_update.cmd` at 06:00 every day, which is `update --mode lite --fetch-days 7`. Each step's time is printed as `[time] <step>: N.Ns`. Each run writes a log to `data\logs\update_<date>_<time>.log`. A missed run starts when the PC is next available, and you need to be logged in.
- **Trials** have `race_kind = 'trial'` (class T1–T3) on both `core.race` and `core.run`.
- **`racetime_number`** is the off time in minutes after midnight (10:15 → 615), for joining to Betfair markets. GBGB times are UK local time.
- **Prize money:** `prize_won` uses the listed place amounts and gives Others to every other dog that ran. `prize_check` says how the stated total was matched:
  - `ok_declared`: the total covers every declared dog. A withdrawn dog's share goes in `prize_unallocated`.
  - `ok_ran`: the total covers the dogs that ran.
  - `truncated`: the source cut the prize string short (at about 100 characters).
  - `mismatch`, `no_total`, `no_prizes`: the total doesn't fit either count, is missing, or there is no prize string.
  - The source stores the pound sign as U+FFFD in some years.
- **Beaten distances** (`btn_lengths`) are lengths behind the dog in front, and `cum_btn_lengths` is lengths behind the winner. `race.win_margin_lengths` is the 2nd-placed dog's beaten distance. The short codes are SH = 0.05, HD = 0.1, NK = 0.2 and DH = 0 (set in `parsers.MARGIN_CODES`).
- **Run status** is one of:
  - `ran`, `disqualified`, `dnf`;
  - `non_runner`: the dog was listed but has no result;
  - `no_race`: the race was declared void;
  - `duplicate_entry`: the source listed the dog twice in the race. The second listing is excluded from counts and prizes.
- **Meetings saved in two files:** the most recently scraped copy is used. The pairs are listed in `core.meeting_source_conflict`.
- **Revisions:** when a file's content changes it is loaded as a new revision, and the incremental build replaces that meeting in core. A future fetcher can re-fetch the last N days safely.

## Layout

```
gbgb/            Python package (config, load_raw, parsers, normalize, build_core, resolve, qa, cli)
gbgb/sql/        schema SQL
ref/             hand-curated mapping CSVs (keep under version control)
review/          generated candidate lists for name review
tests/           parser tests
data/            the DuckDB database (not for version control)
```
