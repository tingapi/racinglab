# VarLab's short-decay Massey ratings (`feat.massey_s`): assessment

Made 2026-12-26 02:20 by `src/modellab/bench/massey.py`. VarLab store 0.8 (built 2026-12-25T19:50:34.588567, DBLab build 53); 6 features; 111,656 benchmark races. Legacy columns: VarLabLegacy store 0.2.

Base: the current best (step 6 without its four `vsm` columns, the 53 non-market ports, the 52 off-price columns) + round-2 block 2 (117 added columns). LightGBM as VarLab's benchmark (BENCHMARK.md section 9); panel 2017-2019 and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.

Coverage on the benchmark rows: `massey_s__bhd__hl7d` 96.2%, `massey_s__bhd__hl90d` 98.4%, `massey_s__meetings__hl7d` 100.0%, `massey_s__meetings__hl90d` 100.0%, `massey_s__nfp__hl7d` 96.2%, `massey_s__nfp__hl90d` 98.4%.

| Comparison | Cols added | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|---|
| all six massey_s | 6 | +0.0002 (-0.0003 to +0.0007) | 2/3 | +0.0009 (+0.0003 to +0.0015) | 2/2 |
| 7-day three | 3 | -0.0001 (-0.0006 to +0.0004) | 2/3 | +0.0003 (-0.0003 to +0.0010) | 2/2 |
| 90-day three | 3 | -0.0002 (-0.0006 to +0.0003) | 1/3 | +0.0003 (-0.0003 to +0.0009) | 1/2 |
| legacy matchup_ratings theme | 4 | -0.0001 (-0.0006 to +0.0003) | 1/3 | +0.0003 (-0.0003 to +0.0009) | 1/2 |
| legacy run_ratings theme | 8 | -0.0006 (-0.0011 to -0.0002) | 0/3 | -0.0001 (-0.0007 to +0.0005) | 1/2 |
| massey_s - legacy matchup theme | 6 vs 4 | +0.0003 (-0.0002 to +0.0008) | 2/3 | +0.0006 (-0.0000 to +0.0012) | 2/2 |
| legacy matchup theme over massey_s | 10 vs 6 | -0.0004 (-0.0009 to +0.0001) | 0/3 | +0.0000 (-0.0005 to +0.0006) | 1/2 |

## Share of the trees' gain (all six over the base)

| Feature | Share |
|---|---|
| `massey_s__meetings__hl7d` | 0.81% |
| `massey_s__bhd__hl7d` | 0.42% |
| `massey_s__nfp__hl7d` | 0.29% |
| `massey_s__nfp__hl90d` | 0.22% |
| `massey_s__meetings__hl90d` | 0.22% |
| `massey_s__bhd__hl90d` | 0.16% |
