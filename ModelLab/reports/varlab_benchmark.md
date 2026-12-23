# ModelLab replication of VarLab's pre-complex benchmark

Made 2026-12-23 16:10 by `modellab bench-varlab` (src/modellab/bench/varlab.py), from VarLab's published spec (`VarLab/docs/BENCHMARK.md`) and store only. Compared race by race with `VarLab/outputs/benchmark/`.

- VarLab store 0.4, built 2026-12-23T12:21:37.348740, DBLab contract 2.3 build 48; data loaded 2026-12-23T15:55:30.
- Rows 662,588, races 111,656; feature rows missing from a table: 0.
- Contract drift since the reference was made: none.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

## Scores (gain per race over a uniform pick)

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,215 | 0.140355 | 0.140355 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 0 | 2018 | 41,428 | 0.144718 | 0.144718 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2019 | 42,013 | 0.152275 | 0.152275 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | all | 111,656 | 0.146459 | 0.146459 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 2 | 2017 | 28,215 | 0.150755 | 0.150755 | +3.6e-16 | 3.5e-11 | 0 |
| panel | 2 | 2018 | 41,428 | 0.154803 | 0.154803 | -1.1e-15 | 3.0e-11 | 0 |
| panel | 2 | 2019 | 42,013 | 0.158726 | 0.158726 | -1.7e-14 | 2.5e-11 | 0 |
| panel | 2 | all | 111,656 | 0.155256 | 0.155256 | -6.7e-15 | 3.5e-11 | 0 |
| panel | 3 | 2017 | 28,215 | 0.152528 | 0.152528 | +3.4e-15 | 3.7e-11 | 0 |
| panel | 3 | 2018 | 41,428 | 0.156977 | 0.156977 | +3.9e-15 | 6.4e-11 | 0 |
| panel | 3 | 2019 | 42,013 | 0.159312 | 0.159312 | -1.7e-14 | 2.4e-11 | 0 |
| panel | 3 | all | 111,656 | 0.156731 | 0.156731 | -4.1e-15 | 6.4e-11 | 0 |
| panel | 4 | 2017 | 28,215 | 0.154026 | 0.154026 | +3.1e-15 | 3.5e-11 | 0 |
| panel | 4 | 2018 | 41,428 | 0.158817 | 0.158817 | +2.4e-15 | 2.4e-11 | 0 |
| panel | 4 | 2019 | 42,013 | 0.160180 | 0.160180 | -2.0e-14 | 2.6e-11 | 0 |
| panel | 4 | all | 111,656 | 0.158119 | 0.158119 | -5.7e-15 | 3.5e-11 | 0 |
| panel | 5 | 2017 | 28,215 | 0.156226 | 0.156226 | -2.7e-15 | 3.3e-11 | 0 |
| panel | 5 | 2018 | 41,428 | 0.160018 | 0.160018 | +3.1e-15 | 3.3e-11 | 0 |
| panel | 5 | 2019 | 42,013 | 0.160992 | 0.160992 | -2.1e-14 | 2.6e-11 | 0 |
| panel | 5 | all | 111,656 | 0.159426 | 0.159426 | -7.3e-15 | 3.3e-11 | 0 |
| panel | 6 | 2017 | 28,215 | 0.157163 | 0.157163 | +1.6e-15 | 3.5e-11 | 0 |
| panel | 6 | 2018 | 41,428 | 0.161381 | 0.161381 | -5.8e-16 | 2.9e-11 | 0 |
| panel | 6 | 2019 | 42,013 | 0.161093 | 0.161093 | -1.4e-14 | 2.5e-11 | 0 |
| panel | 6 | all | 111,656 | 0.160207 | 0.160207 | -5.2e-15 | 3.5e-11 | 0 |
| walkforward | 0 | 2018 | 41,428 | 0.144727 | 0.144727 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | 2019 | 42,013 | 0.152275 | 0.152275 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | all | 83,441 | 0.148527 | 0.148527 | -2.8e-17 | 8.9e-16 | 0 |
| walkforward | 2 | 2018 | 41,428 | 0.151123 | 0.151123 | -2.8e-14 | 2.5e-11 | 0 |
| walkforward | 2 | 2019 | 42,013 | 0.158726 | 0.158726 | -1.7e-14 | 2.5e-11 | 0 |
| walkforward | 2 | all | 83,441 | 0.154951 | 0.154951 | -2.2e-14 | 2.5e-11 | 0 |
| walkforward | 3 | 2018 | 41,428 | 0.153235 | 0.153235 | -3.5e-14 | 3.0e-11 | 0 |
| walkforward | 3 | 2019 | 42,013 | 0.159312 | 0.159312 | -1.7e-14 | 2.4e-11 | 0 |
| walkforward | 3 | all | 83,441 | 0.156295 | 0.156295 | -2.6e-14 | 3.0e-11 | 0 |
| walkforward | 4 | 2018 | 41,428 | 0.154391 | 0.154391 | -3.7e-14 | 2.1e-11 | 0 |
| walkforward | 4 | 2019 | 42,013 | 0.160180 | 0.160180 | -2.0e-14 | 2.6e-11 | 0 |
| walkforward | 4 | all | 83,441 | 0.157306 | 0.157306 | -2.8e-14 | 2.6e-11 | 0 |
| walkforward | 5 | 2018 | 41,428 | 0.155061 | 0.155061 | -3.7e-14 | 2.6e-11 | 0 |
| walkforward | 5 | 2019 | 42,013 | 0.160992 | 0.160992 | -2.1e-14 | 2.6e-11 | 0 |
| walkforward | 5 | all | 83,441 | 0.158047 | 0.158047 | -2.9e-14 | 2.6e-11 | 0 |
| walkforward | 6 | 2018 | 41,428 | 0.156495 | 0.156495 | -3.6e-14 | 2.6e-11 | 0 |
| walkforward | 6 | 2019 | 42,013 | 0.161093 | 0.161093 | -1.4e-14 | 2.5e-11 | 0 |
| walkforward | 6 | all | 83,441 | 0.158810 | 0.158810 | -2.5e-14 | 2.6e-11 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0; kept/dropped differs: 0; iterations differ: 0; training races differ: 0.
- Coefficients, max abs difference: 1.4e-08; standardisation mean / sd, max relative difference: 0.0e+00 / 0.0e+00.
- E9-E13 fills: 13 columns (VarLab 13), max abs difference 0.0e+00, null counts differ in 0.
- `years.csv` (rounded to 1e-6), max difference: 4.7e-07.
- Fit times (s), step:train years: {'0:2018-2019': 1.4, '0:2017-2019': 0.7, '0:2017-2018': 0.7, '0:2017': 0.3, '2:2018-2019': 43.4, '2:2017-2019': 32.8, '2:2017-2018': 34.9, '2:2017': 12.2, '3:2018-2019': 52.7, '3:2017-2019': 43.6, '3:2017-2018': 41.4, '3:2017': 14.2, '4:2018-2019': 53.2, '4:2017-2019': 41.0, '4:2017-2018': 41.2, '4:2017': 15.5, '5:2018-2019': 65.4, '5:2017-2019': 54.4, '5:2017-2018': 54.0, '5:2017': 20.8, '6:2018-2019': 71.4, '6:2017-2019': 56.0, '6:2017-2018': 56.4, '6:2017': 19.6}.
