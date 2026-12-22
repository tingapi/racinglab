# VarLabLegacy follow-up: the two families together, in-fold selection, and overlap with VarLab

Made 2026-12-22 02:26 by `modellab bench-legacy followup` (src/modellab/bench/legacy.py). Same baselines, races, folds and fit as `reports/legacy_assessment.md`.

## 1-2. Blocks added to the baseline

- COMBO: matchup ratings (4) + run ratings (8).
- topK_pool: the K columns with the largest training-set gain on the frozen baseline, chosen inside each fold from the training years only (pool: the historic family, or all 818), then fitted with the baseline and scored on the test year.

### Over step 2

| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |
|---|---|---|---|---|---|
| COMBO | 12 | +0.0010 (+0.0007 to +0.0012) | 3/3 | +0.0008 (+0.0004 to +0.0011) | 2/2 |
| top10_historic | 10 | +0.0008 (+0.0004 to +0.0011) | 2/3 | +0.0003 (-0.0002 to +0.0007) | 1/2 |
| top25_historic | 25 | +0.0015 (+0.0011 to +0.0019) | 3/3 | +0.0005 (-0.0000 to +0.0011) | 2/2 |
| top50_historic | 50 | +0.0020 (+0.0015 to +0.0024) | 3/3 | +0.0009 (+0.0003 to +0.0016) | 2/2 |
| top10_all | 10 | +0.0011 (+0.0007 to +0.0014) | 2/3 | +0.0002 (-0.0003 to +0.0007) | 1/2 |
| top25_all | 25 | +0.0020 (+0.0016 to +0.0025) | 3/3 | +0.0008 (+0.0002 to +0.0014) | 2/2 |
| top50_all | 50 | +0.0024 (+0.0019 to +0.0029) | 3/3 | +0.0011 (+0.0005 to +0.0018) | 2/2 |

### Over step 6

| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |
|---|---|---|---|---|---|
| COMBO | 12 | +0.0009 (+0.0006 to +0.0012) | 3/3 | +0.0007 (+0.0004 to +0.0010) | 2/2 |
| top10_historic | 10 | +0.0004 (+0.0001 to +0.0007) | 3/3 | +0.0001 (-0.0003 to +0.0005) | 2/2 |
| top25_historic | 25 | +0.0008 (+0.0005 to +0.0012) | 3/3 | +0.0005 (+0.0000 to +0.0010) | 2/2 |
| top50_historic | 50 | +0.0016 (+0.0011 to +0.0020) | 3/3 | +0.0011 (+0.0003 to +0.0018) | 2/2 |
| top10_all | 10 | +0.0008 (+0.0005 to +0.0012) | 3/3 | +0.0005 (+0.0000 to +0.0010) | 2/2 |
| top25_all | 25 | +0.0015 (+0.0011 to +0.0019) | 3/3 | +0.0010 (+0.0005 to +0.0016) | 2/2 |
| top50_all | 50 | +0.0021 (+0.0016 to +0.0026) | 3/3 | +0.0015 (+0.0007 to +0.0022) | 2/2 |

### Which columns the in-fold selection picks (over step 6, top 25 of all, 4 folds)

6 columns are picked in all 4 folds, 15 in at least 3.

| Column | Folds picked |
|---|---|
| `hdkr_rw0_min_ru_act_runnerage` | 4 |
| `hdkpr_rw0_min_ru_act_runnerage` | 4 |
| `hdm_rw0_min_ru_act_runnerage` | 4 |
| `hr_rw7_matchuprate_ru_nfp` | 4 |
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | 4 |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | 4 |
| `hkpr_rw120_mea_ru_nrap` | 3 |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | 3 |
| `hrr_rw120_sum_ru_floorspeed_diff` | 3 |
| `hs_rw120_sum_ru_topthree_divby_hgs_rw0_sum_ru_count_plus_1` | 3 |
| `hs_rw120_sum_ru_nap` | 3 |
| `hps_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | 3 |
| `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed` | 3 |
| `hs_rw120_mea_ru_ctrlogcapmetresbehind` | 3 |
| `hs_rw120_sum_ru_ctrcapawaytime` | 3 |
| `hgo_rw120_mea_ru_clearspeed` | 2 |
| `hgpr_rw0_max_ru_dog_born_month_id` | 2 |
| `hdgpr_rw0_max_ru_floorspeed` | 2 |
| `hr_rw30_sum_ht_rw120_mea_ru_nfp_comp` | 2 |
| `hs_rw90_runrate_ru_ctrlogcapmetresbehind` | 2 |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | 2 |
| `hrr_rw120_mea_ru_floorspeed_diff` | 2 |
| `hmp_rw120_sum_ru_winner_by_ra_prize_total_stated` | 2 |
| `hpr_rw120_mea_ru_countpositionchange` | 2 |
| `hm_rw120_sum_ra_max_ru_troublespeed` | 2 |

## 3. How much of each candidate VarLab's step-6 columns already explain

Within races, over all benchmark rows: R^2 of the candidate on all 380 step-6 columns (1 = VarLab's set carries it fully), and its most correlated step-6 columns. Candidates: the matchup and run ratings, and the 40 best single variables over step 6. R^2 on the catalog uses all published VarLab features; the nearest features are from the catalog. A low R^2 means VarLab has nothing like it.

| Candidate | Family | Single gain over step 6 | R^2 on step 6 | R^2 on the catalog | Nearest VarLab features (r) |
|---|---|---|---|---|---|
| `hps_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00017 | 0.03 | 0.15 | `oth_sir__run__n__all` (+0.21), `sir__run__n__all` (+0.21), `sir__run__n__hl365d` (+0.19) |
| `hks_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00012 | 0.04 | 0.11 | `vsm__rnr__res_win__hl4r` (+0.18), `vsm__rnr__res_win__hl365d` (+0.18), `vsm__rnr__res_win__all` (+0.17) |
| `hs_rw120_sum_ru_nap` | legacy:historic | +0.00015 | 0.05 | 0.53 | `oth_sir__early_rel__mean__hl14d` (-0.57), `sir__run__n__hl120d` (+0.41), `sir__run__n__hl365d` (+0.35) |
| `hs_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | +0.00009 | 0.05 | 0.43 | `lsq__bhd__sire` (-0.58), `sir__nfp__mean__hl120d` (-0.44), `sir__win__mean__hl120d` (-0.42) |
| `ht_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | -0.00002 | 0.06 | 0.08 | `trn__nfp__mean__hl30d` (-0.20), `trn__nfp__mean__hl120d` (-0.19), `trn__top3__mean__hl30d` (-0.19) |
| `hs_rw120_sum_ru_ctrcapawaytime` | legacy:historic | +0.00013 | 0.06 | 0.56 | `oth_sir__early_rel__mean__hl14d` (+0.56), `sir__run__n__hl120d` (-0.43), `sir__run__n__hl365d` (-0.35) |
| `hgpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00008 | 0.06 | 0.13 | `vsm__rnr__res_win__hl4r` (+0.18), `rnr_trp__win__mean__hl4r` (+0.18), `rnr_trp__win__mean__hl120d` (+0.18) |
| `hs_rw120_mea_ru_com_atp` | legacy:historic | +0.00008 | 0.07 | 0.41 | `oth_sir__early_rel__mean__hl14d` (-0.52), `sir__win__mean__hl120d` (+0.44), `sir__win__mean__hl365d` (+0.44) |
| `ho_rw120_mea_ru_countpositionchange` | legacy:historic | +0.00011 | 0.08 | 0.12 | `br__fin_strong__ae` (+0.13), `rnr__fin_strong__mean__hl120d` (+0.12), `rnr__fin_strong__mean__hl365d` (+0.12) |
| `hpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00007 | 0.09 | 0.19 | `vsm__trn__res_win__hl120d` (+0.26), `vsm__trn__res_win__hl365d` (+0.23), `trf_z__trn_trk__win__mean__hl30d` (+0.20) |
| `hs_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | legacy:run_ratings | +0.00004 | 0.09 | 0.38 | `lsq__bhd__sire` (+0.50), `sir__win__mean__hl120d` (+0.40), `oth_sir__win__mean__hl120d` (+0.39) |
| `hdkp_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00007 | 0.09 | 0.38 | `trk_dst_trp__win__off__hl365d` (+0.29), `trk_dst_trp__win__mean__hl365d` (+0.29), `trk_trp__win__off__hl365d` (+0.26) |
| `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed` | legacy:historic | +0.00011 | 0.09 | 0.45 | `oth_sir__speed_par__mean__hl14d` (+0.56), `sir__nfp__mean__hl365d` (+0.52), `lsq__speed_par__sire` (+0.52) |
| `hs_rw120_mea_ru_logcapmetresbehind` | legacy:historic | +0.00009 | 0.10 | 0.76 | `sir__nfp__mean__hl120d` (-0.83), `sir__nfp__mean__hl365d` (-0.80), `sir__top3__mean__hl120d` (-0.78) |
| `hpr_rw120_mea_ru_countpositionchange` | legacy:historic | +0.00010 | 0.11 | 0.14 | `br__fin_strong__ae` (+0.13), `rnr__fin_strong__mean__hl120d` (+0.13), `rnr__fin_strong__mean__hl365d` (+0.13) |
| `hgpt_rw120_mea_ru_floorspeed` | legacy:historic | +0.00009 | 0.12 | 0.21 | `trn_trk__nfp__mean__hl365d` (+0.26), `trf_dm__trn_trk__nfp__mean__hl365d` (+0.26), `oth_trn_trk__time_rel__mean__hl730d` (-0.25) |
| `hs_rw120_mea_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00013 | 0.12 | 0.89 | `sir__nfp__mean__hl120d` (-0.90), `sir__nfp__mean__hl365d` (-0.86), `sir__top3__mean__hl120d` (-0.82) |
| `hdpt_rw7_mea_ru_floorspeed` | legacy:historic | +0.00009 | 0.14 | 0.22 | `oth_trn_trk__speed_par__mean__hl120d` (+0.40), `oth_trn__speed_par__mean__hl120d` (+0.39), `trn__nfp__mean__hl120d` (+0.30) |
| `hrr_rw120_mea_ru_floorspeed_diff` | legacy:head_to_head | +0.00007 | 0.16 | 0.96 | `h2h__speed_par_diff__hl365d` (+0.97), `h2h__speed_par_diff__all` (+0.95), `h2h__nfp_diff__hl365d` (+0.88) |
| `hdkp_rw14_sum_ru_capmetresbehind` | legacy:historic | +0.00007 | 0.20 | 0.35 | `trk_trp__time_rel__mean__hl365d` (+0.49), `trk_trp__time_rel__off__hl365d` (+0.49), `trk_dst_trp__time_rel__mean__hl365d` (+0.44) |
| `hdm_rw0_min_ru_act_runnerage` | legacy:historic | +0.00016 | 0.20 | 0.36 | `dam__run__n__hl120d` (-0.20), `rnr_trf__speed_par_trl__mean__all` (+0.18), `trf_dm__rnr_trf__speed_par_trl__mean__hl365d` (+0.17) |
| `hrr_rw120_sum_ru_floorspeed_diff` | legacy:head_to_head | +0.00010 | 0.21 | 0.58 | `h2h__speed_par_diff__hl365d` (+0.71), `h2h__speed_par_diff__all` (+0.69), `h2h__nfp_diff__hl365d` (+0.65) |
| `hdgpr_rw0_max_ru_floorspeed` | legacy:historic | +0.00007 | 0.21 | 0.35 | `rnr_trk_trp__speed_par__mean__hl120d` (+0.31), `rnr_dst_trp__speed_par__mean__hl60d` (+0.31), `rnr_dst_trp__speed_par__mean__hl2r` (+0.31) |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | +0.00012 | 0.23 | 0.44 | `trn__win__mean__hl14d` (+0.51), `trn_trk__win__mean__hl14d` (+0.51), `trf_z__trn_trk__win__mean__hl30d` (+0.43) |
| `hm_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | -0.00000 | 0.28 | 0.38 | `lsq__bhd__dam` (-0.48), `trf_dm__dam__nfp__mean__hl120d` (-0.47), `dam__nfp__mean__hl120d` (-0.47) |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | +0.00010 | 0.29 | 0.36 | `rnr_any__run__n__hl30d` (+0.35), `rnr_trk__run__n__hl30d` (+0.33), `rnr__run__n__hl30d` (+0.33) |
| `hdkpr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00014 | 0.33 | 0.49 | `bys__n_runs` (+0.28), `elo__games__all` (+0.27), `rnr_trl__run__n__all` (+0.27) |
| `hdgkpr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00008 | 0.33 | 0.48 | `bys__n_runs` (+0.37), `elo__games__all` (+0.36), `br__win__exp` (+0.35) |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00010 | 0.33 | 0.49 | `trn__nfp__mean__hl14d` (-0.60), `trn_trk__nfp__mean__hl14d` (-0.56), `trf_z__trn__top3__mean__hl14d` (-0.55) |
| `hdkp_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | +0.00004 | 0.36 | 0.64 | `trk_dst_trp__nfp__off__hl365d` (-0.67), `trk_dst_trp__nfp__mean__hl365d` (-0.67), `trk_dst_trp__win__off__hl365d` (-0.66) |
| `hdkr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00016 | 0.36 | 0.54 | `rnr_trl__run__n__all` (+0.24), `mup__opp_rating__mean__all` (+0.23), `bys__n_runs` (+0.23) |
| `ht_rw120_mea_hr_rw0_max_ra_mea_hr_rw30_mea_ru_nfp` | legacy:historic | +0.00007 | 0.40 | 0.66 | `oth_trn__speed_par__mean__hl120d` (+0.70), `oth_trn_trk__speed_par__mean__hl120d` (+0.65), `oth_trn__time_rel__mean__hl365d` (-0.50) |
| `hr_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | legacy:run_ratings | +0.00001 | 0.41 | 0.46 | `trf_dm__vsm__rnr__lnpn__hl4r` (+0.57), `vsm__rnr__lnpn__hl4r` (+0.57), `trf_z__vsm__rnr__lnpn__hl4r` (+0.53) |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00014 | 0.42 | 0.63 | `trn__nfp__mean__hl14d` (-0.68), `trn_trk__nfp__mean__hl14d` (-0.64), `trf_z__trn__top3__mean__hl14d` (-0.63) |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00009 | 0.46 | 0.67 | `trn__nfp__mean__hl14d` (-0.71), `trf_z__trn__top3__mean__hl14d` (-0.65), `trn_trk__nfp__mean__hl14d` (-0.64) |
| `hdkr_rw0_max_ru_nap` | legacy:historic | +0.00007 | 0.47 | 0.69 | `rnr_trk_dst__early_rel__mean__all` (-0.50), `rnr_trk_dst__early_rel__mean__hl365d` (-0.50), `rnr_trk_dst_grd__early_rel__mean__hl730d` (-0.50) |
| `hgpr_rw120_mea_ru_nrap` | legacy:historic | +0.00009 | 0.50 | 0.57 | `bys__n_runs` (-0.64), `elo__games__all` (-0.63), `br__win__exp` (-0.62) |
| `hr_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | -0.00000 | 0.51 | 0.56 | `rnr_trk__time_rel__mean__hl30d` (+0.57), `rnr__time_rel__mean__hl30d` (+0.57), `rnr__time_rel__mean__hl4r` (+0.57) |
| `hr_rw90_runrate_ru_nfp` | legacy:run_ratings | +0.00000 | 0.55 | 0.59 | `rnr_trk__nfp__mean__hl30d` (+0.64), `rnr__nfp__mean__hl4r` (+0.64), `trf_dm__rnr__nfp__mean__hl30d` (+0.64) |
| `hkpr_rw120_mea_ru_nrap` | legacy:historic | +0.00011 | 0.56 | 0.63 | `bys__n_runs` (-0.67), `elo__games__all` (-0.66), `br__win__exp` (-0.65) |
| `hgr_rw7_mea_ru_nap` | legacy:historic | +0.00010 | 0.57 | 0.80 | `rnr_grd__early_rel__mean__hl30d` (-0.79), `rnr_trk_dst__early_rel__mean__hl30d` (-0.77), `rnr_grd__early_rel__mean__hl4r` (-0.76) |
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | legacy:matchup_ratings | +0.00025 | 0.60 | 0.67 | `rnr_trk_dst__speed_par__mean__hl30d` (-0.55), `rnr_dstb__speed_par__mean__hl30d` (-0.54), `rnr_trk__speed_par__mean__hl30d` (-0.54) |
| `hdm_rw120_mea_ru_act_runnerage` | legacy:historic | +0.00007 | 0.63 | 0.69 | `bys__n_runs` (+0.72), `elo__games__all` (+0.71), `br__win__exp` (+0.70) |
| `hgpr_rw0_max_ru_dog_born_month_id` | legacy:historic | +0.00010 | 0.64 | 0.69 | `bys__n_runs` (-0.73), `elo__games__all` (-0.72), `br__win__exp` (-0.71) |
| `hgr_rw30_mea_ru_nap` | legacy:historic | +0.00007 | 0.67 | 0.84 | `rnr_grd__early_rel__mean__hl30d` (-0.85), `rnr_grd__early_rel__mean__hl4r` (-0.84), `rnr_trk_dst__early_rel__mean__hl30d` (-0.84) |
| `hr_rw7_matchuprate_ru_nfp` | legacy:matchup_ratings | +0.00018 | 0.67 | 0.74 | `rnr_grd__nfp__mean__hl30d` (+0.64), `rnr_trk__nfp__mean__hl30d` (+0.61), `rnr_trk_dst__nfp__mean__hl30d` (+0.61) |
| `hr_rw90_matchuprate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:matchup_ratings | +0.00002 | 0.75 | 0.78 | `trf_dm__vsm__rnr__lnpn__hl4r` (+0.63), `vsm__rnr__lnpn__hl4r` (+0.63), `vsm__rnr__lnpn__hl365d` (+0.62) |
| `hkr_rw0_max_ru_dog_born_month_id` | legacy:historic | +0.00007 | 0.77 | 0.81 | `bys__n_runs` (-0.81), `elo__games__all` (-0.80), `br__win__exp` (-0.79) |
| `hr_rw90_matchuprate_ru_logcapmetresbehind` | legacy:matchup_ratings | +0.00001 | 0.88 | 0.91 | `trf_dm__massey__speed_par` (-0.86), `massey__speed_par` (-0.86), `massey__nfp` (-0.85) |
