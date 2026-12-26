# ModelLab replication of VarLab's pre-complex benchmark: LightGBM

Made 2026-12-25 22:09 by `modellab bench-varlab lgbm-run|lgbm-compare` (src/modellab/lgbm.py, src/modellab/bench/varlab_lgbm.py), from `VarLab/docs/BENCHMARK.md` section 9 and the published store only. Compared race by race with `VarLab/outputs/benchmark/lgbm/`.

- VarLab store 0.8, built 2026-12-25T19:50:34.588567, DBLab build 53; rows 662,588, races 111,656.
- LightGBM 4.7.0, 32 threads.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,215 | 0.140356 | 0.140356 | +2.8e-17 | 2.7e-15 | 0 |
| panel | 0 | 2018 | 41,428 | 0.144743 | 0.144743 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | 2019 | 42,013 | 0.152281 | 0.152281 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | all | 111,656 | 0.146471 | 0.146471 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 2 | 2017 | 28,215 | 0.147982 | 0.147982 | +0.0e+00 | 3.6e-15 | 0 |
| panel | 2 | 2018 | 41,428 | 0.153583 | 0.153583 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 2 | 2019 | 42,013 | 0.157807 | 0.157807 | -2.2e-16 | 8.3e-12 | 0 |
| panel | 2 | all | 111,656 | 0.153757 | 0.153757 | -1.4e-16 | 8.3e-12 | 0 |
| panel | 3 | 2017 | 28,215 | 0.150665 | 0.150665 | +0.0e+00 | 2.2e-15 | 0 |
| panel | 3 | 2018 | 41,428 | 0.155162 | 0.155162 | -9.7e-16 | 1.8e-12 | 0 |
| panel | 3 | 2019 | 42,013 | 0.158789 | 0.158789 | +3.2e-15 | 1.1e-11 | 0 |
| panel | 3 | all | 111,656 | 0.155390 | 0.155390 | +8.6e-16 | 1.1e-11 | 0 |
| panel | 4 | 2017 | 28,215 | 0.153263 | 0.153263 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 4 | 2018 | 41,428 | 0.156796 | 0.156796 | +2.8e-17 | 1.8e-15 | 0 |
| panel | 4 | 2019 | 42,013 | 0.160061 | 0.160061 | -2.8e-17 | 2.7e-15 | 0 |
| panel | 4 | all | 111,656 | 0.157132 | 0.157132 | +5.6e-17 | 2.7e-15 | 0 |
| panel | 5 | 2017 | 28,215 | 0.153959 | 0.153959 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 5 | 2018 | 41,428 | 0.158213 | 0.158213 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 5 | 2019 | 42,013 | 0.160929 | 0.160929 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 5 | all | 111,656 | 0.158160 | 0.158160 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 6 | 2017 | 28,215 | 0.157054 | 0.157054 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 6 | 2018 | 41,428 | 0.160097 | 0.160097 | -2.8e-17 | 1.8e-15 | 0 |
| panel | 6 | 2019 | 42,013 | 0.162726 | 0.162726 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 6 | all | 111,656 | 0.160317 | 0.160317 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 0 | 2018 | 41,428 | 0.143998 | 0.143998 | +0.0e+00 | 4.4e-16 | 0 |
| walkforward | 0 | 2019 | 42,013 | 0.152281 | 0.152281 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 0 | all | 83,441 | 0.148169 | 0.148169 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | 2018 | 41,428 | 0.151131 | 0.151131 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 2 | 2019 | 42,013 | 0.157807 | 0.157807 | -2.2e-16 | 8.3e-12 | 0 |
| walkforward | 2 | all | 83,441 | 0.154493 | 0.154493 | -1.4e-16 | 8.3e-12 | 0 |
| walkforward | 3 | 2018 | 41,428 | 0.153801 | 0.153801 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 3 | 2019 | 42,013 | 0.158789 | 0.158789 | +3.2e-15 | 1.1e-11 | 0 |
| walkforward | 3 | all | 83,441 | 0.156312 | 0.156312 | +1.6e-15 | 1.1e-11 | 0 |
| walkforward | 4 | 2018 | 41,428 | 0.155313 | 0.155313 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 4 | 2019 | 42,013 | 0.160061 | 0.160061 | -2.8e-17 | 2.7e-15 | 0 |
| walkforward | 4 | all | 83,441 | 0.157704 | 0.157704 | +0.0e+00 | 2.7e-15 | 0 |
| walkforward | 5 | 2018 | 41,428 | 0.156043 | 0.156043 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 5 | 2019 | 42,013 | 0.160929 | 0.160929 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 5 | all | 83,441 | 0.158504 | 0.158504 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 6 | 2018 | 41,428 | 0.158537 | 0.158537 | -2.8e-17 | 8.9e-16 | 0 |
| walkforward | 6 | 2019 | 42,013 | 0.162726 | 0.162726 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 6 | all | 83,441 | 0.160646 | 0.160646 | -2.8e-17 | 1.8e-15 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0.
- Betfair start coefficient, max abs difference: 4.4e-16.
- Fold columns whose best iteration / rounds differ: 0 / 0; fitting or validation race counts differ: 0.
- Gain importance, max relative difference: 0.0e+00.
- Fit times (s): {'panel:0:2017': 5.3, 'panel:0:2018': 4.5, 'panel:0:2019': 4.5, 'walkforward:0:2018': 3.3, 'walkforward:0:2019': 4.5, 'panel:2:2017': 30.4, 'panel:2:2018': 29.0, 'panel:2:2019': 29.6, 'walkforward:2:2018': 10.2, 'walkforward:2:2019': 29.5, 'panel:3:2017': 35.3, 'panel:3:2018': 24.9, 'panel:3:2019': 25.7, 'walkforward:3:2018': 10.6, 'walkforward:3:2019': 25.6, 'panel:4:2017': 49.6, 'panel:4:2018': 26.1, 'panel:4:2019': 47.7, 'walkforward:4:2018': 17.5, 'walkforward:4:2019': 63.9, 'panel:5:2017': 73.5, 'panel:5:2018': 61.6, 'panel:5:2019': 66.5, 'walkforward:5:2018': 22.0, 'walkforward:5:2019': 67.3, 'panel:6:2017': 91.6, 'panel:6:2018': 65.2, 'panel:6:2019': 61.4, 'walkforward:6:2018': 17.2, 'walkforward:6:2019': 46.7}.

## Notes

- The one race over 1e-6 (race 539097, step 5, 2019 fold, shared by panel and walk-forward: 2.2e-3) is explained. The fold's Betfair start coefficient differs from VarLab's by 4.4e-16 (2 units in the last place of the 1-D clogit). That moves the trees' leaf values by about 1e-10 from tree 116 on and flips the default missing-value direction at two nodes (trees 332 and 436, `decision_type` 8 / 10, a tie); race 539097 has a NULL there. Refitting the fold with VarLab's exact coefficient matches every race within 9e-16. Every split, threshold, best iteration and gain importance is otherwise identical.
- ModelLab's fits are bit-identical at 8 and 16 threads and across four equivalent softmax formulations.
