# Decisions (cross-cutting)

One dated line per decision, newest last. Component decisions live in each component's `docs/DECISIONS.md`.

- 2026-12-09: The repo `tingapi/varlab` is a monorepo of component folders: DBLab, VarLab, ModelLab, and LegacyCalc
  if gate L1 passes. Dependency direction is DBLab -> VarLab -> (LegacyCalc) -> ModelLab, through published contracts
  only (`docs/PLAN_2026-12-09.md` §1).
- 2026-12-09: Betfair history goes into DBLab, behind its model contract.
- 2026-12-09: Legacy variables: evaluate extracting `newcalc` into `LegacyCalc/` behind gates L1 (coverage study) and
  L2 (extract and adapt). Exact golden parity is no longer a goal, because the source changed.
- 2026-12-09: P0 implemented: VarLab moved from the repo root into `VarLab/` with `git mv` (history kept); each
  component folder has its own `.claude/settings.json` with the full isolation deny rules.
- 2026-12-09: One repo. The root is renamed RacingLab (`E:\Claude\RacingLab`, `tingapi/racinglab`), with DBLab,
  VarLab and ModelLab as sibling folders. DBLab's working copy moves from `E:\Claude\DBLab` into the repo; a junction
  at the old path keeps the scheduled task and VarLab working until they are re-pointed (`docs/ROADMAP.md`).
- 2026-12-11: VarLab may read DBLab's exchange views (`model.bf_*`, `model.race_bf`), through `varlab.market` only,
  under two as-at rules: past races count only from the next day (no intra-day results); the current race's market
  only from snapshots at or before the decision lead (never `off`). ModelLab still reads the current race's market
  from DBLab for its baselines and backtests. Details: `VarLab/docs/DECISIONS.md`, `VarLab/docs/VARIABLE_NOTES.md`.
