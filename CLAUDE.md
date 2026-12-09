# CLAUDE.md — racing feature and model platform (repo root)

This repo (`tingapi/varlab`, `E:\Claude\VarLab`) is a **monorepo of component folders**. Each component has its own
`CLAUDE.md`, which is loaded together with this file. Open **one chat per component folder**. A chat opened at the
repo root is for cross-cutting work only: layout, this file, `docs/ROADMAP.md` and `docs/DECISIONS.md`.

## Components and dependency direction

```
DBLab  ->  VarLab  ->  (LegacyCalc)  ->  ModelLab
```

| Folder | Role | Publishes |
|---|---|---|
| `DBLab/` | sources -> cleaned DuckDB (GBGB now, Betfair next) | `model.*` views + `model.contract` |
| `VarLab/` | canonical schema, source adapters, feature engine, feature store | canonical + features contracts (P1) |
| `LegacyCalc/` | extracted `newcalc` behind a VarLab-fed interface; **not created** unless gate L1 passes | `legacy.*` features |
| `ModelLab/` | targets, feature assessment, models, backtests | reports only |

- **Dependency direction is one way.** A component reads only the **published contract** of the component upstream
  (versioned views or files, checked first). It never reads another component's internals, and never writes to
  another component's folder.
- **Each folder is self-contained:** its own `CLAUDE.md`, `pyproject.toml`, `.venv`, `tests/`,
  `docs/DECISIONS.md`, `docs/STATUS.md` and `.claude/settings.json` (isolation deny rules).

## Contracts index

| Contract | Owner | Where | Current |
|---|---|---|---|
| `model.contract` | DBLab | `E:\Claude\DBLab\data\gbgb.duckdb`; rules in `E:\Claude\DBLab\docs\DATA_NOTES.md` | 2.x (VarLab supports majors 1 and 2) |
| `canonical.contract` | VarLab | to be defined in P1 (`VarLab/docs/CANONICAL.md`) | none yet |
| `features.catalog` | VarLab | to be defined in P1 | none yet |

## DBLab is (temporarily) a junction

**Until P0 is finished** (runbook in `docs/ROADMAP.md`: rename to RacingLab, then move DBLab in), `DBLab/` in this
repo is a **junction** to `E:\Claude\DBLab`, the one working copy. It holds `data/`, and the 06:00
scheduled task "GBGB daily update" runs from it. Git (2.36) follows the junction and tracks the real files.

- **Never** run `git clean`, `git checkout -- .`, `git reset --hard` or `git stash` across the repo or `DBLab/`.
  They act on the live DBLab files, and `git clean -x` would delete its database.
- Git does not work from inside `E:\Claude\DBLab`; DBLab chats use `git -C E:\Claude\VarLab ... -- DBLab`.
- A fresh clone has `DBLab/` as an ordinary folder: on another machine, either use it as is or recreate the junction.
- After upgrading Git for Windows, check that `git status` still lists DBLab's files (not one `DBLab` symlink).
- Other components never write to `DBLab/`.

## Isolation (hard rules, every component)

Never read, write, list, import or copy from:

- `E:\Claude\Migrate\` (the migration project), `E:\Claude\VariableFilter\`, `C:\Github\csrm\`;
- `E:\woofwoof\` / `\\BANACHTEN\Storage\` and `J:\woofwoof\` (production and legacy data);
- `E:\Claude\Creds\`, or any MySQL / other database, except DBLab's DuckDB as its contract allows;
- the `newcalc` package, srbetting, or any legacy code, pickles or pre-calculated variable frames.

If a task seems to need any of these, stop and ask the human. The rules are enforced by the deny rules in each
`.claude/settings.json`. The single planned exception (LegacyCalc reading srbetting tag `v1.0.0` during L2) needs a
dated entry in `docs/DECISIONS.md` first.

## Shared working rules

- Discuss before building; every phase in `docs/ROADMAP.md` ends at a gate the human approves.
- Cross-cutting decisions go in `docs/DECISIONS.md`; component decisions and state go in the component's own
  `docs/DECISIONS.md` and `docs/STATUS.md`, so a new chat can pick up without the conversation history.
- Python 3.12+, current library versions, each component's own `.venv`. Data and outputs stay out of git.
- Never print secrets. Never write outside this repo folder.
- Git: commit when a piece of work is agreed; push only when the human asks. Remote: `origin` =
  `git@github-varlab:tingapi/varlab.git` (repo-scoped deploy key).
