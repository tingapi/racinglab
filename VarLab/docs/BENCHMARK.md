# The pre-complex benchmark (conditional logit and LightGBM, steps 0 and 2-6)

The spec of the scores VarLab used for its feature decisions: steps 0 and 2-6 of the ladder in
`docs/OPTIMAL_MODEL.html`, conditional logit (sections 1-8) and LightGBM from Betfair's log-odds (section 9). It is
written for ModelLab's replication (requests `ModelLab/docs/requests/VARLAB_benchmark.md` and
`VARLAB_benchmark_lgbm.md`), and is meant to be complete without VarLab's code.

- **Code:** `tools/benchmark/benchmark.py`. It reads the published store only (`feat.*`, `canon.*`: `docs/STORE.md`).
- **Reference files:** `outputs/benchmark/` (section 8).
- **Built from:** store 0.1 (`feat.contract`), DBLab contract 2.1, build 33, on 2026-12-21.

## 1. Races and rows

**A race is in the set** when all of these hold in `canon.event`:

- `race_date` is from 2017-01-01 to 2019-12-31;
- `race_kind = 'race'` (no trials) and `race_status = 'resulted'`;
- exactly one entry has `entry_status = 'ran'` and `finish_pos = 1`. So dead-heat races are excluded, and none are
  left;
- at least 2 entries have `entry_status` in (`ran`, `dnf`, `disqualified`);
- every such entry has an `sp_decimal`, and a `canon.market_m060` row with both `bf_win_back0` and `bf_win_lay0`
  not NULL.

That gives **112,002 races**: 28,320 in 2017, 41,587 in 2018 and 42,095 in 2019.

**The rows** are the race's entries with `entry_status` in (`ran`, `dnf`, `disqualified`): 664,363 in all,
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
  values used are `null_fill` in `columns.csv`. 99,171 values in 13 columns are filled:
  - the 9 grade, distance and track change columns of E13, 10,906 each: about 1.6% of rows, runners with no earlier
    race;
  - `cc__wt_dev`, `cc__wt_step` and `cc__wt_slope`, 163 each;
  - `cc__wt_sd`, 528.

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
| 0 | 0.140304 | 0.144324 | 0.152133 | **0.146242** | 0.144333 | 0.152133 | **0.148257** |
| 2 | 0.150850 | 0.154371 | 0.158684 | **0.155102** | 0.150614 | 0.158684 | **0.154673** |
| 3 | 0.152625 | 0.156528 | 0.159308 | **0.156586** | 0.152715 | 0.159308 | **0.156032** |
| 4 | 0.154186 | 0.158377 | 0.160200 | **0.158003** | 0.153925 | 0.160200 | **0.157082** |
| 5 | 0.156362 | 0.159591 | 0.161023 | **0.159313** | 0.154545 | 0.161023 | **0.157804** |
| 6 | 0.157204 | 0.160887 | 0.161168 | **0.160061** | 0.155846 | 0.161168 | **0.158523** |

**Reconciliation with the scores the ladder was drawn from.** The script compares each race with the saved per-race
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
| 0 | 0.140305 | 0.144332 | 0.152150 | **0.146252** | 0.144316 | 0.152150 | **0.148257** |
| 2 | 0.149685 | 0.153394 | 0.157431 | **0.153974** | 0.150584 | 0.157431 | **0.154029** |
| 3 | 0.151092 | 0.155772 | 0.158824 | **0.155736** | 0.153838 | 0.158824 | **0.156346** |
| 4 | 0.153369 | 0.157520 | 0.159508 | **0.157218** | 0.154486 | 0.159508 | **0.157012** |
| 5 | 0.154330 | 0.157532 | 0.160956 | **0.158009** | 0.155031 | 0.160956 | **0.158011** |
| 6 | 0.157766 | 0.160082 | 0.162784 | **0.160512** | 0.157403 | 0.162784 | **0.160110** |

**Reconciliation with the ladder's saved LightGBM scores** (`lgbm/manifest.json`, `reconciliation`):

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
