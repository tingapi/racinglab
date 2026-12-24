# Roadmap

Phases from `docs/PLAN_2026-12-09.md` §5. Each phase ends at a gate the human approves. One chat per folder.

| Phase | Where | What | Status |
|---|---|---|---|
| P0 | repo root | monorepo restructure, root `CLAUDE.md`, this roadmap, per-folder settings; 17 tests green after the move | done: A–C 2026-12-10, D 2026-12-11 (junction removed); last check: the 12 Dec 06:00 run on the new path |
| P1 | VarLab | canonical schema + `dblab_gbgb` adapter + synthetic second source -> feature engine + store + contract -> families 1–5 | not started |
| V1 | VarLabLegacy | fork VarLab's DBLab base (attach, contract, canon.event, market, as-at harness, store) | done 2026-12-14 (gate approved) |
| V2 | VarLabLegacy | inventory Cyber, copy manifest, copy the variable-generation code unchanged | done 2026-12-14 (gate approved) |
| V3 | VarLabLegacy | map legacy MySQL fields to DBLab (read-only MySQL probe), coverage; convert the code to DBLab names, as-at feeding | done 2026-12-14 (gates V3a, V3b approved) |
| P2 | ModelLab | targets, feature cards, win conditional logit (walk-forward), SP baseline; starts once family 1 exists | not started |
| V4 | VarLabLegacy | full build into `varlablegacy.duckdb` (VarLab's store layout), as-at harness per family | done 2026-12-15 (gate approved): 818 variables, 2014-01..2026-11 |
| V5 | VarLabLegacy, then ModelLab | hand-over: contracts index; ModelLab adds the store to its inputs | VarLabLegacy's part done 2026-12-15 (store 0.1); store 0.2 2026-12-24 (VarLab's data screens, Q4), `VarLabLegacy/docs/STORE.md`; ModelLab's part next |
| P4 | DBLab, then ModelLab | Betfair history + market contract, then backtest v1 | exchange prices from tracker LiveData loaded in DBLab (contract 2.0); market contract next |
| P5 | ModelLab | 2nd/3rd finishing models, place and forecast/tricast evaluation | not started |
| P6 | DBLab + VarLab | first real second source (US GH or OZ trots), a new adapter only | not started |
| P7 | later | production path: pre-race cards, live features | not started |

## Status per component

- **DBLab:** `E:\Claude\RacingLab\DBLab` (holds `data/` and `.venv`, runs the 06:00 job). Contract 2.0 (exchange
  prices, B5–B8).
- **VarLab:** stage 1 done (attach, contract check, `base.event`, as-at harness), plus exchange prices under the day
  and decision-point as-at rules (2026-12-11). See `VarLab/docs/STATUS.md`.
- **VarLabLegacy:** created 2026-12-14; replaces LegacyCalc and gates L1 / L2 (`docs/DECISIONS.md`). V1-V4 done; store
  0.1 published 2026-12-15 (818 legacy variables, 2014-01..2026-11). See `VarLabLegacy/docs/STATUS.md`.
- **ModelLab:** folder skeleton only (rules, docs, settings); no code until P2.

## Finishing P0: rename to RacingLab, move DBLab in (runbook)

Decided 2026-12-09 (see `docs/DECISIONS.md`): one repo, renamed RacingLab, with DBLab, VarLab and ModelLab as sibling
folders. **Done (2026-12-11):** parts A–D. The repo is `tingapi/racinglab` at `E:\Claude\RacingLab`; DBLab's one
working copy is `E:\Claude\RacingLab\DBLab`; the scheduled task, VarLab's paths and DBLab's `.venv` use it, and the
junction `E:\Claude\DBLab` is removed. Left: confirm the 12 Dec 06:00 run (part D step 5). The runbook below is kept
as a record.

**Part A, the human, any time:** on GitHub, rename `tingapi/varlab` to `tingapi/racinglab` (Settings -> Repository
name). The deploy key stays attached; GitHub redirects the old name.

**Part B, the human, when DBLab is idle:**
1. No DBLab chat working, no Betfair load running, and not between 05:45 and 06:30 (the daily job).
2. Close VS Code. In Explorer, rename `E:\Claude\VarLab` to `E:\Claude\RacingLab`.
3. Reopen VS Code at `E:\Claude\RacingLab`. Start a new chat there and ask it to "finish P0 per docs/ROADMAP.md".

**Part C, Claude, in the new root chat.** Check each step before going on; stop and report on any surprise.
1. **Idle check:** DBLab's database can be opened read-only; no python process runs from DBLab; not near 06:00.
2. **Remote:** `git remote set-url origin git@github-varlab:tingapi/racinglab.git`, then `git ls-remote origin`.
3. **Move DBLab in:**
   - remove the junction `RacingLab\DBLab` with `rmdir` (this leaves its target untouched);
   - move `E:\Claude\DBLab` to `E:\Claude\RacingLab\DBLab` (same drive: a rename, including `data/` and `.venv`);
   - create the junction `E:\Claude\DBLab` -> `E:\Claude\RacingLab\DBLab`. This is temporary, so the scheduled task,
     DBLab's `.venv` and VarLab's `SRC_DB` path keep working unchanged.
4. **Check:** `git status` lists DBLab's pending files, plain `git` works from inside `DBLab/`, and `data/` and
   `.venv` are ignored.
5. **VarLab:** re-run `pip install -e .[test]` in `VarLab/` (the editable install holds the old path), then
   `pytest -q`: expect 17 passed.
6. **Docs:**
   - replace `E:\Claude\VarLab` / `tingapi/varlab` with the new names in `CLAUDE.md`, `VarLab/CLAUDE.md` and this file;
   - add `DBLab/CLAUDE.md` (component rules, pointer to the root file);
   - move Claude Code's memory folder for this project to the new path.
7. **Commit:** commit the layout and docs. DBLab's own work in progress (the Betfair loader, contract 1.1) is
   committed separately, once the human or the DBLab chat agrees it. Push, then check `origin/main`.

**Part D, Claude, after C works for a day (one 06:00 run):** finish the move by re-pointing everything to the new path.
1. Point the scheduled task "GBGB daily update" at `E:\Claude\RacingLab\DBLab` (both the command and "Start in").
2. Change VarLab's default `SRC_DB` and `DATA_NOTES` paths in `config.py`, and in `CLAUDE.md`.
3. Recreate DBLab's `.venv` in place from a `pip freeze` of the old one (its launchers hold absolute paths).
4. Remove the junction `E:\Claude\DBLab`.
5. Check the next 06:00 run succeeds.

From then on: one chat per folder, at `E:\Claude\RacingLab\DBLab`, `...\VarLab`, `...\VarLabLegacy` and `...\ModelLab`.
