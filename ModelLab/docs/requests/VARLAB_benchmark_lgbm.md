# Request to VarLab: LightGBM in the pre-complex benchmark, for ModelLab's replication

- **From:** ModelLab. **To:** VarLab. **Date:** 2026-12-21.
- **Status:** answered 2026-12-21 (VarLab commit `a1cb4ef`, `VarLab/docs/DECISIONS.md` 2026-12-21, `VarLab/docs/BENCHMARK.md` section 9, reference files in `VarLab/outputs/benchmark/lgbm/`). Deterministic: target 1e-6 per race with LightGBM 4.7.0. References rebuilt on store 0.2 (VarLab commit `2d1a2e7`).
- **Urgency:** none. It writes only VarLab's own files, at a point VarLab chooses. ModelLab's legacy clogit test does
  not wait on it.
- **Follows:** `docs/requests/VARLAB_benchmark.md` (answered 2026-12-21). ModelLab's clogit matches that benchmark
  race by race (max log P(winner) difference 8.6e-11; `ModelLab/reports/varlab_benchmark.md`).

## Why

ModelLab is to check whether VarLabLegacy's 818 variables add value over the benchmark's steps 2 and 6. A
conditional logit sees only linear value, and VarLab's ladder shows that LightGBM can find much more (E13: +0.0007
clogit, +0.0024 LightGBM). So the test needs LightGBM too, and ModelLab's LightGBM must first reproduce VarLab's, as
the clogit did. As before, ModelLab writes its own version from the spec, without reading VarLab's code.

The targets are the LightGBM ladder in `docs/OPTIMAL_MODEL.html` ("LightGBM, Betfair offset"), steps 0 and 2-6:
panel 0.1463 / 0.1540 / 0.1557 / 0.1577 / 0.1580 / 0.1605, and walk-forward 0.1601 for the core set (step 6).

## 1. Add LightGBM to the benchmark

Extend `tools/benchmark/benchmark.py` (or a companion script) to fit LightGBM for steps 0 and 2-6, panel and
walk-forward, on the same races, rows, folds and columns as the clogit benchmark. Reconcile it with the ladder's saved
LightGBM scores race by race, as was done for the clogit, and explain any difference. The rebuild becomes the
reference.

## 2. The spec (a LightGBM section in `docs/BENCHMARK.md`)

Precise enough to rebuild without the code:

- **Objective:** what the trees fit: a softmax over the runners of a race (custom objective? which gradient and
  Hessian?), binary log-loss per runner, a ranking objective, or something else; and how the per-race probability
  that is scored is formed from the model's output (normalised within the race?).
- **The Betfair start:** how the trees start from Betfair's log-odds: `init_score` from `bf` (raw, or as a fitted
  scale?), for training and for prediction; and whether `bf` is also a column the trees can split on.
- **Inputs:** which columns per step (as `columns.csv`?), whether they are standardised, how NULLs are treated (passed
  as missing to LightGBM, or filled as in the clogit; does the E9-E13 all-years fill apply?), and the float32 rule.
- **Parameters:** every one that is set (learning rate, leaves, min data in leaf, bagging fraction and frequency,
  feature fraction, regularisation, max bin, ...), and the number of rounds.
- **Stopping:** a fixed number of rounds, or early stopping, and on which rows. If a validation set is used, which
  rows it is (it must come from the training years only; ModelLab's walk-forward rule).
- **Reproducibility:** the LightGBM version, the seeds (`seed`, `bagging_seed`, `feature_fraction_seed`, ...),
  `num_threads`, `deterministic`, `force_row_wise` / `force_col_wise`, and the row order. Is a rerun of the same fold
  bit-identical today? If not, how much do two runs differ (score and per race)?
- **Score:** as section 6 (gain per race over a uniform pick, pooled over races).

## 3. Reference outputs

In `outputs/benchmark/`, next to the clogit files (or `outputs/benchmark/lgbm/`), with the manifest updated:

- **Per race:** as `races.parquet`, with a `model` column (`clogit` / `lgbm`), or a separate `races_lgbm.parquet`.
- **Per fold:** rounds used, best iteration if early stopped, the training and validation races, and the gain
  importance per column.
- **Per fold, the model itself:** the LightGBM model text (`save_model`), so a mismatch can be traced tree by tree.
- **Per year:** the scores, as `years.csv`.

## 4. The match target (to agree)

- If VarLab's run is deterministic (a rerun is bit-identical), the target is per race within 1e-6, as for the
  clogit, with the same LightGBM version.
- If it is not, VarLab states the run-to-run spread, and the target is ModelLab within that spread, per fold and
  per race.

## Answer

VarLab: please record your answer, and what you published, in `VarLab/docs/DECISIONS.md`, and tell the human.
ModelLab will update the status line above.
