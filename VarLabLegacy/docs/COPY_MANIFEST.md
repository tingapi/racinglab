# Copy manifest: Cyber -> VarLabLegacy (V2)

**Approved by the human 2026-12-14; copied the same day.** Per-file source sha256: `src/varlablegacy/legacy/PROVENANCE.md`.

| | |
|---|---|
| Source | `E:\Claude\Migrate\Cyber` (76 files in `src/newcalc`), commit `ccc6c99` (`ccc6c99877bcec65811c491438f31aa00ecdef93`), working tree clean (2026-12-14) |
| Target | `VarLabLegacy/src/varlablegacy/legacy/` |
| Copy method | byte for byte; package imports `newcalc.` renamed to `varlablegacy.legacy.`; no other change except the cuts listed under "Partial" |

**Rule (the human):** only the code that generates variables. Not copied:

- the project plan and migration documents;
- golden data and parity, comparison or cross-check code;
- MySQL and replay readers, legacy-binary importers and the output archive.

## Summary

| Class | Files | Lines | What |
|---|---|---|---|
| **Keep** (unchanged) | 68 | 11,841 | variable grammar, registry, planner and runner, kernels, families, state store, config CSVs |
| **Partial** (copied with cuts) | 3 | about 650 of 920 | `adapters/db.py`, `adapters/state_store.py`, `api.py` |
| **Drop** in `src/newcalc` | 5 | 2,460 | output archive, `t_varrecords` merge, OZ/US variable lists |
| **Drop**: everything outside `src/newcalc` | 329 tracked files, plus untracked data folders | n/a | plan, docs, tests, goldens, tools, legacy source, captures |

Some files are kept unchanged in V2 but rewritten in V3: those that read the update cell or name legacy MySQL
columns (`families/inputs.py`, `kernels/update_cell.py`, the column names in `constants.py`, `context.py` and
`runconfig.py`). They are copied as they are now, so that V3's renaming shows as a clean diff.

## Keep: copied unchanged (`src/newcalc/` -> `src/varlablegacy/legacy/`)

| Path | Lines | Role |
|---|---|---|
| `__init__.py` | 16 | package doc |
| `constants.py` | 926 | named constants, with legacy origins: column names, half-lives, enums. **V3: rename columns to DBLab names** |
| `context.py` | 210 | run context (country, sport); per-country column sets. **V3: rename** |
| `runconfig.py` | 69 | per-run config: info columns, all-time metrics, update-cell mapping. **V3: rename** |
| `run_control.py` | 155 | stage 0 "races to do" for the live / static path (pure logic, no I/O). Not used by the historic build; kept for the later live path |
| `py.typed` | 0 | marker |
| `adapters/__init__.py` | 5 | package doc |
| `adapters/config_files.py` | 78 | loads `MetricList.csv` and the master variable list, sha256-checked (package data, no DB) |
| `adapters/parquet_store.py` | 660 | the Parquet state store: end-of-month aggregate / all-time / competitor state. Refuses production paths |
| `grammar/__init__.py`, `family.py`, `registry.py`, `types.py` | 267 | variable grammar, family protocol, registry, symbolic schema |
| `plan/__init__.py`, `batch.py`, `planner.py`, `runner.py`, `output.py`, `roll_forward.py`, `ratings_pool.py` | 942 | planner and runner, period column store, output assembly, end-of-period roll-forward, ratings process pool |
| `families/__init__.py`, `base.py`, `outcome.py`, `price.py`, `days_since.py`, `historic.py`, `historic_derivatives.py`, `competitor.py`, `head_to_head.py`, `delta.py`, `ratings.py`, `ratings_tasks.py`, `pending.py` | 2,494 | the variable families (stages 2-10) |
| `families/inputs.py` | 134 | stage 1: the period's batch source from the DB / update cell. **V3: rewritten to read DBLab** |
| `kernels/__init__.py`, `agg_engine.py`, `aggregates.py`, `all_time.py`, `base.py`, `competitor.py`, `date_limits.py`, `days_since.py`, `delta.py`, `dtypes.py`, `gpr_ratings.py`, `head_to_head.py`, `lsmr_legacy.py`, `matchup_ratings.py`, `normalise.py`, `numerics.py`, `outcome.py`, `positions.py`, `price.py`, `run_ratings.py` | 4,603 | pure calculation kernels (no I/O) |
| `kernels/update_cell.py` | 175 | raw input assembly: renames, casts, row filters on the update-cell frame. **V3: rewritten for DBLab columns** |
| `config/__init__.py`, `MetricList.csv`, `historic_calls.csv`, `competitor_calls.csv`, `delta_calls.csv`, `head_to_head_calls.csv`, `gpr_ratings_calls.csv`, `matchup_ratings_calls.csv`, `run_ratings_calls.csv`, `run_ratings_base_vars.csv`, `distance_group_splits.csv`, `normalised_positions.csv` | 289 | grammar config: metrics, call sites, rating fits. **V3: rename columns** |
| `config/MasterVariableLists/UKGreyhoundRacing.csv` | 818 | the 818 UK greyhound variables. **V3: rename the input columns it names** |

Comments in kept files still mention goldens, parity and legacy line numbers, for example in `constants.py` (the
`DEFAULT_REL_TOL` parity tolerance) and `kernels/numerics.py`. These are notes on where formulas came from, with no
code paths, so they are copied as they are.

## Partial: copied with these cuts only

| Path | Kept | Cut | Why |
|---|---|---|---|
| `adapters/db.py` (171) | the `DbReader` protocol, `check_read_only`, `database_name`, `available_columns(_sql)`, `update_cell_sql`, `var_records_sql` (SQL text only; the families import these names) | `MySqlReader`, `ReplayReader`, `DEFAULT_CREDS_FILE`, and the `json` / `os` / `threading` imports they use | no MySQL connection and no golden replay in `src/`. In V3 a DBLab reader implements `DbReader`, and the SQL helpers are replaced |
| `adapters/state_store.py` (229) | `StateNotAvailable`, `ReadOnlyStore`, `is_production_path`, `PriorState`, the `StateStore` and `MemoCache` protocols | `_load_pickle` and `LegacyBinaryStore` (lines 117-229) | it imports legacy pickled `.df` binaries (excluded: legacy pickles or pre-calculated frames). `ParquetStateStore` is the store |
| `api.py` (480) | `default_registry`, `registry_through`, `Session`, `static`, `historic`, `live` and their result classes | the output-archive import and `_archive`, `_archive_month`, `_historic_archive`, `_archive_lookup`, plus their call sites (each month is always recomputed); the `t_varrecords` branch of `historic` (`VarRecordsSource`, `vr_only`) | the archive is a cache of finished outputs. `t_varrecords` merges legacy MySQL model-set tables, which are not variables. V4 replaces `historic` with the DBLab-fed day-by-day build |

## Drop inside `src/newcalc`

| Path | Lines | Why |
|---|---|---|
| `adapters/output_archive.py` | 267 | per-period output archive (a cache of finished outputs, not a calculation) |
| `plan/var_records.py` | 118 | merges legacy MySQL `t_varrecords*` model-set columns into the output, not variables. Its lazy import in `plan/output.py` stays as dead code until V3 removes it |
| `config/MasterVariableLists/OZGreyhoundRacing.csv`, `OZHarnessRacing.csv`, `USGreyhoundRacing.csv` | 2,075 | other countries and sports; DBLab holds UK greyhounds only. Their sha256 entries in `constants.py` stay, unused |

## Drop: everything outside `src/newcalc`

| Path | Why |
|---|---|
| `CLAUDE.md`, `KICKOFF_PROMPT.md`, `docs/integration/*`, `docs/migration/*` (`LEDGER`, `ARCHITECTURE`, `PROCESS`, `DISCREPANCIES`, `PERFORMANCE`, `STATE_STORE`, `LEGACY_EDITS`, `dependency_graph`) | project plan and process |
| `docs/migration/variables/*.md` (25 spec cards and a template) | formula specs mixed with parity notes. **Not copied**: V3 reads them in place in Cyber when a formula's inputs need checking (permanent read access) |
| `tests/unit/*` (39), `tests/parity/*` (54), `tests/conftest.py` | parity and golden tests; the unit tests rely on legacy fixtures and stored legacy values. VarLabLegacy writes its own tests on DBLab-shaped data |
| `tests/fixtures/golden/*` (150), `tests/fixtures/legacy_numerics/*` (32), `tests/fixtures/inputs/*` (2) | golden data and stored legacy values |
| `tools/*` (inventory, show, eval, import of legacy state, output archive, perf benchmarks, suite watchdog, `tools/out`) | tooling for the migration, parity and benchmarks |
| `Legacy/`, `captures/`, `snapshots/`, `work/` (not tracked) | legacy source, captured runs, state snapshots, scratch data |
| `pyproject.toml`, `.gitattributes`, `.gitignore`, `.claude/` | Cyber's own project files. VarLabLegacy's `pyproject.toml` adds the runtime dependencies: `python-dateutil` (comes with pandas) is already there; `numba`, `scipy` and `pyarrow` are already listed. Versions are not pinned to Cyber's parity pins |

## After the copy (gate V2)

- The `varlablegacy.legacy` package and every module import cleanly.
- `rg -i "mysql|pymysql|sqlalchemy|ReplayReader|LegacyBinaryStore|read_pickle"` over `src/` finds no code, only
  comments this manifest explains.
- `docs/DECISIONS.md` records the Cyber commit, the copy date and this manifest.
- Committed on its own, before any V3 change.

Not checked at V2: whether the copy computes anything. It still expects legacy MySQL column names, so it cannot run
on DBLab until V3.
