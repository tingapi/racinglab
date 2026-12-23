# VarLab's ports of the legacy ideas: assessment

Made 2026-12-23 16:49 by `src/modellab/bench/ports.py`. VarLab store 0.4 (built 2026-12-23T12:21:37.348740, DBLab contract 2.3, build 48); 71 port features (VarLab DECISIONS 2026-12-23, E20). Benchmark rows of store 0.4 (111,656 races); the VarLabLegacy columns are store 0.1's, mapped onto them by race and runner.

LightGBM as VarLab's benchmark (BENCHMARK.md section 9) over step 6; panel 2017-2019 (leave one year out) and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.

| Comparison | Cols | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|---|
| age: port over step 6 | 7 | +0.0001 (-0.0003 to +0.0006) | 2/3 | +0.0004 (-0.0001 to +0.0010) | 2/2 |
| age: legacy theme over step 6 | 20 | +0.0006 (+0.0002 to +0.0011) | 3/3 | +0.0005 (-0.0000 to +0.0011) | 2/2 |
| age: port - legacy theme | 7 | -0.0005 (-0.0010 to -0.0000) | 0/3 | -0.0001 (-0.0007 to +0.0004) | 1/2 |
| early: port over step 6 | 13 | +0.0001 (-0.0003 to +0.0006) | 1/3 | +0.0008 (+0.0002 to +0.0014) | 2/2 |
| early: legacy theme over step 6 | 44 | -0.0002 (-0.0007 to +0.0003) | 1/3 | +0.0005 (-0.0001 to +0.0011) | 2/2 |
| early: port - legacy theme | 13 | +0.0003 (-0.0002 to +0.0008) | 3/3 | +0.0004 (-0.0003 to +0.0010) | 2/2 |
| market: port over step 6 | 18 | +0.0001 (-0.0004 to +0.0005) | 1/3 | +0.0007 (+0.0001 to +0.0012) | 2/2 |
| market: legacy theme over step 6 | 18 | +0.0000 (-0.0004 to +0.0005) | 2/3 | +0.0001 (-0.0005 to +0.0008) | 1/2 |
| market: port - legacy theme | 18 | +0.0000 (-0.0004 to +0.0004) | 2/3 | +0.0005 (-0.0000 to +0.0010) | 2/2 |
| behind: port over step 6 | 20 | +0.0000 (-0.0004 to +0.0005) | 2/3 | +0.0004 (-0.0002 to +0.0009) | 2/2 |
| behind: legacy theme over step 6 | 57 | -0.0000 (-0.0006 to +0.0005) | 2/3 | +0.0001 (-0.0006 to +0.0007) | 1/2 |
| behind: port - legacy theme | 20 | +0.0001 (-0.0005 to +0.0006) | 2/3 | +0.0003 (-0.0004 to +0.0010) | 2/2 |
| home: port over step 6 | 13 | -0.0002 (-0.0007 to +0.0002) | 1/3 | +0.0001 (-0.0004 to +0.0006) | 2/2 |
| home: legacy theme over step 6 | 24 | +0.0002 (-0.0003 to +0.0006) | 2/3 | +0.0002 (-0.0004 to +0.0008) | 2/2 |
| home: port - legacy theme | 13 | -0.0004 (-0.0009 to +0.0000) | 0/3 | -0.0001 (-0.0007 to +0.0004) | 0/2 |
| all ports over step 6 | 71 | +0.0009 (+0.0004 to +0.0015) | 3/3 | +0.0005 (-0.0002 to +0.0012) | 2/2 |
| all 818 legacy over step 6 | 818 | +0.0010 (+0.0003 to +0.0017) | 2/3 | +0.0014 (+0.0005 to +0.0022) | 2/2 |
| all ports - all legacy | 71 | -0.0001 (-0.0008 to +0.0007) | 1/3 | -0.0009 (-0.0018 to +0.0000) | 0/2 |
| ports + legacy over step 6 | 889 | +0.0019 (+0.0012 to +0.0027) | 3/3 | +0.0016 (+0.0008 to +0.0024) | 2/2 |
| legacy over step 6 + ports | 889 | +0.0010 (+0.0003 to +0.0017) | 3/3 | +0.0012 (+0.0003 to +0.0020) | 2/2 |

**Share of the legacy gain the ports recover:** panel 94%, walkforward 34%.

## The ports that carry the trees (all ports over step 6)

| Feature | Share of the trees' gain |
|---|---|
| `rnr__early_rel__mean__hl7d` | 0.59% |
| `rnr_grd__early_nr__mean__hl7d` | 0.51% |
| `trn_trk__behind_lnc__mean__hl7d` | 0.48% |
| `age__first_trk_dst` | 0.48% |
| `rnr__late_rel__mean__hl7d` | 0.45% |
| `trn__behind_lnc__mean__hl7d` | 0.42% |
| `age__vs_med` | 0.39% |
| `rnr__early_nr__mean__hl7d` | 0.38% |
| `trn_trk__behind_lnc__mean__hl14d` | 0.38% |
| `rnr_trk__early_nr__mean__hl7d` | 0.35% |
| `age__years` | 0.32% |
| `vsmv__rnr_trk_dst__res_win__hl365d` | 0.31% |
| `age__first_trk` | 0.30% |
| `rnr_grd__early_nr__mean__hl30d` | 0.29% |
| `vsmv__trn_trk_dst__res_win__all` | 0.28% |

## Reading (2026-12-23)

- **Baseline first:** ModelLab's step 6 matches VarLab's store-0.4 benchmark: clogit MATCH (coefficients within
  1.4e-8), LightGBM race by race within 2.2e-11 (store 0.2's one 2-ulp race no longer occurs).
- **Store 0.4 made step 6 stronger, so the legacy gain is smaller:** all 818 legacy columns now add +0.0010 panel and
  +0.0014 walk-forward (store 0.2: +0.0018 / +0.0016; 608 crossed-market races fewer, so not exactly comparable).
- **All 71 ports add +0.0009 on the panel (3/3 years, interval above zero): 94% of the legacy gain with 9% of the
  columns.** Walk-forward they add +0.0005 (2/2 years, interval includes zero), 34% of legacy's +0.0014.
- **Ports and legacy are complementary, not substitutes:** together +0.0019 panel / +0.0016 walk-forward; the legacy
  columns still add +0.0010 / +0.0012 over step 6 + ports. So much of the legacy value is in ideas not yet ported.
- **Per idea, against its own legacy theme:** early pace (+0.0003 panel 3/3, +0.0004 walk-forward 2/2), market
  surprise (+0.0000 / +0.0005) and metres behind (+0.0001 / +0.0003) match or beat their legacy themes. **Age** is
  short of its theme on the panel (-0.0005, 0/3, interval at zero; walk-forward -0.0001) and **home pace** too
  (-0.0004 panel, 0/3; -0.0001 walk-forward). Each single block is small and noisy (intervals of about +-0.0005).
- **Short half-lives carry the trees:** 7 of the top 10 port features are 7-day decays (early, late, the trainer x
  track behind measure), with age at first track-distance run and age against the race median.
