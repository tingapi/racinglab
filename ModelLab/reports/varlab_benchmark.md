# ModelLab replication of VarLab's pre-complex benchmark

Made 2026-12-26 10:19 by `modellab bench-varlab` (src/modellab/bench/varlab.py), from VarLab's published spec (`VarLab/docs/BENCHMARK.md`) and store only. Compared race by race with `VarLab/outputs/benchmark/`.

- VarLab store 0.9, built 2026-12-25T21:56:36.107769, DBLab contract 2.2 build 53; data loaded 2026-12-26T10:05:37.
- Rows 662,588, races 111,656; feature rows missing from a table: 0.
- Contract drift since the reference was made: {'built_at': ['2026-12-25 19:50:34.588567', '2026-12-25T21:56:36.107769'], 'store_version': ['0.8', '0.9'], 'tables': ['50', 54], 'variables': ['1837', 1894]}.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

## Scores (gain per race over a uniform pick)

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,215 | 0.140355 | 0.140355 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 0 | 2018 | 41,428 | 0.144718 | 0.144718 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2019 | 42,013 | 0.152275 | 0.152275 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | all | 111,656 | 0.146459 | 0.146459 | +0.0e+00 | 1.3e-15 | 0 |
| panel | 2 | 2017 | 28,215 | 0.150680 | 0.150680 | +5.3e-16 | 3.5e-11 | 0 |
| panel | 2 | 2018 | 41,428 | 0.154715 | 0.154715 | -1.4e-15 | 2.2e-11 | 0 |
| panel | 2 | 2019 | 42,013 | 0.158644 | 0.158644 | -1.7e-14 | 2.3e-11 | 0 |
| panel | 2 | all | 111,656 | 0.155174 | 0.155174 | -6.7e-15 | 3.5e-11 | 0 |
| panel | 3 | 2017 | 28,215 | 0.152425 | 0.152425 | -8.8e-15 | 3.6e-11 | 0 |
| panel | 3 | 2018 | 41,428 | 0.156879 | 0.156879 | -3.8e-15 | 1.9e-11 | 0 |
| panel | 3 | 2019 | 42,013 | 0.159248 | 0.159248 | -1.3e-14 | 2.4e-11 | 0 |
| panel | 3 | all | 111,656 | 0.156645 | 0.156645 | -8.4e-15 | 3.6e-11 | 0 |
| panel | 4 | 2017 | 28,215 | 0.153931 | 0.153931 | -4.2e-15 | 3.5e-11 | 0 |
| panel | 4 | 2018 | 41,428 | 0.158680 | 0.158680 | -4.0e-15 | 1.7e-11 | 0 |
| panel | 4 | 2019 | 42,013 | 0.160134 | 0.160134 | -2.1e-14 | 2.6e-11 | 0 |
| panel | 4 | all | 111,656 | 0.158027 | 0.158027 | -1.0e-14 | 3.5e-11 | 0 |
| panel | 5 | 2017 | 28,215 | 0.156158 | 0.156158 | -7.0e-15 | 3.3e-11 | 0 |
| panel | 5 | 2018 | 41,428 | 0.159896 | 0.159896 | -7.9e-15 | 2.0e-11 | 0 |
| panel | 5 | 2019 | 42,013 | 0.160970 | 0.160970 | -2.1e-14 | 2.6e-11 | 0 |
| panel | 5 | all | 111,656 | 0.159356 | 0.159356 | -1.3e-14 | 3.3e-11 | 0 |
| panel | 6 | 2017 | 28,215 | 0.157079 | 0.157079 | +2.3e-15 | 3.3e-11 | 0 |
| panel | 6 | 2018 | 41,428 | 0.161263 | 0.161263 | -3.3e-15 | 3.2e-11 | 0 |
| panel | 6 | 2019 | 42,013 | 0.161059 | 0.161059 | -1.5e-14 | 2.4e-11 | 0 |
| panel | 6 | all | 111,656 | 0.160129 | 0.160129 | -6.5e-15 | 3.3e-11 | 0 |
| walkforward | 0 | 2018 | 41,428 | 0.144727 | 0.144727 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | 2019 | 42,013 | 0.152275 | 0.152275 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | all | 83,441 | 0.148527 | 0.148527 | -2.8e-17 | 8.9e-16 | 0 |
| walkforward | 2 | 2018 | 41,428 | 0.151011 | 0.151011 | -3.6e-14 | 3.0e-11 | 0 |
| walkforward | 2 | 2019 | 42,013 | 0.158644 | 0.158644 | -1.7e-14 | 2.3e-11 | 0 |
| walkforward | 2 | all | 83,441 | 0.154854 | 0.154854 | -2.7e-14 | 3.0e-11 | 0 |
| walkforward | 3 | 2018 | 41,428 | 0.153092 | 0.153092 | -4.1e-14 | 3.4e-11 | 0 |
| walkforward | 3 | 2019 | 42,013 | 0.159248 | 0.159248 | -1.3e-14 | 2.4e-11 | 0 |
| walkforward | 3 | all | 83,441 | 0.156192 | 0.156192 | -2.7e-14 | 3.4e-11 | 0 |
| walkforward | 4 | 2018 | 41,428 | 0.154203 | 0.154203 | -4.3e-14 | 3.1e-11 | 0 |
| walkforward | 4 | 2019 | 42,013 | 0.160134 | 0.160134 | -2.1e-14 | 2.6e-11 | 0 |
| walkforward | 4 | all | 83,441 | 0.157189 | 0.157189 | -3.2e-14 | 3.1e-11 | 0 |
| walkforward | 5 | 2018 | 41,428 | 0.154977 | 0.154977 | -4.5e-14 | 2.9e-11 | 0 |
| walkforward | 5 | 2019 | 42,013 | 0.160970 | 0.160970 | -2.1e-14 | 2.6e-11 | 0 |
| walkforward | 5 | all | 83,441 | 0.157995 | 0.157995 | -3.3e-14 | 2.9e-11 | 0 |
| walkforward | 6 | 2018 | 41,428 | 0.156400 | 0.156400 | -4.7e-14 | 3.2e-11 | 0 |
| walkforward | 6 | 2019 | 42,013 | 0.161059 | 0.161059 | -1.5e-14 | 2.4e-11 | 0 |
| walkforward | 6 | all | 83,441 | 0.158746 | 0.158746 | -3.1e-14 | 3.2e-11 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0; kept/dropped differs: 0; iterations differ: 0; training races differ: 0.
- Coefficients, max abs difference: 2.7e-08; standardisation mean / sd, max relative difference: 0.0e+00 / 0.0e+00.
- E9-E13 fills: 13 columns (VarLab 13), max abs difference 0.0e+00, null counts differ in 0.
- `years.csv` (rounded to 1e-6), max difference: 5.0e-07.
- Fit times (s), step:train years: {'0:2018-2019': 0.8, '0:2017-2019': 0.6, '0:2017-2018': 0.7, '0:2017': 0.3, '2:2018-2019': 37.7, '2:2017-2019': 29.2, '2:2017-2018': 29.2, '2:2017': 11.6, '3:2018-2019': 51.0, '3:2017-2019': 40.4, '3:2017-2018': 38.5, '3:2017': 12.9, '4:2018-2019': 50.6, '4:2017-2019': 39.0, '4:2017-2018': 38.7, '4:2017': 14.2, '5:2018-2019': 62.7, '5:2017-2019': 52.1, '5:2017-2018': 51.3, '5:2017': 20.0, '6:2018-2019': 64.9, '6:2017-2019': 51.4, '6:2017-2018': 56.8, '6:2017': 19.4}.
