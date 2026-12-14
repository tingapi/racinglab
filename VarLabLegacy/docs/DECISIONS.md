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
