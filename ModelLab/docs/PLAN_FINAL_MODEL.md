# Plan: P2, the final model

Written 2026-12-28 for the request `docs/requests/MODELLAB_final_model.md` (repo root). Approved and revised the same
day (the human). Section 10 records the human's decisions.

## 1. What is built

The win model: one probability per runner that took part, summing to 1 per race, at the 60 s decision point, for
races with a live price. It is a frozen specification (inputs, fit windows, refit schedule, parameters, seeds), and
it is the model the human's simulations of 2025 and 2026 will bet with.

## 2. The protected years: 2025 and 2026

The human will simulate calendar 2025, and later 2026. A simulated day sees:
- every result up to the day before;
- the day's line-up;
- each race's live (60 s) price.

Nothing ModelLab does in P2 may invalidate that. The rules:

1. **Never scored.** No log-likelihood, calibration, comparison with the market or look of any kind at a 2025 or
   2026 probability against its outcome, including for the Betfair start alone. Scoring them is the simulation's
   job.
2. **Never used to choose.** Nothing about the specification is decided on 2025-26 outcomes, at any stage, before or
   after the freeze. That covers the columns, settings, refit schedule, calibration, seeds and network folds. Every
   choice rests on 2024 and earlier.
3. **Used as training data, as a live system would.** A model used on day D may be fitted on results before D,
   including earlier 2025-26 days. The 2026 model is the frozen specification refitted, never reselected.
4. **Freeze first.** The specification is frozen and hashed (`spec.json`) before any 2025 probability is written.
   Each protected year's probabilities are written once, under that hash. A later change of specification needs
   evidence from 2024 or earlier, gets a new hash, and is reported as such.
5. **A guard in code.** The scoring and selection functions refuse rows dated 2025 or later, with a test. The
   protected years' outputs carry no outcome columns.

The as-at rule already matches the simulation:
- **Features:** every feature, complex input and network history uses earlier days only, so a dog's 1 May 2025
  form includes its run of 30 April.
- **Today's race:** of the race itself, only its exchange market at or before 60 s is used.

VarLab's store is built by fixed rules or settings fitted on 2015-2016. Its assessments used 2017-2019, so nothing
upstream was tuned on 2025-26.

**One small mismatch.** The field is the runners that took part, which is known after the race. At 60 s, a
simulation sees the line-up then. The two differ only when a dog is withdrawn after 60 s. P2 counts how often: dogs
with a 60 s price that did not take part.

## 3. Starting point (step 0)

Phase C's final model is LightGBM over:
- every store 0.9 catalog feature;
- PLW, SEG and REC;
- the network's 20 heads;
- the Betfair start (`bf_coef × bf`, `canon.market_m060`).

It scored 0.1713 panel / 0.1715 walk-forward on one seed. It gets three changes, so that it is a model we could run:

1. **No all-years fill.** The benchmark fills E9-E13 NULLs with the mean over all three years, test year included
   (a look-ahead kept in `bench/varlab.py` only to match VarLab). The final model leaves them as NaN. The cost is
   reported on 2018-2019 against phase C.
2. **ModelLab's own rows and validation draw.** Races are selected from `canon.event` by the benchmark's rule
   (BENCHMARK.md section 1) for every year from 2017. The validation races are 15% of each fit's training races
   (`default_rng(0)`). On 2017-2019 this must give the benchmark's 111,656 races; it is checked.
3. **Three LightGBM seeds** (0, 1, 2), with each race's log-likelihood averaged over the seeds. The validation draw
   is fixed.

## 4. Selection: walk-forward over 2018-2024

- **Test years 2018 to 2024.** Each is fitted on 2017 to the year before. That is seven years and about 300,000
  races, against two years and 83,000 in the first plan. The panel is reported for step 0 only, for continuity with
  phase C.
- **Scores:** gains are per race, paired by race, pooled over the seven years, with 95% intervals and the number of
  years better.
- **Adding something** (a column set, a setting, a step) is adopted when its interval is above zero.
- **Removing something** (pruning, a simpler form) is adopted when it costs nothing: point estimate at least
  -0.0001, and the interval contains zero or lies above it. A simpler model wins a tie.
- **Order:** candidates are tested one at a time, each over the best model so far. Every one is reported, adopted or
  not. The list in section 5 is fixed in advance. Anything thought of later is noted for after P2.
- **Cost:** 7 folds × 3 seeds a candidate, with training growing to 7 years, is roughly 1-2 hours a candidate at 32
  threads. It is measured on step 0, and the C3 pruning is expected to cut it.

## 5. Candidates, in order

| # | Candidate | What is compared | Rule |
|---|---|---|---|
| C1 | official grades out | drop the 21 official-grade columns (VarLab finding 1) | removal |
| C2 | past-price set | 60 s set only / off set only / both (as now), like any other columns | removal |
| C3 | catalog pruning | drop columns with zero split gain in every fold and seed, then the lowest-gain tail in two steps (half, then a quarter of what is left) | removal |
| C4 | complex variables' form | (a) all 27 as now; (b) the network's win head + PLW + SEG + REC; (c) no SEG / REC | removal |
| C5 | learner settings | a fixed grid: learning rate 0.05 / 0.02; leaves 15 / 31; min_data_in_leaf 2000 / 500; feature_fraction 0.5 / 0.3 (one factor at a time, then the best two combined) | addition |
| C6 | seed ensemble | the final probabilities as the average of the 3 seeds' models (log space, renormalised per race), against one seed; and whether 5 seeds are worth it | addition |
| C7 | refit schedule | the LightGBM model refitted yearly (as above), quarterly or monthly, each on every race from 2017 to the day before its block; scored over 2020-2024 in monthly blocks | addition (more frequent must gain) |
| C8 | calibration | one temperature on the race softmax, fitted on each fit's validation races; reliability by price band and by field size | addition |

**The network's seeds.** Phase C averaged 2 seeds. Over 2017-2024, the plan measures:
- seed 0 alone, seed 1 alone, and the two averaged;
- in the network's direct score, and in the model at step 0.

A third seed is trained only if 1 seed to 2 gains more than 0.0005.

**The network's refit.** The network stays yearly: a fold takes 10-13 hours. Its inputs still update daily. If C7
shows that refitting often matters a lot, a twice-yearly network refit is tested on 2020-2024 after P2.

**Not tried in P2:**
- new features;
- the bespoke grade (VarLab finding 3, panel-only);
- refitting PLW, SEG or REC on later years;
- other learners.

## 6. The complex variables for 2020-2026

The rules are phase C's, unchanged:

- **PLW, SEG, REC, place2:** the 2015-2016 fits, frozen, applied to every later race entry. PLW exists for every
  year; SEG, REC and place2 need REC's lags and the inputs for 2020 on (`build prepare` extended).
- **The network:** one fold a year, each trained on 2015 to the year before, with validation from 1 October of the
  last training year. Two seeds.
  - The data: `nn/data_all`, 2015-2026, 3,656,995 rows, built 2026-12-28. Its 2015-2019 rows equal `nn/data`,
    except 4 rows where a dog ran twice on one earlier day (the known ASOF order quirk).
  - Folds 2020-2024 (for the selection) started on 2026-12-28 (STATUS).
  - Folds 2025 and 2026 (simulation inputs only) follow. They score nothing; their validation is from training
    years.
- **As-at:** `complex/asat.py` is extended to 8 random races a year from 2020 to 2026. It rebuilds the inputs from
  earlier days with the card blanked, and repeats the fold's prediction. It compares inputs, not outcomes.
- **Direct checks** (PLW, SEG and the network against the market) run on 2017-2024 only.

## 7. Probabilities and the simulation hand-off

- **2018-2024:** walk-forward, out of sample, from the frozen specification refitted by its schedule.
- **2017:** there is no earlier year with a 60 s market to train on. These would come from a model trained on later
  years, so they are flagged `oos = false`, never for backtests.
- **2025, then 2026:** after the freeze, each block's model is fitted on everything before the block's first day.
  The probabilities for every race with a 60 s price are written once, with the spec hash and no outcomes, for the
  human's simulation. The fitted models are kept, so a simulation can be rerun from them.

## 8. Store versions

- The plan pins VarLab store 0.9 (`feat.contract` checked first), with ModelLab's `complex.duckdb` built on it.
- If VarLab publishes a new store during P2:
  - **before the freeze:** no rebase, unless the new store fixes a data error that touches the model's inputs, or
    the human decides to rebase. A rebase means rebuilding every complex variable, retraining the network (2-3
    days) and repeating the selection.
  - **after the freeze:** no rebase in P2.
- New features in a later store are a candidate for the round after P2, measured over the frozen model.

## 9. Outputs

- `outputs/final_model/`:
  - `spec.json`, the frozen specification: columns, settings, refit schedule, seeds, fit windows, store and code
    versions, hash;
  - `probs.parquet` (race_id, runner_id, year, p, oos), 2017-2024;
  - `sim_2025/` (then `sim_2026/`): probabilities, models and the spec hash, no outcomes;
  - the candidate runs.
- `outputs/complex.duckdb`, extended to 2026.
- `reports/final_model.md`: step 0, every candidate (adopted or not), the frozen specification. Nothing about 2025-26
  beyond counts of races and runners.
- Code: `src/modellab/final/` (rows, fit, candidates, spec, sim); tests with dummy stores, including the
  protected-year guard.

## 10. Decisions (the human, 2026-12-28)

1. **No model without a market:** probabilities only for races with a live price (section 2).
2. **No rebase during P2**, except for a data error or the human's decision.
3. **The past-price set** is decided by the removal rule, like any other columns.
4. **P2 started** on the human's word, after VarLab's shrinkage and half-life test was done (no store change). The
   network's 2020-2024 folds were started at once.
5. **2025 and 2026 are protected** for the human's simulations (section 2). Every calculation is allowed that does
   not invalidate them, so 2020-2024 is used for selection.
6. **The simulation sees** results up to the day before, the line-up, and the race's live (60 s) price. Models may
   be refitted on results before the day, so the refit schedule is a candidate (C7).
