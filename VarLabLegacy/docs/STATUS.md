# Status

**2026-12-26: frozen** (root decision 2026-12-26; ROADMAP V6). Store 0.2 (`outputs/varlablegacy.duckdb`,
`legacy.contract` 0.2, data 2014-01-06..2026-11-30) is final: a read-only reference ModelLab may still attach. No
rebuilds, new months or new variables. Open questions: none (Q1-Q4 all decided before the freeze; none open for
ModelLab or VarLab). Background jobs: none started by this chat; every output is unchanged since the 0.2
publication (2026-12-24 14:36). The process list and scheduled tasks were not checked (not
permitted from this chat). Deleted on the human's word (2026-12-26): store 0.1 (`outputs/varlablegacy_store01.duckdb`,
11.9 GB), the build state (`outputs/legacy_state/`, 1.6 GB) and the mapping scratch (`outputs/mapping/`,
`outputs/rename_check/`); nothing downstream read them. The `_02` build file had already become `varlablegacy.duckdb`.
Without the build state the store cannot be extended month by month; a rebuild would start from 2014.

**2026-12-24: store 0.2 published.** `outputs/varlablegacy.duckdb` is store 0.2 (0.1 kept as
`outputs/varlablegacy_store01.duckdb`); `legacy.contract`: 0.2, data 2014-01-06..2026-11-30, 818 variables, 10
tables, 3,966,902 rows (0.1 less the 15 runs of the 3 races Q6 drops), lead 60, DBLab 2.2 builds 51,52, screens
VarLab f471289.
- Build: 155 months in about 16 h over two runs (night 2014-01..2020-06, stopped at 05:23; day 2020-07..2026-11,
  06:11-14:08); one stop after 2014-12 fixed (the state writer and mixed object keys, commit 1e7d8a1).
- Checks: layout (no duplicate keys, every row in canon, catalog 818 with rows); as-at harness 2019-06-15 and
  2025-04-15, 0 mismatches, control caught; Q4: 14 of ModelLab's 15 rows NaN, out-of-range normalised-position
  means 97 -> 7 (all +-0.50000006 rounding); coverage per year within 0.0003 of 0.1 to 2024, 2025 -0.0011, 2026
  -0.0016 (sprint keys whose sectionals were 0, Q8); 2018: 421 variables unchanged, 6.3% of values differ, small
  (time-based ratings correlate 0.9998+ with 0.1); 88 tests pass.

**2026-12-23: store 0.2 being built** (the human approved the plan): VarLab's data-quality screens and the Q4 fix,
in one rebuild. Built into `outputs/varlablegacy_02.duckdb`; store 0.1 (`outputs/varlablegacy.duckdb`) stays
untouched until 0.2 is checked, then the files are swapped (0.1 kept as `outputs/varlablegacy_store01.duckdb`).
- Code (commit f5f00e0): `quality.py` forked from VarLab f471289; `build-canon` screens `canon.event` (as published
  in `canon.event_raw`, flags in `qa.flag`) and builds `qa.market`; `dblab_input` blanks the legacy inputs each rule
  hits (weight Q1/Q1b, distance Q2, birth month Q5, finish time Q3/Q3b/Q3c/Q7/Q3s/Q8f, sectional
  Q3/Q3b/Q3c/Q7/Q8), drops Q6 races; the market serves only snapshots passing M1/M2 (also the legacy price inputs);
  means with a decayed count below float32 tiny are NaN (`agg_engine`, head-to-head roll-up).
- Canon (DBLab build 51, contract 2.2, data to 2026-12-22): 4,981,005 entries, 1,246,867 races. Flag counts equal
  VarLab's published counts (`VarLab/docs/DATA_QUALITY.md`) for every rule: exactly for Q1 (runs that took part:
  2,755 race / 2,965 trial), Q1b 1,069, Q3 161, Q3s 22, Q3b 812, Q5 (took part: 371 / 576), Q6 9, Q7 81, Q8 3,353,
  Q8f 20, Q9 434, Q11 61, Q12 93, market M1 at m060 1,285; Q2 29,994 (+12) and Q3c 1,470 (+1) from one more day of
  DBLab data.
- Build: `build-legacy --last 2026-11`, from 2014-01, night 1 started 22:45 (log `outputs/build_legacy_02_night1.log`),
  stops by 05:30, resumes after DBLab's 06:00 update.
- To do after the build: as-at harness, the Q4 check (ModelLab's 15 rows NaN, no `nap` mean out of range), coverage
  by year against 0.1, `publish` (store 0.2), `docs/STORE.md`, the root contracts index, swap the files.

**2026-12-15: V5 (VarLabLegacy's part) done; gate V4 approved.** Store 0.1 published: `legacy.contract` written
(`cli publish --dblab-builds 36,37`; data 2014-01-06..2026-11-30, 818 variables, 10 tables, 3,966,917 rows, lead
60 s); consumer rules in `docs/STORE.md`; root contracts index and roadmap updated. Remaining: ModelLab's chat adds the
store to its inputs (attach read-only as `varlablegacy`, check `legacy.contract`, join on `(source, race_id,
runner_id)`).

**2026-12-15: V4 done (gate approved).** `outputs/varlablegacy.duckdb` holds the legacy variables for 2014-01..2026-11.
- Tables (VarLab's layout, key `(source, race_id, runner_id)`, FLOAT values): `feat.lg_historic` 703 variables,
  `lg_competitor` 47, `lg_delta` 23, `lg_price_price_final` 11, `lg_days_since` 10, `lg_head_to_head` 9,
  `lg_run_ratings` 8, `lg_matchup_ratings` 4, `lg_trap_position` 2, `lg_first_run` 1: 818 variables, each table
  3,966,917 rows, no duplicate keys; `feat.catalog` 818 entries with rows filled; `feat.skipped` empty.
- Rows: DBLab's row set (resulted races, runs ran / dnf / disqualified) less 112 rows: 59 races with 1-2 runners,
  which legacy's batch-row step drops (its places-paid table has no row for them). Every row is in `canon.event`
  (rebuilt from DBLab build 37: 4,973,188 entries, 1,244,806 races).
- Coverage by year (mean non-null share over the 818 variables; variables >= 50% non-null):

  | Year | Runs | Mean coverage | Variables >= 50% |
  |---|---|---|---|
  | 2014 | 326,925 | 0.754 | 688 |
  | 2015 | 337,292 | 0.795 | 695 |
  | 2016 | 333,549 | 0.806 | 695 |
  | 2017 | 334,324 | 0.901 | 804 |
  | 2018 | 352,170 | 0.939 | 815 |
  | 2019 | 353,142 | 0.941 | 818 |
  | 2020 | 246,122 | 0.941 | 817 |
  | 2021 | 293,493 | 0.944 | 817 |
  | 2022 | 288,207 | 0.941 | 817 |
  | 2023 | 297,383 | 0.935 | 817 |
  | 2024 | 295,859 | 0.941 | 817 |
  | 2025 | 274,736 | 0.940 | 817 |
  | 2026 | 233,715 | 0.936 | 817 |

  The early years fill as the history builds up; the 11 price variables are empty before 2017 (no exchange prices
  in DBLab), 0.43 in 2017, 0.8-0.9 from 2021. April-May 2020 had no racing (both months run with 0 rows).
- Build: about 13.7 h of build time over four runs (resumed with `--resume`; paused for DBLab's 06:00 update and on
  request), 30 s per month in 2014 rising to 300-480 s from 2018 (run ratings ~90 s, matchup ratings ~60 s a month).
  Free memory stayed above 70 GB after the state fix. The months to 2019-08 read DBLab build 36, later ones build 37
  (the daily update adds new days only).
- As-at harness: 0 mismatches over the 818 variables, control `ru_nfp` differs, on 2014-03-12, 2016-05-11,
  2019-06-15, 2023-08-01, 2025-04-15 and 2026-11-30 (the last two after the build changes).
- Tests: 56 (55 pass, the live store layout test included; canonical passes after the canon rebuild).
- Fixes during the build: the carried state is computed each month (a lazy chain kept every month in memory); the
  state is saved per month for `--resume`; `--stop-at`, `--min-free-gb`; empty months; stale tables dropped.

**Next (V5):** hand-over: the root contracts index gains the `varlablegacy` store; ModelLab's chat adds it.

**2026-12-14: V3 steps 4-6 done (gate V3a approved; code converted), at gate V3b.**
- Inputs renamed to DBLab names inside the code's grammar (18 names + the date column; `mapping/rename.json`): a pure
  refactor, all 818 variables identical on the legacy month before and after (`tools/rename/`); 86 names changed.
- MySQL adapter removed; `varlablegacy.dblab_input.DBLabReader` builds the stage-1 input from DBLab (row set, global
  run id, grade lookup, comment lookup + token rule) with prices via `varlablegacy.market.legacy_prices`.
- Sample month end to end from DBLab: 2019-06, 29,761 runs x 818 variables in 23 s. Against the same code fed the
  legacy month (an input check, both from an empty state): 29,595 matched runs, median correlation 0.998; 641
  variables >= 0.99, 770 >= 0.95, 27 < 0.9 (min / max / weight-delta variables moved by single outlier values).
  Differences come from the sources: DBLab merges duplicate sire / dog ids and uses race-day trainers; matched pool
  totals are DBLab's 'off' snapshot, 2.5% (win) / 5% (place) below legacy's later total (no later point in DBLab).
- Tests: 53 pass, incl. no legacy MySQL names or MySQL / credentials code in `src/` (`tests/test_legacy_names.py`)
  and the reader on synthetic data (`tests/test_dblab_input.py`); live `check` passes.

**Next (V4):** `build-legacy` over the full history (monthly periods, state rolled forward, two price passes) into
`outputs/varlablegacy.duckdb` (`feat.*`, catalog), as-at harness per family.

**2026-12-14: V3 steps 1-3 done (inventory, mapping, coverage), at gate V3a.** Details: `docs/MAPPING.md`.
- Inventory: the 818 UK variables all plan on the legacy input schema and read 40 input columns (38 from the DB, 2
  computed). Mapping in `mapping/inputs.csv`: 14 direct, 16 derived (date ids, grade group, run id, 12 comment
  flags), 8 exchange; every legacy row of 2019-06 matched a DBLab run; direct values equal 100%.
- Coverage: all 818 computable from DBLab; none unavailable.
- Open at the gate: exchange point (legacy = `off`), comment-flag method, variable names (226 change with the inputs).
- Tools (read-only): `tools/mapping/mysql_probe.py`, `inventory.py`, `match.py`, `comment_flags.py`,
  `write_inputs_csv.py`; their data in `outputs/mapping/` (not in git).

**2026-12-14: V2 done, at gate V2.**
- Legacy variable code copied from Cyber `ccc6c99` into `src/varlablegacy/legacy/` per `docs/COPY_MANIFEST.md`
  (68 kept, 3 partial, 5 dropped; `legacy/PROVENANCE.md`).
- Checks: every kept file equals its source after the import rename alone; all 57 modules import; the default
  registry builds (18 families); no MySQL, replay, legacy-pickle or archive code left (only comments, legacy SQL text
  in `adapters/db.py`, and the unreachable lazy `var_records` import in `plan/output.py`, removed in V3).
- Not yet runnable on DBLab: the code still expects legacy MySQL column names (V3).

**Next (V3):** input inventory, read-only MySQL probe (`tools/mapping/`), `mapping/inputs.csv` + `docs/MAPPING.md`,
coverage, then gate V3a.

**2026-12-14: Step 0 (this folder's part) and V1 done; gate V1 approved by the human.**
- Folder rules (`CLAUDE.md`), settings with the agreed exceptions (`.claude/settings.json`), docs skeleton.
- V1: VarLab base forked (see DECISIONS); trimmed CLI (`check`, `build-canon`, `build-market`); store layout test.
- Gate V1: 48 tests pass (live included); live `check` passes (contract 2.1, build 36); `build-canon`: 4,973,048
  entries, 1,244,782 races, 59 s.
- Root docs updated (DECISIONS, CLAUDE.md, ROADMAP): the Cyber and Creds exceptions are recorded; V2 may start.

## Phases (plan agreed 2026-12-14)

| Phase | What | Gate |
|---|---|---|
| V1 | fork VarLab's DBLab base (attach, contract, canon.event, market, as-at harness, store) | tests pass; `check` and `build-canon` pass live |
| V2 | inventory Cyber, `docs/COPY_MANIFEST.md` (keep / drop / input side), copy the kept code unchanged into `src/varlablegacy/legacy/` | the human approves the manifest; package imports; no MySQL code |
| V3 | input inventory; read-only MySQL probe (`tools/mapping/`); `mapping/inputs.csv` + `docs/MAPPING.md`; coverage; then convert the code to DBLab names, DBLab-fed inputs, day-by-day as-at feeding | V3a: the human approves mapping + coverage; V3b: no legacy names / MySQL in `src/`, a sample month builds |
| V4 | `build-legacy`: full history into `outputs/varlablegacy.duckdb` (`feat.*`, catalog, skipped) | as-at harness per family; catalog counts; coverage by year |
| V5 | hand-over: STATUS, root contracts index; ModelLab's chat adds the store | the human |
