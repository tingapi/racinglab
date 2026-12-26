# Porting list: which VarLabLegacy ideas are worth porting to VarLab

Made 2026-12-26 07:56 by `modellab bench-porting` (src/modellab/bench/porting.py). Store 0.2 benchmark rows; baseline step 6 (the full non-complex VarLab set), LightGBM as VarLab's benchmark; panel and walk-forward as `reports/legacy_lgbm.md`.

Each legacy column is assigned to one idea (theme) from its family and measure (`outputs/legacy_porting/themes.csv`). Columns:

- **LightGBM gain**: step 6 + only that theme's legacy columns, nats per race over step 6 (95%), years better.
- **Share**: the theme's share of the trees' gain when all 818 legacy columns are added (mean of 4 fits); **low-R^2 share**: the part of it from columns VarLab's catalog explains less than half of.
- **Picks**: in-fold top-50 selections over step 6 (column x fold, out of 200).
- **Best single**: the theme's best clogit single variable over step 6 (panel).
- **R^2 median**: within-race R^2 of the theme's columns on all 1,671 VarLab features (1 = VarLab has it).

## Themes, ranked by LightGBM gain over step 6

| Theme | Cols | LightGBM panel (95%) | Years | Walk-forward (95%) | Years | Share | Low-R^2 share | Picks | Best single | R^2 median |
|---|---|---|---|---|---|---|---|---|---|---|
| early_pace | 44.0 | +0.0007 (+0.0002 to +0.0013) | 2/3 | +0.0003 (-0.0004 to +0.0010) | 2/2 | 5.2% | 1.2% | 17.0 | +0.00015 | 0.63 |
| finishing | 102.0 | +0.0007 (+0.0001 to +0.0012) | 2/3 | +0.0000 (-0.0007 to +0.0007) | 1/2 | 8.9% | 3.8% | 10.0 | +0.00008 | 0.55 |
| home_time | 24.0 | +0.0005 (+0.0001 to +0.0010) | 3/3 | -0.0000 (-0.0007 to +0.0006) | 1/2 | 2.3% | 1.4% | 4.0 | +0.00007 | 0.43 |
| layoff_changes | 26.0 | +0.0005 (+0.0000 to +0.0010) | 2/3 | -0.0008 (-0.0015 to -0.0001) | 0/2 | 1.9% | 0.8% | 2.0 | +0.00003 | 0.57 |
| age | 20.0 | +0.0003 (-0.0001 to +0.0008) | 2/3 | -0.0002 (-0.0008 to +0.0004) | 1/2 | 2.0% | 0.8% | 37.0 | +0.00017 | 0.56 |
| head_to_head | 9.0 | +0.0003 (-0.0002 to +0.0008) | 2/3 | -0.0012 (-0.0018 to -0.0006) | 0/2 | 1.1% | 0.3% | 16.0 | +0.00011 | 0.58 |
| weight | 29.0 | +0.0003 (-0.0001 to +0.0008) | 2/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 | 2.5% | 2.5% | 0.0 | +0.00004 | 0.17 |
| race_value | 78.0 | +0.0003 (-0.0002 to +0.0008) | 2/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 | 5.6% | 4.5% | 6.0 | +0.00004 | 0.27 |
| opponents_beaten | 47.0 | +0.0003 (-0.0003 to +0.0008) | 1/3 | -0.0007 (-0.0014 to +0.0000) | 0/2 | 3.9% | 2.6% | 6.0 | +0.00007 | 0.47 |
| market_surprise | 18.0 | +0.0002 (-0.0002 to +0.0007) | 1/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 | 2.3% | 1.4% | 12.0 | +0.00018 | 0.42 |
| matchup_ratings | 4.0 | +0.0002 (-0.0003 to +0.0006) | 2/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 | 0.2% | 0.0% | 8.0 | +0.00025 | 0.76 |
| metres_behind | 57.0 | +0.0002 (-0.0004 to +0.0007) | 2/3 | -0.0001 (-0.0008 to +0.0006) | 1/2 | 5.6% | 2.6% | 23.0 | +0.00014 | 0.49 |
| experience | 11.0 | +0.0001 (-0.0003 to +0.0005) | 2/3 | -0.0004 (-0.0010 to +0.0002) | 0/2 | 0.8% | 0.0% | 3.0 | +0.00005 | 0.87 |
| position_change | 22.0 | +0.0001 (-0.0004 to +0.0005) | 2/3 | -0.0004 (-0.0011 to +0.0002) | 0/2 | 2.2% | 1.6% | 9.0 | +0.00011 | 0.27 |
| comments | 104.0 | +0.0000 (-0.0004 to +0.0005) | 1/3 | -0.0003 (-0.0009 to +0.0004) | 0/2 | 6.9% | 3.4% | 6.0 | +0.00008 | 0.49 |
| price_now | 11.0 | +0.0000 (-0.0004 to +0.0005) | 2/3 | -0.0005 (-0.0011 to +0.0000) | 0/2 | 1.5% | 0.1% | 0.0 | +0.00002 | 0.66 |
| race_shape | 5.0 | +0.0000 (-0.0004 to +0.0005) | 1/3 | -0.0002 (-0.0007 to +0.0004) | 0/2 | 0.2% | 0.2% | 0.0 | +0.00006 | 0.25 |
| speed_figures | 120.0 | +0.0000 (-0.0005 to +0.0005) | 1/3 | -0.0006 (-0.0012 to +0.0001) | 0/2 | 7.2% | 4.4% | 36.0 | +0.00011 | 0.38 |
| trap | 25.0 | -0.0002 (-0.0006 to +0.0003) | 1/3 | -0.0008 (-0.0014 to -0.0003) | 0/2 | 1.5% | 0.6% | 0.0 | +0.00002 | 0.72 |
| run_time | 10.0 | -0.0002 (-0.0006 to +0.0002) | 1/3 | -0.0005 (-0.0011 to +0.0001) | 0/2 | 0.5% | 0.3% | 0.0 | +0.00004 | 0.24 |
| run_ratings | 8.0 | -0.0002 (-0.0007 to +0.0002) | 0/3 | -0.0003 (-0.0009 to +0.0003) | 0/2 | 0.8% | 0.5% | 4.0 | +0.00009 | 0.45 |
| price_history | 44.0 | -0.0003 (-0.0007 to +0.0002) | 1/3 | -0.0008 (-0.0015 to -0.0002) | 0/2 | 4.2% | 2.3% | 1.0 | +0.00004 | 0.47 |

## The strongest columns of each theme

By LightGBM gain share (all 818 over step 6). Key letters as the legacy grammar writes them; `rw<n>` is the window in days (`rw0` = all history).

### early_pace

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hgr_rw7_mea_ru_nap` | 0.58% | +0.00010 | 4 | 0.80 | `rnr_grd__early_rel__mean__hl30d` (-0.79) |
| `hr_rw7_mea_ru_nap` | 0.37% | +0.00004 | 1 | 0.88 | `rnr_trk_dst__early_rel__mean__hl30d` (-0.80) |
| `hr_rw7_mea_ru_ctrcapawaytime` | 0.31% | +0.00000 | 0 | 0.75 | `lst1__early_rel` (+0.75) |
| `hr_rw7_sum_ru_ctrcapawaytime` | 0.28% | +0.00001 | 0 | 0.77 | `rnr__early_rel__mean__hl30d` (+0.77) |
| `hdgkp_rw120_mea_ru_ctrcapawaytime` | 0.18% | -0.00001 | 0 | 0.54 | `trk_dst_grd_trp__early_rel__off__hl365d` (+0.69) |
| `ht_rw7_sum_ru_ctrcapawaytime` | 0.14% | +0.00000 | 1 | 0.22 | `oth_trn_trk__early_rel__mean__all` (+0.30) |

### finishing

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp` | 0.28% | -0.00001 | 0 | 0.46 | `rnr_trk__run__n__hl120d` (-0.46) |
| `hdr_rw120_sum_ru_nfp` | 0.27% | +0.00001 | 0 | 0.90 | `rnr__nfp__mean__hl120d` (+0.80) |
| `hdkr_rw30_sum_ru_winner` | 0.25% | +0.00002 | 0 | 0.94 | `rnr_trk_dst__win__mean__hl30d` (+0.79) |
| `hs_rw120_mea_ru_topthree` | 0.21% | +0.00006 | 0 | 0.93 | `sir__top3__mean__hl120d` (+0.96) |
| `hs_rw120_sum_ru_topthree_divby_hgs_rw0_sum_ru_count_plus_1` | 0.18% | -0.00003 | 3 | 0.46 | `oth_sir__win__mean__hl120d` (+0.37) |
| `hr_rw0_min_hr_rw30_sum_ra_mea_hr_rw30_mea_ru_nfp` | 0.18% | -0.00001 | 0 | 0.56 | `rnr__speed_par_traffic__mean__all` (+0.43) |

### home_time

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hgr_rw7_sum_ru_ctrcaphometime` | 0.16% | +0.00002 | 0 | 0.73 | `trf_z__lst1__late_rel` (+0.68) |
| `hgpt_rw120_sum_ru_nhp` | 0.16% | +0.00005 | 0 | 0.35 | `trk_dst_trp__early_rel__off__hl365d` (+0.38) |
| `hkt_rw7_sum_ru_ctrcaphometime` | 0.15% | +0.00007 | 3 | 0.47 | `trn__nfp__mean__hl14d` (-0.57) |
| `hgt_rw120_sum_ru_ctrcaphometime` | 0.13% | +0.00002 | 0 | 0.39 | `trn__nfp__mean__hl120d` (-0.47) |
| `hpr_rw7_sum_ru_nhp` | 0.13% | +0.00002 | 0 | 0.66 | `rnr_trp__nfp__mean__hl30d` (+0.58) |
| `hgpr_rw7_sum_ru_nhp` | 0.13% | +0.00003 | 0 | 0.56 | `rnr_trp__nfp__mean__hl30d` (+0.51) |

### layoff_changes

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hdr_rw7_mea_ru_lastrun_logdaysago` | 0.24% | -0.00001 | 0 | 0.75 | `gap__1_2` (+0.74) |
| `hdkpr_rw0_max_ru_lastrun_logdaysago` | 0.20% | +0.00003 | 2 | 0.37 | `rnr_trk_dst_trp__run__n__all` (+0.34) |
| `ru_logdayssince_ru_floorspeed_best` | 0.17% | -0.00001 | 0 | 0.68 | `rnr_trk__run__n__all` (+0.59) |
| `hr_rw7_sum_ru_lastrun_logdaysago` | 0.16% | +0.00000 | 0 | 0.84 | `bys__sd_post` (-0.60) |
| `ru_lastrun_runnerweight` | 0.16% | +0.00001 | 0 | 0.20 | `br__break_slow__ae` (+0.20) |
| `ru_logdayssince_tr_track_id` | 0.15% | +0.00001 | 0 | 0.89 | `ds__trk` (+0.74) |

### age

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `ho_rw120_mea_ru_act_runnerage` | 0.17% | +0.00006 | 2 | 0.43 | `bys__n_runs` (+0.53) |
| `hkpr_rw120_mea_ru_nrap` | 0.16% | +0.00011 | 4 | 0.63 | `bys__n_runs` (-0.67) |
| `hdkr_rw0_min_ru_act_runnerage` | 0.15% | +0.00017 | 4 | 0.54 | `rnr_trl__run__n__all` (+0.24) |
| `hgpr_rw120_mea_ru_nrap` | 0.15% | +0.00009 | 3 | 0.57 | `bys__n_runs` (-0.64) |
| `hdkpr_rw0_min_ru_act_runnerage` | 0.14% | +0.00014 | 4 | 0.49 | `bys__n_runs` (+0.28) |
| `hkr_rw0_max_ru_dog_born_month_id` | 0.13% | +0.00007 | 4 | 0.81 | `bys__n_runs` (-0.81) |

### head_to_head

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hrr_rw120_mea_ru_floorspeed_diff` | 0.29% | +0.00008 | 3 | 0.96 | `h2h__speed_par_diff__hl365d` (+0.97) |
| `hrr_rw120_sum_ru_floorspeed_diff` | 0.20% | +0.00011 | 4 | 0.58 | `h2h__speed_par_diff__hl365d` (+0.71) |
| `hrr_rw7_mea_ru_floorspeed_diff` | 0.20% | +0.00007 | 3 | 0.77 | `h2h__speed_par_diff__hl365d` (+0.81) |
| `hrr_rw120_sum_ru_nfp_comp` | 0.11% | +0.00006 | 2 | 0.42 | `h2h__nfp_diff__hl365d` (-0.62) |
| `hrr_rw30_sum_ru_nfp_comp` | 0.09% | +0.00007 | 1 | 0.37 | `h2h__nfp_diff__hl365d` (-0.54) |
| `hrr_rw120_mea_ru_nfp_comp` | 0.08% | +0.00005 | 2 | 0.65 | `h2h__nfp_diff__hl365d` (-0.78) |

### weight

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw120_mea_ru_weight_kg_delta` | 0.24% | +0.00001 | 0 | 0.05 | `cc__wt_dev` (+0.21) |
| `hr_rw7_sum_ru_weight_kg_delta` | 0.22% | +0.00002 | 0 | 0.07 | `cc__wt_step` (+0.21) |
| `hr_rw120_sum_ru_weight_kg_delta` | 0.20% | -0.00001 | 0 | 0.20 | `cc__wt_dev` (+0.44) |
| `ru_prox_mea_hr_rw30_mea_ru_weight_kg` | 0.18% | +0.00002 | 0 | 0.19 | `br__break_slow__ae` (+0.21) |
| `hds_rw0_min_ru_normrunnerweight` | 0.15% | -0.00001 | 0 | 0.21 | `sir__run__n__hl365d` (-0.42) |
| `hm_rw120_mea_ra_med_ru_weight_kg` | 0.12% | -0.00001 | 0 | 0.36 | `oth_dam__speed_par__mean__hl120d` (+0.51) |

### race_value

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hpr_rw120_mea_ra_exc_one_inc_liv_win_pool` | 0.23% | +0.00001 | 0 | 0.09 | `prk__pagerank_pg` (+0.13) |
| `hkr_rw120_sum_ru_winner_by_ra_exc_one_inc_liv_win_pool` | 0.20% | -0.00001 | 0 | 0.63 | `vsm__rnr__res_win__hl4r` (+0.48) |
| `hgpr_rw7_sum_ra_prize_total_stated` | 0.19% | -0.00000 | 0 | 0.48 | `rnr_trp__run__n__hl30d` (+0.50) |
| `hr_rw7_mea_ru_winner_by_ra_prize_total_stated` | 0.19% | +0.00000 | 0 | 0.50 | `rnr__win__mean__hl30d` (+0.59) |
| `hdkr_logadj_hdkr_rw30_sum_ru_winner_by_ra_prize_total_stated` | 0.16% | +0.00002 | 0 | 0.87 | `rnr_trk_dst__win__mean__hl30d` (+0.62) |
| `hmp_rw120_sum_ru_winner_by_ra_prize_total_stated` | 0.16% | +0.00001 | 2 | 0.47 | `dam__run__n__hl120d` (+0.56) |

### opponents_beaten

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw0_max_ru_act_runnerage_beat` | 0.21% | +0.00001 | 0 | 0.46 | `br__tr_any__sd` (-0.53) |
| `hr_rw120_sum_ht_rw120_mea_ru_nfp_beat` | 0.20% | +0.00004 | 1 | 0.48 | `mup__opp_rating_beaten__mean__hl120d` (+0.49) |
| `hr_rw120_sum_hr_rw30_mea_ru_nfp_comp` | 0.17% | +0.00003 | 0 | 0.71 | `mup__opp_rating_beaten__mean__hl120d` (+0.64) |
| `hr_rw30_mea_hr_rw30_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_comp` | 0.17% | +0.00003 | 0 | 0.15 | `trf_dm__mup__opp_rating__mean__hl120d` (+0.24) |
| `hr_rw7_mea_hr_rw30_mea_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_comp` | 0.16% | +0.00007 | 1 | 0.12 | `trf_dm__mup__opp_rating__mean__hl120d` (+0.16) |
| `hr_rw120_sum_hr_rw30_mea_ru_nap_beat` | 0.14% | +0.00004 | 0 | 0.39 | `cc__dst_vs_usual` (+0.28) |

### market_surprise

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | 0.24% | +0.00012 | 3 | 0.44 | `trn__win__mean__hl14d` (+0.51) |
| `hkt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.24% | +0.00004 | 0 | 0.53 | `vsm__trn__res_win__hl120d` (+0.53) |
| `hs_rw120_mea_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.17% | -0.00003 | 1 | 0.34 | `sir__win__mean__hl120d` (+0.48) |
| `hpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.17% | +0.00008 | 1 | 0.19 | `vsm__trn__res_win__hl120d` (+0.26) |
| `hgpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.15% | +0.00009 | 1 | 0.13 | `vsm__rnr__res_win__hl4r` (+0.18) |
| `hps_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 0.15% | +0.00018 | 3 | 0.15 | `oth_sir__run__n__all` (+0.21) |

### matchup_ratings

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | 0.11% | +0.00025 | 4 | 0.67 | `rnr_trk_dst__speed_par__mean__hl30d` (-0.55) |
| `hr_rw7_matchuprate_ru_nfp` | 0.04% | +0.00018 | 4 | 0.74 | `rnr_grd__nfp__mean__hl30d` (+0.64) |
| `hr_rw90_matchuprate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.04% | +0.00000 | 0 | 0.78 | `trf_dm__vsm__rnr__lnpn__hl4r` (+0.63) |
| `hr_rw90_matchuprate_ru_logcapmetresbehind` | 0.03% | +0.00001 | 0 | 0.91 | `trf_dm__massey__speed_par` (-0.86) |

### metres_behind

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | 0.39% | +0.00014 | 4 | 0.63 | `trn__nfp__mean__hl14d` (-0.68) |
| `hkr_rw7_mea_ru_normcapmetresbehind` | 0.29% | +0.00006 | 1 | 0.62 | `rnr_trk_dst__nfp__mean__hl2r` (-0.68) |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | 0.26% | +0.00010 | 3 | 0.67 | `trn__nfp__mean__hl14d` (-0.71) |
| `hkr_rw7_sum_ru_capmetresbehind` | 0.17% | +0.00002 | 0 | 0.82 | `lst1__behind_s` (+0.54) |
| `hkpr_rw7_sum_ru_normcapmetresbehind` | 0.16% | +0.00002 | 0 | 0.64 | `rnr_trp__run__n__hl30d` (+0.48) |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | 0.16% | +0.00011 | 4 | 0.49 | `trn__nfp__mean__hl14d` (-0.60) |

### experience

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hmp_logadj_hmp_rw120_sum_ru_count` | 0.15% | +0.00005 | 3 | 0.62 | `dam__run__n__hl120d` (+0.67) |
| `hr_logadj_hr_rw7_sum_ru_count` | 0.12% | +0.00000 | 0 | 0.94 | `bys__sd_post` (-0.72) |
| `hdkr_logadj_hdkr_rw120_sum_ru_count` | 0.09% | +0.00000 | 0 | 0.99 | `rnr_trk_dst__run__n__hl120d` (+0.85) |
| `hgm_rw0_sum_ru_count` | 0.08% | +0.00002 | 0 | 0.60 | `dam__run__n__hl365d` (+0.71) |
| `hgr_logadj_hgr_rw0_sum_ru_count` | 0.07% | +0.00000 | 0 | 0.77 | `trf_dm__rnr_trk_dst__run__n__hl365d` (+0.69) |
| `hmp_logadj_hmp_rw0_sum_ru_count` | 0.07% | +0.00004 | 0 | 0.67 | `dam__run__n__hl365d` (+0.73) |

### position_change

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkr_rw7_sum_ru_countpositionchange` | 0.36% | +0.00010 | 4 | 0.36 | `rnr_any__run__n__hl30d` (+0.35) |
| `ho_rw120_mea_ru_countpositionchange` | 0.22% | +0.00011 | 3 | 0.12 | `br__fin_strong__ae` (+0.13) |
| `hdr_rw7_sum_ra_sum_ru_countpositionchange` | 0.21% | +0.00002 | 0 | 0.58 | `rnr_trk_dst__run__n__hl30d` (+0.51) |
| `hpr_rw120_mea_ru_countpositionchange` | 0.20% | +0.00010 | 2 | 0.14 | `br__fin_strong__ae` (+0.13) |
| `hmp_rw120_mea_ru_countpositionchange` | 0.19% | +0.00004 | 0 | 0.09 | `br__fin_strong__ae` (+0.10) |
| `hr_rw7_sum_ra_entropyrating` | 0.14% | +0.00001 | 0 | 0.61 | `rnr_any__run__n__hl30d` (+0.52) |

### comments

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw30_mea_ru_com_rai_ru_trap_higher_plus_hr_rw30_mea_ru_com_wid_ru_trap_lower` | 0.22% | +0.00004 | 2 | 0.57 | `trp__time_rel__mean__hl365d` (-0.50) |
| `hr_rw30_sum_ru_com_tbl_delta` | 0.17% | -0.00001 | 0 | 0.61 | `lst1__tr_any` (+0.70) |
| `hdkt_rw7_mea_ru_com_atp` | 0.16% | -0.00002 | 0 | 0.15 | `trn_trk__win__mean__hl14d` (+0.29) |
| `hpr_rw30_mea_ru_com_fip` | 0.15% | -0.00001 | 0 | 0.43 | `rnr__fin_strong__mean__hl4r` (+0.57) |
| `hdgkp_rw120_mea_ru_com_tbl` | 0.14% | +0.00001 | 0 | 0.77 | `trp__run__n__all` (+0.74) |
| `hps_rw120_mea_ru_com_tbl` | 0.14% | +0.00000 | 0 | 0.49 | `trp__run__n__all` (+0.59) |

### price_now

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.69% | -0.00000 | 0 | 0.98 | `mkt__logp_mid` (+0.98) |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_log` | 0.30% | +0.00000 | 0 | 0.81 | `mkt__logp_mid` (+0.87) |
| `ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.21% | -0.00001 | 0 | 0.96 | `mkt__rank` (-0.97) |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.10% | +0.00002 | 0 | 0.77 | `mkt__logp_mid` (+0.79) |
| `ru_exc_one_inc_liv_pla_mid_pri_0_npp` | 0.07% | -0.00001 | 0 | 0.73 | `mkt__rank` (-0.82) |
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_by_ra_grade_group_eq_2` | 0.05% | +0.00000 | 0 | 0.24 | `mkt__rank` (-0.41) |

### race_shape

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hkt_rw120_mea_ra_distance_m` | 0.06% | +0.00003 | 0 | 0.17 | `trf_dm__trn__nfp__mean__hl365d` (+0.17) |
| `ht_rw120_mea_ra_distance_m` | 0.05% | +0.00006 | 0 | 0.25 | `oth_trn__nfp__mean__hl365d` (+0.21) |
| `hr_rw120_sum_ra_logdistance` | 0.04% | -0.00000 | 0 | 1.00 | `rnr__run__n__hl120d` (+0.96) |
| `hkr_rw0_min_ra_distance_m` | 0.03% | -0.00003 | 0 | 0.39 | `cc__dst_vs_usual` (-0.38) |
| `hgs_rw0_max_ra_distance_m` | 0.02% | -0.00001 | 0 | 0.15 | `sir__run__n__hl365d` (+0.27) |

### speed_figures

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed` | 0.38% | +0.00001 | 0 | 0.88 | `rnr_trk__time_rel__mean__hl30d` (-0.74) |
| `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed` | 0.24% | +0.00011 | 4 | 0.45 | `oth_sir__speed_par__mean__hl14d` (+0.56) |
| `hdkr_rw120_sum_ra_max_ru_clearspeed` | 0.16% | -0.00000 | 0 | 0.72 | `rnr_trk_dst__run__n__hl120d` (+0.69) |
| `hop_rw0_min_ra_max_ru_troublespeed` | 0.15% | +0.00005 | 2 | 0.29 | `oth_own__run__n__all` (-0.42) |
| `hdpr_rw7_sum_ru_troublespeed` | 0.15% | +0.00000 | 0 | 0.52 | `lst1__tr_any` (+0.37) |
| `hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_plus_ky_mea_hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_minus_ky_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_plus_ky_mea_hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_minus_ky_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed` | 0.14% | -0.00002 | 0 | 0.49 | `trf_dm__rnr_trk__speed_par_traffic__mean__hl4r` (+0.49) |

### trap

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hm_rw120_mea_ru_lowest_ru_ntp` | 0.11% | -0.00002 | 0 | 0.39 | `trp__run__n__all` (-0.49) |
| `hdkt_rw7_sum_ru_high_ru_ntp` | 0.09% | +0.00000 | 0 | 0.67 | `trn_trk__run__n__hl14d` (+0.79) |
| `hdkt_rw7_mea_ru_highest_ru_ntp` | 0.09% | +0.00000 | 0 | 0.09 | `lst1__trap` (-0.18) |
| `hm_rw120_mea_ru_highest_ru_ntp` | 0.09% | -0.00001 | 0 | 0.40 | `trp__early_rel__mean__all` (+0.47) |
| `hr_rw120_sum_ru_low_ru_ntp` | 0.08% | +0.00000 | 0 | 0.93 | `br__line_wide__exp` (+0.84) |
| `hkpr_rw7_sum_ru_low_ru_ntp` | 0.08% | +0.00001 | 0 | 0.74 | `trp__run__n__all` (-0.67) |

### run_time

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw120_mea_ra_min_ru_run_time` | 0.10% | -0.00001 | 0 | 0.91 | `cc__dst_vs_usual` (-0.90) |
| `hkr_rw120_mea_ra_min_ru_run_time` | 0.08% | -0.00000 | 0 | 0.76 | `cc__dst_vs_usual` (-0.77) |
| `hpr_rw120_mea_ra_min_ru_run_time` | 0.07% | +0.00000 | 0 | 0.63 | `cc__dst_vs_usual` (-0.70) |
| `hgpt_rw120_mea_ra_med_ru_run_time` | 0.06% | +0.00001 | 0 | 0.04 | `cc__dst_vs_usual` (-0.06) |
| `hgkpr_rw30_mea_ra_med_ru_run_time` | 0.05% | +0.00001 | 0 | 0.19 | `lst1__dist_change` (-0.17) |
| `hgt_rw120_mea_ra_med_ru_run_time` | 0.04% | +0.00002 | 0 | 0.06 | `cc__dst_vs_usual` (-0.06) |

### run_ratings

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hm_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.20% | -0.00000 | 0 | 0.38 | `lsq__bhd__dam` (-0.48) |
| `hr_rw90_runrate_ru_nfp` | 0.10% | +0.00000 | 0 | 0.59 | `rnr_trk__nfp__mean__hl30d` (+0.64) |
| `ht_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.09% | -0.00002 | 0 | 0.08 | `trn__nfp__mean__hl30d` (-0.20) |
| `hdkp_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.08% | +0.00004 | 0 | 0.64 | `trk_dst_trp__nfp__off__hl365d` (-0.67) |
| `hr_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.08% | -0.00000 | 0 | 0.56 | `rnr_trk__time_rel__mean__hl30d` (+0.57) |
| `hs_rw90_runrate_ru_ctrlogcapmetresbehind` | 0.08% | +0.00009 | 3 | 0.43 | `lsq__bhd__sire` (-0.58) |

### price_history

| Column | Share | Clogit single | Picks | R^2 on catalog | Nearest VarLab feature (r) |
|---|---|---|---|---|---|
| `hr_rw7_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | 0.26% | +0.00000 | 0 | 0.58 | `rnr_any__run__n__hl30d` (-0.49) |
| `hko_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.18% | +0.00003 | 0 | 0.24 | `vsm__trn__nfp_vs_mkt__hl120d` (-0.29) |
| `hgt_rw120_mea_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.16% | +0.00004 | 1 | 0.48 | `vsm__trn__nfp_vs_mkt__hl120d` (-0.55) |
| `hdm_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | 0.15% | +0.00003 | 0 | 0.41 | `vsm__rnr__lnpn__hl365d` (+0.49) |
| `hpr_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.15% | +0.00003 | 0 | 0.58 | `trf_z__vsm__rnr__lnpn__hl4r` (+0.61) |
| `hr_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_npp` | 0.15% | +0.00003 | 0 | 0.83 | `vsm__rnr__lnpn__hl365d` (+0.79) |

