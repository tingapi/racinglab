# Roadmap

Rewritten 2026-12-24 from each component's `docs/STATUS.md` (the earlier phase table and the P0 runbook are in git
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

## Where each component is (2026-12-24)

- **DBLab:** stable. The daily lite update runs at 06:00 (build 52, contract 2.2: results 2014 on, exchange prices
  from 2017 on). Ongoing: dog-name review. No `docs/STATUS.md` yet (requested, `DBLab/docs/requests/ROOT_status.md`).
- **VarLab:** store 0.6 (1,831 standard features in 49 tables, DBLab build 52; `VarLab/docs/STORE.md`). Data-quality
  screens since store 0.4. **Not yet in line with the field rule** (root `CLAUDE.md`; to-do in `VarLab/docs/STATUS.md`): store 0.8.
  Complex research (PLW, SEG, REC, place2, the GRU network; the optimal-model report, LightGBM 0.1703 on the
  2017-2019 panel) sits in `VarLab/tools` and moves to ModelLab (phase C).
- **VarLabLegacy:** store 0.2 published (818 variables, 2014-01..2026-11, VarLab's screens). Waits on ModelLab.
- **ModelLab:** replicates VarLab's benchmark race by race (clogit and LightGBM); assesses legacy value and VarLab's
  ports. Porting round 1 recovered +0.0009 panel / +0.0005 walk-forward of the legacy gain; round 2 (store 0.6) is
  being assessed. No complex variables or final model yet; 2020 onward untouched.

## Order of work

| # | Phase | Where | What | Status |
|---|---|---|---|---|
| 1 | L2 | ModelLab | assess VarLab's round-2 ports (store 0.6), `reports/legacy_ports_2.md` | running 2026-12-24 |
| 2 | S7 | VarLab | store 0.7: the daily pairwise (Massey) ratings, built on a copy of 0.6 as VarLab planned | to agree in VarLab |
| 3 | S8 | VarLab | store 0.8: a **full rebuild** that applies the field rule (took-part fields, no non-runner rows), started after 0.7 | after S7 |
| 4 | L3 | ModelLab, then the human | final legacy-gap measurement on VarLab 0.8 against VarLabLegacy 0.2; porting closes when the remaining legacy gain walk-forward is under +0.0003 or its interval includes zero (agreed 2026-12-24); otherwise one more targeted round | after S8 |
| 5 | V6 | VarLabLegacy | freeze: store 0.2 kept as a reference, no further work | after L3 |
| 6 | C | VarLab, then ModelLab | move the complex variables: VarLab publishes the run-level inputs they need (today internal: `meas.*`); ModelLab rebuilds PLW, SEG, REC, place2 and the GRU network under the field rule and as-at rules, and must reproduce VarLab's optimal-model ladder before VarLab's `tools` copies retire | not started |
| 7 | P2 | ModelLab | the final model: walk-forward selection on 2017-2019, then the first look at 2020 onward | not started |
| 8 | P4 | ModelLab (DBLab for data) | staking backtests on executable exchange prices | not started; Betfair history before 2017 open with DBLab |
| 9 | P5 | ModelLab | 2nd / 3rd place, forecast / tricast models (place2 is the start) | not started |
| 10 | P6 | DBLab + VarLab | a first second source (US GH or OZ trots), a new adapter only | later |
| 11 | P7 | all | production: pre-race cards, live features and probabilities | later |

## Done

- P0 (2026-12-10..12): monorepo `tingapi/racinglab`, DBLab moved in, the scheduled task on the new path.
- P1 in substance (VarLab, 2026-12-12..24): canonical schema, `dblab_gbgb` adapter, engine, store and catalog,
  families E1-E20, screens; stores 0.1-0.6. Consumer rules: `VarLab/docs/STORE.md`.
- V1-V5 (VarLabLegacy, 2026-12-14..24): fork, copy, mapping, full build, hand-over; stores 0.1, 0.2.
- ModelLab parts A and B (2026-12-19..21): input layer; the benchmark replication; the legacy assessment and
  porting rounds 1-2 (2026-12-21..24).
- DBLab: contract 2.0 exchange prices (2026-12-10), 2.1 track geometry and hare, 2.2 owner source; values as
  published, screening is VarLab's (2026-12-23).
