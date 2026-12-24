# ModelLab replication of VarLab's pre-complex benchmark: LightGBM

Made 2026-12-24 17:18 by `modellab bench-varlab lgbm-run|lgbm-compare` (src/modellab/lgbm.py, src/modellab/bench/varlab_lgbm.py), from `VarLab/docs/BENCHMARK.md` section 9 and the published store only. Compared race by race with `VarLab/outputs/benchmark/lgbm/`.

- VarLab store 0.5, built 2026-12-24T16:06:03.702003, DBLab build 52; rows 662,588, races 111,656.
- LightGBM 4.7.0, 32 threads.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,215 | 0.140356 | 0.140356 | +2.8e-17 | 2.7e-15 | 0 |
| panel | 0 | 2018 | 41,428 | 0.144743 | 0.144743 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | 2019 | 42,013 | 0.152281 | 0.152281 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | all | 111,656 | 0.146471 | 0.146471 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 2 | 2017 | 28,215 | 0.148490 | 0.148490 | +7.8e-16 | 1.3e-11 | 0 |
| panel | 2 | 2018 | 41,428 | 0.153453 | 0.153453 | -2.8e-17 | 1.8e-15 | 0 |
| panel | 2 | 2019 | 42,013 | 0.157661 | 0.157661 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 2 | all | 111,656 | 0.153783 | 0.153783 | +2.2e-16 | 1.3e-11 | 0 |
| panel | 3 | 2017 | 28,215 | 0.150067 | 0.150067 | -1.1e-15 | 1.1e-12 | 0 |
| panel | 3 | 2018 | 41,428 | 0.155259 | 0.155259 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 3 | 2019 | 42,013 | 0.158671 | 0.158671 | -2.8e-17 | 7.5e-15 | 0 |
| panel | 3 | all | 111,656 | 0.155231 | 0.155231 | -2.8e-16 | 1.1e-12 | 0 |
| panel | 4 | 2017 | 28,215 | 0.152881 | 0.152881 | -6.1e-16 | 1.5e-12 | 0 |
| panel | 4 | 2018 | 41,428 | 0.156694 | 0.156694 | -2.8e-17 | 1.8e-15 | 0 |
| panel | 4 | 2019 | 42,013 | 0.160029 | 0.160029 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 4 | all | 111,656 | 0.156985 | 0.156985 | -1.1e-16 | 1.5e-12 | 0 |
| panel | 5 | 2017 | 28,215 | 0.154362 | 0.154362 | -2.8e-17 | 1.8e-15 | 0 |
| panel | 5 | 2018 | 41,428 | 0.157758 | 0.157758 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 5 | 2019 | 42,013 | 0.161196 | 0.161196 | -1.7e-16 | 1.4e-13 | 0 |
| panel | 5 | all | 111,656 | 0.158194 | 0.158194 | -5.6e-17 | 1.4e-13 | 0 |
| panel | 6 | 2017 | 28,215 | 0.157497 | 0.157497 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 6 | 2018 | 41,428 | 0.160154 | 0.160154 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 6 | 2019 | 42,013 | 0.162322 | 0.162322 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 6 | all | 111,656 | 0.160298 | 0.160298 | +2.8e-17 | 1.8e-15 | 0 |
| walkforward | 0 | 2018 | 41,428 | 0.143998 | 0.143998 | +0.0e+00 | 4.4e-16 | 0 |
| walkforward | 0 | 2019 | 42,013 | 0.152281 | 0.152281 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 0 | all | 83,441 | 0.148169 | 0.148169 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | 2018 | 41,428 | 0.150892 | 0.150892 | +0.0e+00 | 4.4e-16 | 0 |
| walkforward | 2 | 2019 | 42,013 | 0.157661 | 0.157661 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | all | 83,441 | 0.154300 | 0.154300 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 3 | 2018 | 41,428 | 0.153974 | 0.153974 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 3 | 2019 | 42,013 | 0.158671 | 0.158671 | -2.8e-17 | 7.5e-15 | 0 |
| walkforward | 3 | all | 83,441 | 0.156339 | 0.156339 | +0.0e+00 | 7.5e-15 | 0 |
| walkforward | 4 | 2018 | 41,428 | 0.155710 | 0.155710 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 4 | 2019 | 42,013 | 0.160029 | 0.160029 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 4 | all | 83,441 | 0.157885 | 0.157885 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 5 | 2018 | 41,428 | 0.155256 | 0.155256 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 5 | 2019 | 42,013 | 0.161196 | 0.161196 | -1.7e-16 | 1.4e-13 | 0 |
| walkforward | 5 | all | 83,441 | 0.158247 | 0.158247 | -8.3e-17 | 1.4e-13 | 0 |
| walkforward | 6 | 2018 | 41,428 | 0.158140 | 0.158140 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 6 | 2019 | 42,013 | 0.162322 | 0.162322 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 6 | all | 83,441 | 0.160246 | 0.160246 | +0.0e+00 | 1.8e-15 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0.
- Betfair start coefficient, max abs difference: 4.4e-16.
- Fold columns whose best iteration / rounds differ: 0 / 0; fitting or validation race counts differ: 0.
- Gain importance, max relative difference: 0.0e+00.
- Fit times (s): {'panel:0:2017': 13.2, 'panel:0:2018': 13.1, 'panel:0:2019': 13.0, 'walkforward:0:2018': 11.8, 'walkforward:0:2019': 13.1, 'panel:2:2017': 60.7, 'panel:2:2018': 55.8, 'panel:2:2019': 68.9, 'walkforward:2:2018': 21.5, 'walkforward:2:2019': 65.3, 'panel:3:2017': 60.0, 'panel:3:2018': 41.5, 'panel:3:2019': 55.6, 'walkforward:3:2018': 20.4, 'walkforward:3:2019': 55.4, 'panel:4:2017': 49.5, 'panel:4:2018': 37.4, 'panel:4:2019': 40.1, 'walkforward:4:2018': 13.0, 'walkforward:4:2019': 38.0, 'panel:5:2017': 62.6, 'panel:5:2018': 45.4, 'panel:5:2019': 39.3, 'walkforward:5:2018': 12.3, 'walkforward:5:2019': 38.5, 'panel:6:2017': 91.3, 'panel:6:2018': 43.8, 'panel:6:2019': 60.6, 'walkforward:6:2018': 16.2, 'walkforward:6:2019': 60.8}.

## Notes

- The one race over 1e-6 (race 539097, step 5, 2019 fold, shared by panel and walk-forward: 2.2e-3) is explained. The fold's Betfair start coefficient differs from VarLab's by 4.4e-16 (2 units in the last place of the 1-D clogit). That moves the trees' leaf values by about 1e-10 from tree 116 on and flips the default missing-value direction at two nodes (trees 332 and 436, `decision_type` 8 / 10, a tie); race 539097 has a NULL there. Refitting the fold with VarLab's exact coefficient matches every race within 9e-16. Every split, threshold, best iteration and gain importance is otherwise identical.
- ModelLab's fits are bit-identical at 8 and 16 threads and across four equivalent softmax formulations.
