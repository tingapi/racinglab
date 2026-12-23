# Porting list: which VarLabLegacy ideas are worth porting to VarLab

Made 2026-12-22 13:56 by `modellab bench-porting` (src/modellab/bench/porting.py). Store 0.2 benchmark rows; baseline step 6 (the full non-complex VarLab set), LightGBM as VarLab's benchmark; panel and walk-forward as `reports/legacy_lgbm.md`.

Each legacy column is assigned to one idea (theme) from its family and measure (`outputs/legacy_porting/themes.csv`). Columns:

- **LightGBM gain**: step 6 + only that theme's legacy columns, nats per race over step 6 (95%), years better.
- **Share**: the theme's share of the trees' gain when all 818 legacy columns are added (mean of 4 fits); **low-R^2 share**: the part of it from columns VarLab's catalog explains less than half of.
- **Picks**: in-fold top-50 selections over step 6 (column x fold, out of 200).
- **Best single**: the theme's best clogit single variable over step 6 (panel).
- **R^2 median**: within-race R^2 of the theme's columns on all 1,671 VarLab features (1 = VarLab has it).

## Themes, ranked by LightGBM gain over step 6

| Theme | Cols | LightGBM panel (95%) | Years | Walk-forward (95%) | Years | Share | Low-R^2 share | Picks | Best single | R^2 median |
|---|---|---|---|---|---|---|---|---|---|---|
| early_pace | 44.0 | +0.0007 (+0.0001 to +0.0012) | 3/3 | +0.0005 (-0.0001 to +0.0012) | 2/2 | 5.2% | 1.2% | 16.0 | +0.00015 | 0.63 |
| age | 20.0 | +0.0006 (+0.0001 to +0.0011) | 2/3 | +0.0003 (-0.0003 to +0.0009) | 2/2 | 1.9% | 0.8% | 38.0 | +0.00016 | 0.56 |
| market_surprise | 18.0 | +0.0005 (+0.0000 to +0.0010) | 2/3 | +0.0001 (-0.0005 to +0.0007) | 1/2 | 2.5% | 1.5% | 12.0 | +0.00017 | 0.42 |
| metres_behind | 57.0 | +0.0005 (-0.0000 to +0.0011) | 3/3 | +0.0006 (-0.0000 to +0.0012) | 2/2 | 5.4% | 2.5% | 23.0 | +0.00014 | 0.49 |
| finishing | 102.0 | +0.0005 (-0.0001 to +0.0011) | 3/3 | -0.0001 (-0.0008 to +0.0006) | 1/2 | 8.9% | 3.8% | 11.0 | +0.00007 | 0.55 |
| home_time | 24.0 | +0.0004 (-0.0001 to +0.0009) | 2/3 | +0.0001 (-0.0005 to +0.0007) | 1/2 | 2.1% | 1.3% | 2.0 | +0.00006 | 0.43 |
| opponents_beaten | 47.0 | +0.0003 (-0.0002 to +0.0008) | 1/3 | +0.0001 (-0.0005 to +0.0008) | 1/2 | 4.0% | 2.7% | 5.0 | +0.00006 | 0.47 |
| race_value | 78.0 | +0.0002 (-0.0003 to +0.0008) | 3/3 | -0.0000 (-0.0007 to +0.0006) | 1/2 | 6.1% | 4.8% | 7.0 | +0.00004 | 0.27 |
| matchup_ratings | 4.0 | +0.0002 (-0.0002 to +0.0007) | 1/3 | +0.0001 (-0.0004 to +0.0007) | 1/2 | 0.2% | 0.0% | 8.0 | +0.00025 | 0.76 |
| layoff_changes | 26.0 | +0.0002 (-0.0003 to +0.0007) | 2/3 | +0.0001 (-0.0005 to +0.0006) | 1/2 | 1.9% | 0.8% | 2.0 | +0.00003 | 0.57 |
| experience | 11.0 | +0.0001 (-0.0003 to +0.0006) | 3/3 | +0.0002 (-0.0004 to +0.0007) | 2/2 | 0.9% | 0.0% | 3.0 | +0.00005 | 0.87 |
| run_time | 10.0 | +0.0001 (-0.0004 to +0.0006) | 1/3 | -0.0001 (-0.0007 to +0.0005) | 0/2 | 0.6% | 0.3% | 0.0 | +0.00004 | 0.24 |
| race_shape | 5.0 | +0.0001 (-0.0004 to +0.0005) | 1/3 | -0.0001 (-0.0007 to +0.0004) | 0/2 | 0.2% | 0.1% | 0.0 | +0.00006 | 0.25 |
| price_now | 11.0 | -0.0000 (-0.0005 to +0.0004) | 1/3 | -0.0001 (-0.0006 to +0.0004) | 1/2 | 1.2% | 0.1% | 0.0 | +0.00002 | 0.66 |
| trap | 25.0 | -0.0000 (-0.0005 to +0.0005) | 2/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 | 1.4% | 0.6% | 0.0 | +0.00002 | 0.72 |
| speed_figures | 120.0 | -0.0000 (-0.0006 to +0.0005) | 1/3 | -0.0003 (-0.0009 to +0.0004) | 1/2 | 7.4% | 4.7% | 38.0 | +0.00011 | 0.38 |
| head_to_head | 9.0 | -0.0000 (-0.0005 to +0.0004) | 1/3 | -0.0001 (-0.0007 to +0.0004) | 1/2 | 1.2% | 0.4% | 15.0 | +0.00010 | 0.58 |
| price_history | 44.0 | -0.0001 (-0.0006 to +0.0004) | 1/3 | -0.0003 (-0.0009 to +0.0003) | 1/2 | 4.1% | 2.2% | 0.0 | +0.00003 | 0.47 |
| comments | 104.0 | -0.0001 (-0.0007 to +0.0004) | 1/3 | -0.0003 (-0.0009 to +0.0003) | 1/2 | 7.0% | 3.8% | 7.0 | +0.00008 | 0.49 |
| run_ratings | 8.0 | -0.0001 (-0.0006 to +0.0004) | 1/3 | +0.0002 (-0.0003 to +0.0008) | 2/2 | 0.8% | 0.6% | 4.0 | +0.00009 | 0.45 |
| position_change | 22.0 | -0.0002 (-0.0007 to +0.0003) | 1/3 | -0.0001 (-0.0007 to +0.0006) | 1/2 | 2.3% | 1.8% | 9.0 | +0.00011 | 0.27 |
| weight | 29.0 | -0.0003 (-0.0008 to +0.0002) | 1/3 | -0.0009 (-0.0016 to -0.0003) | 0/2 | 2.5% | 2.4% | 0.0 | +0.00002 | 0.17 |

## The strongest columns of each theme

By LightGBM gain share (all 818 over step 6). Key letters as the legacy grammar writes them; `rw<n>` is the window in days (`rw0` = all history).

### early_pace

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hgr_rw7_mea_ru_nap` | 0.41% | +0.00010 | 4 | 0.80 | `rnr_grd__early_rel__mean__hl30d` (-0.79) |
| `hr_rw7_mea_ru_nap` | 0.41% | +0.00004 | 1 | 0.88 | `rnr_trk_dst__early_rel__mean__hl30d` (-0.80) |
| `hr_rw7_mea_ru_ctrcapawaytime` | 0.35% | +0.00000 | 0 | 0.75 | `lst1__early_rel` (+0.75) |
| `hr_rw7_sum_ru_ctrcapawaytime` | 0.26% | +0.00001 | 0 | 0.77 | `rnr__early_rel__mean__hl30d` (+0.77) |
| `hdgkp_rw120_mea_ru_ctrcapawaytime` | 0.23% | -0.00000 | 0 | 0.54 | `trk_dst_grd_trp__early_rel__off__hl365d` (+0.69) |
| `hgr_rw30_mea_ru_ctrcapawaytime` | 0.17% | +0.00005 | 0 | 0.70 | `rnr_grd__early_rel__mean__hl30d` (+0.77) |

### age

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hdkpr_rw0_min_ru_act_runnerage` | 0.17% | +0.00014 | 4 | 0.49 | `bys__n_runs` (+0.28) |
| `hgpr_rw120_mea_ru_nrap` | 0.16% | +0.00009 | 3 | 0.57 | `bys__n_runs` (-0.64) |
| `hdkr_rw0_min_ru_act_runnerage` | 0.16% | +0.00016 | 4 | 0.54 | `rnr_trl__run__n__all` (+0.24) |
| `hkpr_rw120_mea_ru_nrap` | 0.14% | +0.00011 | 4 | 0.63 | `bys__n_runs` (-0.67) |
| `hkr_rw0_max_ru_dog_born_month_id` | 0.12% | +0.00007 | 4 | 0.81 | `bys__n_runs` (-0.81) |
| `hdm_rw0_min_ru_act_runnerage` | 0.12% | +0.00016 | 4 | 0.36 | `dam__run__n__hl120d` (-0.20) |

### market_surprise

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | 0.24% | +0.00012 | 3 | 0.44 | `trn__win__mean__hl14d` (+0.51) |
| `hkt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.20% | +0.00004 | 0 | 0.53 | `vsm__trn__res_win__hl120d` (+0.53) |
| `hdr_rw30_mea_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.19% | +0.00001 | 0 | 0.77 | `vsm__rnr__res_win__hl4r` (+0.77) |
| `hdr_rw7_mea_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.17% | +0.00000 | 0 | 0.72 | `vsm__rnr__res_win__hl4r` (+0.68) |
| `hpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.16% | +0.00007 | 1 | 0.19 | `vsm__trn__res_win__hl120d` (+0.26) |
| `hgpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.16% | +0.00008 | 1 | 0.13 | `vsm__rnr__res_win__hl4r` (+0.18) |

### metres_behind

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | 0.36% | +0.00014 | 4 | 0.63 | `trn__nfp__mean__hl14d` (-0.68) |
| `hkr_rw7_mea_ru_normcapmetresbehind` | 0.31% | +0.00006 | 1 | 0.62 | `rnr_trk_dst__nfp__mean__hl2r` (-0.68) |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | 0.23% | +0.00009 | 2 | 0.67 | `trn__nfp__mean__hl14d` (-0.71) |
| `hkpr_rw7_sum_ru_normcapmetresbehind` | 0.17% | +0.00002 | 0 | 0.64 | `rnr_trp__run__n__hl30d` (+0.48) |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | 0.16% | +0.00010 | 4 | 0.49 | `trn__nfp__mean__hl14d` (-0.60) |
| `ht_rw0_max_ra_med_ru_capmetresbehind` | 0.15% | +0.00002 | 0 | 0.08 | `btf__ae_win_sd` (-0.15) |

### finishing

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp` | 0.24% | -0.00001 | 0 | 0.46 | `rnr_trk__run__n__hl120d` (-0.46) |
| `hdr_rw30_sum_ru_topthree` | 0.23% | +0.00001 | 0 | 0.96 | `rnr_trk_dst__run__n__hl30d` (+0.69) |
| `hs_rw120_mea_ru_topthree` | 0.20% | +0.00006 | 0 | 0.93 | `sir__top3__mean__hl120d` (+0.96) |
| `hdkr_rw30_sum_ru_winner` | 0.20% | +0.00002 | 0 | 0.94 | `rnr_trk_dst__win__mean__hl30d` (+0.79) |
| `hdr_rw120_sum_ru_nfp` | 0.18% | +0.00001 | 0 | 0.90 | `rnr__nfp__mean__hl120d` (+0.80) |
| `hdkr_rw30_mea_ru_winner` | 0.17% | +0.00001 | 0 | 0.94 | `rnr_trk_dst__win__mean__hl30d` (+0.91) |

### home_time

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hgr_rw7_sum_ru_ctrcaphometime` | 0.21% | +0.00002 | 1 | 0.73 | `trf_z__lst1__late_rel` (+0.68) |
| `hgpt_rw120_mea_ru_ctrcaphometime` | 0.15% | +0.00002 | 0 | 0.26 | `trn__nfp__mean__hl120d` (-0.28) |
| `hkt_rw7_sum_ru_ctrcaphometime` | 0.14% | +0.00006 | 0 | 0.47 | `trn__nfp__mean__hl14d` (-0.57) |
| `hdm_rw120_mea_ru_ctrcaphometime` | 0.12% | +0.00001 | 0 | 0.59 | `trf_z__rnr_trk_dst__late_rel__mean__all` (+0.59) |
| `hr_rw7_sum_ru_nhp` | 0.12% | +0.00002 | 0 | 0.78 | `trf_z__lst1__late_rel` (-0.70) |
| `hgt_rw120_sum_ru_ctrcaphometime` | 0.11% | +0.00001 | 0 | 0.39 | `trn__nfp__mean__hl120d` (-0.47) |

### opponents_beaten

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw7_mea_hr_rw30_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_comp` | 0.21% | +0.00006 | 1 | 0.12 | `trf_dm__mup__opp_rating__mean__hl120d` (+0.16) |
| `hr_rw120_sum_hr_rw30_mea_ru_nap_beat` | 0.17% | +0.00004 | 0 | 0.39 | `cc__dst_vs_usual` (+0.28) |
| `hr_rw7_mea_hr_logadj_hr_rw30_sum_ru_winner_by_ra_exc_one_inc_liv_win_pool_comp` | 0.16% | -0.00000 | 0 | 0.13 | `cc__grd_step3` (-0.20) |
| `hr_rw30_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_beat` | 0.16% | -0.00002 | 0 | 0.23 | `vsm__rnr__nfp_vs_mkt__hl4r` (+0.30) |
| `hr_rw0_max_ru_act_runnerage_beat` | 0.14% | +0.00001 | 0 | 0.46 | `br__tr_any__sd` (-0.53) |
| `hr_rw120_sum_ht_rw120_mea_ru_nfp_beat` | 0.14% | +0.00004 | 1 | 0.48 | `mup__opp_rating_beaten__mean__hl120d` (+0.49) |

### race_value

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hgpt_rw7_mea_ra_exc_one_inc_liv_win_pool` | 0.21% | -0.00000 | 0 | 0.02 | `oth_trn_trk__speed_par__mean__hl120d` (+0.05) |
| `hpr_rw120_mea_ra_exc_one_inc_liv_win_pool` | 0.20% | +0.00001 | 0 | 0.09 | `prk__pagerank_pg` (+0.13) |
| `hgpr_rw7_sum_ra_prize_total_stated` | 0.18% | +0.00000 | 0 | 0.48 | `rnr_trp__run__n__hl30d` (+0.50) |
| `hr_rw7_mea_ru_winner_by_ra_prize_total_stated` | 0.17% | +0.00000 | 0 | 0.50 | `rnr__win__mean__hl30d` (+0.59) |
| `hdkr_logadj_hdkr_rw30_sum_ru_winner_by_ra_prize_total_stated` | 0.16% | +0.00002 | 0 | 0.87 | `rnr_trk_dst__win__mean__hl30d` (+0.62) |
| `hgr_rw7_sum_ra_exc_one_inc_liv_win_pool` | 0.15% | +0.00000 | 0 | 0.35 | `rnr_grd__run__n__hl30d` (+0.35) |

### matchup_ratings

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | 0.11% | +0.00025 | 4 | 0.67 | `rnr_trk_dst__speed_par__mean__hl30d` (-0.55) |
| `hr_rw7_matchuprate_ru_nfp` | 0.06% | +0.00018 | 4 | 0.74 | `rnr_grd__nfp__mean__hl30d` (+0.64) |
| `hr_rw90_matchuprate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.03% | +0.00002 | 0 | 0.78 | `trf_dm__vsm__rnr__lnpn__hl4r` (+0.63) |
| `hr_rw90_matchuprate_ru_logcapmetresbehind` | 0.02% | +0.00001 | 0 | 0.91 | `trf_dm__massey__speed_par` (-0.86) |

### layoff_changes

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hdr_rw7_mea_ru_lastrun_logdaysago` | 0.23% | -0.00001 | 0 | 0.75 | `gap__1_2` (+0.74) |
| `hdkpr_rw0_max_ru_lastrun_logdaysago` | 0.21% | +0.00002 | 2 | 0.37 | `rnr_trk_dst_trp__run__n__all` (+0.34) |
| `hdpr_rw30_mea_ru_lastrun_logdaysago` | 0.16% | +0.00001 | 0 | 0.40 | `rnr_any__run__n__hl30d` (-0.42) |
| `ru_lastrun_runnerweight` | 0.16% | +0.00001 | 0 | 0.20 | `br__break_slow__ae` (+0.20) |
| `hr_rw120_mea_ru_lastrun_logdaysago` | 0.15% | -0.00000 | 0 | 0.69 | `rnr_any__run__n__hl30d` (-0.54) |
| `hr_rw7_sum_ru_lastrun_logdaysago` | 0.14% | +0.00000 | 0 | 0.84 | `bys__sd_post` (-0.60) |

### experience

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hmp_logadj_hmp_rw120_sum_ru_count` | 0.17% | +0.00005 | 3 | 0.62 | `dam__run__n__hl120d` (+0.67) |
| `hop_logadj_hop_rw0_sum_ru_count` | 0.13% | -0.00000 | 0 | 0.60 | `oth_own__run__n__all` (+0.70) |
| `hr_logadj_hr_rw7_sum_ru_count` | 0.12% | +0.00000 | 0 | 0.94 | `bys__sd_post` (-0.72) |
| `hmp_logadj_hmp_rw0_sum_ru_count` | 0.11% | +0.00004 | 0 | 0.67 | `dam__run__n__hl365d` (+0.73) |
| `hgr_logadj_hgr_rw0_sum_ru_count` | 0.09% | +0.00000 | 0 | 0.77 | `trf_dm__rnr_trk_dst__run__n__hl365d` (+0.69) |
| `hgm_rw0_sum_ru_count` | 0.08% | +0.00002 | 0 | 0.60 | `dam__run__n__hl365d` (+0.71) |

### run_time

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkr_rw120_mea_ra_min_ru_run_time` | 0.09% | -0.00000 | 0 | 0.76 | `cc__dst_vs_usual` (-0.77) |
| `hr_rw120_mea_ra_min_ru_run_time` | 0.09% | -0.00001 | 0 | 0.91 | `cc__dst_vs_usual` (-0.90) |
| `hpr_rw120_mea_ra_min_ru_run_time` | 0.08% | +0.00000 | 0 | 0.63 | `cc__dst_vs_usual` (-0.70) |
| `hgkpr_rw30_mea_ra_med_ru_run_time` | 0.06% | +0.00001 | 0 | 0.19 | `lst1__dist_change` (-0.17) |
| `hgt_rw120_mea_ra_med_ru_run_time` | 0.05% | +0.00001 | 0 | 0.06 | `cc__dst_vs_usual` (-0.06) |
| `hgpr_rw0_min_ra_med_ru_run_time` | 0.05% | +0.00000 | 0 | 0.21 | `cc__dst_vs_usual` (-0.19) |

### race_shape

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `ht_rw120_mea_ra_distance_m` | 0.06% | +0.00006 | 0 | 0.25 | `oth_trn__nfp__mean__hl365d` (+0.21) |
| `hkt_rw120_mea_ra_distance_m` | 0.05% | +0.00003 | 0 | 0.17 | `trf_dm__trn__nfp__mean__hl365d` (+0.17) |
| `hkr_rw0_min_ra_distance_m` | 0.03% | -0.00003 | 0 | 0.39 | `cc__dst_vs_usual` (-0.38) |
| `hr_rw120_sum_ra_logdistance` | 0.03% | -0.00000 | 0 | 1.00 | `rnr__run__n__hl120d` (+0.96) |
| `hgs_rw0_max_ra_distance_m` | 0.00% | -0.00001 | 0 | 0.15 | `sir__run__n__hl365d` (+0.27) |

### price_now

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.55% | -0.00000 | 0 | 0.98 | `mkt__logp_mid` (+0.98) |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_log` | 0.26% | +0.00000 | 0 | 0.81 | `mkt__logp_mid` (+0.87) |
| `ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.14% | -0.00000 | 0 | 0.96 | `mkt__rank` (-0.97) |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.09% | +0.00002 | 0 | 0.77 | `mkt__logp_mid` (+0.79) |
| `ru_exc_one_inc_liv_pla_mid_pri_0_npp` | 0.07% | -0.00001 | 0 | 0.73 | `mkt__rank` (-0.82) |
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_by_ra_grade_group_eq_2` | 0.03% | +0.00000 | 0 | 0.24 | `mkt__rank` (-0.41) |

### trap

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hm_rw120_mea_ru_lowest_ru_ntp` | 0.10% | -0.00003 | 0 | 0.39 | `trp__run__n__all` (-0.49) |
| `hdo_rw120_mea_ru_low_ru_ntp` | 0.10% | +0.00000 | 0 | 0.46 | `lst1__trap` (+0.57) |
| `hds_rw120_sum_ru_ntp` | 0.09% | +0.00000 | 0 | 0.26 | `sir__run__n__hl365d` (+0.45) |
| `hdkt_rw7_sum_ru_high_ru_ntp` | 0.08% | +0.00000 | 0 | 0.67 | `trn_trk__run__n__hl14d` (+0.79) |
| `hps_rw120_mea_ru_low_ru_ntp` | 0.08% | -0.00000 | 0 | 0.99 | `trp__run__n__all` (-0.80) |
| `hm_rw120_mea_ru_highest_ru_ntp` | 0.07% | -0.00001 | 0 | 0.40 | `trp__early_rel__mean__all` (+0.47) |

### speed_figures

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed` | 0.30% | +0.00001 | 0 | 0.88 | `rnr_trk__time_rel__mean__hl30d` (-0.74) |
| `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed` | 0.21% | +0.00011 | 4 | 0.45 | `oth_sir__speed_par__mean__hl14d` (+0.56) |
| `hop_rw0_max_ru_troublespeed` | 0.18% | -0.00001 | 0 | 0.28 | `oth_own__run__n__all` (+0.36) |
| `hmp_rw0_max_ru_troublespeed` | 0.15% | +0.00002 | 0 | 0.38 | `dam__run__n__hl365d` (+0.47) |
| `hdpr_rw7_sum_ru_troublespeed` | 0.15% | +0.00000 | 0 | 0.52 | `lst1__tr_any` (+0.37) |
| `hop_rw0_min_ra_max_ru_troublespeed` | 0.14% | +0.00005 | 2 | 0.29 | `oth_own__run__n__all` (-0.42) |

### head_to_head

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hrr_rw7_mea_ru_floorspeed_diff` | 0.23% | +0.00006 | 3 | 0.77 | `h2h__speed_par_diff__hl365d` (+0.81) |
| `hrr_rw120_mea_ru_floorspeed_diff` | 0.20% | +0.00007 | 3 | 0.96 | `h2h__speed_par_diff__hl365d` (+0.97) |
| `hrr_rw120_sum_ru_floorspeed_diff` | 0.19% | +0.00010 | 4 | 0.58 | `h2h__speed_par_diff__hl365d` (+0.71) |
| `hrr_rw30_sum_ru_nfp_comp` | 0.15% | +0.00006 | 1 | 0.37 | `h2h__nfp_diff__hl365d` (-0.54) |
| `hrr_rw120_sum_ru_nfp_comp` | 0.12% | +0.00006 | 2 | 0.42 | `h2h__nfp_diff__hl365d` (-0.62) |
| `hrr_rw30_mea_ru_nfp_comp` | 0.11% | +0.00005 | 1 | 0.60 | `h2h__nfp_diff__hl365d` (-0.73) |

### price_history

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw7_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.24% | +0.00000 | 0 | 0.58 | `rnr_any__run__n__hl30d` (-0.49) |
| `hpr_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.21% | +0.00002 | 0 | 0.58 | `trf_z__vsm__rnr__lnpn__hl4r` (+0.61) |
| `hr_rw7_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr_delta` | 0.17% | +0.00000 | 0 | 0.36 | `vsm__rnr__lnpn__last` (+0.44) |
| `hr_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.16% | +0.00002 | 0 | 0.83 | `vsm__rnr__lnpn__hl365d` (+0.79) |
| `hgt_rw120_mea_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.15% | +0.00003 | 0 | 0.48 | `vsm__trn__nfp_vs_mkt__hl120d` (-0.55) |
| `hdm_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | 0.15% | +0.00002 | 0 | 0.41 | `vsm__rnr__lnpn__hl365d` (+0.49) |

### comments

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw30_mea_ru_com_rai_ru_trap_higher_plus_hr_rw30_mea_ru_com_wid_ru_trap_lower` | 0.24% | +0.00004 | 2 | 0.57 | `trp__time_rel__mean__hl365d` (-0.50) |
| `hps_rw120_mea_ru_com_tbl` | 0.21% | +0.00000 | 0 | 0.49 | `trp__run__n__all` (+0.59) |
| `hr_rw30_sum_ru_com_tbl_delta` | 0.16% | -0.00001 | 0 | 0.61 | `lst1__tr_any` (+0.70) |
| `hko_rw120_mea_ru_com_atp` | 0.14% | +0.00002 | 0 | 0.27 | `rnr_trk__led_early__mean__hl365d` (+0.38) |
| `hdpr_rw120_mea_ru_com_tbl` | 0.13% | -0.00002 | 0 | 0.52 | `rnr_trp__tr_any__mean__hl365d` (+0.65) |
| `hop_rw120_mea_ru_com_atp` | 0.13% | -0.00000 | 0 | 0.28 | `rnr_trp__led_early__mean__hl365d` (+0.40) |

### run_ratings

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hm_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.22% | -0.00000 | 0 | 0.38 | `lsq__bhd__dam` (-0.48) |
| `hs_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | 0.11% | +0.00004 | 1 | 0.38 | `lsq__bhd__sire` (+0.50) |
| `hdkp_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.10% | +0.00004 | 0 | 0.64 | `trk_dst_trp__nfp__off__hl365d` (-0.67) |
| `hr_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | 0.09% | +0.00001 | 0 | 0.46 | `trf_dm__vsm__rnr__lnpn__hl4r` (+0.57) |
| `hr_rw90_runrate_ru_nfp` | 0.09% | +0.00000 | 0 | 0.59 | `rnr_trk__nfp__mean__hl30d` (+0.64) |
| `hs_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.09% | +0.00009 | 3 | 0.43 | `lsq__bhd__sire` (-0.58) |

### position_change

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkr_rw7_sum_ru_countpositionchange` | 0.43% | +0.00010 | 4 | 0.36 | `rnr_any__run__n__hl30d` (+0.35) |
| `ho_rw120_mea_ru_countpositionchange` | 0.23% | +0.00011 | 3 | 0.12 | `br__fin_strong__ae` (+0.13) |
| `hpr_rw120_mea_ru_countpositionchange` | 0.18% | +0.00010 | 2 | 0.14 | `br__fin_strong__ae` (+0.13) |
| `hdr_rw7_sum_ra_sum_ru_countpositionchange` | 0.18% | +0.00001 | 0 | 0.58 | `rnr_trk_dst__run__n__hl30d` (+0.51) |
| `hr_rw7_sum_ra_entropyrating` | 0.16% | +0.00001 | 0 | 0.61 | `rnr_any__run__n__hl30d` (+0.52) |
| `hps_rw120_mea_ra_max_ru_countpositionchange` | 0.15% | -0.00001 | 0 | 0.20 | `trp__run__n__all` (-0.27) |

### weight

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw7_sum_ru_weight_kg_delta` | 0.34% | +0.00000 | 0 | 0.07 | `cc__wt_step` (+0.21) |
| `hr_rw120_mea_ru_weight_kg_delta` | 0.24% | -0.00001 | 0 | 0.05 | `cc__wt_dev` (+0.21) |
| `ru_prox_mea_hr_rw30_mea_ru_weight_kg` | 0.17% | +0.00002 | 0 | 0.19 | `br__break_slow__ae` (+0.21) |
| `hr_rw120_sum_ru_weight_kg_delta` | 0.13% | +0.00000 | 0 | 0.20 | `cc__wt_dev` (+0.44) |
| `hm_rw120_mea_ra_med_ru_weight_kg` | 0.13% | -0.00001 | 0 | 0.36 | `oth_dam__speed_par__mean__hl120d` (+0.51) |
| `hkpt_rw120_mea_ru_normrunnerweight` | 0.11% | -0.00000 | 0 | 0.13 | `trp__early_rel__mean__hl365d` (-0.21) |

