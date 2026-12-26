# CLAUDE.md — racing feature and model platform (repo root)

This repo (`tingapi/racinglab`, `E:\Claude\RacingLab`) is a **monorepo of component folders**. Each component has its own
`CLAUDE.md`, which is loaded together with this file. Open **one chat per component folder**. A chat opened at the
repo root is for cross-cutting work only: layout, this file, `docs/ROADMAP.md` and `docs/DECISIONS.md`.

## Components and dependency direction

```
DBLab  ->  VarLab        ->  ModelLab
DBLab  ->  VarLabLegacy  ->  ModelLab
```

| Folder | Role | Publishes |
|---|---|---|
| `DBLab/` | sources -> cleaned DuckDB: GBGB results and exchange prices, history then daily | `model.*` views + `model.contract` |
| `VarLab/` | standard (not model-based) variables: canonical schema, adapters, data-quality screens, feature engine, store | `varlab.duckdb` (`canon.*`, `feat.*`, `feat.contract`) |
| `VarLabLegacy/` | throw-away: the legacy variable code (ported in Migrate\Cyber) on DBLab's data, to compare variable quality; frozen since porting closed (2026-12-26); replaced the planned LegacyCalc | `varlablegacy.duckdb` (`feat.*`, `legacy.contract`) |
| `ModelLab/` | (1) complex variables (models fitted on earlier years), (2) the final model; feature assessment, backtests | reports (complex variables to be published when built) |

- **Dependency direction is one way.** A component reads only the **published contract** of the component upstream
  (versioned views or files, checked first). It never reads another component's internals, and never writes to
  another component's folder. One exception (2026-12-26, `docs/DECISIONS.md`): for phase C, ModelLab may read the
  code in `VarLab/tools/{place, stack2, place2, nn}` read-only and copy it, with the source commit recorded.
- **Each folder is self-contained:** its own `CLAUDE.md`, `pyproject.toml`, `.venv`, `tests/`,
  `docs/DECISIONS.md`, `docs/STATUS.md` and `.claude/settings.json` (isolation deny rules).

## Contracts index

| Contract | Owner | Where | Current |
|---|---|---|---|
| `model.contract` | DBLab | `DBLab\data\gbgb.duckdb`; rules in `DBLab\docs\DATA_NOTES.md` | 2.2 (readers accept major 2 only) |
| VarLab store (`canon.*`, `feat.*`, `feat.catalog`) | VarLab | `VarLab\outputs\varlab.duckdb`; check `feat.contract` first; rules in `VarLab\docs\STORE.md`, `CANONICAL.md` | 0.9 (2026-12-25; data 2014-01..2026-12-24; 1,894 features; field rule from 0.8; canonical 0.1) |
| `varlablegacy` store | VarLabLegacy | `VarLabLegacy\outputs\varlablegacy.duckdb`; VarLab's `feat.*` / `feat.catalog` layout; check `legacy.contract` first; rules in `VarLabLegacy\docs\STORE.md` | 0.2, frozen (2026-12-24; data 2014-01..2026-11; VarLab's data screens; no further builds) |

## DBLab holds live data

`DBLab/` is DBLab's one working copy. It holds `data/` (the DuckDB, not in git) and its own `.venv`, and the 06:00
scheduled task "GBGB daily update" runs from it.

- **Never** run `git clean`, `git checkout -- .`, `git reset --hard` or `git stash` across the repo or `DBLab/`.
  They act on the live DBLab files, and `git clean -x` would delete its database.
- The old path `E:\Claude\DBLab` no longer exists (P0 part D, 2026-12-11): use `E:\Claude\RacingLab\DBLab`.
- Other components never write to `DBLab/`.

## The field: runners that took part (hard rule, every component)

A race's field is the dogs that **took part**: DBLab `status` ran, dnf or disqualified (DATA_NOTES R2). A declaration
is only a possible run and means nothing: 6 declared and 5 ran is a 5-runner race. Non-runners (and void races) are
never rows, never in a field size, a field mean, rank, share or normalisation, and never an opponent. This holds for
today's race as well as past races; field size is the count of dogs that took part, never `n_declared` (2026-12-23).

## Isolation (hard rules, every component)

Never read, write, list, import or copy from:

- `E:\Claude\Migrate\` (the migration project), `E:\Claude\VariableFilter\`, `C:\Github\csrm\`;
- `E:\woofwoof\` / `\\BANACHTEN\Storage\` and `J:\woofwoof\` (production and legacy data);
- `E:\Claude\Creds\`, or any MySQL / other database, except DBLab's DuckDB as its contract allows;
- the `newcalc` package, srbetting, or any legacy code, pickles or pre-calculated variable frames.

If a task seems to need any of these, stop and ask the human. The rules are enforced by the deny rules in each
`.claude/settings.json`. Any exception needs a dated entry in `docs/DECISIONS.md` first. The only exceptions
(2026-12-14) are VarLabLegacy's: read `E:\Claude\Migrate\Cyber` read-only; and read `E:\Claude\Creds` and query the
legacy MySQL read-only for field mapping during its phase V3 only. Details in `VarLabLegacy/CLAUDE.md`. And VarLab's:
read `E:\Claude\VariableFilter` code and docs read-only for the comment comparison (`VarLab/tools/compare_vf/`).

## Shared working rules

- Discuss before building; every phase in `docs/ROADMAP.md` ends at a gate the human approves.
- Cross-cutting decisions go in `docs/DECISIONS.md`; component decisions and state go in the component's own
  `docs/DECISIONS.md` and `docs/STATUS.md`, so a new chat can pick up without the conversation history.
- Python 3.12+, current library versions, each component's own `.venv`. Data and outputs stay out of git.
- Never print secrets. Never write outside this repo folder.
- Background jobs (shells, builds, watchers): the chat that starts one stops it before the chat ends. A job meant to
  outlive the chat (e.g. an overnight build) is recorded in the component's `docs/STATUS.md` with its command, log
  and process id, and the next chat checks it. Never stop a job another chat or the human started (2026-12-26).
- Git: commit when a piece of work is agreed; push only when the human asks. Remote: `origin` =
  `git@github-varlab:tingapi/racinglab.git` (repo-scoped deploy key; the SSH host alias keeps its old name).
