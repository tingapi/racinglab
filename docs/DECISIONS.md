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
- 2026-12-14: New component **VarLabLegacy** (the human): the legacy variable code ported in `E:\Claude\Migrate\Cyber`,
  run on DBLab's data instead of the legacy MySQL, publishing a DuckDB with VarLab's store layout
  (`VarLabLegacy/outputs/varlablegacy.duckdb`) for ModelLab. Dependencies: DBLab -> VarLab -> ModelLab and
  DBLab -> VarLabLegacy -> ModelLab; VarLabLegacy forks VarLab's DBLab-reading code once (commit `bc77045`) and then
  never imports VarLab or reads its outputs. It **replaces LegacyCalc**, gates L1 / L2 and the planned srbetting
  `v1.0.0` exception. Its gates (V1–V5) are internal, with no golden or parity comparison: the goldens came from a
  different source. Feature names are those the legacy grammar generates. As-at rules are VarLab's (next day only;
  the current race's market at or before the decision lead).
- 2026-12-14: Isolation exceptions, **VarLabLegacy only** (the human): read `E:\Claude\Migrate\Cyber`, read-only,
  permanently (copy only variable-generation code: no comparisons, golden checks, MySQL readers); read
  `E:\Claude\Creds` and run Cyber's database queries read-only against the legacy MySQL, for field mapping only (its
  phase V3, from `VarLabLegacy/tools/mapping/`), secrets never printed; the Creds / `mysql` denies return after its
  gate V3a. Writes to Migrate and Creds stay denied. Every other component keeps full isolation.
- 2026-12-14: Isolation exception, VarLab only (the human): read `E:\Claude\VariableFilter` code and docs, read-only, to rebuild its comment variables and Beyer speed rating from DBLab data for a comparison with VarLab's comment variables. No VariableFilter data, pickles, precomputed frames or old-database access; nothing copied verbatim; the rebuild lives in `VarLab/tools/compare_vf/`, outside `VarLab/src/`. Writes to VariableFilter stay denied. Every other component keeps full isolation from it.
- 2026-12-15: VarLabLegacy store 0.1 published (gate V4 approved by the human): `varlablegacy.duckdb` in VarLab's layout plus one table `legacy.contract` in its own schema, which consumers check first (store_version major 0). VarLabLegacy follows VarLab's features contract once P1 defines it. ModelLab adds the store to its inputs from its own chat.
- 2026-12-23: The field rule, every component (the human): a race's field is the dogs that took part (ran / dnf /
  disqualified); a declaration means nothing (6 declared, 5 ran = a 5-runner race). Non-runners are never rows, never
  counted in a field and never opponents, for today's race as for past races. Supersedes VarLab's 2026-12-12 / 13
  'today's field = all declared runners'. Rule in the root `CLAUDE.md`; VarLab's code and store are brought in line
  from a VarLab chat (`VarLab/docs/STATUS.md`).

- 2026-12-24: Structure (the human): DBLab sources the data; VarLab builds the standard (not model-based) variables and
  the data-quality screens; VarLabLegacy is throw-away, frozen once porting closes; ModelLab has two jobs, (1) the
  complex variables and (2) the final model. Supersedes ModelLab's 2026-12-19 line that complex features stay out
  until revisited. VarLab builds no new complex variables; its complex research in `VarLab/tools` moves to ModelLab
  (ROADMAP phase C). Dependencies unchanged: DBLab -> VarLab / VarLabLegacy -> ModelLab.
- 2026-12-24: Standard and complex, anchored on step 6 of VarLab's benchmark ladder (`VarLab/docs/BENCHMARK.md`:
  Betfair + core + comments + E9-E13, the core set) (the human). **Standard (VarLab):** what step 6 contains, plus
  any new per-runner measure of the dog or its connections recomputed day by day from past runs, including ratings
  and filters with a few settings tuned on the warm-up years (e.g. the E20 ports, the collateral rating, the pairwise
  Massey ratings). **Complex (ModelLab):** what the ladder adds after step 6 (PLW, SEG, REC, the GRU network, the
  LightGBM stacking), plus any new model that takes the standard features or the raw run history and predicts the
  race outcome, fitted on a block of earlier years and then frozen. Test: if a feature can only be built after such a
  model is fitted, it is complex. Unclear cases go to the human.
- 2026-12-24: Porting stop rule (the human): legacy porting closes when, on VarLab's store 0.8, the 818 legacy
  variables add under +0.0003 per race walk-forward over VarLab's set, or that gain's interval includes zero;
  otherwise one more targeted round. VarLabLegacy is then frozen.
- 2026-12-24: The field-rule rebuild is VarLab's store 0.8, started after 0.7 (the daily pairwise ratings) is done
  (the human). The final legacy-gap measurement uses 0.8.
- 2026-12-26: Background jobs (the human): the chat that starts a shell, build or watcher stops it before it ends; a
  job meant to outlive the chat is recorded in the component's `docs/STATUS.md` (command, log, process id). After
  VarLab's incident of 2026-12-25 (a leftover shell from an earlier session truncated `e11.py`). Rule in the root
  `CLAUDE.md`.
- 2026-12-26: Exception to 'never reads another component's internals', ModelLab only, for phase C (the human):
  ModelLab may read the code in `VarLab/tools/{place, stack2, place2, nn}` read-only, and copy it into
  `ModelLab/src` with the VarLab commit it came from recorded. It never imports from VarLab, never reads VarLab's
  data internals (`cmp.*`, `meas.run`, ...) and never writes to `VarLab/`. Ends when phase C is accepted.

- 2026-12-26: Porting closed (the human), on ModelLab's measurement on VarLab store 0.9
  (`ModelLab/reports/porting_stop_rule.md`, 3 seeds averaged). The stop rule is read against VarLab's whole set
  (B + the whole catalog): legacy's 818 variables add -0.0002 per race walk-forward (-0.0007 to +0.0004; seeds
  -0.0005 to +0.0003), so the rule is met. Over the narrower base B (526 columns) legacy adds +0.0013, but VarLab's
  own unused catalog adds +0.0018 over B, more than legacy: the gain is column count, not knowledge VarLab lacks.
  No further porting round. VarLabLegacy is frozen (ROADMAP V6, `docs/requests/VARLABLEGACY_freeze.md`). Two
  consequences: the final model starts from VarLab's whole catalog, not a hand-picked best set (the catalog beats B
  by +0.0018 walk-forward); and feature comparisons average several seeds, since seeds alone move a result by up
  to 0.0009, three times the stop-rule threshold.
- 2026-12-28: Phase C accepted (the human), on `ModelLab/reports/phase_c.md` (ModelLab commit 9b26023; VarLab
  store 0.9; VarLab code copied at a2e1f56). Ladder steps 7-9 within VarLab's intervals in both models, panel and
  walk-forward; direct checks within 0.002 (PLW -1.6485 vs -1.6501, SEG, place2 +0.0235 over Harville, the network
  by year); as-at clean live for REC and the network, synthetic for PLW, SEG and place2 (fixed fits on as-at
  inputs). Step 10 and the final model sit above VarLab's (0.1713 panel / 0.1715 walk-forward vs 0.1703 / 0.1696):
  store 0.9's 1,894 catalog features against VarLab's 1,551. ModelLab now owns PLW, SEG, REC, place2 and the network
  (`ModelLab/outputs/complex.duckdb`); VarLab's copies in `tools/{place, stack2, place2, nn}` retire as research
  history (`docs/requests/VARLAB_tools_retire.md`). The 2026-12-26 exception (ModelLab reading that code) ends here.
  Next: P2, the final model (`docs/requests/MODELLAB_final_model.md`).
- 2026-12-28: No Betfair history before 2017, for now (the human). DBLab's exchange prices start with the tracker
  logs on 21 Mar 2017; earlier data would need a Betfair login or a paid tier, which DBLab's sourcing rule (DBLab
  `docs/DECISIONS.md` 2026-12-12) does not allow. P4's backtests start in 2017. Revisit only by a new dated entry.
- 2026-12-28: The protected years are 2025 and 2026 (the human; ModelLab `docs/DECISIONS.md` 2026-12-28,
  `ModelLab/docs/PLAN_FINAL_MODEL.md` section 2). They are kept for the human's simulations: no component scores a
  2025-26 prediction against its outcome or uses those outcomes to choose anything (features, settings, refit
  schedule, calibration, seeds); they serve only as training data for later days, as a live system would. Any model
  is frozen and hashed before a protected-year prediction is written. 2017-2024 may be used for selection (P2:
  walk-forward, test years 2018-2024). Replaces 'nothing from 2020 on is scored until P2's single run' (the
  2026-12-28 P2 request) and ModelLab's 'from 2020 on stays untouched'.
