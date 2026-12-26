# CLAUDE.md — VarLabLegacy

**Frozen since 2026-12-26** (root decision): store 0.2 is a read-only reference; no new work without a root decision.

VarLabLegacy runs the **legacy variable calculations** (code ported in the migration project `E:\Claude\Migrate\Cyber`)
on **DBLab's data** instead of the old MySQL database, and publishes a feature store with the same structure as
VarLab's, so ModelLab can use both side by side.

It is the `VarLabLegacy/` component folder of the monorepo `tingapi/racinglab` (`E:\Claude\RacingLab`); the repo-root
`CLAUDE.md` applies too. Dependency direction: `DBLab -> VarLabLegacy -> ModelLab`. It reads DBLab's published
contract the same way VarLab does (code forked from VarLab, see `docs/DECISIONS.md`), and is otherwise independent of
VarLab: it never imports VarLab code and never reads VarLab's outputs.

Plan and phases (V1–V5, each ending at a gate the human approves): `docs/STATUS.md`.

## Isolation (hard rules, with this component's exceptions)

Exceptions (the human, 2026-12-14; recorded in the root `docs/DECISIONS.md`). **Both ended with the freeze
(2026-12-26)**; reading Cyber is denied again in `.claude/settings.json`. Kept for the record:

- **Cyber, read-only, permanent.** `E:\Claude\Migrate\Cyber` may be read, to copy the variable-generation code and
  later fixes. Never write there. Copy only code that generates variables: no comparisons, golden or parity checks,
  MySQL or Replay readers, archive writers.
- **Creds and the legacy MySQL, read-only, for mapping only (V3).** `E:\Claude\Creds` may be read, and Cyber's
  database queries run read-only against the legacy MySQL, only from `tools/mapping/`, to map legacy field names to
  DBLab's. Sessions are read-only (`SET SESSION TRANSACTION READ ONLY`; SELECT / SHOW / DESCRIBE only). **Never print,
  log or commit a secret.** Once the mapping is approved (gate V3a) the deny rules for Creds and `mysql` go back
  into `.claude/settings.json`.

Never read, write, list, import or copy from (unchanged): the rest of `E:\Claude\Migrate\`, `E:\Claude\VariableFilter\`,
`C:\Github\csrm\`, `E:\woofwoof\` / `\\BANACHTEN\Storage\`, `J:\woofwoof\`, any pickle or pre-calculated variable
frame. If a task seems to need any of these, stop and ask the human.

## Data

- **The only source for building variables: DBLab's DuckDB**, `E:\Claude\RacingLab\DBLab\data\gbgb.duckdb`.
  - Attach it read-only (`varlablegacy.source`), never copy it; read only `model.*` views; check `model.contract`
    first (`varlablegacy.contract`; major 2).
  - Code in `src/` never touches MySQL or Creds (a test enforces it from V3).
  - After V3 the code uses **DBLab field names only**; legacy names (`ru_*`, `ra_*`, `me_*`, `t_*` tables) remain only
    in `mapping/inputs.csv` and `docs/MAPPING.md`.
  - Data quirks: `E:\Claude\RacingLab\DBLab\docs\DATA_NOTES.md`, by entry id (D3, S6 …).
  - DBLab's update runs at 06:00 and holds the write lock: don't build then.
- **As-at rules (VarLab's, adopted):** a past race counts only from the next day (`race_date < D`); the current race:
  its runners (results blanked) and its exchange market only at or before the decision lead (default 60 s), never
  `off`. Exchange views are read only through `varlablegacy.market`; every family passes `varlablegacy.asat.check`.
- **Field (hard rule, root `CLAUDE.md`):** a race's field is the dogs that took part (ran / dnf / disqualified);
  declared non-runners are never rows, never in a field and never opponents (2026-12-23; Q3).
- Output: `outputs/varlablegacy.duckdb` (not in git), VarLab's layout: `canon.*`, `feat.<table>` keyed
  `(source, race_id, runner_id)` with REAL values, `feat.catalog`, `feat.skipped`. Feature names are those the legacy
  grammar generates.

## Working rules

- Discuss before building; each phase ends at a gate the human approves.
- Decisions in `docs/DECISIONS.md` (dated, one line each); state in `docs/STATUS.md`.
- Code in `src/varlablegacy/`, the copied legacy code in `src/varlablegacy/legacy/`, tests in `tests/`.
- Python 3.12+, this folder's own `.venv`. The repo is `* -text`: write files from Python with `newline=''`.
- Never write outside this folder. Never run `git clean`, `git checkout -- .`, `git reset --hard` or `git stash`.
- Git: commit when a piece of work is agreed; push only when the human asks.
