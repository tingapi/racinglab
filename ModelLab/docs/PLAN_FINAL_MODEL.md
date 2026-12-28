# Plan: P2, the final model (for the human to approve)

Written 2026-12-28 for the request `docs/requests/MODELLAB_final_model.md` (repo root). Nothing is built before the
human approves this plan. Section 9 records the human's answers.

## 1. What is built

The win model: one probability per runner that took part, summing to 1 per race, built at the 60 s decision point.
It is a frozen specification (inputs, fit windows, parameters, seeds), with its probabilities from 2018 to the latest
data and the report `reports/final_model.md`.

**Starting point (step 0):** phase C's final model, LightGBM over:
- every store 0.9 catalog feature;
- PLW, SEG and REC;
- the network's 20 heads;
- the Betfair start (`bf_coef × bf`, `canon.market_m060`).

It scored 0.1713 panel / 0.1715 walk-forward on one seed. Before any candidate it gets three changes, so that the
starting point is a model we could actually run:

1. **No all-years fill.** The benchmark fills E9-E13 NULLs with the mean over all three years, test year included
   (`bench/varlab.py`, kept there only to match VarLab). This is a look-ahead. The final model leaves NULLs as NaN
   (LightGBM's own missing-value handling); the plan reports what the change costs.
2. **ModelLab's own rows and validation draw.** The benchmark races are reselected by ModelLab from `canon.event`
   with the benchmark's rule (BENCHMARK.md section 1), not read from VarLab's reference files. The same goes for the
   validation races (15% of the training races, `default_rng(0)`). For 2017-2019 this must give the same 111,656
   races as before; it is checked.
3. **Three LightGBM seeds** (0, 1, 2), with each race's log-likelihood averaged over the seeds. The validation draw
   stays fixed, so seeds change only bagging and column sampling.

## 2. Selection: 2017-2019, walk-forward decides

- **Walk-forward decides:** 2018 trained on 2017, and 2019 trained on 2017-2018. The panel (leave-one-year-out) is
  reported beside it but does not decide.
- **Scores:** gains are per race, paired by race, with 95% intervals and the number of years better.
- **Adding something** (a column set, a setting, a step) is adopted when its walk-forward interval is above zero.
- **Removing something** (pruning, a simpler form) is adopted when it costs nothing walk-forward: point estimate at
  least -0.0001, and the interval contains zero or lies above it. A simpler model wins a tie.
- **Order:** candidates are tested one at a time, each over the best model so far. Every one is reported, adopted or
  not.
- **A warning:** walk-forward has only two test years, and 2018 trains on 2017's 28,215 races alone. With many
  candidates, one will pass by chance, so the list in section 3 is kept short and fixed in advance. Nothing is added
  to it after seeing results, except as a note for after P2.
- **Cost:** one LightGBM fit on the whole catalog takes about 70 s walk-forward and 165 s panel at 32 threads, so a
  candidate on 3 seeds and both schemes takes about 25 minutes.

## 3. Candidates, in order

| # | Candidate | What is compared | Note |
|---|---|---|---|
| C1 | official grades out | drop the 21 official-grade columns | VarLab finding 1: nothing walk-forward |
| C2 | past-price set | 60 s set only / off set only / both (as now) | removal rule, like any other columns (the human, 2026-12-28); on store 0.8 none differed |
| C3 | catalog pruning | drop columns with zero split gain in every fold and seed, then the lowest-gain tail in two steps (half, then a quarter of what is left) | removal rule; mainly for speed and robustness |
| C4 | complex variables' form | (a) all 27 as now; (b) the network's win head only + PLW + SEG + REC; (c) no SEG / REC (they added +0.0003 in LightGBM) | removal rule |
| C5 | learner settings | a fixed grid of 8: learning rate 0.05 / 0.02; leaves 15 / 31; min_data_in_leaf 2000 / 500; feature_fraction 0.5 / 0.3 (one factor at a time from the current settings, plus the best two combined) | addition rule |
| C6 | seed ensemble | the final probabilities as the average of the 3 seeds' models (in log space, renormalised per race), against one seed | addition rule; also says if 5 seeds are worth it |
| C7 | calibration | one temperature on the race softmax, fitted on the fold's validation races; reliability by price band and by field size | addition rule; the sum-to-1 property kept |

**The network's seeds.** Phase C averaged 2 seeds. From the files already made, the plan measures:
- seed 0 alone, seed 1 alone, and the two averaged;
- in the network's direct score, and in the final model at step 0.

A third seed is trained only if 1 seed to 2 gains more than 0.0005 walk-forward. Below that, a third seed is likely
to add under half as much. The cost is about 7 h for 2017-2019, and about 2 days once 2020 onward is included.

**Not tried in P2:** new features of any kind; the bespoke grade (VarLab finding 3, panel-only); refitting PLW, SEG,
REC on later years (section 4); other learners.

## 4. 2020 onward: building the inputs without looking

The complex variables are produced for 2020 to the latest data (2026-12-24) under phase C's rules unchanged:

- **PLW, SEG, REC, place2:** the 2015-2016 fits, as frozen, applied to every later race entry. PLW already exists for
  every year; SEG, REC and place2 need REC's lags and the inputs for 2020 onward (`build prepare` extended).
- **The network:** one fold per year, 2020 to 2026, each trained on 2015 to the year before, with validation from
  1 October of the last training year. These are VarLab's folds continued. Two seeds (or three, by section 3).
  - Cost is the main item: about 3,000 s per training year per seed, so roughly 47 h per seed for the seven folds.
    The two seeds run in parallel at 17 threads, about 2 days.
  - It is recorded in STATUS as a long job.
  - It starts only when the human says so, once they are satisfied that the feature rebuilds and recalibrations
    are complete (the human, 2026-12-28). VarLab's shrinkage and half-life test is still running.
- **The final model's rows:** the benchmark's race rule over every year, with the full catalog and the complex
  variables from the store (step 0's three changes apply).
- **As-at:** `complex/asat.py` is extended to 8 random races a year from 2020 to 2026. It rebuilds REC lags and the
  network's arrays from earlier days with the card blanked, and repeats the fold's prediction. This is a check of
  the inputs, not a score.
- **Nothing from 2020 on is scored.** The builders' direct checks (PLW, SEG and the network against the market) are
  limited to 2019 and earlier, and the training logs show only validation losses from training years.

**The single run (after the human approves the frozen specification):**
- For each test year Y from 2020 to 2026, the frozen model is fitted on 2017 to Y-1, with the same rules and seeds.
- Its probabilities for Y are scored against:
  - the Betfair 60 s market alone (the 1-D start);
  - phase C's final model refitted the same way (one seed, as phase C).
- Gains are per race, paired, with intervals, by year.
- Nothing is tuned afterwards; whatever it shows is reported as it is.

## 5. Races without a 60 s market

The benchmark rule keeps only races where every runner has an SP and a valid Betfair 60 s price. That is about half
of 2017's resulted races and 70% of 2018-2019's.

- **The filter only chooses rows, never history.** Every race a dog took part in feeds its features in every later
  race, whether either race had a market. This covers:
  - form, times, comments and ratings (VarLab's features exist for every race entry, 3,983,920 since 2014);
  - PLW (fitted on 2015-2016, when no race has a 60 s price);
  - the network (trained on every resulted race, its history built from every earlier run).

  Only the past-price features are blank for a run that had no price.
- **The final model gives probabilities only for races with a live price** (the human, 2026-12-28). There is
  no use for a probability where there is no Betfair line to trade, so no model without a market start is built.
  The 60 s price stands in for the live price we would trade at. How the edge depends on when the price is taken
  is P4's question.

## 6. Probabilities from 2017 to the latest data

- 2018 onward: walk-forward, out of sample. 2018-2019 come from the selection folds; 2020-2026 from the single run.
- 2017: there is no earlier year with a 60 s market to train on. 2017 probabilities would come from a model trained
  on 2018-2019, a look-ahead. They are written but flagged `oos = false`, never for backtests.

## 7. Store versions

- The plan pins VarLab store 0.9 (`feat.contract` checked first), with ModelLab's `complex.duckdb` built on it.
- If VarLab publishes a new store during P2:
  - **before the freeze:** ModelLab does not rebase, unless the new store fixes a data error that touches the model's
    inputs, or the human decides to rebase (agreed 2026-12-28). A rebase means rebuilding every complex variable and retraining the network (2-3 days), and repeating the
    selection.
  - **after the freeze:** no rebase in P2.
- New features in a later store are a candidate for the round after P2, measured over the frozen model.

## 8. Outputs

- `outputs/final_model/`:
  - `spec.json`, the frozen specification: columns, settings, seeds, fit windows, store and code versions;
  - the probabilities as `probs.parquet` (race_id, runner_id, year, p, oos), 2017 to the latest data;
  - the candidate runs.
- `outputs/complex.duckdb`, extended to 2026 (the network's folds 2020-2026).
- `reports/final_model.md`: step 0, each candidate (adopted or not), the frozen specification; later, the single run
  on 2020 onward.
- Code: `src/modellab/final/` (rows, fit, candidates, spec, run); tests with dummy stores.

## 9. Decisions (the human, 2026-12-28)

1. **The network for 2020-2026** starts when the human says so, after the feature rebuilds and recalibrations
   (VarLab's shrinkage and half-life test) are complete.
2. **No rebase during P2**, except for a data error or the human's decision.
3. **The past-price set** is decided by the removal rule, like any other columns, with no separate decision by the
   human.
4. **No model without a market** (section 5).
5. **P2 waits:** no selection on store 0.9 now. Nothing is built or run until the human starts P2.
