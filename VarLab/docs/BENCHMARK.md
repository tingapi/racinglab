# The pre-complex benchmark (conditional logit and LightGBM, steps 0 and 2-6)

The spec of the scores VarLab used for its feature decisions: steps 0 and 2-6 of the ladder in
`docs/OPTIMAL_MODEL.html`, conditional logit (sections 1-8) and LightGBM from Betfair's log-odds (section 9). It is
written for ModelLab's replication (requests `ModelLab/docs/requests/VARLAB_benchmark.md` and
`VARLAB_benchmark_lgbm.md`), and is meant to be complete without VarLab's code.

- **Code:** `tools/benchmark/benchmark.py`. It reads the published store only (`feat.*`, `canon.*`: `docs/STORE.md`).
- **Reference files:** `outputs/benchmark/` (section 8).
- **Built from:** store 0.8 (`feat.contract`; the field rule), DBLab contract 2.2, build 53, on 2026-12-25. (Store
  0.1, build 33, gave the first version of these files; 0.2 the second, 0.4 the third, 0.5 the fourth; section 8 says
  what changed.)

## 1. Races and rows

**A race is in the set** when all of these hold in `canon.event`:

- `race_date` is from 2017-01-01 to 2019-12-31;
- `race_kind = 'race'` (no trials) and `race_status = 'resulted'`;
- exactly one entry has `entry_status = 'ran'` and `finish_pos = 1`. So dead-heat races are excluded, and none are
  left;
- at least 2 entries have `entry_status` in (`ran`, `dnf`, `disqualified`);
- every such entry has an `sp_decimal`, and a `canon.market_m060` row with both `bf_win_back0` and `bf_win_lay0`
  not NULL.

That gives **111,656 races**: 28,215 in 2017, 41,428 in 2018 and 42,013 in 2019 (store 0.4; store 0.2 / 0.3 had
112,264, store 0.1 112,002). Since store 0.4, `canon.market_m060` has no prices where the race's 60 s Betfair win
market fails the data-quality check (a crossed book, `docs/DATA_QUALITY.md` M1), so those races leave the set.

**The rows** are the race's entries with `entry_status` in (`ran`, `dnf`, `disqualified`): 662,588 in all,
ordered by `race_id`, then `runner_id`.

- Non-runners and void entries are neither rows nor part of the conditions.
- `n_runners` is the number of rows in the race.

**Target:** `won = 1` for the entry with `entry_status = 'ran'` and `finish_pos = 1`, else 0. There is exactly one
per race.

## 2. The Betfair column

`bf = ln(2 / (bf_win_back0 + bf_win_lay0))` from `canon.market_m060`, the joined row for the same
`(race_id, runner_id)`. This is the log of the implied probability at the back/lay mid price, 60 s before the off.

- It is not normalised within the race: a constant per race cancels in a conditional logit.
- It is computed in double precision, then **stored as float32** (section 4).

## 3. Columns per step

`outputs/benchmark/columns.csv` holds one row per step and column, in fit order, with these fields:

| Field | What |
|---|---|
| `step` | the ladder step |
| `order` | the column's place in the fit |
| `column` | the column name |
| `table` | `canon.market_m060` or `feat.<tbl>` |
| `part` | which part of the step the column belongs to (below) |
| `null_fill` | E9-E13 only: the value used for NULLs (section 4) |
| `nulls_filled` | E9-E13 only: how many values that fill replaced |

| Step | Parts | Columns |
|---|---|---|
| 0 | BF | 1 |
| 2 | BF + CORE + CMT | 260 |
| 3 | + E9 (`feat.bayes_speed`, 13) | 273 |
| 4 | + E10 (`feat.bayes_early`, 17) | 290 |
| 5 | + E11 (`feat.bayes_rates`, 56) + E12 (`feat.bayes_trainer`, 7) | 353 |
| 6 | + E13 (`feat.circumstance`, 27): the core set | 380 |

- **CORE** is the 80 core features (`varlab.features.core_set`).
- **CMT** is every `feat.catalog` feature whose `capabilities` contain `comments`, excluding the E9-E13 tables. E11 is
  comment-dependent too, but it is its own step.
- CORE and CMT overlap. Together they are 259 distinct columns, placed after `bf` in catalog order (`tbl`, then `name`).
- The E-family columns follow in the order the steps add them.
- Column order does not change the fit beyond rounding.

## 4. Values, missing values and standardisation

- **Precision.** Every value is float32: feature tables store REAL, and `bf` is cast to float32. The arithmetic below
  is done in float64 on those values.
- **E9-E13 NULLs.** Before anything else, each one is replaced by the column's mean over all rows of all three years,
  computed in float32. That mean includes the test year: a small look-ahead kept so the numbers match the report. The
  values used are `null_fill` in `columns.csv`. 99,029 values in 13 columns are filled:
  - the 9 grade, distance and track change columns of E13, 10,889 each: about 1.6% of rows, runners with no earlier
    race;
  - `cc__wt_dev`, `cc__wt_step` and `cc__wt_slope`, 164 each;
  - `cc__wt_sd`, 536.

  E9-E12 have no NULLs in the set.
- **Standardisation.** For each fold and column, take the mean and the population sd (ddof 0) over the **training
  rows**, ignoring NULLs. An sd of 0 becomes 1. Then `z = (x - mean) / sd`.
- **Remaining NULLs** (core and comment columns) are set to 0 *after* standardising, i.e. to the training mean.
- `bf` is standardised like every other column, and its coefficient is fitted. There is no fixed offset and no
  intercept (it would cancel).

## 5. The fit

A conditional logit: P(i wins race r) = exp(z_i · b) / Σ_{j in r} exp(z_j · b). It is fitted on the training rows by
Newton's method:

1. **Drop the columns with no within-race variation.** A column is dropped when
   Σ_rows (z - race mean of z)² ≤ 1e-9 × (number of training rows). Its coefficient is 0.
   - In the published folds this drops `shp__race_crowd` (steps 2-6) and eight E13 race-level columns (step 6):
     `cc__dst_band`, `cc__grd_level`, `cc__grd_level_n`, `cc__track_level`, `cc__type_hp`, `cc__type_hurdle`,
     `cc__type_it` and `cc__type_open`.
   - `folds.parquet` column `kept` records each column's status.
2. **Ridge.** λ = 1e-6 × (number of training races). The objective is LL(b) - ½ λ ‖b‖², where
   LL(b) = Σ_races [z_winner · b - log Σ_j exp(z_j · b)].
3. **Start** with b = 0.
4. **Each iteration** (at most 50):
   - p_j is the within-race softmax, and m_r = Σ_{j in r} p_j z_j;
   - the gradient is g = Σ_races (z_winner - m_r) - λ b;
   - the Hessian is H = -Σ_rows p_j (z_j - m_r)(z_j - m_r)ᵀ - λ I;
   - the step is s = solve(H, g).
5. **Step halving.** With t = 1, try b_new = b - t s. Accept it if objective(b_new) ≥ objective(b) - 1e-9;
   otherwise halve t and try again, at most 30 times. After 30 halvings, take the last b_new.
6. **Stop** when max |t s| < 1e-7. The folds take 5-6 iterations (`folds.parquet` column `iterations`).

## 6. Score

For each test race:

- `ll = log P(winner)` under the fitted b;
- `gain = ll + ln(n_runners)`, the gain over a uniform pick, in nats per race.

**The score** of a year is the mean gain over its test races. The overall score is the **mean over all test races
pooled**, not the mean of the year means.

**Comparing two models** (as in the reports):

- Take d = gain_new - gain_base per race, over all test races pooled.
- The 95% interval is mean(d) ± 1.96 × sd(d, ddof 1) / √n.
- "Better in k of 3 years" counts the years where the new model's year score is higher.

## 7. Folds

| Scheme | Test year | Trained on |
|---|---|---|
| panel | 2017 | 2018-2019 |
| panel | 2018 | 2017, 2019 |
| panel | 2019 | 2017-2018 |
| walkforward | 2018 | 2017 |
| walkforward | 2019 | 2017-2018 |

Walk-forward 2019 is the same fit as the panel's 2019 fold. In every fold the standardisation (section 4) comes from
that fold's training rows only.

## 8. Results and reference files

| Step | Panel 2017 | 2018 | 2019 | **Panel, all** | Walk-forward 2018 | 2019 | **Walk-forward, all** |
|---|---|---|---|---|---|---|---|
| 0 | 0.140355 | 0.144718 | 0.152275 | **0.146459** | 0.144727 | 0.152275 | **0.148527** |
| 2 | 0.150680 | 0.154715 | 0.158644 | **0.155174** | 0.151011 | 0.158644 | **0.154854** |
| 3 | 0.152425 | 0.156879 | 0.159248 | **0.156645** | 0.153092 | 0.159248 | **0.156192** |
| 4 | 0.153931 | 0.158680 | 0.160134 | **0.158027** | 0.154203 | 0.160134 | **0.157189** |
| 5 | 0.156158 | 0.159896 | 0.160970 | **0.159356** | 0.154977 | 0.160970 | **0.157995** |
| 6 | 0.157079 | 0.161263 | 0.161059 | **0.160129** | 0.156400 | 0.161059 | **0.158746** |

**Store 0.8 against store 0.7 (2026-12-25).** The field rule (`docs/STORE.md`, store 0.8): the same 111,656 races and columns; the field-relative columns (shares, ranks, field normalisations and their within-race transforms) change in the races that had a non-runner. Steps 2-6 move by -0.00003 to +0.00003, step 0 not at all (panel step 6 0.160129 against 0.160103, walk-forward 0.158746 against 0.158730). Store-0.7 reference files: `outputs/benchmark_store07/` (0.5's scores: 0.6 and 0.7 added no benchmark column).

**Store 0.5 against store 0.4 (2026-12-24).** The same 111,656 races and columns. Four of the columns are `vsm`
features (ln(p x n) decayed and last, the priced-run count, NFP vs market rank), which store 0.5 measures against a past
race's off price instead of its 60 s price (`docs/VARIABLE_NOTES.md`, price roles); they and their within-race
transforms change, nothing else does. Every step from 2 scores about 0.0001 lower (panel step 6 0.160103 against
0.160207; lower in every year of both schemes). Those columns were chosen on the 60 s definitions, so this is no test
of the off price as such; store 0.5 also publishes the 60 s versions (`vsm_m060`, `vsm_scope_m060`). Store-0.4
reference files: `outputs/benchmark_store04/`.

**Store 0.4 against store 0.3 (2026-12-23).** The data-quality rebuild (`docs/DATA_QUALITY.md`) left 608 races out
of the set: their 60 s market is a crossed book. They are races the market called badly (step-0 gain 0.085 on store
0.3, against 0.146 overall). Every other race is kept with the same winner. On the 111,656 common races the
conditional logit's scores moved by at most 0.00006 a step. The store-0.3 reference files are kept in
`outputs/benchmark_store03/`. Store 0.3's race set is store 0.2's, so its files equal the store-0.2 numbers below.

**Store 0.2 against store 0.1.** Rebuilding the store from DBLab build 45 added 262 races to the set (build 45 has their
prices or results) and kept every one of the 112,002 earlier races, with the same winners. On those common races
the conditional logit's scores moved by at most 0.0001 a step and every step's gain over step 0 by at most 0.0001.
The changed inputs are the hare side (`geo__hare_outside`, the `rnr_hare__*` features and their `trf_*` transforms),
fitted lap lengths (up to 0.02 m, so `lap_speed` / `early_speed`) and a few races' market or result data. The
store-0.1 reference files are kept in `outputs/benchmark_store01/`, the comparison in
`outputs/reports/bench_store02_vs_store01.csv`.

**Reconciliation with the scores the ladder was drawn from** (store 0.1; the store-0.2 run has no saved ladder to
compare with, because its race set differs). The script compares each race with the saved per-race
gains and records the result in `manifest.json` under `reconciliation`.

- **Steps 0, 2, 3, 5, 6 (panel) and step 6 (walk-forward):** identical, with every race within 3e-13.
- **Step 4 (panel):** the year scores agree to 4e-8, and single races differ by up to 1.2e-3. The ladder's step-4
  scores were made with the E10 prototype (`cmp.bayes_refine`, the heavy-tailed early rating before it was published).
  This benchmark uses the published `feat.bayes_early`. The reference is this benchmark.
- **The other walk-forward steps** were never scored before. These are their first numbers.

**Files in `outputs/benchmark/`:**

| File | What |
|---|---|
| `races.parquet` | one row per scheme, step, test year and race: `scheme`, `step`, `test_year`, `race_id`, `n_runners`, `winner_runner_id`, `ll`, `gain` |
| `folds.parquet` | one row per fold and column: `scheme`, `step`, `test_year`, `train_years`, `order`, `column`, `coef` (on the standardised scale), `mean`, `sd` (the standardisation), `kept`, `iterations`, `train_races` |
| `years.csv` | the scores above (`test_year = all` for the pooled score) |
| `columns.csv` | section 3 |
| `manifest.json` | `feat.contract`, row and race counts, the E9-E13 fills, the reconciliation |

Rebuild everything with `python tools/benchmark/benchmark.py` (about 17 minutes); `--columns-only` writes
`columns.csv` alone.

## 9. LightGBM

The same races, rows, target, folds, Betfair column, E9-E13 fills and score as sections 1-7. Only the model differs.

- **Code:** `python tools/benchmark/benchmark.py --model lgbm` (about 35 minutes).
- **Reference files:** `outputs/benchmark/lgbm/`.
- **LightGBM** 4.7.0 (Python package), numpy 2.5.5.

### 9.1 Columns and values

- **The columns per step** are in `lgbm/columns.csv`, in fit order. The order matters here: `feature_fraction`
  samples columns by position.
  - It is the conditional logit's order (section 3), except step 5. There E11's rate columns come first (`ae`, `sd`,
    `p`, `exp` for each event, in E11's event order), then its field `share` / `rank` columns, as the ladder's
    tool had them.
- **The values** are the raw float32 values (section 4), as float64. They are **not** standardised.
- **NULLs** are passed to LightGBM as missing: NaN, with LightGBM's default handling.
  - The exception is E9-E13, which are filled first, exactly as in section 4 (`null_fill`).
- `bf` is the first column, so the trees can split on it. It is also the start (9.2).

### 9.2 The Betfair start

1. Per fold, fit a one-column conditional logit on **raw** `bf` (not standardised). Use **all** training rows, the
   validation races included, and the fit of section 5 (ridge 1e-6 × races, Newton, step halving).
2. Its coefficient is `bf_coef` (1.002 to 1.010) in `lgbm/folds.parquet`.
3. `init_score = bf_coef × bf` for the fitting rows, the validation rows and the test rows. (A NULL `bf` would be -5;
   none occurs in the set.)

### 9.3 Validation races

- Take the fold's training races (`race_id`, sorted ascending) and draw 15% of them, `int(0.15 × n)`, without
  replacement, with `numpy.random.default_rng(0).choice(races, int(0.15 * n), replace=False)`.
- **The drawn ids are published** in `lgbm/validation.parquet` (`scheme`, `step`, `test_year`, `race_id`). Use the
  file rather than redrawing.
- They come from the training years only. They are the same for every step of a fold, because the races are the same.
- **The fitting rows** are the other training rows, in `race_id`, `runner_id` order.

### 9.4 Datasets, objective and parameters

**The datasets:**

- `lgb.Dataset(X_fit, label=won, init_score=init_fit, params={"max_bin": 63, "verbose": -1})`;
- `lgb.Dataset(X_valid, label=won, init_score=init_valid, reference=<the fitting set>)`.

The bins therefore come from the fitting rows.

**The objective** is custom: a softmax within the race. For the current raw scores F (start + trees) of the fitting
rows:

- p = exp(F) / Σ_race exp(F);
- gradient = p - won;
- Hessian = max(p (1 - p), 1e-6). This is the diagonal of the softmax Hessian, floored.

**The parameters** set, as `lgb.train(params, ...)`:

| Parameter | Value |
|---|---|
| `objective` | the function above (LightGBM 4: a callable in `params`) |
| `learning_rate` | 0.05 |
| `num_leaves` | 15 |
| `min_data_in_leaf` | 2000 |
| `bagging_fraction`, `bagging_freq` | 0.8, 1 (every round) |
| `feature_fraction` | 0.5 |
| `lambda_l2` | 10 |
| `max_bin` | 63 |
| `seed` | 0 (LightGBM derives its bagging and feature-fraction seeds from it) |
| `metric` | `"None"` |
| `verbose` | -1 |
| `num_threads` | 4 |
| `num_boost_round` | 4000 at most |

Everything else is LightGBM 4.7.0's default. `deterministic`, `force_row_wise` and `force_col_wise` are not set.

### 9.5 Stopping and prediction

- **The validation metric** is `race_ll`: minus the mean log P(winner) over the validation races, from the start
  plus the trees (lower is better). It is passed as `feval`.
- **Early stopping** happens after 100 rounds without improvement: `lgb.early_stopping(100)`.
- **The model returned** keeps the trees up to the best iteration (`best_iteration`). That is the saved model.
  Training ran 100 rounds past it (`rounds` in `folds.parquet`).
  - Step 0 stops at 1: one column, already the start, leaves the trees nothing to add.
- **There is no refit** on all training races. The test raw score is
  `init_test + booster.predict(X_test, raw_score=True, num_iteration=best_iteration)`.
- **The score** is section 6: `ll` from the softmax within the race, `gain = ll + ln(n_runners)`.

### 9.6 Reproducibility

The run is deterministic. This was tested on the step-6 panel 2017 fold: every race's `ll` was **bit-identical**
across a rerun with 4 threads, with 8 and 16 threads, and with `deterministic` + `force_row_wise`. Each was also
identical to the saved ladder score.

- The trees in the saved models are identical. The files differ only in the `[num_threads: ...]`,
  `[deterministic: ...]` and `[force_row_wise: ...]` parameter lines.
- **The match target** is therefore per race within 1e-6, as for the conditional logit, with LightGBM 4.7.0.
  Another version may change the trees.
- `lgbm/fold_<scheme>_<step>_<year>.txt` is each fold's model (`save_model`), for tracing a mismatch tree by tree.

### 9.7 Results and reference files

| Step | Panel 2017 | 2018 | 2019 | **Panel, all** | Walk-forward 2018 | 2019 | **Walk-forward, all** |
|---|---|---|---|---|---|---|---|
| 0 | 0.140356 | 0.144743 | 0.152281 | **0.146471** | 0.143998 | 0.152281 | **0.148169** |
| 2 | 0.147982 | 0.153583 | 0.157807 | **0.153757** | 0.151131 | 0.157807 | **0.154493** |
| 3 | 0.150665 | 0.155162 | 0.158789 | **0.155390** | 0.153801 | 0.158789 | **0.156312** |
| 4 | 0.153263 | 0.156796 | 0.160061 | **0.157132** | 0.155313 | 0.160061 | **0.157704** |
| 5 | 0.153959 | 0.158213 | 0.160929 | **0.158160** | 0.156043 | 0.160929 | **0.158504** |
| 6 | 0.157054 | 0.160097 | 0.162726 | **0.160317** | 0.158537 | 0.162726 | **0.160646** |

**Store 0.8 against store 0.7:** the same races; panel step 6 0.160317 against 0.160298 (+0.0000), walk-forward 0.160646 against 0.160246 (+0.0004). Files of store 0.7: `outputs/benchmark_store07/lgbm/`.

**Store 0.5 against store 0.4:** the same races; panel step 6 0.160298 against 0.160549 (-0.0003; 2017 and 2018
lower, 2019 higher), walk-forward 0.160246 against 0.160155 (+0.0001, both years higher). Files of store 0.4:
`outputs/benchmark_store04/lgbm/`.

**Store 0.4 against store 0.3:** on the common races LightGBM's scores moved by -0.0007 to +0.0001 a step (the
validation races are drawn from a race list that lost 608 races, so early stopping chose different trees), the same
noise as between 0.1 and 0.2. Files of store 0.3: `outputs/benchmark_store03/lgbm/`.

**Store 0.2 against store 0.1:** on the common races LightGBM's scores moved by -0.0005 to +0.0004 a step; the gains
over step 0 moved by up to +0.0008. The validation races are drawn from the race list (section 9), and that list
changed, so early stopping chose different trees. The match target for ModelLab is unchanged: these files, race by
race, within 1e-6.

**Reconciliation with the ladder's saved LightGBM scores** (store 0.1; `outputs/benchmark_store01/lgbm/manifest.json`):

- **Steps 0, 2, 3, 5, 6 (panel) and step 6 (walk-forward):** identical, every race exactly equal.
- **Step 4 (panel):** 0.157218 against the ladder's 0.1577. The ladder's step 4 used the E10 prototype
  (`cmp.bayes_refine`), and LightGBM's trees amplify the small value differences, which the conditional logit did
  not (section 8). The rebuilt step 4 equals, race by race, the published-E10 cell that the ladder's step 5 was
  measured against.
  - So the ladder's step-4 LightGBM score is 0.0005 too high, and its E10 gain is +0.0015, not +0.0020.
  - The step-5 gain (+0.0008) is unchanged.
- **The other walk-forward steps** are new.
- **Walk-forward 2019** is the panel's 2019 fold (the same training years), identical race by race.

**Files in `outputs/benchmark/lgbm/`:**

| File | What |
|---|---|
| `races.parquet` | as section 8, with `model = 'lgbm'` |
| `folds.parquet` | one row per fold and column: `scheme`, `step`, `test_year`, `train_years`, `order`, `column`, `gain_importance` (at the best iteration), `bf_coef`, `best_iteration`, `rounds` (trained), `train_races`, `fit_races`, `valid_races` |
| `validation.parquet` | the validation race ids per fold (9.3) |
| `fold_<scheme>_<step>_<year>.txt` | each fold's model (`save_model`: the trees to the best iteration) |
| `years.csv`, `columns.csv` | the scores above; LightGBM's column order (9.1) |
| `manifest.json` | as section 8, plus `lightgbm` (version, threads, parameters, stopping) |
