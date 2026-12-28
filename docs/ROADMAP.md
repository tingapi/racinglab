# Roadmap

Rewritten 2026-12-24, updated 2026-12-28, from each component's `docs/STATUS.md` (the earlier phase table and the P0 runbook are in git
history and `docs/PLAN_2026-12-09.md`). Each phase ends at a gate the human approves. One chat per folder; this file
is kept by the root chat.

## The structure (the human, 2026-12-24)

| Component | Job | Lifetime |
|---|---|---|
| RacingLab (root) | the umbrella: layout, cross-cutting rules, contracts index, this roadmap | permanent |
| DBLab | source data: the GBGB and exchange history, then GBGB and Betfair going forward; publishes `model.*` | permanent |
| VarLab | standard (not model-based) variables, and the data-quality screens that keep garbage out of them | permanent |
| VarLabLegacy | the legacy variables, rebuilt with the legacy code on DBLab's data, to compare variable quality only | throw-away: frozen once porting closes |
| ModelLab | (1) complex variables, models fitted on earlier years that feed the final model; (2) the final model of the probabilities | permanent |

Standard and complex: see `docs/DECISIONS.md` (2026-12-24).

## Where each component is (2026-12-26)

- **DBLab:** running, maintenance only. Daily lite update at 06:00, clean on 24-26 Dec (build 53, contract 2.2:
  results 2014 on, exchange prices from 2017 on). Ongoing: dog-name review. No `docs/STATUS.md` yet (requested
  2026-12-24, `docs/requests/DBLAB_status.md`, unanswered).
- **VarLab:** build done, entering maintenance. Store 0.9 (1,894 standard features in 54 tables, DBLab build 53;
  `VarLab/docs/STORE.md`). 0.7 added the daily Massey ratings, 0.8 the field rule (screen Q0; 423 features changed)
  and published the run tables `meas.feat` and `meas.speed_par`, 0.9 the weight features (no gain in VarLab's check).
  Its complex research in `VarLab/tools` is retired (eight tools, 2026-12-28, VarLab 0d5de9d; derived data kept for
  the human); seven races with an impossible source distance asked of DBLab (`VarLab/docs/requests/DBLAB_race_distance.md`).
  Grade and distance groupings tested (2026-12-28, `VarLab/docs/requests/MODELLAB_groups.md`): none adopted, the
  official grades add nothing; shrinkage and half-life test still running. Open with the human: which past-price set
  to keep (the off set no longer beats the 60 s set on 0.8).
- **VarLabLegacy:** frozen (porting closed 2026-12-26). Store 0.2 (818 variables, 2014-01..2026-11) kept as a
  read-only reference; freeze note `docs/requests/VARLABLEGACY_freeze.md`.
- **ModelLab:** phase C done and accepted (2026-12-28, `ModelLab/reports/phase_c.md`): PLW, SEG, REC, place2 and the
  network rebuilt on store 0.9, the ladder within VarLab's intervals, final model 0.1713 panel / 0.1715 walk-forward
  (VarLab 0.1703 / 0.1696). Next: P2, the final model (`docs/requests/MODELLAB_final_model.md`). The stop-rule
  measurement on 0.9 (`ModelLab/reports/porting_stop_rule.md`, 3 seeds): legacy over VarLab's whole catalog
  -0.0002 walk-forward (-0.0007 to +0.0004), rule met; over the narrower base B +0.0013, below the control (VarLab's
  unused catalog, +0.0018). Porting closed (the human, 2026-12-26). 2020 onward untouched.

## Order of work

| # | Phase | Where | What | Status |
|---|---|---|---|---|
| 1 | L3 | ModelLab | the porting stop-rule measurement on VarLab 0.9: legacy over the full current best, a column-count control, seeds (`docs/requests/MODELLAB_porting_stop_rule.md`) | done 2026-12-26: rule met over B + the whole catalog |
| 2 | L3 | the human | close porting by the stop rule (agreed 2026-12-24), or one last round only if ModelLab's evidence names concrete ideas | done 2026-12-26: porting closed (`docs/DECISIONS.md`) |
| 3 | V6 | VarLabLegacy | freeze: store 0.2 kept as a read-only reference, no further work | done 2026-12-26 (VarLabLegacy 64892e1) |
| 4 | C | ModelLab (VarLab for inputs) | move the complex variables: ModelLab plans and rebuilds PLW, SEG, REC, place2 and the GRU network from VarLab's published store (`meas.feat`, `meas.speed_par`; the GRU lag inputs from `meas.feat` or a VarLab request), under the field and as-at rules; it must reproduce VarLab's optimal-model ladder before VarLab's `tools` copies retire | done 2026-12-28, accepted (`ModelLab/reports/phase_c.md`); VarLab's `tools` copies retire (`docs/requests/VARLAB_tools_retire.md`) |
| 5 | P2 | ModelLab | the final model: walk-forward selection on 2017-2019 from VarLab's whole catalog plus the complex variables (several seeds averaged), then the first look at 2020 onward | requested 2026-12-28 (`docs/requests/MODELLAB_final_model.md`); plan first |
| 6 | P4 | ModelLab (DBLab for data) | staking backtests on executable exchange prices | not started; Betfair history before 2017 open with DBLab |
| 7 | P5 | ModelLab | 2nd / 3rd place, forecast / tricast models (place2 is the start) | not started |
| 8 | P6 | DBLab + VarLab | a first second source (US GH or OZ trots), a new adapter only | later |
| 9 | P7 | all | production: pre-race cards, live features and probabilities | later |

Housekeeping: ModelLab's `docs/STATUS.md` is one long entry headed 2026-12-22 (to split into dated entries);
background jobs are stopped by the chat that started them (root rule 2026-12-26, after VarLab's incident of
2026-12-25: a leftover shell truncated `e11.py`, restored).

## Done

- P0 (2026-12-10..12): monorepo `tingapi/racinglab`, DBLab moved in, the scheduled task on the new path.
- P1 in substance (VarLab, 2026-12-12..24): canonical schema, `dblab_gbgb` adapter, engine, store and catalog,
  families E1-E21, screens; stores 0.1-0.9 (0.7 Massey ratings, 0.8 the field rule, 0.9 weight, 2026-12-24..25).
  Consumer rules: `VarLab/docs/STORE.md`.
- V1-V5 (VarLabLegacy, 2026-12-14..24): fork, copy, mapping, full build, hand-over; stores 0.1, 0.2.
- L3 (ModelLab and the human, 2026-12-26): the porting stop rule met on VarLab 0.9; porting closed.
- V6 (VarLabLegacy, 2026-12-26): frozen; store 0.2 kept, store 0.1 and the build state deleted.
- C (ModelLab, 2026-12-26..28): the complex variables rebuilt on store 0.9; accepted 2026-12-28.
- ModelLab parts A and B (2026-12-19..21): input layer; the benchmark replication; the legacy assessment and
  porting rounds 1-2 (2026-12-21..24); all rerun on VarLab 0.8 (2026-12-26).
- DBLab: contract 2.0 exchange prices (2026-12-10), 2.1 track geometry and hare, 2.2 owner source; values as
  published, screening is VarLab's (2026-12-23).
