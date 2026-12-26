# VarLab's legacy ports, round 2: assessment

Made 2026-12-26 02:20 by `src/modellab/bench/ports2.py`. VarLab store 0.8 (built 2026-12-25T19:50:34.588567, DBLab build 53); 48 round-2 features (`feat.vsm_short` 36, `feat.beh_trn_s` 6, `feat.beh_rnr_s` 6); 111,656 benchmark races. The legacy columns are VarLabLegacy store 0.2's.

Base (the current best, `reports/past_prices.md`): step 6 without its four `vsm` columns, the 53 non-market ports and the 52 off-price columns (105 added columns). LightGBM as VarLab's benchmark (BENCHMARK.md section 9); panel 2017-2019 and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.

| Comparison | Cols added | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|---|
| block 1: market surprise, short decays | 36 | +0.0000 (-0.0004 to +0.0005) | 1/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 |
| legacy market_surprise theme | 18 | +0.0006 (+0.0001 to +0.0010) | 3/3 | +0.0004 (-0.0001 to +0.0010) | 2/2 |
| block 1 - legacy theme | 36 vs 18 | -0.0006 (-0.0010 to -0.0001) | 1/3 | -0.0010 (-0.0015 to -0.0004) | 0/2 |
| block 2: metres behind, short decays and sums | 12 | +0.0005 (-0.0000 to +0.0009) | 3/3 | -0.0003 (-0.0010 to +0.0003) | 1/2 |
| legacy metres_behind theme | 57 | -0.0000 (-0.0006 to +0.0005) | 1/3 | +0.0000 (-0.0006 to +0.0007) | 1/2 |
| block 2 - legacy theme | 12 vs 57 | +0.0005 (-0.0000 to +0.0010) | 3/3 | -0.0003 (-0.0011 to +0.0004) | 1/2 |
| blocks 1 and 2 | 48 | +0.0005 (+0.0001 to +0.0010) | 2/3 | -0.0000 (-0.0006 to +0.0006) | 1/2 |
| blocks 1 and 2 - block 2 | 48 vs 12 | +0.0001 (-0.0004 to +0.0005) | 2/3 | +0.0003 (-0.0003 to +0.0009) | 2/2 |

## Round-2 features that carry the trees (blocks 1 and 2 over the base)

| Feature | Share of the trees' gain |
|---|---|
| `trn_trk__behind_lnc__sum__hl7d` | 0.34% |
| `trn__behind_lnc__sum__hl7d` | 0.33% |
| `rnr_trk_dst__behind_lnc__mean__hl7d` | 0.31% |
| `trn_trk__behind_lnc__sum__hl14d` | 0.26% |
| `rnr_trk__behind_lnc__mean__hl7d` | 0.24% |
| `vsmv__trn_trp__res_win__hl30d` | 0.21% |
| `vsmv__trn_trk_dst__res_win__hl14d` | 0.20% |
| `trn__behind_lnc__sum__hl14d` | 0.19% |
| `vsmv__trn_trk_dst__res_win__hl7d` | 0.19% |
| `vsmv__trn_trk_dst__res_win__hl30d` | 0.19% |
| `vsmv__trn_trp__res_win__hl7d` | 0.19% |
| `vsmv__trn_trp__res_win__hl14d` | 0.18% |
