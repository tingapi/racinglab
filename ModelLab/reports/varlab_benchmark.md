# ModelLab replication of VarLab's pre-complex benchmark

Made 2026-12-21 13:47 by `modellab bench-varlab` (src/modellab/bench/varlab.py), from VarLab's published spec (`VarLab/docs/BENCHMARK.md`) and store only. Compared race by race with `VarLab/outputs/benchmark/`.

- VarLab store 0.1, built 2026-12-21T11:39:44.822151, DBLab contract 2.1 build 33; data loaded 2026-12-21T13:33:32.
- Rows 664,363, races 112,002; feature rows missing from a table: 0.
- Contract drift since the reference was made: none.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

## Scores (gain per race over a uniform pick)

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,320 | 0.140304 | 0.140304 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2018 | 41,587 | 0.144324 | 0.144324 | +0.0e+00 | 4.4e-16 | 0 |
| panel | 0 | 2019 | 42,095 | 0.152133 | 0.152133 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | all | 112,002 | 0.146242 | 0.146242 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 2 | 2017 | 28,320 | 0.150850 | 0.150850 | -8.2e-15 | 2.2e-11 | 0 |
| panel | 2 | 2018 | 41,587 | 0.154371 | 0.154371 | -5.3e-15 | 1.9e-11 | 0 |
| panel | 2 | 2019 | 42,095 | 0.158684 | 0.158684 | -4.5e-14 | 8.4e-11 | 0 |
| panel | 2 | all | 112,002 | 0.155102 | 0.155102 | -2.1e-14 | 8.4e-11 | 0 |
| panel | 3 | 2017 | 28,320 | 0.152625 | 0.152625 | -1.4e-14 | 1.9e-11 | 0 |
| panel | 3 | 2018 | 41,587 | 0.156528 | 0.156528 | -4.2e-15 | 2.0e-11 | 0 |
| panel | 3 | 2019 | 42,095 | 0.159308 | 0.159308 | -4.8e-14 | 8.4e-11 | 0 |
| panel | 3 | all | 112,002 | 0.156586 | 0.156586 | -2.3e-14 | 8.4e-11 | 0 |
| panel | 4 | 2017 | 28,320 | 0.154186 | 0.154186 | -1.1e-14 | 1.9e-11 | 0 |
| panel | 4 | 2018 | 41,587 | 0.158377 | 0.158377 | -6.1e-15 | 2.7e-11 | 0 |
| panel | 4 | 2019 | 42,095 | 0.160200 | 0.160200 | -4.7e-14 | 8.5e-11 | 0 |
| panel | 4 | all | 112,002 | 0.158003 | 0.158003 | -2.3e-14 | 8.5e-11 | 0 |
| panel | 5 | 2017 | 28,320 | 0.156362 | 0.156362 | -1.3e-14 | 2.0e-11 | 0 |
| panel | 5 | 2018 | 41,587 | 0.159591 | 0.159591 | -4.1e-15 | 1.7e-11 | 0 |
| panel | 5 | 2019 | 42,095 | 0.161023 | 0.161023 | -4.1e-14 | 8.6e-11 | 0 |
| panel | 5 | all | 112,002 | 0.159313 | 0.159313 | -2.0e-14 | 8.6e-11 | 0 |
| panel | 6 | 2017 | 28,320 | 0.157204 | 0.157204 | -1.4e-14 | 2.1e-11 | 0 |
| panel | 6 | 2018 | 41,587 | 0.160887 | 0.160887 | -3.0e-15 | 2.1e-11 | 0 |
| panel | 6 | 2019 | 42,095 | 0.161168 | 0.161168 | -3.7e-14 | 8.3e-11 | 0 |
| panel | 6 | all | 112,002 | 0.160061 | 0.160061 | -1.9e-14 | 8.3e-11 | 0 |
| walkforward | 0 | 2018 | 41,587 | 0.144333 | 0.144333 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 0 | 2019 | 42,095 | 0.152133 | 0.152133 | +0.0e+00 | 8.9e-16 | 0 |
| walkforward | 0 | all | 83,682 | 0.148257 | 0.148257 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | 2018 | 41,587 | 0.150614 | 0.150614 | -9.1e-15 | 1.5e-11 | 0 |
| walkforward | 2 | 2019 | 42,095 | 0.158684 | 0.158684 | -4.5e-14 | 8.4e-11 | 0 |
| walkforward | 2 | all | 83,682 | 0.154673 | 0.154673 | -2.7e-14 | 8.4e-11 | 0 |
| walkforward | 3 | 2018 | 41,587 | 0.152715 | 0.152715 | -1.8e-14 | 1.3e-11 | 0 |
| walkforward | 3 | 2019 | 42,095 | 0.159308 | 0.159308 | -4.8e-14 | 8.4e-11 | 0 |
| walkforward | 3 | all | 83,682 | 0.156032 | 0.156032 | -3.3e-14 | 8.4e-11 | 0 |
| walkforward | 4 | 2018 | 41,587 | 0.153925 | 0.153925 | -1.9e-14 | 1.5e-11 | 0 |
| walkforward | 4 | 2019 | 42,095 | 0.160200 | 0.160200 | -4.7e-14 | 8.5e-11 | 0 |
| walkforward | 4 | all | 83,682 | 0.157082 | 0.157082 | -3.3e-14 | 8.5e-11 | 0 |
| walkforward | 5 | 2018 | 41,587 | 0.154545 | 0.154545 | -1.8e-14 | 1.4e-11 | 0 |
| walkforward | 5 | 2019 | 42,095 | 0.161023 | 0.161023 | -4.1e-14 | 8.6e-11 | 0 |
| walkforward | 5 | all | 83,682 | 0.157804 | 0.157804 | -2.9e-14 | 8.6e-11 | 0 |
| walkforward | 6 | 2018 | 41,587 | 0.155846 | 0.155846 | -1.6e-14 | 1.5e-11 | 0 |
| walkforward | 6 | 2019 | 42,095 | 0.161168 | 0.161168 | -3.7e-14 | 8.3e-11 | 0 |
| walkforward | 6 | all | 83,682 | 0.158523 | 0.158523 | -2.7e-14 | 8.3e-11 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0; kept/dropped differs: 0; iterations differ: 0; training races differ: 0.
- Coefficients, max abs difference: 2.3e-08; standardisation mean / sd, max relative difference: 0.0e+00 / 0.0e+00.
- E9-E13 fills: 13 columns (VarLab 13), max abs difference 0.0e+00, null counts differ in 0.
- `years.csv` (rounded to 1e-6), max difference: 4.8e-07.
- Fit times (s), step:train years: {'0:2018-2019': 0.8, '0:2017-2019': 0.7, '0:2017-2018': 0.7, '0:2017': 0.3, '2:2018-2019': 38.2, '2:2017-2019': 29.4, '2:2017-2018': 28.6, '2:2017': 11.1, '3:2018-2019': 48.5, '3:2017-2019': 39.7, '3:2017-2018': 40.6, '3:2017': 13.5, '4:2018-2019': 50.8, '4:2017-2019': 42.2, '4:2017-2018': 42.1, '4:2017': 16.7, '5:2018-2019': 63.6, '5:2017-2019': 51.6, '5:2017-2018': 50.4, '5:2017': 19.1, '6:2018-2019': 62.7, '6:2017-2019': 49.8, '6:2017-2018': 49.5, '6:2017': 18.6}.
