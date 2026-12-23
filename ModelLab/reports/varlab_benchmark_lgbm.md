# ModelLab replication of VarLab's pre-complex benchmark: LightGBM

Made 2026-12-23 16:29 by `modellab bench-varlab lgbm-run|lgbm-compare` (src/modellab/lgbm.py, src/modellab/bench/varlab_lgbm.py), from `VarLab/docs/BENCHMARK.md` section 9 and the published store only. Compared race by race with `VarLab/outputs/benchmark/lgbm/`.

- VarLab store 0.4, built 2026-12-23T12:21:37.348740, DBLab build 48; rows 662,588, races 111,656.
- LightGBM 4.7.0, 16 threads.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,215 | 0.140356 | 0.140356 | +2.8e-17 | 2.7e-15 | 0 |
| panel | 0 | 2018 | 41,428 | 0.144743 | 0.144743 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | 2019 | 42,013 | 0.152281 | 0.152281 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | all | 111,656 | 0.146471 | 0.146471 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 2 | 2017 | 28,215 | 0.148586 | 0.148586 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 2 | 2018 | 41,428 | 0.153786 | 0.153786 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 2 | 2019 | 42,013 | 0.157741 | 0.157741 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 2 | all | 111,656 | 0.153960 | 0.153960 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 3 | 2017 | 28,215 | 0.150358 | 0.150358 | +0.0e+00 | 3.2e-13 | 0 |
| panel | 3 | 2018 | 41,428 | 0.155411 | 0.155411 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 3 | 2019 | 42,013 | 0.159401 | 0.159401 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 3 | all | 111,656 | 0.155636 | 0.155636 | +0.0e+00 | 3.2e-13 | 0 |
| panel | 4 | 2017 | 28,215 | 0.152823 | 0.152823 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 4 | 2018 | 41,428 | 0.156729 | 0.156729 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 4 | 2019 | 42,013 | 0.160535 | 0.160535 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 4 | all | 111,656 | 0.157174 | 0.157174 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 5 | 2017 | 28,215 | 0.154356 | 0.154356 | -1.1e-16 | 7.0e-14 | 0 |
| panel | 5 | 2018 | 41,428 | 0.158000 | 0.158000 | -1.7e-16 | 3.2e-13 | 0 |
| panel | 5 | 2019 | 42,013 | 0.160413 | 0.160413 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 5 | all | 111,656 | 0.157987 | 0.157987 | -8.3e-17 | 3.2e-13 | 0 |
| panel | 6 | 2017 | 28,215 | 0.157778 | 0.157778 | -5.3e-14 | 2.2e-11 | 0 |
| panel | 6 | 2018 | 41,428 | 0.160743 | 0.160743 | +1.1e-14 | 1.4e-11 | 0 |
| panel | 6 | 2019 | 42,013 | 0.162219 | 0.162219 | +1.7e-15 | 1.5e-12 | 0 |
| panel | 6 | all | 111,656 | 0.160549 | 0.160549 | -8.5e-15 | 2.2e-11 | 0 |
| walkforward | 0 | 2018 | 41,428 | 0.143998 | 0.143998 | +0.0e+00 | 4.4e-16 | 0 |
| walkforward | 0 | 2019 | 42,013 | 0.152281 | 0.152281 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 0 | all | 83,441 | 0.148169 | 0.148169 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | 2018 | 41,428 | 0.150861 | 0.150861 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 2 | 2019 | 42,013 | 0.157741 | 0.157741 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | all | 83,441 | 0.154326 | 0.154326 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 3 | 2018 | 41,428 | 0.153660 | 0.153660 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 3 | 2019 | 42,013 | 0.159401 | 0.159401 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 3 | all | 83,441 | 0.156551 | 0.156551 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 4 | 2018 | 41,428 | 0.154999 | 0.154999 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 4 | 2019 | 42,013 | 0.160535 | 0.160535 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 4 | all | 83,441 | 0.157786 | 0.157786 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 5 | 2018 | 41,428 | 0.155842 | 0.155842 | +2.8e-17 | 8.9e-16 | 0 |
| walkforward | 5 | 2019 | 42,013 | 0.160413 | 0.160413 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 5 | all | 83,441 | 0.158143 | 0.158143 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 6 | 2018 | 41,428 | 0.158062 | 0.158062 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 6 | 2019 | 42,013 | 0.162219 | 0.162219 | +1.7e-15 | 1.5e-12 | 0 |
| walkforward | 6 | all | 83,441 | 0.160155 | 0.160155 | +8.6e-16 | 1.5e-12 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0.
- Betfair start coefficient, max abs difference: 4.4e-16.
- Fold columns whose best iteration / rounds differ: 0 / 0; fitting or validation race counts differ: 0.
- Gain importance, max relative difference: 2.3e-08.
- Fit times (s): {'panel:0:2017': 8.3, 'panel:0:2018': 6.9, 'panel:0:2019': 6.6, 'walkforward:0:2018': 4.8, 'walkforward:0:2019': 5.8, 'panel:2:2017': 33.1, 'panel:2:2018': 42.4, 'panel:2:2019': 59.8, 'walkforward:2:2018': 17.1, 'walkforward:2:2019': 59.1, 'panel:3:2017': 40.8, 'panel:3:2018': 33.1, 'panel:3:2019': 35.3, 'walkforward:3:2018': 12.7, 'walkforward:3:2019': 34.8, 'panel:4:2017': 47.1, 'panel:4:2018': 32.6, 'panel:4:2019': 34.1, 'walkforward:4:2018': 13.3, 'walkforward:4:2019': 32.9, 'panel:5:2017': 74.4, 'panel:5:2018': 48.7, 'panel:5:2019': 71.4, 'walkforward:5:2018': 15.0, 'walkforward:5:2019': 67.7, 'panel:6:2017': 74.7, 'panel:6:2018': 67.9, 'panel:6:2019': 50.2, 'walkforward:6:2018': 16.4, 'walkforward:6:2019': 73.6}.

## Notes

- The one race over 1e-6 (race 539097, step 5, 2019 fold, shared by panel and walk-forward: 2.2e-3) is explained. The fold's Betfair start coefficient differs from VarLab's by 4.4e-16 (2 units in the last place of the 1-D clogit). That moves the trees' leaf values by about 1e-10 from tree 116 on and flips the default missing-value direction at two nodes (trees 332 and 436, `decision_type` 8 / 10, a tie); race 539097 has a NULL there. Refitting the fold with VarLab's exact coefficient matches every race within 9e-16. Every split, threshold, best iteration and gain importance is otherwise identical.
- ModelLab's fits are bit-identical at 8 and 16 threads and across four equivalent softmax formulations.
