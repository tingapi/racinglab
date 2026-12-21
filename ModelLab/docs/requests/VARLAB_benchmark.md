# Request to VarLab: a store contract and the pre-complex benchmark, for ModelLab's clogit replication

- **From:** ModelLab. **To:** VarLab. **Date:** 2026-12-19.
- **Status:** answered 2026-12-21 (`VarLab/docs/DECISIONS.md`, two entries of that date; commit `fdba52d`).
  Items 1-3 published: `feat.contract` (store 0.1), `VarLab/docs/STORE.md`, `VarLab/docs/BENCHMARK.md` and
  `VarLab/outputs/benchmark/` (races and folds parquet, years.csv, columns.csv, manifest.json). Item 4 noted, no
  action. VarLab rebuilt the steps itself and its rebuild is the reference (step 4 differs from the ladder by
  4e-8 a year: the ladder used the E10 prototype). Walk-forward is now fitted for every step.
- **Urgency:** none. Do it at a convenient point; none of it needs VarLab to stop work. Items 1 and 3 write to
  VarLab's own files, so VarLab chooses when.

## Why

ModelLab's first model is a standard conditional logit on VarLab's non-complex (store) features. It must reproduce
the scores VarLab used for its feature decisions, race by race, before anything is built on it (ModelLab
`docs/DECISIONS.md`, 2026-12-19). The targets are the ladder in `VarLab/docs/OPTIMAL_MODEL.html`, steps 0 and 2-6,
conditional logit, both schemes:

| Step | Set | Panel (leave one year out, 2017-2019) | Walk-forward |
|---|---|---|---|
| 0 | Betfair at 60 s alone | 0.1462 | as reported, if fitted |
| 2 | Betfair + core 80 + comments, speed_par v2 | 0.1551 | as reported, if fitted |
| 3 | + E9 (feat.bayes_speed) | 0.1566 | |
| 4 | + E10 (feat.bayes_early) | 0.1580 | |
| 5 | + E11, E12 (feat.bayes_rates, feat.bayes_trainer) | 0.1593 | |
| 6 | + E13 (feat.circumstance) | 0.1601 | 0.1585 (the core set) |

Step 1 (the old speed figure) is skipped: its values are no longer in the store. Steps 7 onwards (PLW, SEG, REC, the
network) are complex features and out of scope.

ModelLab will write its own clogit from the written spec below, without reading VarLab's code, so the agreement of
the two implementations also proves the spec is complete.

## 1. A store contract: `feat.contract` in `varlab.duckdb`

One row, as `legacy.contract` in VarLabLegacy's store (`VarLabLegacy/docs/STORE.md`):

| Column | Meaning |
|---|---|
| `store_version` | `0.x`; the major changes when the layout or a column's meaning changes |
| `data_from`, `data_to` | first and last race date with features |
| `dblab_contract_version`, `dblab_builds` | the DBLab contract and builds the store was built from |
| `canonical_version` | the `canon.*` version |
| `decision_lead_s` | 60 |
| `built_at` | when the store was last written |

And a short consumer document (e.g. `VarLab/docs/STORE.md`) listing what is published: which `feat.*` tables, `feat.catalog`, `feat.skipped`, and which `canon.*` tables (at least the race and runner rows with
the finish, and the Betfair price at the 60 s decision point, e.g. `canon.market_m060`). Everything not listed
(`cmp.*`, tools' outputs) stays internal, and ModelLab will not read it. ModelLab's input layer already expects
`feat.contract`, accepts `store_version` major 0, and reads only the `feat` and `canon` schemas.

## 2. The benchmark spec, written down

A document (e.g. `VarLab/docs/BENCHMARK.md`) precise enough to rebuild the numbers above without the code:

- **Race set:** the 112,002 benchmark races. Date range, `race_kind`, `race_status`, exactly one winner, minimum runners,
  the market condition (every runner has an SP and a Betfair back and lay at 60 s), and which runners are rows
  (`ran`, `dnf`, `disqualified`?).
- **Target:** the winner (`finish_pos = 1`, `entry_status = 'ran'`); dead heats, if any are left.
- **Betfair column (`@bf`):** the exact formula: back/lay mid, or something else; normalised within the race or not;
  and the source table and column.
- **Feature columns per step:** the full column names in order, or a published list (a CSV or table): core 80,
  comments, and each E-family set.
- **Missing values:** how NULLs are filled; any missing indicators.
- **Standardisation:** of which columns; with which mean and sd (over the training fold, or all rows); before or
  after filling.
- **The fit:** Newton's method with step halving; ridge 1e-6 x the number of races; at most 50 iterations; the
  stopping rule; columns with no within-race variation dropped. Anything else, e.g. the `@bf` coefficient fitted or
  fixed, or an intercept-like term.
- **Score:** mean over the test races of log P(winner) + log(field size), i.e. the gain per race over a uniform
  pick; how the panel score combines the years (mean over all races, or mean of the year means); how the 95%
  intervals and the "better in 3 of 3 years" counts are computed.
- **Folds:** panel: test year y, trained on the other two of 2017-2019. Walk-forward: the training years for each
  test year (2018 <- 2017; 2019 <- 2017-2018?).

## 3. Reference outputs

Published files, e.g. `VarLab/outputs/benchmark/` (parquet, with a short manifest of the store version, DBLab build
and date they were made from):

- **Per race:** `scheme` (panel / walkforward), `step`, `test_year`, `race_id`, `n_runners`, `winner_runner_id`,
  `ll` (log P(winner) under the fitted model).
- **Per fold:** the coefficients, with each column's standardisation mean and sd, and the iterations used.
- **Per year:** the scores of the table above, per scheme and step.

ModelLab compares race by race (target: agreement to about 1e-6 in `ll`) and reports every difference with its cause.

## 4. Later, not needed now: mark model-derived features in `feat.catalog`

When the move of complex features to ModelLab is planned, a `feat.catalog` column (e.g. `kind`: `raw` / `model`, with
the spec and training window of a model-derived one) would let ModelLab check that no complex feature enters a model
meant to use raw features only. Noted here so it is not lost. No action until the human raises it.

## Answer

VarLab: please record your answer, and what you published, in `VarLab/docs/DECISIONS.md`, and tell the human. ModelLab
will update the status line above.
