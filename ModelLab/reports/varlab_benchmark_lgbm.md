# ModelLab replication of VarLab's pre-complex benchmark: LightGBM

Made 2026-12-21 23:08 by `modellab bench-varlab lgbm-run|lgbm-compare` (src/modellab/lgbm.py, src/modellab/bench/varlab_lgbm.py), from `VarLab/docs/BENCHMARK.md` section 9 and the published store only. Compared race by race with `VarLab/outputs/benchmark/lgbm/`.

- VarLab store 0.2, built 2026-12-21T21:03:29.545127, DBLab build 45; rows 665,926, races 112,264.
- LightGBM 4.7.0, 8 threads.

**Verdict: DIFFERENCES** (target: every race's log P(winner) within 1e-06).

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,342 | 0.140043 | 0.140043 | +2.8e-17 | 2.7e-15 | 0 |
| panel | 0 | 2018 | 41,694 | 0.144118 | 0.144118 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2019 | 42,228 | 0.151976 | 0.151976 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 0 | all | 112,264 | 0.146045 | 0.146045 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 2 | 2017 | 28,342 | 0.149077 | 0.149077 | +5.6e-17 | 8.0e-15 | 0 |
| panel | 2 | 2018 | 41,694 | 0.152696 | 0.152696 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 2 | 2019 | 42,228 | 0.158145 | 0.158145 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 2 | all | 112,264 | 0.153832 | 0.153832 | +0.0e+00 | 8.0e-15 | 0 |
| panel | 3 | 2017 | 28,342 | 0.151925 | 0.151925 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 3 | 2018 | 41,694 | 0.155644 | 0.155644 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 3 | 2019 | 42,228 | 0.159123 | 0.159123 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 3 | all | 112,264 | 0.156014 | 0.156014 | +0.0e+00 | 2.7e-15 | 0 |
| panel | 4 | 2017 | 28,342 | 0.153213 | 0.153213 | +0.0e+00 | 3.6e-15 | 0 |
| panel | 4 | 2018 | 41,694 | 0.157511 | 0.157511 | -2.8e-17 | 8.9e-16 | 0 |
| panel | 4 | 2019 | 42,228 | 0.160298 | 0.160298 | +1.9e-16 | 8.0e-13 | 0 |
| panel | 4 | all | 112,264 | 0.157475 | 0.157475 | +8.3e-17 | 8.0e-13 | 0 |
| panel | 5 | 2017 | 28,342 | 0.153800 | 0.153800 | -5.6e-17 | 2.8e-13 | 0 |
| panel | 5 | 2018 | 41,694 | 0.157898 | 0.157898 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 5 | 2019 | 42,228 | 0.160881 | 0.160881 | -5.3e-08 | 2.2e-03 | 1 |
| panel | 5 | all | 112,264 | 0.157986 | 0.157986 | -2.0e-08 | 2.2e-03 | 1 |
| panel | 6 | 2017 | 28,342 | 0.157065 | 0.157065 | +0.0e+00 | 3.6e-15 | 0 |
| panel | 6 | 2018 | 41,694 | 0.160349 | 0.160349 | +2.8e-17 | 8.9e-16 | 0 |
| panel | 6 | 2019 | 42,228 | 0.162477 | 0.162477 | -2.7e-14 | 1.9e-11 | 0 |
| panel | 6 | all | 112,264 | 0.160321 | 0.160321 | -1.0e-14 | 1.9e-11 | 0 |
| walkforward | 0 | 2018 | 41,694 | 0.143278 | 0.143278 | +2.8e-17 | 1.8e-15 | 0 |
| walkforward | 0 | 2019 | 42,228 | 0.151976 | 0.151976 | +0.0e+00 | 2.7e-15 | 0 |
| walkforward | 0 | all | 83,922 | 0.147655 | 0.147655 | +0.0e+00 | 2.7e-15 | 0 |
| walkforward | 2 | 2018 | 41,694 | 0.150111 | 0.150111 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | 2019 | 42,228 | 0.158145 | 0.158145 | +0.0e+00 | 2.7e-15 | 0 |
| walkforward | 2 | all | 83,922 | 0.154154 | 0.154154 | +0.0e+00 | 2.7e-15 | 0 |
| walkforward | 3 | 2018 | 41,694 | 0.153472 | 0.153472 | -2.8e-17 | 1.8e-15 | 0 |
| walkforward | 3 | 2019 | 42,228 | 0.159123 | 0.159123 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 3 | all | 83,922 | 0.156315 | 0.156315 | -2.8e-17 | 1.8e-15 | 0 |
| walkforward | 4 | 2018 | 41,694 | 0.154187 | 0.154187 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 4 | 2019 | 42,228 | 0.160298 | 0.160298 | +1.9e-16 | 8.0e-13 | 0 |
| walkforward | 4 | all | 83,922 | 0.157262 | 0.157262 | +8.3e-17 | 8.0e-13 | 0 |
| walkforward | 5 | 2018 | 41,694 | 0.154833 | 0.154833 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 5 | 2019 | 42,228 | 0.160881 | 0.160881 | -5.3e-08 | 2.2e-03 | 1 |
| walkforward | 5 | all | 83,922 | 0.157876 | 0.157876 | -2.7e-08 | 2.2e-03 | 1 |
| walkforward | 6 | 2018 | 41,694 | 0.157095 | 0.157095 | +2.8e-17 | 1.8e-15 | 0 |
| walkforward | 6 | 2019 | 42,228 | 0.162477 | 0.162477 | -2.7e-14 | 1.9e-11 | 0 |
| walkforward | 6 | all | 83,922 | 0.159803 | 0.159803 | -1.3e-14 | 1.9e-11 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0.
- Betfair start coefficient, max abs difference: 6.7e-16.
- Fold columns whose best iteration / rounds differ: 0 / 0; fitting or validation race counts differ: 0.
- Gain importance, max relative difference: 0.0e+00.
- Fit times (s): {'panel:0:2017': 6.6, 'panel:0:2018': 5.1, 'panel:0:2019': 4.6, 'walkforward:0:2018': 3.4, 'walkforward:0:2019': 4.4, 'panel:2:2017': 50.4, 'panel:2:2018': 37.2, 'panel:2:2019': 42.1, 'walkforward:2:2018': 13.1, 'walkforward:2:2019': 44.3, 'panel:3:2017': 48.6, 'panel:3:2018': 61.1, 'panel:3:2019': 31.9, 'walkforward:3:2018': 13.7, 'walkforward:3:2019': 29.3, 'panel:4:2017': 58.4, 'panel:4:2018': 48.6, 'panel:4:2019': 50.2, 'walkforward:4:2018': 16.2, 'walkforward:4:2019': 50.3, 'panel:5:2017': 66.8, 'panel:5:2018': 46.1, 'panel:5:2019': 49.4, 'walkforward:5:2018': 16.2, 'walkforward:5:2019': 48.9, 'panel:6:2017': 77.6, 'panel:6:2018': 61.0, 'panel:6:2019': 50.8, 'walkforward:6:2018': 17.6, 'walkforward:6:2019': 51.5}.

## Notes

- The one race over 1e-6 (race 539097, step 5, 2019 fold, shared by panel and walk-forward: 2.2e-3) is explained. The fold's Betfair start coefficient differs from VarLab's by 4.4e-16 (2 units in the last place of the 1-D clogit). That moves the trees' leaf values by about 1e-10 from tree 116 on and flips the default missing-value direction at two nodes (trees 332 and 436, `decision_type` 8 / 10, a tie); race 539097 has a NULL there. Refitting the fold with VarLab's exact coefficient matches every race within 9e-16. Every split, threshold, best iteration and gain importance is otherwise identical.
- ModelLab's fits are bit-identical at 8 and 16 threads and across four equivalent softmax formulations.
