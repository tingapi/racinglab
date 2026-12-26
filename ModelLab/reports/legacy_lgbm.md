# Do VarLabLegacy's variables add value over VarLab's benchmark? (LightGBM)

Made 2026-12-26 07:56 by `modellab bench-legacy lgbm-run|lgbm-report` (src/modellab/bench/legacy.py). LightGBM as VarLab's benchmark (`reports/varlab_benchmark_lgbm.md`): Betfair start, VarLab's validation races, early stopping; legacy columns raw, NULL = missing, after the baseline's columns. Same races and folds as the clogit (`reports/legacy_assessment.md`), whose gains are repeated for comparison. Gains are nats per race over the LightGBM baseline; the interval is 95%.

## Over step 6

Baseline: panel 0.160317, walk-forward 0.160646.

| Block | Columns | LightGBM panel (95%) | Years | LightGBM walk-forward (95%) | Years | Clogit panel | Clogit walk-forward |
|---|---|---|---|---|---|---|---|
| ALL | 818 | +0.0021 (+0.0014 to +0.0028) | 3/3 | +0.0014 (+0.0005 to +0.0023) | 2/2 | +0.0004 | -0.0049 |
| COMBO | 12 | +0.0006 (+0.0002 to +0.0011) | 2/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 | +0.0009 | +0.0007 |
| top25_all | 25 | +0.0005 (-0.0001 to +0.0010) | 2/3 | -0.0000 (-0.0008 to +0.0007) | 1/2 | +0.0015 | +0.0010 |
| top50_all | 50 | +0.0014 (+0.0008 to +0.0020) | 3/3 | +0.0008 (+0.0000 to +0.0016) | 2/2 | +0.0021 | +0.0017 |
| legacy:competitor | 47 | +0.0003 (-0.0003 to +0.0008) | 1/3 | -0.0007 (-0.0014 to +0.0000) | 0/2 | +0.0002 | -0.0003 |
| legacy:days_since | 10 | -0.0001 (-0.0006 to +0.0003) | 1/3 | -0.0007 (-0.0013 to -0.0001) | 0/2 | +0.0000 | -0.0002 |
| legacy:delta | 23 | -0.0001 (-0.0006 to +0.0003) | 2/3 | -0.0007 (-0.0014 to -0.0001) | 0/2 | +0.0001 | -0.0001 |
| legacy:first_run | 1 | -0.0001 (-0.0005 to +0.0004) | 1/3 | -0.0006 (-0.0012 to -0.0001) | 0/2 | -0.0000 | +0.0000 |
| legacy:head_to_head | 9 | +0.0003 (-0.0002 to +0.0008) | 2/3 | -0.0012 (-0.0018 to -0.0006) | 0/2 | +0.0001 | -0.0001 |
| legacy:historic | 703 | +0.0017 (+0.0009 to +0.0024) | 3/3 | +0.0011 (+0.0002 to +0.0019) | 2/2 | -0.0003 | -0.0044 |
| legacy:matchup_ratings | 4 | +0.0002 (-0.0003 to +0.0006) | 2/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 | +0.0007 | +0.0005 |
| legacy:price_price_final | 11 | +0.0000 (-0.0004 to +0.0005) | 2/3 | -0.0005 (-0.0011 to +0.0000) | 0/2 | +0.0001 | -0.0000 |
| legacy:run_ratings | 8 | -0.0002 (-0.0007 to +0.0002) | 0/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 | +0.0003 | +0.0002 |
| legacy:trap_position | 2 | +0.0002 (-0.0002 to +0.0006) | 2/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 | +0.0000 | +0.0000 |
| theme:age | 20 | +0.0003 (-0.0001 to +0.0008) | 2/3 | -0.0002 (-0.0008 to +0.0004) | 1/2 |  |  |
| theme:comments | 104 | +0.0000 (-0.0004 to +0.0005) | 1/3 | -0.0003 (-0.0009 to +0.0004) | 0/2 |  |  |
| theme:early_pace | 44 | +0.0007 (+0.0002 to +0.0013) | 2/3 | +0.0003 (-0.0004 to +0.0010) | 2/2 |  |  |
| theme:experience | 11 | +0.0001 (-0.0003 to +0.0005) | 2/3 | -0.0004 (-0.0010 to +0.0002) | 0/2 |  |  |
| theme:finishing | 102 | +0.0007 (+0.0001 to +0.0012) | 2/3 | +0.0000 (-0.0007 to +0.0007) | 1/2 |  |  |
| theme:head_to_head | 9 | +0.0003 (-0.0002 to +0.0008) | 2/3 | -0.0012 (-0.0018 to -0.0006) | 0/2 |  |  |
| theme:home_time | 24 | +0.0005 (+0.0001 to +0.0010) | 3/3 | -0.0000 (-0.0007 to +0.0006) | 1/2 |  |  |
| theme:layoff_changes | 26 | +0.0005 (+0.0000 to +0.0010) | 2/3 | -0.0008 (-0.0015 to -0.0001) | 0/2 |  |  |
| theme:market_surprise | 18 | +0.0002 (-0.0002 to +0.0007) | 1/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 |  |  |
| theme:matchup_ratings | 4 | +0.0002 (-0.0003 to +0.0006) | 2/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 |  |  |
| theme:metres_behind | 57 | +0.0002 (-0.0004 to +0.0007) | 2/3 | -0.0001 (-0.0008 to +0.0006) | 1/2 |  |  |
| theme:opponents_beaten | 47 | +0.0003 (-0.0003 to +0.0008) | 1/3 | -0.0007 (-0.0014 to +0.0000) | 0/2 |  |  |
| theme:position_change | 22 | +0.0001 (-0.0004 to +0.0005) | 2/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 |  |  |
| theme:price_history | 44 | -0.0003 (-0.0007 to +0.0002) | 1/3 | -0.0008 (-0.0015 to -0.0002) | 0/2 |  |  |
| theme:price_now | 11 | +0.0000 (-0.0004 to +0.0005) | 2/3 | -0.0005 (-0.0011 to +0.0000) | 0/2 |  |  |
| theme:race_shape | 5 | +0.0000 (-0.0004 to +0.0005) | 1/3 | -0.0002 (-0.0007 to +0.0004) | 0/2 |  |  |
| theme:race_value | 78 | +0.0003 (-0.0002 to +0.0008) | 2/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 |  |  |
| theme:run_ratings | 8 | -0.0002 (-0.0007 to +0.0002) | 0/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 |  |  |
| theme:run_time | 10 | -0.0002 (-0.0006 to +0.0002) | 1/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 |  |  |
| theme:speed_figures | 120 | +0.0000 (-0.0005 to +0.0005) | 1/3 | -0.0006 (-0.0012 to +0.0001) | 0/2 |  |  |
| theme:trap | 25 | -0.0002 (-0.0006 to +0.0003) | 1/3 | -0.0008 (-0.0014 to -0.0003) | 0/2 |  |  |
| theme:weight | 29 | +0.0003 (-0.0001 to +0.0008) | 2/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 |  |  |

With all 818 added, the legacy columns take 67.3% of the trees' gain (mean over the 4 fits). The 20 legacy columns with the largest share:

| Column | Family | Share of gain |
|---|---|---|
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:price_price_final | 0.69% |
| `hgr_rw7_mea_ru_nap` | legacy:historic | 0.58% |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.39% |
| `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed` | legacy:historic | 0.38% |
| `hr_rw7_mea_ru_nap` | legacy:historic | 0.37% |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | 0.36% |
| `hr_rw7_mea_ru_ctrcapawaytime` | legacy:historic | 0.31% |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_log` | legacy:price_price_final | 0.30% |
| `hkr_rw7_mea_ru_normcapmetresbehind` | legacy:historic | 0.29% |
| `hrr_rw120_mea_ru_floorspeed_diff` | legacy:head_to_head | 0.29% |
| `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp` | legacy:historic | 0.28% |
| `hr_rw7_sum_ru_ctrcapawaytime` | legacy:historic | 0.28% |
| `hdr_rw120_sum_ru_nfp` | legacy:historic | 0.27% |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.26% |
| `hr_rw7_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:historic | 0.26% |
| `hdkr_rw30_sum_ru_winner` | legacy:historic | 0.25% |
| `hr_rw120_mea_ru_weight_kg_delta` | legacy:delta | 0.24% |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | 0.24% |
| `hdr_rw7_mea_ru_lastrun_logdaysago` | legacy:historic | 0.24% |
| `hkt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | 0.24% |

## Over step 2

Baseline: panel 0.153757, walk-forward 0.154493.

| Block | Columns | LightGBM panel (95%) | Years | LightGBM walk-forward (95%) | Years | Clogit panel | Clogit walk-forward |
|---|---|---|---|---|---|---|---|
| ALL | 818 | +0.0046 (+0.0038 to +0.0054) | 3/3 | +0.0036 (+0.0027 to +0.0045) | 2/2 | +0.0026 | -0.0027 |
| COMBO | 12 | +0.0005 (+0.0001 to +0.0009) | 3/3 | +0.0000 (-0.0005 to +0.0005) | 1/2 | +0.0009 | +0.0007 |
| top25_all | 25 | +0.0024 (+0.0019 to +0.0029) | 3/3 | +0.0016 (+0.0010 to +0.0023) | 2/2 | +0.0022 | +0.0013 |
| top50_all | 50 | +0.0026 (+0.0020 to +0.0032) | 3/3 | +0.0019 (+0.0011 to +0.0027) | 2/2 | +0.0026 | +0.0016 |
| legacy:competitor | 47 | +0.0003 (-0.0001 to +0.0007) | 2/3 | +0.0001 (-0.0005 to +0.0006) | 1/2 | +0.0003 | -0.0003 |
| legacy:days_since | 10 | +0.0003 (-0.0001 to +0.0006) | 2/3 | +0.0003 (-0.0001 to +0.0008) | 2/2 | +0.0003 | -0.0001 |
| legacy:delta | 23 | +0.0007 (+0.0003 to +0.0012) | 3/3 | -0.0001 (-0.0007 to +0.0004) | 1/2 | +0.0005 | +0.0004 |
| legacy:first_run | 1 | +0.0002 (-0.0002 to +0.0005) | 2/3 | -0.0012 (-0.0018 to -0.0007) | 0/2 | +0.0000 | +0.0001 |
| legacy:head_to_head | 9 | +0.0002 (-0.0002 to +0.0005) | 2/3 | +0.0001 (-0.0004 to +0.0005) | 1/2 | +0.0001 | -0.0000 |
| legacy:historic | 703 | +0.0028 (+0.0021 to +0.0035) | 3/3 | +0.0025 (+0.0017 to +0.0034) | 2/2 | +0.0014 | -0.0026 |
| legacy:matchup_ratings | 4 | +0.0002 (-0.0002 to +0.0005) | 2/3 | +0.0004 (-0.0001 to +0.0008) | 1/2 | +0.0005 | +0.0004 |
| legacy:price_price_final | 11 | -0.0001 (-0.0004 to +0.0003) | 1/3 | -0.0001 (-0.0005 to +0.0003) | 0/2 | +0.0001 | +0.0001 |
| legacy:run_ratings | 8 | +0.0003 (-0.0001 to +0.0006) | 2/3 | -0.0000 (-0.0005 to +0.0004) | 1/2 | +0.0004 | +0.0004 |
| legacy:trap_position | 2 | -0.0005 (-0.0009 to -0.0001) | 1/3 | -0.0003 (-0.0007 to +0.0002) | 1/2 | +0.0000 | +0.0001 |

With all 818 added, the legacy columns take 77.4% of the trees' gain (mean over the 4 fits). The 20 legacy columns with the largest share:

| Column | Family | Share of gain |
|---|---|---|
| `hr_rw120_sum_ru_weight_kg_delta` | legacy:delta | 0.75% |
| `hr_rw120_mea_ru_weight_kg_delta` | legacy:delta | 0.53% |
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:price_price_final | 0.51% |
| `hgr_rw7_mea_ru_nap` | legacy:historic | 0.47% |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.38% |
| `hrr_rw120_mea_ru_floorspeed_diff` | legacy:head_to_head | 0.33% |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | 0.32% |
| `hr_rw7_sum_ru_weight_kg_delta` | legacy:delta | 0.32% |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | 0.32% |
| `hr_rw30_mea_ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_plus_ky_mea_hr_rw30_mea_ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_minus_ky_mea_ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_rank_norm` | legacy:historic | 0.31% |
| `hr_rw7_mea_ru_ctrcapawaytime` | legacy:historic | 0.30% |
| `hr_rw7_mea_hr_rw30_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_comp` | legacy:competitor | 0.30% |
| `hdgkp_rw120_mea_ru_ctrcapawaytime` | legacy:historic | 0.30% |
| `hpr_rw120_mea_ru_countpositionchange` | legacy:historic | 0.29% |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | 0.29% |
| `hkr_rw7_mea_ru_normcapmetresbehind` | legacy:historic | 0.28% |
| `hm_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | 0.28% |
| `hrr_rw120_sum_ru_floorspeed_diff` | legacy:head_to_head | 0.28% |
| `hdr_rw7_mea_ru_lastrun_logdaysago` | legacy:historic | 0.28% |
| `hr_rw7_mea_ru_nap` | legacy:historic | 0.27% |

