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
