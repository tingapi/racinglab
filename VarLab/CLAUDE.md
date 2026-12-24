# CLAUDE.md — VarLab

VarLab is a **fresh project for constructing race/runner variables from scratch**, to feed probability models. The
design is open: what variables to build, how, and how to judge them is decided in discussion in this project's chats.
Scope (root `docs/DECISIONS.md`, 2026-12-24): **standard** variables and the data-quality screens only. Complex
(model-based) variables are ModelLab's; the research ones in `tools/` move there (`docs/ROADMAP.md` phase C).

VarLab is the `VarLab/` component folder of the monorepo `tingapi/racinglab` (`E:\Claude\RacingLab`). The repo-root `CLAUDE.md` (component map,
dependency direction, contracts index) applies too. Open VarLab chats in this folder. VarLab reads DBLab's published
contract only and publishes its own (canonical + features, from P1) for ModelLab. (VarLabLegacy, which replaced the planned LegacyCalc, reads DBLab only, never VarLab.)

## Isolation (hard rules)

This project is deliberately independent of every earlier piece of work on this machine. Never read, write, list,
import or copy from:

- `E:\Claude\Migrate\` (an unrelated migration project), `E:\Claude\VariableFilter\`, `C:\Github\csrm\`;
- `E:\woofwoof\` / `\\BANACHTEN\Storage\` and `J:\woofwoof\` (production and legacy data);
- `E:\Claude\Creds\`, or any MySQL / other database, **except** DBLab's DuckDB file (read only, see Data);
- the `newcalc` package, srbetting, or any legacy code, pickles or pre-calculated variable frames.

If a task seems to need any of these, stop and ask the human instead. These rules are also enforced by deny rules in
`.claude/settings.json`.

Exception (2026-12-14, `docs/DECISIONS.md`): read `E:\Claude\VariableFilter` **code and docs** read-only, to rebuild its
comment variables and Beyer speed rating in `tools/compare_vf/` (never in `src/`). No VariableFilter data, pickles,
frames or old database; nothing copied verbatim; never write there.

## Data

- **Source of truth: DBLab's DuckDB database**, `E:\Claude\RacingLab\DBLab\data\gbgb.duckdb` (GBGB results and exchange prices, cleaned).
  - Attach it **read-only** (`ATTACH ... (READ_ONLY)`), never open it writable, and never copy it.
  - Read only its `model.*` views, never `core.*`, `raw.*`, `res.*` or `ref.*`.
  - **As-at (hard rules, `docs/VARIABLE_NOTES.md`):** past races count only from the next day (`race_date < D`,
    nothing intra-day). The race itself: only its exchange market, and only snapshots at or before the decision
    lead (never `off`, never `race_bf`). Exchange views are read only through `varlab.market`; every variable
    passes `varlab.asat.check` at each lead it is built for.
  - **Field (hard rule, root `CLAUDE.md`):** a race's field is the dogs that took part (ran / dnf / disqualified),
    today's race included; declared non-runners are never rows, never in a field and never opponents (2026-12-23).
  - Check `model.contract` first (`contract_version` major must be supported).
  - Its data quirks and rules are in `E:\Claude\RacingLab\DBLab\docs\DATA_NOTES.md`; refer to entries by ID (D3, S6 …).
  - DBLab's daily update runs at 06:00 and holds the write lock while it runs: don't run VarLab builds then.
- Derived outputs go to `outputs/` inside this folder (not in git): `VarLab/outputs/varlab.duckdb`.
- No network data sources unless the human asks.

## Working rules

- Discuss before building: agree the approach for each kind of variable before writing code for it.
- Record decisions in `docs/DECISIONS.md` (dated, one line each) and the current state in `docs/STATUS.md`, so a new
  chat can pick up without the conversation history.
- Code in `src/`, tests in `tests/`. Pure, vectorised functions where possible; I/O behind small adapters.
- Python 3.12+, current library versions; this folder's own `VarLab/.venv`.
- Never print secrets. Never write outside this folder (DBLab is read only from here).
- Git: commit when a piece of work is agreed; push only when the human asks.
