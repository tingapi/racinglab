# ModelLab replication of VarLab's pre-complex benchmark

Made 2026-12-21 22:55 by `modellab bench-varlab` (src/modellab/bench/varlab.py), from VarLab's published spec (`VarLab/docs/BENCHMARK.md`) and store only. Compared race by race with `VarLab/outputs/benchmark/`.

- VarLab store 0.2, built 2026-12-21T21:03:29.545127, DBLab contract 2.2 build 45; data loaded 2026-12-21T22:39:14.
- Rows 665,926, races 112,264; feature rows missing from a table: 0.
- Contract drift since the reference was made: none.

**Verdict: MATCH** (target: every race's log P(winner) within 1e-06).

## Scores (gain per race over a uniform pick)

| Scheme | Step | Test year | Races | ModelLab | VarLab | Difference | Max race diff | Races > 1e-6 |
|---|---|---|---|---|---|---|---|---|
| panel | 0 | 2017 | 28,342 | 0.140331 | 0.140331 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2018 | 41,694 | 0.144146 | 0.144146 | +0.0e+00 | 8.9e-16 | 0 |
| panel | 0 | 2019 | 42,228 | 0.151973 | 0.151973 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 0 | all | 112,264 | 0.146127 | 0.146127 | +0.0e+00 | 1.8e-15 | 0 |
| panel | 2 | 2017 | 28,342 | 0.150816 | 0.150816 | +1.9e-14 | 3.0e-11 | 0 |
| panel | 2 | 2018 | 41,694 | 0.154183 | 0.154183 | -2.9e-14 | 2.4e-11 | 0 |
| panel | 2 | 2019 | 42,228 | 0.158497 | 0.158497 | +2.3e-14 | 2.8e-11 | 0 |
| panel | 2 | all | 112,264 | 0.154956 | 0.154956 | +2.4e-15 | 3.0e-11 | 0 |
| panel | 3 | 2017 | 28,342 | 0.152613 | 0.152613 | +2.2e-14 | 3.1e-11 | 0 |
| panel | 3 | 2018 | 41,694 | 0.156347 | 0.156347 | -3.2e-14 | 2.8e-11 | 0 |
| panel | 3 | 2019 | 42,228 | 0.159087 | 0.159087 | +2.3e-14 | 3.2e-11 | 0 |
| panel | 3 | all | 112,264 | 0.156435 | 0.156435 | +1.9e-15 | 3.2e-11 | 0 |
| panel | 4 | 2017 | 28,342 | 0.154147 | 0.154147 | +2.1e-14 | 3.0e-11 | 0 |
| panel | 4 | 2018 | 41,694 | 0.158181 | 0.158181 | -3.4e-14 | 2.8e-11 | 0 |
| panel | 4 | 2019 | 42,228 | 0.159999 | 0.159999 | +2.0e-14 | 3.1e-11 | 0 |
| panel | 4 | all | 112,264 | 0.157846 | 0.157846 | +2.8e-16 | 3.1e-11 | 0 |
| panel | 5 | 2017 | 28,342 | 0.156324 | 0.156324 | +2.2e-14 | 3.1e-11 | 0 |
| panel | 5 | 2018 | 41,694 | 0.159387 | 0.159387 | -3.4e-14 | 5.0e-11 | 0 |
| panel | 5 | 2019 | 42,228 | 0.160788 | 0.160788 | +2.5e-14 | 3.2e-11 | 0 |
| panel | 5 | all | 112,264 | 0.159141 | 0.159141 | +2.3e-15 | 5.0e-11 | 0 |
| panel | 6 | 2017 | 28,342 | 0.157171 | 0.157171 | +2.3e-14 | 3.1e-11 | 0 |
| panel | 6 | 2018 | 41,694 | 0.160681 | 0.160681 | -3.1e-14 | 2.6e-11 | 0 |
| panel | 6 | 2019 | 42,228 | 0.160905 | 0.160905 | +3.0e-14 | 3.0e-11 | 0 |
| panel | 6 | all | 112,264 | 0.159879 | 0.159879 | +5.4e-15 | 3.1e-11 | 0 |
| walkforward | 0 | 2018 | 41,694 | 0.144156 | 0.144156 | -2.8e-17 | 8.9e-16 | 0 |
| walkforward | 0 | 2019 | 42,228 | 0.151973 | 0.151973 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 0 | all | 83,922 | 0.148089 | 0.148089 | +0.0e+00 | 1.8e-15 | 0 |
| walkforward | 2 | 2018 | 41,694 | 0.150498 | 0.150498 | +3.3e-14 | 9.0e-12 | 0 |
| walkforward | 2 | 2019 | 42,228 | 0.158497 | 0.158497 | +2.3e-14 | 2.8e-11 | 0 |
| walkforward | 2 | all | 83,922 | 0.154523 | 0.154523 | +2.8e-14 | 2.8e-11 | 0 |
| walkforward | 3 | 2018 | 41,694 | 0.152605 | 0.152605 | +3.3e-14 | 8.1e-12 | 0 |
| walkforward | 3 | 2019 | 42,228 | 0.159087 | 0.159087 | +2.3e-14 | 3.2e-11 | 0 |
| walkforward | 3 | all | 83,922 | 0.155867 | 0.155867 | +2.8e-14 | 3.2e-11 | 0 |
| walkforward | 4 | 2018 | 41,694 | 0.153805 | 0.153805 | +3.4e-14 | 2.3e-11 | 0 |
| walkforward | 4 | 2019 | 42,228 | 0.159999 | 0.159999 | +2.0e-14 | 3.1e-11 | 0 |
| walkforward | 4 | all | 83,922 | 0.156922 | 0.156922 | +2.7e-14 | 3.1e-11 | 0 |
| walkforward | 5 | 2018 | 41,694 | 0.154407 | 0.154407 | +3.6e-14 | 1.2e-11 | 0 |
| walkforward | 5 | 2019 | 42,228 | 0.160788 | 0.160788 | +2.5e-14 | 3.2e-11 | 0 |
| walkforward | 5 | all | 83,922 | 0.157618 | 0.157618 | +3.1e-14 | 3.2e-11 | 0 |
| walkforward | 6 | 2018 | 41,694 | 0.155717 | 0.155717 | +3.2e-14 | 1.9e-11 | 0 |
| walkforward | 6 | 2019 | 42,228 | 0.160905 | 0.160905 | +3.0e-14 | 3.0e-11 | 0 |
| walkforward | 6 | all | 83,922 | 0.158328 | 0.158328 | +3.1e-14 | 3.0e-11 | 0 |

## Other checks

- Races only in ModelLab / only in VarLab: 0 / 0; field size differs: 0; winner differs: 0.
- Fold columns unmatched: 0; column order differs: 0; kept/dropped differs: 0; iterations differ: 0; training races differ: 0.
- Coefficients, max abs difference: 2.1e-08; standardisation mean / sd, max relative difference: 0.0e+00 / 0.0e+00.
- E9-E13 fills: 13 columns (VarLab 13), max abs difference 0.0e+00, null counts differ in 0.
- `years.csv` (rounded to 1e-6), max difference: 4.9e-07.
- Fit times (s), step:train years: {'0:2018-2019': 1.3, '0:2017-2019': 0.6, '0:2017-2018': 0.6, '0:2017': 0.3, '2:2018-2019': 41.7, '2:2017-2019': 33.5, '2:2017-2018': 30.9, '2:2017': 11.4, '3:2018-2019': 51.6, '3:2017-2019': 47.9, '3:2017-2018': 42.8, '3:2017': 14.9, '4:2018-2019': 59.6, '4:2017-2019': 48.4, '4:2017-2018': 47.8, '4:2017': 17.4, '5:2018-2019': 77.6, '5:2017-2019': 58.7, '5:2017-2018': 56.2, '5:2017': 24.1, '6:2018-2019': 82.2, '6:2017-2019': 66.3, '6:2017-2018': 66.7, '6:2017': 24.4}.
