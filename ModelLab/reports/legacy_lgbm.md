# Do VarLabLegacy's variables add value over VarLab's benchmark? (LightGBM)

Made 2026-12-22 02:51 by `modellab bench-legacy lgbm-run|lgbm-report` (src/modellab/bench/legacy.py). LightGBM as VarLab's benchmark (`reports/varlab_benchmark_lgbm.md`): Betfair start, VarLab's validation races, early stopping; legacy columns raw, NULL = missing, after the baseline's columns. Same races and folds as the clogit (`reports/legacy_assessment.md`), whose gains are repeated for comparison. Gains are nats per race over the LightGBM baseline; the interval is 95%.

## Over step 6

Baseline: panel 0.160321, walk-forward 0.159803.

| Block | Columns | LightGBM panel (95%) | Years | LightGBM walk-forward (95%) | Years | Clogit panel | Clogit walk-forward |
|---|---|---|---|---|---|---|---|
| ALL | 818 | +0.0018 (+0.0010 to +0.0025) | 3/3 | +0.0016 (+0.0007 to +0.0024) | 2/2 | -0.0004 | -0.0059 |
| COMBO | 12 | +0.0000 (-0.0005 to +0.0005) | 2/3 | -0.0004 (-0.0010 to +0.0002) | 0/2 | +0.0009 | +0.0007 |
| top25_all | 25 | +0.0010 (+0.0004 to +0.0016) | 3/3 | +0.0006 (-0.0001 to +0.0012) | 2/2 | +0.0015 | +0.0010 |
| top50_all | 50 | +0.0013 (+0.0007 to +0.0019) | 3/3 | +0.0012 (+0.0005 to +0.0020) | 2/2 | +0.0021 | +0.0015 |
| legacy:competitor | 47 | +0.0003 (-0.0002 to +0.0008) | 1/3 | +0.0001 (-0.0005 to +0.0008) | 1/2 | +0.0002 | -0.0004 |
| legacy:days_since | 10 | +0.0000 (-0.0005 to +0.0005) | 1/3 | -0.0000 (-0.0006 to +0.0005) | 1/2 | +0.0000 | -0.0002 |
| legacy:delta | 23 | -0.0002 (-0.0006 to +0.0003) | 1/3 | -0.0004 (-0.0010 to +0.0002) | 0/2 | -0.0001 | -0.0003 |
| legacy:first_run | 1 | -0.0000 (-0.0005 to +0.0004) | 1/3 | -0.0003 (-0.0009 to +0.0002) | 0/2 | -0.0000 | +0.0000 |
| legacy:head_to_head | 9 | -0.0000 (-0.0005 to +0.0004) | 1/3 | -0.0001 (-0.0007 to +0.0004) | 1/2 | +0.0001 | -0.0001 |
| legacy:historic | 703 | +0.0019 (+0.0012 to +0.0026) | 3/3 | +0.0014 (+0.0006 to +0.0023) | 2/2 | -0.0010 | -0.0051 |
| legacy:matchup_ratings | 4 | +0.0002 (-0.0002 to +0.0007) | 1/3 | +0.0001 (-0.0004 to +0.0007) | 1/2 | +0.0007 | +0.0006 |
| legacy:price_price_final | 11 | -0.0000 (-0.0005 to +0.0004) | 1/3 | -0.0001 (-0.0006 to +0.0004) | 1/2 | +0.0001 | -0.0000 |
| legacy:run_ratings | 8 | -0.0001 (-0.0006 to +0.0004) | 1/3 | +0.0002 (-0.0003 to +0.0008) | 2/2 | +0.0003 | +0.0002 |
| legacy:trap_position | 2 | -0.0004 (-0.0009 to +0.0001) | 1/3 | -0.0006 (-0.0012 to -0.0000) | 0/2 | +0.0000 | +0.0000 |

With all 818 added, the legacy columns take 67.7% of the trees' gain (mean over the 4 fits). The 20 legacy columns with the largest share:

| Column | Family | Share of gain |
|---|---|---|
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:price_price_final | 0.55% |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | 0.43% |
| `hgr_rw7_mea_ru_nap` | legacy:historic | 0.41% |
| `hr_rw7_mea_ru_nap` | legacy:historic | 0.41% |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.36% |
| `hr_rw7_mea_ru_ctrcapawaytime` | legacy:historic | 0.35% |
| `hr_rw7_sum_ru_weight_kg_delta` | legacy:delta | 0.34% |
| `hkr_rw7_mea_ru_normcapmetresbehind` | legacy:historic | 0.31% |
| `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed` | legacy:historic | 0.30% |
| `hr_rw7_sum_ru_ctrcapawaytime` | legacy:historic | 0.26% |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_log` | legacy:price_price_final | 0.26% |
| `hr_rw120_mea_ru_weight_kg_delta` | legacy:delta | 0.24% |
| `hr_rw30_mea_ru_com_rai_ru_trap_higher_plus_hr_rw30_mea_ru_com_wid_ru_trap_lower` | legacy:historic | 0.24% |
| `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp` | legacy:historic | 0.24% |
| `hr_rw7_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:historic | 0.24% |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | 0.24% |
| `hdr_rw7_mea_ru_lastrun_logdaysago` | legacy:historic | 0.23% |
| `hrr_rw7_mea_ru_floorspeed_diff` | legacy:head_to_head | 0.23% |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.23% |
| `hdr_rw30_sum_ru_topthree` | legacy:historic | 0.23% |

## Over step 2

Baseline: panel 0.153832, walk-forward 0.154154.

| Block | Columns | LightGBM panel (95%) | Years | LightGBM walk-forward (95%) | Years | Clogit panel | Clogit walk-forward |
|---|---|---|---|---|---|---|---|
| ALL | 818 | +0.0042 (+0.0034 to +0.0049) | 3/3 | +0.0035 (+0.0026 to +0.0044) | 2/2 | +0.0014 | -0.0042 |
| COMBO | 12 | +0.0006 (+0.0001 to +0.0010) | 3/3 | +0.0003 (-0.0002 to +0.0007) | 2/2 | +0.0010 | +0.0008 |
| top25_all | 25 | +0.0015 (+0.0010 to +0.0020) | 3/3 | +0.0014 (+0.0008 to +0.0020) | 2/2 | +0.0020 | +0.0008 |
| top50_all | 50 | +0.0022 (+0.0016 to +0.0028) | 3/3 | +0.0015 (+0.0008 to +0.0022) | 2/2 | +0.0024 | +0.0011 |
| legacy:competitor | 47 | +0.0005 (+0.0000 to +0.0009) | 3/3 | +0.0006 (+0.0000 to +0.0011) | 2/2 | +0.0003 | -0.0005 |
| legacy:days_since | 10 | +0.0008 (+0.0004 to +0.0012) | 3/3 | +0.0004 (-0.0001 to +0.0010) | 2/2 | +0.0003 | -0.0001 |
| legacy:delta | 23 | +0.0009 (+0.0005 to +0.0014) | 3/3 | +0.0004 (-0.0002 to +0.0009) | 2/2 | +0.0001 | +0.0000 |
| legacy:first_run | 1 | -0.0001 (-0.0005 to +0.0002) | 1/3 | +0.0001 (-0.0004 to +0.0005) | 1/2 | +0.0000 | +0.0001 |
| legacy:head_to_head | 9 | +0.0005 (+0.0001 to +0.0009) | 3/3 | +0.0003 (-0.0001 to +0.0008) | 2/2 | +0.0000 | -0.0001 |
| legacy:historic | 703 | +0.0029 (+0.0022 to +0.0037) | 3/3 | +0.0024 (+0.0016 to +0.0032) | 2/2 | +0.0006 | -0.0036 |
| legacy:matchup_ratings | 4 | +0.0004 (+0.0000 to +0.0008) | 3/3 | +0.0004 (-0.0001 to +0.0008) | 2/2 | +0.0006 | +0.0004 |
| legacy:price_price_final | 11 | -0.0000 (-0.0004 to +0.0004) | 2/3 | -0.0001 (-0.0006 to +0.0003) | 1/2 | +0.0002 | +0.0001 |
| legacy:run_ratings | 8 | +0.0001 (-0.0003 to +0.0005) | 1/3 | -0.0001 (-0.0006 to +0.0004) | 1/2 | +0.0005 | +0.0004 |
| legacy:trap_position | 2 | -0.0000 (-0.0004 to +0.0004) | 1/3 | +0.0000 (-0.0005 to +0.0005) | 1/2 | +0.0001 | +0.0001 |

With all 818 added, the legacy columns take 78.3% of the trees' gain (mean over the 4 fits). The 20 legacy columns with the largest share:

| Column | Family | Share of gain |
|---|---|---|
| `hr_rw120_sum_ru_weight_kg_delta` | legacy:delta | 0.65% |
| `hr_rw120_mea_ru_weight_kg_delta` | legacy:delta | 0.45% |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | 0.38% |
| `hr_rw30_mea_ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_plus_ky_mea_hr_rw30_mea_ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_minus_ky_mea_ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_rank_norm` | legacy:historic | 0.38% |
| `hgr_rw7_mea_ru_nap` | legacy:historic | 0.37% |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.37% |
| `hr_rw7_mea_ru_nap` | legacy:historic | 0.34% |
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:price_price_final | 0.33% |
| `hdgkp_rw120_mea_ru_ctrcapawaytime` | legacy:historic | 0.33% |
| `hr_rw7_sum_ru_weight_kg_delta` | legacy:delta | 0.33% |
| `hkr_rw7_mea_ru_normcapmetresbehind` | legacy:historic | 0.31% |
| `hr_rw7_mea_ru_ctrcapawaytime` | legacy:historic | 0.30% |
| `hpr_rw120_mea_ru_countpositionchange` | legacy:historic | 0.29% |
| `hrr_rw7_mea_ru_floorspeed_diff` | legacy:head_to_head | 0.27% |
| `hr_rw7_mea_hr_rw30_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_comp` | legacy:competitor | 0.27% |
| `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_rank_norm` | legacy:historic | 0.27% |
| `hr_rw30_mea_ru_com_rai_ru_trap_higher_plus_hr_rw30_mea_ru_com_wid_ru_trap_lower` | legacy:historic | 0.27% |
| `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp` | legacy:historic | 0.26% |
| `hpr_rw120_mea_ra_exc_one_inc_liv_win_pool` | legacy:historic | 0.26% |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.26% |

