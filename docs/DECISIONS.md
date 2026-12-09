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
