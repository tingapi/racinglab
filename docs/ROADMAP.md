# Roadmap

Phases from `docs/PLAN_2026-12-09.md` §5. Each phase ends at a gate the human approves. One chat per folder.

| Phase | Where | What | Status |
|---|---|---|---|
| P0 | repo root | monorepo restructure, root `CLAUDE.md`, this roadmap, per-folder settings; 17 tests green after the move | **done, at gate** (2026-12-09); DBLab copy question open |
| P1 | VarLab | canonical schema + `dblab_gbgb` adapter + synthetic second source -> feature engine + store + contract -> families 1–5 | not started |
| L1 | migration chat | legacy input coverage study -> gate | not started |
| P2 | ModelLab | targets, feature cards, win conditional logit (walk-forward), SP baseline; starts once family 1 exists | not started |
| L2 | LegacyCalc (+ migration for the cross-check) | extract, map, cross-check, if L1 approves | not started |
| P4 | DBLab, then ModelLab | Betfair history + market contract, then backtest v1 | Betfair loading under way in `E:\Claude\DBLab` (contract 1.1) |
| P5 | ModelLab | 2nd/3rd finishing models, place and forecast/tricast evaluation | not started |
| P6 | DBLab + VarLab | first real second source (US GH or OZ trots), a new adapter only | not started |
| P7 | later | production path: pre-race cards, live features | not started |

## Status per component

- **DBLab:** working copy `E:\Claude\DBLab` (outside git, holds `data/`, runs the 06:00 job, Betfair work in
  progress). `DBLab/` in this repo is an older snapshot (`a0e7325`): it lacks `load_betfair.py`,
  `ref/bf_track_map.csv`, `tests/test_betfair.py` and the contract 1.1 changes.
- **VarLab:** stage 1 done (attach, contract check, `base.event`, as-at harness). See `VarLab/docs/STATUS.md`.
- **LegacyCalc:** not created; waits for gate L1.
- **ModelLab:** folder skeleton only (rules, docs, settings); no code until P2.

## Open question at the P0 gate

**Which DBLab copy is the one working copy?** The two have diverged. The options are:

1. Make the repo copy the working copy: sync `E:\Claude\DBLab`'s code into `DBLab/`, move `data/` and `.venv`
   there, re-point the scheduled task and VarLab's `SRC_DB` / `DATA_NOTES` paths, then retire `E:\Claude\DBLab`.
2. Keep `E:\Claude\DBLab` as the working copy and make it the git working tree for `DBLab/` (e.g. a sparse checkout
   or a junction), so there is still only one copy.

Do this only when no DBLab chat or job is running (not during the 06:00 update or a Betfair load).
