# What is left: the legacy themes over step 6 + VarLab's ports

Made 2026-12-23 18:44 by `src/modellab/bench/ports.py` (rank_run, rank_report). As `reports/legacy_ports.md`: store 0.4 benchmark rows, LightGBM over step 6, here with all 71 ports in the base; each theme's legacy columns added. Gain in nats per race, paired by race (95%); walk-forward = 2018 (trained on 2017) and 2019 (trained on 2017-2018). Share: the theme's share of the trees' gain with all ports and all 818 legacy columns (mean of 4 fits).

| Theme | Cols | Over step 6 + ports, panel | Years | Walk-forward | Years | Share | Leading columns |
|---|---|---|---|---|---|---|---|
| finishing | 102 | +0.0005 (-0.0001 to +0.0010) | 2/3 | +0.0002 (-0.0006 to +0.0009) | 1/2 | 8.5% | `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp`, `hdr_rw30_sum_ru_topthree`, `hdr_rw120_sum_ru_nfp` |
| market_surprise | 18 | +0.0004 (-0.0001 to +0.0009) | 3/3 | +0.0008 (+0.0001 to +0.0014) | 2/2 | 2.1% | `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10`, `hgpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm`, `hks_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` |
| run_ratings | 8 | +0.0004 (-0.0001 to +0.0009) | 2/3 | +0.0003 (-0.0003 to +0.0010) | 1/2 | 0.7% | `hm_rw90_runrate_ru_ctrlogcapmetresbehind`, `hdkp_rw90_runrate_ru_ctrlogcapmetresbehind`, `hs_rw90_runrate_ru_ctrlogcapmetresbehind` |
| metres_behind | 57 | +0.0004 (-0.0002 to +0.0009) | 3/3 | +0.0008 (+0.0001 to +0.0015) | 2/2 | 5.2% | `hkt_rw7_sum_ru_ctrlogcapmetresbehind`, `hkr_rw7_mea_ru_normcapmetresbehind`, `ht_rw7_sum_ru_ctrlogcapmetresbehind` |
| early_pace | 44 | +0.0002 (-0.0003 to +0.0007) | 1/3 | +0.0005 (-0.0002 to +0.0011) | 2/2 | 4.7% | `hgr_rw7_mea_ru_nap`, `hr_rw7_mea_ru_nap`, `hr_rw7_mea_ru_ctrcapawaytime` |
| experience | 11 | +0.0002 (-0.0003 to +0.0007) | 2/3 | +0.0001 (-0.0005 to +0.0008) | 1/2 | 0.7% | `hr_logadj_hr_rw7_sum_ru_count`, `hmp_logadj_hmp_rw120_sum_ru_count`, `hgr_logadj_hgr_rw0_sum_ru_count` |
| age | 20 | +0.0001 (-0.0004 to +0.0006) | 2/3 | +0.0003 (-0.0003 to +0.0010) | 2/2 | 1.8% | `ho_rw120_mea_ru_act_runnerage`, `hdkpr_rw0_min_ru_act_runnerage`, `hdgkpr_rw0_min_ru_act_runnerage` |
| run_time | 10 | +0.0000 (-0.0005 to +0.0005) | 1/3 | +0.0005 (-0.0001 to +0.0012) | 2/2 | 0.5% | `hkr_rw120_mea_ra_min_ru_run_time`, `hr_rw120_mea_ra_min_ru_run_time`, `hpr_rw120_mea_ra_min_ru_run_time` |
| layoff_changes | 26 | -0.0000 (-0.0005 to +0.0005) | 1/3 | +0.0002 (-0.0005 to +0.0009) | 1/2 | 1.7% | `hdr_rw7_mea_ru_lastrun_logdaysago`, `hdkpr_rw0_max_ru_lastrun_logdaysago`, `ru_logdayssince_tr_track_id` |
| position_change | 22 | -0.0000 (-0.0005 to +0.0005) | 1/3 | +0.0002 (-0.0004 to +0.0009) | 1/2 | 2.1% | `hkr_rw7_sum_ru_countpositionchange`, `ho_rw120_mea_ru_countpositionchange`, `hdr_rw7_sum_ra_sum_ru_countpositionchange` |
| head_to_head | 9 | -0.0001 (-0.0006 to +0.0004) | 2/3 | +0.0005 (-0.0002 to +0.0011) | 2/2 | 1.1% | `hrr_rw120_mea_ru_floorspeed_diff`, `hrr_rw7_mea_ru_floorspeed_diff`, `hrr_rw120_sum_ru_floorspeed_diff` |
| matchup_ratings | 4 | -0.0002 (-0.0007 to +0.0003) | 1/3 | +0.0008 (+0.0001 to +0.0014) | 2/2 | 0.2% | `hr_rw7_matchuprate_ru_logcapmetresbehind`, `hr_rw7_matchuprate_ru_nfp`, `hr_rw90_matchuprate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` |
| opponents_beaten | 47 | -0.0002 (-0.0007 to +0.0004) | 1/3 | +0.0003 (-0.0004 to +0.0010) | 2/2 | 3.8% | `hr_rw120_sum_ht_rw120_mea_ru_nfp_beat`, `hr_rw0_max_ru_act_runnerage_beat`, `hr_rw7_mea_hr_rw30_mea_ru_nfp_lost` |
| price_now | 11 | -0.0002 (-0.0007 to +0.0003) | 1/3 | +0.0001 (-0.0005 to +0.0008) | 1/2 | 1.3% | `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log`, `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_log`, `ru_exc_one_inc_liv_win_mid_pri_0_npp` |
| home_time | 24 | -0.0002 (-0.0007 to +0.0003) | 1/3 | +0.0004 (-0.0003 to +0.0010) | 2/2 | 1.9% | `hgr_rw7_sum_ru_ctrcaphometime`, `hgt_rw120_sum_ru_ctrcaphometime`, `hgt_rw120_mea_ru_ctrcaphometime` |
| speed_figures | 120 | -0.0002 (-0.0008 to +0.0003) | 1/3 | +0.0001 (-0.0007 to +0.0008) | 1/2 | 6.9% | `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed`, `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed`, `hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_plus_ky_mea_hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_minus_ky_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_plus_ky_mea_hr_rw30_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed_minus_ky_mea_ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed` |
| race_shape | 5 | -0.0003 (-0.0008 to +0.0002) | 1/3 | -0.0002 (-0.0008 to +0.0005) | 1/2 | 0.2% | `hkt_rw120_mea_ra_distance_m`, `ht_rw120_mea_ra_distance_m`, `hkr_rw0_min_ra_distance_m` |
| trap | 25 | -0.0003 (-0.0008 to +0.0001) | 1/3 | +0.0004 (-0.0003 to +0.0010) | 2/2 | 1.5% | `hm_rw120_mea_ru_lowest_ru_ntp`, `hr_rw120_sum_ru_low_ru_ntp`, `hkpr_rw7_sum_ru_low_ru_ntp` |
| race_value | 78 | -0.0004 (-0.0010 to +0.0001) | 1/3 | +0.0005 (-0.0002 to +0.0012) | 2/2 | 5.6% | `hpr_rw120_mea_ra_exc_one_inc_liv_win_pool`, `hr_rw7_mea_ru_winner_by_ra_prize_total_stated`, `hgpr_rw7_sum_ra_prize_total_stated` |
| weight | 29 | -0.0005 (-0.0010 to +0.0001) | 0/3 | +0.0003 (-0.0004 to +0.0009) | 1/2 | 2.5% | `hr_rw7_sum_ru_weight_kg_delta`, `ru_prox_mea_hr_rw30_mea_ru_weight_kg`, `hr_rw120_mea_ru_weight_kg_delta` |
| comments | 104 | -0.0006 (-0.0011 to -0.0000) | 0/3 | +0.0002 (-0.0005 to +0.0009) | 1/2 | 6.8% | `hps_rw120_mea_ru_com_tbl`, `hr_rw30_mea_ru_com_rai_ru_trap_higher_plus_hr_rw30_mea_ru_com_wid_ru_trap_lower`, `hr_rw30_sum_ru_com_tbl_delta` |
| price_history | 44 | -0.0007 (-0.0012 to -0.0002) | 0/3 | +0.0001 (-0.0006 to +0.0007) | 1/2 | 4.1% | `hgt_rw120_mea_ru_exc_one_inc_liv_win_mid_pri_0_npp`, `hr_rw7_sum_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log`, `hko_rw120_sum_ru_exc_one_inc_liv_win_mid_pri_0_npp` |

## Reading (2026-12-23)

- **No single theme carries what is left** (legacy +0.0010 panel / +0.0012 walk-forward over step 6 + ports): each
  adds +0.0005 or less, and three have a walk-forward interval above zero (market surprise, metres behind, matchup
  ratings).
- **Market surprise** (+0.0004 panel 3/3, +0.0008 walk-forward 2/2, interval above zero) **and metres behind**
  (+0.0004 3/3, +0.0008 2/2, above zero) still add over their ports. Their leading legacy columns use what the ports
  left out: 7-day sums for the trainer at a track and distance (`hdkt_rw7_sum_..._divby_..._plus_10`), where the
  `vsmv__` ports decay over 365 days or all history only; sums (volume x quality), where the behind ports are means;
  and the runner's rank form of metres behind (`normcapmetresbehind`).
- **Finishing** (+0.0005 panel 2/3) leads with a race-quality idea: the lowest, over the dog's races at the track, of
  the race mean of the runners' recent nfp (`hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp`). **Run ratings** (+0.0004 2/3)
  are `runrate` aggregates of the centred metres behind (not yet decoded).
- **Matchup ratings** (4 columns): +0.0008 walk-forward (2/2, interval above zero) but -0.0002 on the panel (1/3):
  the schemes disagree, so uncertain. VarLab's `mup__` features explain most of them (within-race R^2 0.76); the
  `matchuprate` formula is not decoded.
- **Covered:** early pace (+0.0002 / +0.0005) and age (+0.0001 / +0.0003) add little once the ports are in.
- **Not worth porting:** price history (-0.0007 panel, 0/3, interval below zero), comments (-0.0006, 0/3), weight,
  race value, trap, race shape.
