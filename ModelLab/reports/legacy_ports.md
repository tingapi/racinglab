# VarLab's ports of the legacy ideas: assessment

Made 2026-12-26 02:17 by `src/modellab/bench/ports.py`. VarLab store 0.8 (built 2026-12-25T19:50:34.588567, DBLab contract 2.2, build 53); 71 port features (VarLab DECISIONS 2026-12-23, E20). Benchmark rows (111,656 races); the VarLabLegacy columns are store 0.2's, joined by race and runner.

LightGBM as VarLab's benchmark (BENCHMARK.md section 9) over step 6; panel 2017-2019 (leave one year out) and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.

| Comparison | Cols | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|---|
| age: port over step 6 | 7 | +0.0002 (-0.0003 to +0.0007) | 2/3 | -0.0006 (-0.0012 to +0.0000) | 0/2 |
| age: legacy theme over step 6 | 20 | +0.0003 (-0.0001 to +0.0008) | 2/3 | -0.0002 (-0.0008 to +0.0004) | 1/2 |
| age: port - legacy theme | 7 | -0.0001 (-0.0006 to +0.0004) | 1/3 | -0.0003 (-0.0009 to +0.0003) | 1/2 |
| early: port over step 6 | 13 | +0.0003 (-0.0001 to +0.0008) | 2/3 | -0.0005 (-0.0012 to +0.0001) | 0/2 |
| early: legacy theme over step 6 | 44 | +0.0007 (+0.0002 to +0.0013) | 2/3 | +0.0003 (-0.0004 to +0.0010) | 2/2 |
| early: port - legacy theme | 13 | -0.0004 (-0.0009 to +0.0001) | 1/3 | -0.0008 (-0.0015 to -0.0002) | 0/2 |
| market: port over step 6 | 18 | -0.0003 (-0.0007 to +0.0002) | 1/3 | -0.0007 (-0.0013 to -0.0001) | 0/2 |
| market: legacy theme over step 6 | 18 | +0.0002 (-0.0002 to +0.0007) | 1/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 |
| market: port - legacy theme | 18 | -0.0005 (-0.0009 to -0.0000) | 0/3 | -0.0003 (-0.0008 to +0.0002) | 1/2 |
| behind: port over step 6 | 20 | -0.0001 (-0.0006 to +0.0003) | 2/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 |
| behind: legacy theme over step 6 | 57 | +0.0002 (-0.0004 to +0.0007) | 2/3 | -0.0001 (-0.0008 to +0.0006) | 1/2 |
| behind: port - legacy theme | 20 | -0.0003 (-0.0008 to +0.0002) | 1/3 | -0.0004 (-0.0010 to +0.0003) | 0/2 |
| home: port over step 6 | 13 | +0.0001 (-0.0003 to +0.0006) | 2/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 |
| home: legacy theme over step 6 | 24 | +0.0005 (+0.0001 to +0.0010) | 3/3 | -0.0000 (-0.0007 to +0.0006) | 1/2 |
| home: port - legacy theme | 13 | -0.0004 (-0.0009 to +0.0000) | 1/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 |
| all ports over step 6 | 71 | +0.0008 (+0.0003 to +0.0013) | 3/3 | +0.0002 (-0.0005 to +0.0009) | 2/2 |
| all 818 legacy over step 6 | 818 | +0.0021 (+0.0014 to +0.0028) | 3/3 | +0.0014 (+0.0005 to +0.0023) | 2/2 |
| all ports - all legacy | 71 | -0.0013 (-0.0020 to -0.0006) | 0/3 | -0.0012 (-0.0020 to -0.0003) | 0/2 |
| ports + legacy over step 6 | 889 | +0.0023 (+0.0015 to +0.0030) | 3/3 | +0.0011 (+0.0002 to +0.0020) | 2/2 |
| legacy over step 6 + ports | 889 | +0.0015 (+0.0007 to +0.0022) | 3/3 | +0.0009 (+0.0001 to +0.0018) | 2/2 |

**Share of the legacy gain the ports recover:** panel 38%, walkforward 14%.

## The ports that carry the trees (all ports over step 6)

| Feature | Share of the trees' gain |
|---|---|
| `rnr__early_rel__mean__hl7d` | 0.59% |
| `rnr_grd__early_nr__mean__hl7d` | 0.55% |
| `rnr__late_rel__mean__hl7d` | 0.47% |
| `trn_trk__behind_lnc__mean__hl7d` | 0.44% |
| `trn__behind_lnc__mean__hl7d` | 0.43% |
| `age__first_trk_dst` | 0.42% |
| `age__first_trk` | 0.39% |
| `age__vs_med` | 0.38% |
| `rnr_trk__early_nr__mean__hl7d` | 0.37% |
| `age__years` | 0.36% |
| `trn_trk__behind_lnc__mean__hl14d` | 0.35% |
| `vsmv__trn_trp__res_win__all` | 0.34% |
| `vsmv__rnr_trk_dst__res_win__hl365d` | 0.31% |
| `rnr_trk__late_nr__mean__hl7d` | 0.30% |
| `vsmv__trn_trp__res_win__hl365d` | 0.30% |
