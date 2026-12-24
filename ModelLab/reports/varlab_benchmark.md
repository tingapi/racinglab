# ModelLab replication of VarLab's pre-complex benchmark

Made 2026-12-24 16:57 by `modellab bench-varlab` (src/modellab/bench/varlab.py), from VarLab's published spec (`VarLab/docs/BENCHMARK.md`) and store only. Compared race by race with `VarLab/outputs/benchmark/`.

- VarLab store 0.5, built 2026-12-24T16:06:03.702003, DBLab contract 2.2 build 52; data loaded 2026-12-24T16:41:05.
- Rows 662,588, races 111,656; feature rows missing from a table: 0.
- Contract drift since the reference was made: {'built_at': ['2026-12-24 13:33:59.777953', '2026-12-24T16:06:03.702003'], 'tables': ['44', 46], 'variables': ['1747', 1783]}.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

## Scores (gain per race over a uniform pick)

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,215 | 0.140355 | 0.140355 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 0 | 2018 | 41,428 | 0.144718 | 0.144718 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2019 | 42,013 | 0.152275 | 0.152275 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | all | 111,656 | 0.146459 | 0.146459 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 2 | 2017 | 28,215 | 0.150682 | 0.150682 | +1.4e-15 | 3.3e-11 | 0 |
| panel | 2 | 2018 | 41,428 | 0.154688 | 0.154688 | +1.7e-15 | 2.5e-11 | 0 |
| panel | 2 | 2019 | 42,013 | 0.158609 | 0.158609 | -1.7e-14 | 2.4e-11 | 0 |
| panel | 2 | all | 111,656 | 0.155151 | 0.155151 | -5.3e-15 | 3.3e-11 | 0 |
| panel | 3 | 2017 | 28,215 | 0.152463 | 0.152463 | +6.7e-16 | 3.4e-11 | 0 |
| panel | 3 | 2018 | 41,428 | 0.156881 | 0.156881 | +3.7e-15 | 2.8e-11 | 0 |
| panel | 3 | 2019 | 42,013 | 0.159201 | 0.159201 | -9.4e-15 | 2.5e-11 | 0 |
| panel | 3 | all | 111,656 | 0.156637 | 0.156637 | -2.0e-15 | 3.4e-11 | 0 |
| panel | 4 | 2017 | 28,215 | 0.153961 | 0.153961 | -4.4e-16 | 3.4e-11 | 0 |
| panel | 4 | 2018 | 41,428 | 0.158715 | 0.158715 | +3.7e-15 | 1.6e-11 | 0 |
| panel | 4 | 2019 | 42,013 | 0.160068 | 0.160068 | -9.8e-15 | 2.7e-11 | 0 |
| panel | 4 | all | 111,656 | 0.158023 | 0.158023 | -2.4e-15 | 3.4e-11 | 0 |
| panel | 5 | 2017 | 28,215 | 0.156158 | 0.156158 | +3.4e-15 | 3.7e-11 | 0 |
| panel | 5 | 2018 | 41,428 | 0.159913 | 0.159913 | +5.1e-15 | 2.9e-11 | 0 |
| panel | 5 | 2019 | 42,013 | 0.160877 | 0.160877 | -1.6e-14 | 2.5e-11 | 0 |
| panel | 5 | all | 111,656 | 0.159327 | 0.159327 | -3.4e-15 | 3.7e-11 | 0 |
| panel | 6 | 2017 | 28,215 | 0.157079 | 0.157079 | +4.5e-15 | 3.7e-11 | 0 |
| panel | 6 | 2018 | 41,428 | 0.161286 | 0.161286 | -2.4e-15 | 1.7e-11 | 0 |
| panel | 6 | 2019 | 42,013 | 0.160967 | 0.160967 | -1.5e-14 | 2.5e-11 | 0 |
| panel | 6 | all | 111,656 | 0.160103 | 0.160103 | -5.5e-15 | 3.7e-11 | 0 |
| walkforward | 0 | 2018 | 41,428 | 0.144727 | 0.144727 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | 2019 | 42,013 | 0.152275 | 0.152275 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | all | 83,441 | 0.148527 | 0.148527 | -2.8e-17 | 8.9e-16 | 0 |
| walkforward | 2 | 2018 | 41,428 | 0.151043 | 0.151043 | -3.7e-14 | 3.0e-11 | 0 |
| walkforward | 2 | 2019 | 42,013 | 0.158609 | 0.158609 | -1.7e-14 | 2.4e-11 | 0 |
| walkforward | 2 | all | 83,441 | 0.154853 | 0.154853 | -2.7e-14 | 3.0e-11 | 0 |
| walkforward | 3 | 2018 | 41,428 | 0.153176 | 0.153176 | -4.9e-14 | 3.4e-11 | 0 |
| walkforward | 3 | 2019 | 42,013 | 0.159201 | 0.159201 | -9.4e-15 | 2.5e-11 | 0 |
| walkforward | 3 | all | 83,441 | 0.156209 | 0.156209 | -2.9e-14 | 3.4e-11 | 0 |
| walkforward | 4 | 2018 | 41,428 | 0.154337 | 0.154337 | -4.8e-14 | 2.6e-11 | 0 |
| walkforward | 4 | 2019 | 42,013 | 0.160068 | 0.160068 | -9.8e-15 | 2.7e-11 | 0 |
| walkforward | 4 | all | 83,441 | 0.157223 | 0.157223 | -2.9e-14 | 2.7e-11 | 0 |
| walkforward | 5 | 2018 | 41,428 | 0.155034 | 0.155034 | -5.0e-14 | 2.9e-11 | 0 |
| walkforward | 5 | 2019 | 42,013 | 0.160877 | 0.160877 | -1.6e-14 | 2.5e-11 | 0 |
| walkforward | 5 | all | 83,441 | 0.157976 | 0.157976 | -3.3e-14 | 2.9e-11 | 0 |
| walkforward | 6 | 2018 | 41,428 | 0.156462 | 0.156462 | -4.6e-14 | 2.6e-11 | 0 |
| walkforward | 6 | 2019 | 42,013 | 0.160967 | 0.160967 | -1.5e-14 | 2.5e-11 | 0 |
| walkforward | 6 | all | 83,441 | 0.158730 | 0.158730 | -3.1e-14 | 2.6e-11 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0; kept/dropped differs: 0; iterations differ: 0; training races differ: 0.
- Coefficients, max abs difference: 1.3e-08; standardisation mean / sd, max relative difference: 0.0e+00 / 0.0e+00.
- E9-E13 fills: 13 columns (VarLab 13), max abs difference 0.0e+00, null counts differ in 0.
- `years.csv` (rounded to 1e-6), max difference: 4.7e-07.
- Fit times (s), step:train years: {'0:2018-2019': 1.2, '0:2017-2019': 0.7, '0:2017-2018': 0.8, '0:2017': 0.3, '2:2018-2019': 43.6, '2:2017-2019': 40.7, '2:2017-2018': 37.3, '2:2017': 12.9, '3:2018-2019': 55.5, '3:2017-2019': 44.8, '3:2017-2018': 45.0, '3:2017': 15.3, '4:2018-2019': 58.9, '4:2017-2019': 47.6, '4:2017-2018': 45.3, '4:2017': 16.4, '5:2018-2019': 74.8, '5:2017-2019': 59.7, '5:2017-2018': 59.2, '5:2017': 22.9, '6:2018-2019': 80.2, '6:2017-2019': 63.5, '6:2017-2018': 65.3, '6:2017': 26.0}.
