# Request to ModelLab: phase C, the complex variables

- **From:** the root chat (RacingLab). **To:** ModelLab. **Date:** 2026-12-26.
- **Status:** done and accepted (the human, 2026-12-28; root `docs/DECISIONS.md`): `ModelLab/reports/phase_c.md`,
  ModelLab commit 9b26023. The exception to read VarLab's `tools` code has ended.
- **Decisions behind it:** root `docs/DECISIONS.md`, 2026-12-24 (ModelLab's two jobs; standard and complex anchored on
  step 6); VarLab `docs/DECISIONS.md` 2026-12-19 (the recommended versions), 2026-12-24 (no VarLab refits; `meas.feat`
  and `meas.speed_par` published, the GRU lag arrays and `cmp.*` not). Order of work: root `docs/ROADMAP.md`, row 4.
- **First step:** a plan in `ModelLab/docs/`, for the human to approve. Nothing built before that.

## What moves

The complex variables now in `VarLab/tools`, in the versions VarLab recommended (OPTIMAL_MODEL, 2026-12-19):

| Variable | VarLab source | What it is |
|---|---|---|
| PLW | `tools/place` | the stacked win index: a conditional logit on 374 inputs (the core set + E13), fitted once on 2015-2016 |
| SEG | `tools/stack2` | segment indices: PLW plus a per-segment deviation (distance band; standard distances by field strength), fitted on 2015-2016 |
| REC | `tools/stack2` | the learned recency index over the last 10 runs, fitted on 2015-2016 |
| place2 | `tools/place2` | exact second place: stage-2 Plackett-Luce, PLW x temperature + a deviation on PLW's inputs, fitted on 2015-2016 (for placings and forecasts, not the win model) |
| NNH | `tools/nn` | the GRU network: the last 8 runs (transformer) + a GRU over the last 64 runs + career counts, trainer and track embeddings, **no dog embedding**, attention across the runners, win + lead / top-half / bottom-two heads; walk-forward networks by year; **two seeds averaged**; the **20 head columns only** (never the dog-vector PCs) |

Not moved: what VarLab tried and did not adopt (E14-E17 prototypes, the joint model, entropy and the like). Refits of
PLW, SEG or REC on later years are not needed (VarLab 2026-12-19: they add nothing in the final model).

## Rules that apply

- **Inputs: VarLab's published store only** (`VarLab/docs/STORE.md`, check `feat.contract` first): `canon.event`
  (the field after screen Q0), `feat.*` and `feat.catalog`, `canon.market_m060`, `meas.feat`, `meas.speed_par`.
  Lag arrays, history windows and outcome shares are model design: ModelLab builds them from these rows (VarLab
  2026-12-24). Never `cmp.*`, `meas.run` or other VarLab internals.
- **Field rule** (root `CLAUDE.md`): fields, outcomes, normalisation and attention over the runners that took part.
  VarLab's `cmp.*` were built on the declared field, so ModelLab's values will differ from them in races with a
  non-runner.
- **As-at:** earlier days only; the race's own market only at or before the 60 s lead. Every complex variable passes
  an as-at harness check (synthetic and live), as VarLab's did.
- **Time:** fit windows as VarLab's (2015-2016; the network walk-forward by year, latest training date before the
  earliest predicted date, asserted). Values may be produced for every year, but nothing from 2020 on is scored or
  looked at until phase P2 opens it.
- **Isolation:** ModelLab's own `.venv`; CPU torch and numba added to ModelLab's dependencies as needed.

## Acceptance

An exact race-by-race match is not possible: VarLab built these on earlier stores with the declared field, and the
network is seed-dependent. So the test is the ladder, rebuilt on VarLab 0.9 with ModelLab's own complex variables:

1. **Each step's gain** (LightGBM and conditional logit, panel 2017-2019 and walk-forward 2018-2019, paired by race)
   within its 95% interval of VarLab's published gain, or the gap explained (field rule, store changes).
   VarLab's figures: `VarLab/docs/OPTIMAL_MODEL.html` and `VarLab/docs/STATUS.md` (2026-12-18/19).
2. **The final model** (every catalog feature + PLW + SEG + REC + NNH, LightGBM) close to VarLab's panel 0.1703 /
   walk-forward 0.1696, judged by the same paired intervals.
3. **Direct checks:** each index's own log P(winner) on 2017-2019 near VarLab's (PLW -1.6501; the no-dog network's
   2-seed average about -1.645 a year); place2's log P(2nd | winner) near VarLab's.
4. **As-at checks clean** for every variable.

If a step falls short beyond its interval, ModelLab may ask VarLab (a request) for a one-off reference export of the
matching `cmp.*` columns to compare value by value.

## Out

- The complex variables in ModelLab's own outputs (e.g. `ModelLab/outputs/complex.duckdb`, not in git), keyed
  `(source, race_id, runner_id)` like VarLab's store. Internal to ModelLab: no contract until another component reads
  them.
- `ModelLab/reports/phase_c.md`: the rebuilt ladder against VarLab's, the direct checks, the as-at results.
- When the human accepts: a note to VarLab that its `tools` copies of these five are retired (kept in git as a
  record, no further runs), and the ROADMAP row closed by the root chat.

## Decided: reading VarLab's code (the human, 2026-12-26)

Option (a), root `docs/DECISIONS.md` 2026-12-26: ModelLab may read the code in `VarLab/tools/{place, stack2, place2,
nn}` **read-only** for phase C, and copy it into `ModelLab/src` with the VarLab commit it came from recorded. Never
import from VarLab, never read VarLab's data internals (`cmp.*`, `meas.run`, ...), never write to `VarLab/`. The
exception ends when phase C is accepted. (Not chosen: (b), VarLab writing a full spec of each model first.)
