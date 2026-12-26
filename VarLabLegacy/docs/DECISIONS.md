# Decisions

One dated line per decision, newest last. Cross-cutting ones are also in the root `docs/DECISIONS.md`.

- 2026-12-14: Component created (the human): the legacy variable code ported in `E:\Claude\Migrate\Cyber`, run on
  DBLab's data instead of the legacy MySQL; output a DuckDB with VarLab's structure for ModelLab. Replaces the planned
  LegacyCalc and its gates L1 / L2; Cyber's roadmap is not carried over; gates are internal (V1–V5) with no golden or
  parity comparison (the goldens came from a different source).
- 2026-12-14: Copy scope: only code that generates variables; no comparisons, golden checks, parity tools, MySQL or
  Replay readers, archive writers.
- 2026-12-14: Exceptions to the isolation rules (the human): read `E:\Claude\Migrate\Cyber` read-only, permanently;
  read `E:\Claude\Creds` and run Cyber's database queries read-only against the legacy MySQL, for field mapping only
  (V3), from `tools/mapping/`; secrets never printed. Creds / `mysql` denies return after gate V3a.
- 2026-12-14: As-at rules are VarLab's: past races from the next day only (`race_date < D`); the current race's
  exchange market only at or before the decision lead (default 60 s), never `off`. Enforced by the forked harness.
- 2026-12-14: Feature names are those the legacy grammar generates; tables and catalog follow VarLab's store layout,
  key `(source, race_id, runner_id)`.
- 2026-12-14: V1: VarLab's base forked at commit `bc77045` (its `src/` and `tests/` unchanged since `c50df65`):
  `config`, `source`, `contract`, `canonical` + `sources/dblab_gbgb`, `market`, `asat`, `store`, and the matching
  tests. Each file carries a provenance header; package renamed `varlablegacy`; env vars `VLL_SRC_DB`,
  `VLL_DATA_NOTES`, `VLL_DB`; `source.connect(db=...)`. No runtime dependency on VarLab.
- 2026-12-14: V2: copy manifest approved (the human) and applied: Cyber `src/newcalc` at commit `ccc6c99` (clean tree)
  -> `src/varlablegacy/legacy/`: 68 files unchanged except `newcalc.` imports renamed, 3 partial (`adapters/db.py`
  without the MySQL / replay readers, `adapters/state_store.py` without the legacy-pickle importer, `api.py` without
  the output archive and `t_varrecords` path), 5 dropped; nothing outside `src/newcalc` (plan, docs, tests,
  goldens, tools). Environment-variable names (`NEWCALC_*`) and metadata labels kept. Provenance and sha256 per
  file in `src/varlablegacy/legacy/PROVENANCE.md`.
- 2026-12-14: Gate V3a approved (the human), recommended options (docs/MAPPING.md section 5): exchange inputs =
  `off` for past races, the decision lead (m060) for the current race; comment flags = legacy comment lookup
  (`mapping/comment_flags.parquet`) + token rule for unseen comments (`mapping/comment_tokens.csv`); variable
  names follow the DBLab input names (226 of 818 change). Grade groups: legacy lookup (`mapping/grade_groups.csv`).
  Creds / `mysql` deny rules restored in `.claude/settings.json` (mapping exception closed).
- 2026-12-14: Legacy grade groups and comment flags are kept for now; whether to move to optimised versions is
  an open question (docs/QUESTIONS.md Q1, Q2) (the human).
- 2026-12-14: Gate V3a decision 3 refined (the human): the code parses its own names (ru_ / ra_ / element prefixes,
  price grammar, substring metric matching), so inputs keep their grammar prefix with the DBLab field in the body
  (`ru_startingtrap` -> `ru_trap`, `ra_csr_raceid` -> `ra_race_id`, `ru_runnerweight` -> `ru_weight_kg` ...); names
  the code invented (`ru_com_*`, `ru_exc_*`) stay. 18 names renamed; 86 of the 818 variable names change.
- 2026-12-14: V3 step 5 done: the period date column is `me_race_date` (was the MySQL `me_local_meetingdate`); the
  MySQL adapter is removed (`adapters/db.py`; its SQL helpers moved to `tools/mapping/legacy_sql.py`), replaced by
  the `InputReader` protocol and `varlablegacy.dblab_input.DBLabReader`; the UK update-cell mapping is identity
  over the DBLab-fed names; the US / OZ mappings (MySQL sources) are not carried; `t_varrecords` raises.
- 2026-12-14: As-at: the legacy engine is already day-as-at (level-1 aggregates use earlier days only; higher
  levels include same-day rows but blank same-day raw me / ra / ru metrics), so the monthly period machinery is
  kept and checked by the as-at harness in V4. Prices: two passes per month, 'off' prices for everything and
  the decision lead (m060) for the current-race price variables (gate V3a 1(a)).
- 2026-12-14: V4 build (`varlablegacy.build`, CLI `build-legacy`): calendar months from 2014-01 (state empty there),
  legacy's historic path per month (request = the 818 variables + what stage 12 rolls; state carried in memory;
  legacy output assembly with first-run screening). Pass B at the decision lead (60 s) supplies the 11 current-race
  price variables (no earlier-day node in their closure; the first-run flag is not one). Tables `feat.lg_<family>`.
- 2026-12-14: As-at fixes in the copied code, found by the harness (`varlablegacy.asat_legacy`, CLI `asat-legacy`),
  each behind a VarLabLegacy constant in `legacy/constants.py`: (1) `EVERY_PERIOD_DATE_IS_CURRENT`: in a multi-day
  period legacy rated a run only if its own result was known (run / match-up ratings); now every period date is a
  current run date; (2) `V173_KEEP_FLOAT`: post-race inputs are never down-cast to uint8, because legacy's log of a
  uint8 position is float16-precise and of a float32 one float32-precise, so values depended on whether today's
  results were present (about 4e-5 relative); (3) `RETAIN_EMPTY_COLUMNS`: empty input columns kept, as float32 NaN
  (DBLab has no exchange prices before ~2017; dropping them changed the schema and the rolled state month to month).
  Also pandas `future.infer_string` off, as Cyber ran the code. Harness: 818 variables, 0 mismatches on 2014-03-12,
  2019-06-15, 2023-08-01, 2026-11-30; no effect from later days of the month.
- 2026-12-14: Known as-at limit, not fixed: the row set is the runners that ran (legacy's), so a race's field and
  starter count exclude non-runners withdrawn before the off. VarLab uses all declared runners. Open question Q3.
- 2026-12-15: Build memory: the carried state is computed at the end of each month (`build.materialise`), not lazily.
  The lazy loaders of `carry_state(store=None)` kept every earlier month's result alive (42 GB by 2016-09). Values
  are the same: legacy's own store path rolls the state eagerly too.
- 2026-12-15: The build is resumable. After each month the state is saved to `outputs/legacy_state/<YYYY-MM>/`
  (parquet_store's lossless frame format; the newest 2 months kept). Every month, also in a continuous run, reads
  its state back from there, so a resumed run equals a continuous one (checked: the saved state reads back
  identical). `build-legacy --resume` deletes rows of later months first; `--stop-at HH:MM` starts no month that
  would end after that time (05:30 keeps clear of DBLab's 06:00 update).
- 2026-12-15: Month time grows with history until the windows fill: the run ratings solve one system per race day
  over 450 days (full by about 2015-04); the run history is capped at 4 years and the aggregates at 3 (2017-18).
- 2026-12-15: Gate V4 approved by the human. V5: the store's contract is `legacy.contract` (one row, its own schema, so
  `feat.*` stays VarLab's layout), written by `cli publish --dblab-builds ...`; store version 0.1. Consumer rules in
  `docs/STORE.md`.
- 2026-12-23: Q4 decided by the human, a deviation from legacy for the next store version (0.2): a decayed mean is
  NaN when its decayed count is below float32's smallest normal number (2^-126, `np.finfo(np.float32).tiny`).
  Weighted means are scale-invariant, so only means resting entirely on subnormal weights change (the noisy 7-day
  means in `docs/NAP_RANGE_ANSWER.md`, about 0.1% of `hr_rw7_mea_ru_nap`); every other value stays legacy's. To do
  at the next rebuild, with no rebuild for this alone: apply it at every site that divides a decayed sum by its count
  (`kernels/agg_engine.py:479`, the head-to-head roll-up, any other mean site); a test that the 15 rows of
  ModelLab's request become NaN and other values are unchanged; store_version 0.2; the `docs/STORE.md` limit
  updated. Not chosen: a practical floor, float64 sums, keeping legacy's values.
- 2026-12-23: Q1 and Q2 decided by the human: keep legacy's grade groups and legacy's comment mapping. VarLabLegacy's
  job is to replicate what the legacy system calculated, on DBLab's data, not to optimise anything; optimised
  groupings and mappings are VarLab's. No change to the code or the store.
- 2026-12-23: Q3 decided by the human: the field is the runners that ran (DBLab status ran / dnf / disqualified),
  a rule for every RacingLab project; who was declared is of no interest (6 declared, 5 ran = a 5-runner race). This
  is the current row set, so no change to the code or the store.
- 2026-12-23: The human: VarLabLegacy applies the same data-quality screens as VarLab (VarLab `docs/DATA_QUALITY.md`,
  `src/varlab/quality.py`, VarLab commit f471289), so legacy variables are judged on the same screened data as
  VarLab's; a legacy variable must not look weak only because it was fed bad values. A deliberate exception to
  replicating legacy (inputs only; the calculations stay legacy's). The screens are forked, as in V1 (copied with a
  provenance header, never imported); VarLab's outputs are never read. Lands with the Q4 fix in the store-0.2
  rebuild; plan in `docs/STATUS.md` once agreed.
- 2026-12-23: Store 0.2 plan approved by the human: VarLab's screens mapped to the legacy inputs as in `dblab_input.SCREEN_INPUTS`
  ('times' blanks finish time and sectional, places kept; Q3s blanks the finish time, which legacy reads as missing,
  not VarLab's well beaten; Q6 drops the race, 9 races, as legacy has no target-only row; flag-only rules and going
  have no effect); market M1/M2 also on the legacy price inputs (pools unscreened, as VarLab). Built into a separate
  file and swapped when checked, so ModelLab never reads a half-built store; store 0.1 is kept.
- 2026-12-24: Store 0.2 published (screens + Q4), replacing 0.1 in `outputs/varlablegacy.duckdb`; 0.1 kept as
  `outputs/varlablegacy_store01.duckdb`. `legacy.contract` gains a column `screens` (the rules' origin). A blank
  (screened) distance gives a missing distance group, which legacy's roll-up turns into the key 0 (legacy
  behaviour, kept); the state writer stores such mixed object keys as JSON text.
- 2026-12-26: Frozen (the human; root `docs/DECISIONS.md` 2026-12-26, porting closed on ModelLab's stop-rule
  measurement on VarLab store 0.9; `docs/requests/VARLABLEGACY_freeze.md`). Store 0.2 stays as published, a read-only
  reference ModelLab may attach: no rebuilds, no new months, no new variables, no fork updates (VarLab's later
  `quality.py` changes are not taken). The isolation exceptions (reading Cyber; Creds and the legacy MySQL for V3)
  have ended; `.claude/settings.json` denies reading `E:\Claude\Migrate` again. New work needs a root decision.
- 2026-12-26: Deleted (the human): store 0.1, the build state `outputs/legacy_state/`, and the mapping scratch
  `outputs/mapping/` and `outputs/rename_check/`. Only store 0.2 and the build logs remain in `outputs/`.
