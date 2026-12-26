# VarLabLegacy follow-up: the two families together, in-fold selection, and overlap with VarLab

Made 2026-12-26 07:56 by `modellab bench-legacy followup` (src/modellab/bench/legacy.py). Same baselines, races, folds and fit as `reports/legacy_assessment.md`.

## 1-2. Blocks added to the baseline

- COMBO: matchup ratings (4) + run ratings (8).
- topK_pool: the K columns with the largest training-set gain on the frozen baseline, chosen inside each fold from the training years only (pool: the historic family, or all 818), then fitted with the baseline and scored on the test year.

### Over step 2

| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |
|---|---|---|---|---|---|
| COMBO | 12 | +0.0009 (+0.0006 to +0.0012) | 3/3 | +0.0007 (+0.0004 to +0.0011) | 2/2 |
| top10_historic | 10 | +0.0010 (+0.0007 to +0.0014) | 3/3 | +0.0004 (-0.0000 to +0.0009) | 2/2 |
| top25_historic | 25 | +0.0015 (+0.0011 to +0.0019) | 3/3 | +0.0008 (+0.0002 to +0.0014) | 2/2 |
| top50_historic | 50 | +0.0019 (+0.0014 to +0.0023) | 3/3 | +0.0007 (+0.0001 to +0.0014) | 2/2 |
| top10_all | 10 | +0.0011 (+0.0008 to +0.0015) | 2/3 | +0.0005 (+0.0000 to +0.0009) | 1/2 |
| top25_all | 25 | +0.0022 (+0.0017 to +0.0027) | 3/3 | +0.0013 (+0.0006 to +0.0019) | 2/2 |
| top50_all | 50 | +0.0026 (+0.0021 to +0.0032) | 3/3 | +0.0016 (+0.0009 to +0.0023) | 2/2 |

### Over step 6

| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |
|---|---|---|---|---|---|
| COMBO | 12 | +0.0009 (+0.0006 to +0.0011) | 3/3 | +0.0007 (+0.0003 to +0.0010) | 2/2 |
| top10_historic | 10 | +0.0005 (+0.0003 to +0.0008) | 3/3 | +0.0002 (-0.0002 to +0.0006) | 1/2 |
| top25_historic | 25 | +0.0010 (+0.0006 to +0.0014) | 3/3 | +0.0006 (+0.0001 to +0.0011) | 2/2 |
| top50_historic | 50 | +0.0016 (+0.0011 to +0.0021) | 3/3 | +0.0011 (+0.0004 to +0.0018) | 2/2 |
| top10_all | 10 | +0.0010 (+0.0007 to +0.0014) | 3/3 | +0.0006 (+0.0002 to +0.0011) | 2/2 |
| top25_all | 25 | +0.0015 (+0.0011 to +0.0019) | 3/3 | +0.0010 (+0.0004 to +0.0016) | 2/2 |
| top50_all | 50 | +0.0021 (+0.0016 to +0.0026) | 3/3 | +0.0017 (+0.0010 to +0.0024) | 2/2 |

### Which columns the in-fold selection picks (over step 6, top 25 of all, 4 folds)

6 columns are picked in all 4 folds, 15 in at least 3.

| Column | Folds picked |
|---|---|
| `hdkpr_rw0_min_ru_act_runnerage` | 4 |
| `hdkr_rw0_min_ru_act_runnerage` | 4 |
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
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | 2 |
| `hrr_rw120_mea_ru_floorspeed_diff` | 2 |
| `hrr_rw7_mea_ru_floorspeed_diff` | 2 |
| `hm_rw120_sum_ra_max_ru_troublespeed` | 2 |
| `hpr_rw120_mea_ru_countpositionchange` | 2 |
| `ho_rw120_mea_ru_countpositionchange` | 2 |

## 3. How much of each candidate VarLab's step-6 columns already explain

Within races, over all benchmark rows: R^2 of the candidate on all 380 step-6 columns (1 = VarLab's set carries it fully), and its most correlated step-6 columns. Candidates: the matchup and run ratings, and the 40 best single variables over step 6. R^2 on the catalog uses all published VarLab features; the nearest features are from the catalog. A low R^2 means VarLab has nothing like it.

| Candidate | Family | Single gain over step 6 | R^2 on step 6 | R^2 on the catalog | Nearest VarLab features (r) |
|---|---|---|---|---|---|
| `hps_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00018 | 0.03 | nan | `shp__out_nb_lp` (+0.08), `br__led_early__rank` (-0.07), `br__led_early__share` (+0.06) |
| `hks_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00012 | 0.04 | nan | `br__win__share` (+0.12), `br__win__ae` (+0.12), `br__win__p` (+0.11) |
| `hs_rw120_sum_ru_nap` | legacy:historic | +0.00015 | 0.05 | nan | `bep__log_p_lead` (+0.15), `bep__p_beat_mean` (+0.14), `bep__mu` (+0.14) |
| `hs_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | +0.00009 | 0.05 | nan | `br__win__sd` (-0.17), `bys__n_runs` (+0.17), `br__win__exp` (+0.16) |
| `ht_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | -0.00002 | 0.06 | nan | `trn_trk__nfp__mean__hl30d` (-0.19), `trn__top3__mean__hl14d` (-0.17), `trn__nfp__mean__hl365d` (-0.17) |
| `hs_rw120_sum_ru_ctrcapawaytime` | legacy:historic | +0.00013 | 0.06 | nan | `bep__log_p_lead` (-0.15), `bep__p_beat_mean` (-0.14), `bep__mu` (-0.14) |
| `hgpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00009 | 0.06 | nan | `vsm__rnr__nfp_vs_mkt__hl4r` (+0.11), `trn_trk__win__mean__hl30d` (+0.10), `rnr_grd__win__mean__all` (+0.09) |
| `hs_rw120_mea_ru_com_atp` | legacy:historic | +0.00008 | 0.07 | nan | `rnr__led_early__mean__hl365d` (+0.18), `rnr__led_early__mean__hl120d` (+0.18), `rnr__led_early__mean__all` (+0.18) |
| `ho_rw120_mea_ru_countpositionchange` | legacy:historic | +0.00011 | 0.08 | nan | `br__fin_strong__ae` (+0.13), `rnr__fin_strong__mean__hl120d` (+0.12), `rnr__fin_strong__mean__hl365d` (+0.12) |
| `hpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00008 | 0.09 | nan | `trn_trk__win__mean__hl30d` (+0.15), `btf__form_rel` (+0.11), `btf__form` (+0.11) |
| `hdkp_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00008 | 0.09 | nan | `br__led_early__share` (+0.08), `br__led_early__p` (+0.08), `shp__style_vs_draw` (-0.08) |
| `hs_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | legacy:run_ratings | +0.00004 | 0.09 | nan | `bys__n_runs` (-0.24), `br__win__exp` (-0.24), `bep__n_runs` (-0.23) |
| `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed` | legacy:historic | +0.00011 | 0.10 | nan | `lsq__speed_par__rnr` (-0.18), `dam__nfp__mean__all` (+0.10), `dam__nfp__mean__hl120d` (+0.10) |
| `hs_rw120_mea_ru_logcapmetresbehind` | legacy:historic | +0.00009 | 0.10 | nan | `dam__nfp__mean__hl120d` (-0.22), `dam__nfp__mean__all` (-0.18), `dam__win__mean__hl365d` (-0.18) |
| `hpr_rw120_mea_ru_countpositionchange` | legacy:historic | +0.00010 | 0.11 | nan | `br__fin_strong__ae` (+0.13), `rnr__fin_strong__mean__hl120d` (+0.13), `rnr__fin_strong__mean__hl365d` (+0.13) |
| `hgpt_rw120_mea_ru_floorspeed` | legacy:historic | +0.00009 | 0.12 | nan | `trn_trk__nfp__mean__hl365d` (+0.26), `trn_trk__win__mean__hl365d` (+0.24), `trn__nfp__mean__hl365d` (+0.23) |
| `hs_rw120_mea_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00013 | 0.12 | nan | `dam__nfp__mean__hl120d` (-0.22), `dam__win__mean__hl365d` (-0.20), `dam__nfp__mean__all` (-0.19) |
| `hdpt_rw7_mea_ru_floorspeed` | legacy:historic | +0.00007 | 0.15 | nan | `trn__nfp__mean__hl365d` (+0.30), `trn__win__mean__hl365d` (+0.29), `trn_trk__nfp__mean__hl365d` (+0.29) |
| `hrr_rw120_mea_ru_floorspeed_diff` | legacy:head_to_head | +0.00008 | 0.16 | nan | `rnr_grd__time_rel__mean__hl4r` (-0.31), `rnr_grd__nfp__mean__hl120d` (+0.30), `rnr_grd__time_rel__mean__hl30d` (-0.29) |
| `hdkp_rw14_sum_ru_capmetresbehind` | legacy:historic | +0.00007 | 0.20 | nan | `br__tr_early__p` (+0.31), `br__tr_any__p` (+0.31), `br__tr_severe__p` (+0.25) |
| `hdm_rw0_min_ru_act_runnerage` | legacy:historic | +0.00014 | 0.20 | nan | `rnr_trf__speed_par_trl__mean__hl365d` (+0.17), `br__win__sd` (-0.15), `bys__n_runs` (+0.15) |
| `hrr_rw120_sum_ru_floorspeed_diff` | legacy:head_to_head | +0.00011 | 0.21 | nan | `rnr_grd__time_rel__mean__hl4r` (-0.36), `rnr_grd__time_rel__mean__hl30d` (-0.36), `rnr_grd__nfp__mean__hl120d` (+0.33) |
| `hdgpr_rw0_max_ru_floorspeed` | legacy:historic | +0.00007 | 0.21 | nan | `rnr_trk_dst__speed_par__mean__all` (+0.29), `rnr_trk_dst__run__n__hl365d` (+0.28), `cc__n_at_band` (+0.28) |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | +0.00012 | 0.23 | nan | `trn_trk__win__mean__hl30d` (+0.37), `trn__top3__mean__hl14d` (+0.21), `trn_trk__nfp__mean__hl30d` (+0.20) |
| `hm_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | -0.00000 | 0.28 | nan | `dam__nfp__mean__hl120d` (-0.47), `dam__nfp__mean__all` (-0.38), `dam__win__mean__hl365d` (-0.36) |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | +0.00010 | 0.29 | nan | `bys__sd_post` (-0.32), `bys__sd_pred` (-0.18), `br__top3__exp` (+0.15) |
| `hkt_rw7_sum_ru_ctrcaphometime` | legacy:historic | +0.00007 | 0.31 | nan | `trn__top3__mean__hl14d` (-0.52), `trn_trk__nfp__mean__hl30d` (-0.44), `trn__nfp__mean__hl365d` (-0.27) |
| `hdgkpr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00008 | 0.33 | nan | `bys__n_runs` (+0.37), `br__win__exp` (+0.35), `bep__n_runs` (+0.34) |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00011 | 0.33 | nan | `trn__top3__mean__hl14d` (-0.53), `trn_trk__nfp__mean__hl30d` (-0.45), `trn_trk__win__mean__hl30d` (-0.37) |
| `hdkpr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00014 | 0.33 | nan | `bys__n_runs` (+0.28), `br__win__sd` (-0.27), `br__win__exp` (+0.26) |
| `hdkp_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | +0.00004 | 0.36 | nan | `shp__out_nb_lp` (+0.36), `bep__p_beat_in` (-0.28), `shp__style_vs_draw` (-0.28) |
| `hdkr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00017 | 0.37 | nan | `bys__n_runs` (+0.23), `br__win__sd` (-0.22), `rnr_trf__speed_par_trl__mean__hl365d` (+0.21) |
| `ht_rw120_mea_hr_rw0_max_ra_mea_hr_rw30_mea_ru_nfp` | legacy:historic | +0.00008 | 0.40 | nan | `trn__nfp__mean__hl365d` (+0.49), `trn__win__mean__hl365d` (+0.43), `btf__ae_win` (+0.40) |
| `hr_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` | legacy:run_ratings | +0.00000 | 0.42 | nan | `vsm__rnr__lnpn__hl4r` (+0.58), `vsm__rnr__lnpn__last` (+0.43), `vsm__rnr__nfp_vs_mkt__hl4r` (-0.36) |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00014 | 0.42 | nan | `trn__top3__mean__hl14d` (-0.60), `trn_trk__nfp__mean__hl30d` (-0.51), `trn_trk__win__mean__hl30d` (-0.43) |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00010 | 0.46 | nan | `trn__top3__mean__hl14d` (-0.63), `trn_trk__nfp__mean__hl30d` (-0.52), `trn_trk__win__mean__hl30d` (-0.44) |
| `hdkr_rw0_max_ru_nap` | legacy:historic | +0.00007 | 0.47 | nan | `br__break_slow__sd` (-0.44), `rnr_trk_dst__early_speed_par__mean__hl4r` (+0.41), `bep__log_p_lead` (+0.41) |
| `hgpr_rw120_mea_ru_nrap` | legacy:historic | +0.00009 | 0.51 | nan | `bys__n_runs` (-0.64), `br__win__exp` (-0.62), `bep__n_runs` (-0.61) |
| `hr_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | -0.00000 | 0.51 | nan | `rnr_trk__time_rel__mean__hl4r` (+0.56), `rnr__nfp__mean__hl30d` (-0.56), `rnr_trk__nfp__mean__hl120d` (-0.54) |
| `hr_rw90_runrate_ru_nfp` | legacy:run_ratings | +0.00000 | 0.55 | nan | `rnr__nfp__mean__hl30d` (+0.64), `rnr_trk__nfp__mean__hl120d` (+0.62), `rnr_trk__top3__mean__hl4r` (+0.56) |
| `hkpr_rw120_mea_ru_nrap` | legacy:historic | +0.00011 | 0.56 | nan | `bys__n_runs` (-0.67), `br__win__exp` (-0.65), `bep__n_runs` (-0.64) |
| `hgr_rw7_mea_ru_nap` | legacy:historic | +0.00010 | 0.57 | nan | `bep__p_beat_mean` (+0.64), `bep__log_p_lead` (+0.63), `bep__p_top2` (+0.62) |
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | legacy:matchup_ratings | +0.00025 | 0.60 | nan | `rnr__speed_par__mean__hl30d` (-0.52), `mean3__speed_par` (-0.52), `rnr_grd__time_rel__mean__hl30d` (+0.51) |
| `hgpr_rw0_max_ru_dog_born_month_id` | legacy:historic | +0.00010 | 0.65 | nan | `bys__n_runs` (-0.73), `br__win__exp` (-0.71), `bep__n_runs` (-0.69) |
| `hgr_rw30_mea_ru_nap` | legacy:historic | +0.00007 | 0.67 | nan | `bep__p_beat_mean` (+0.72), `bep__log_p_lead` (+0.71), `bep__p_top2` (+0.71) |
| `hr_rw7_matchuprate_ru_nfp` | legacy:matchup_ratings | +0.00018 | 0.67 | nan | `rnr__nfp__mean__hl30d` (+0.60), `rnr_grd__time_rel__mean__hl30d` (-0.54), `elo__r__all` (+0.53) |
| `hr_rw90_matchuprate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | legacy:matchup_ratings | +0.00000 | 0.74 | nan | `vsm__rnr__lnpn__hl4r` (+0.63), `bf` (+0.54), `rnr__speed_par__mean__hl120d` (+0.54) |
| `hkr_rw0_max_ru_dog_born_month_id` | legacy:historic | +0.00007 | 0.77 | nan | `bys__n_runs` (-0.81), `br__win__exp` (-0.79), `bep__n_runs` (-0.77) |
| `hr_rw90_matchuprate_ru_logcapmetresbehind` | legacy:matchup_ratings | +0.00001 | 0.88 | nan | `massey__speed_par` (-0.86), `elo__r__all` (-0.75), `rnr_trk_dst__speed_par__mean__hl4r` (-0.63) |
