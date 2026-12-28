# Decisions

One dated line per decision, newest last.

- 2026-12-09: ModelLab created as a component of the monorepo; it consumes published contracts only.
- 2026-12-19: First model work is a standard conditional logit on VarLab's non-complex (store) features, replicating
  VarLab's pre-complex benchmark scores (OPTIMAL_MODEL ladder steps 0 and 2-6: Betfair at 60 s, then speed_par v2
  through + E13; step 1 skipped, its old speed figure is no longer in the store); complex (model-derived) features
  stay out until the human revisits moving that logic from VarLab (the human).
- 2026-12-19: Exception to walk-forward only (the human): leave-one-year-out over 2017-2019 is allowed for the VarLab
  replication benchmark only, so ModelLab can match VarLab's panel scores as well as its walk-forward scores. Never
  for model selection, tuning, stacking or backtests, which stay walk-forward.
- 2026-12-19: Part A approved ahead of P2 (the human): the Python project, an input layer that attaches the DBLab,
  VarLab and VarLabLegacy stores read-only and checks each contract first, and a request to VarLab for its contract
  and benchmark spec. No real store is opened while another component may be writing to it; tests use dummy stores.
- 2026-12-19: Requests to other components are written in ModelLab's own folder, `docs/requests/<TO>_<topic>.md`,
  with a status line; the other component answers in its own `docs/DECISIONS.md`.
- 2026-12-21: ModelLab's clogit replication of VarLab's benchmark passed (race by race, max difference 8.6e-11); step 2
  (Betfair + core 80 + comments) is the baseline for assessing other features (the human).
- 2026-12-21: VarLabLegacy assessment (the human): do the 818 legacy variables add value over step 2 and over step 6
  (the full non-complex VarLab set)? Step 6 decides what is ported to VarLab. Clogit first; LightGBM once ModelLab's
  LightGBM matches VarLab's (request `docs/requests/VARLAB_benchmark_lgbm.md`).
- 2026-12-21: The leave-one-year-out exception is extended to assessing features against VarLab's benchmark (the
  human): reported as panel (2017-2019) and walk-forward (2018-2019) together. 2020 onward stays untouched, kept
  for ModelLab's final models.
- 2026-12-21: Porting legacy value to VarLab: plan A is to reverse-engineer each legacy variable from its name, the
  human's definitions and the data; the legacy code is supplied only if that fails (the human). Definitions given:
  `nap` = normalised away position (like `nfp`, but at the first crossing of the finish line); `nrap` = normalised
  rank of runner age within the race, -0.5 to +0.5 from one age extreme to the other; `countpositionchange` =
  probably how much the order changed between the first timing check and the finish (0 when every runner holds its
  position), to be confirmed.
- 2026-12-26: Phase C plan approved (the human; `docs/PLAN_PHASE_C.md`). Phase C moves VarLab's complex variables into
  ModelLab and replicates them; it does not extend them. Years as VarLab's builds (PLW every year, SEG / REC / place2
  2015-2019, NNH 2017-2019); the network averages two seeds and the ladder's LightGBM fits use seed 0, as VarLab did;
  no gate: run straight through and check in only on an issue. The field rule (runners that took part) is the one
  unavoidable difference.
- 2026-12-28: P2's final model gives probabilities only for races with a live price, the Betfair 60 s price standing
  in for it; no model without a market start is built (the human: no use case for a probability without a Betfair
  line). Races without a price still count as history in every later race's features.
- 2026-12-28: P2 plan answers (the human): the network's 2020-2026 folds start on the human's word, once the feature
  rebuilds and recalibrations are complete (VarLab's shrinkage and half-life test still running); no rebase during
  P2 except for a data error or the human's decision; the past-price set is chosen by the removal rule like any other
  columns.
- 2026-12-28: P2 waits (the human): no selection on store 0.9 now; nothing of P2 is built or run until the human
  starts it, after the feature rebuilds and recalibrations are complete.
- 2026-12-28: P2 started (the human), on the revised `docs/PLAN_FINAL_MODEL.md`. 2025 and 2026 are protected for the
  human's simulations: never scored and never used to choose anything (columns, settings, refit schedule,
  calibration, seeds), only as training data for later days; the specification is frozen and hashed before any 2025
  probability is written. This replaces "2020 onward stays untouched": selection is walk-forward with test years
  2018-2024. A simulated day sees results to the day before, the line-up and the live (60 s) price, so models may be
  refitted on earlier days; the refit schedule is candidate C7. The network's folds 2020-2024 started.
