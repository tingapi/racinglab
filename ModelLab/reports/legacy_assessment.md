# Do VarLabLegacy's variables add value over VarLab's benchmark? (conditional logit)

Made 2026-12-26 07:56 by `modellab bench-legacy` (src/modellab/bench/legacy.py). Baselines: steps 2 and 6 of VarLab's benchmark as replicated by ModelLab (`reports/varlab_benchmark.md`). Step 6 decides what is ported. Gains are nats per race over the baseline, on the same races; the interval is 95%; 'years' counts the test years where the legacy model scores higher.

- VarLabLegacy store 0.2 (data 2014-01-06..2026-11-30, 818 variables, legacy code Cyber ccc6c99).
- Benchmark rows 662,588; rows with no legacy values at all: 0. NULLs become the training mean.
- Linear value only (clogit). LightGBM follows once ModelLab's LightGBM matches VarLab's.

## Blocks added to the baseline

### Over step 2

| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |
|---|---|---|---|---|---|
| ALL | 818 | +0.0026 (+0.0015 to +0.0037) | 2/3 | -0.0027 (-0.0042 to -0.0012) | 0/2 |
| legacy:competitor | 47 | +0.0003 (+0.0000 to +0.0006) | 2/3 | -0.0003 (-0.0007 to +0.0000) | 1/2 |
| legacy:days_since | 10 | +0.0003 (+0.0001 to +0.0005) | 3/3 | -0.0001 (-0.0004 to +0.0001) | 1/2 |
| legacy:delta | 23 | +0.0005 (+0.0002 to +0.0007) | 3/3 | +0.0004 (+0.0001 to +0.0007) | 2/2 |
| legacy:first_run | 1 | +0.0000 (-0.0000 to +0.0001) | 2/3 | +0.0001 (+0.0001 to +0.0002) | 1/2 |
| legacy:head_to_head | 9 | +0.0001 (-0.0000 to +0.0002) | 3/3 | -0.0000 (-0.0002 to +0.0001) | 1/2 |
| legacy:historic | 703 | +0.0014 (+0.0004 to +0.0023) | 2/3 | -0.0026 (-0.0040 to -0.0013) | 0/2 |
| legacy:matchup_ratings | 4 | +0.0005 (+0.0003 to +0.0007) | 3/3 | +0.0004 (+0.0001 to +0.0006) | 2/2 |
| legacy:price_price_final | 11 | +0.0001 (+0.0000 to +0.0003) | 2/3 | +0.0001 (-0.0001 to +0.0003) | 1/2 |
| legacy:run_ratings | 8 | +0.0004 (+0.0002 to +0.0006) | 3/3 | +0.0004 (+0.0002 to +0.0007) | 2/2 |
| legacy:trap_position | 2 | +0.0000 (-0.0000 to +0.0001) | 2/3 | +0.0001 (+0.0000 to +0.0001) | 2/2 |

### Over step 6

| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |
|---|---|---|---|---|---|
| ALL | 818 | +0.0004 (-0.0006 to +0.0014) | 2/3 | -0.0049 (-0.0063 to -0.0035) | 0/2 |
| legacy:competitor | 47 | +0.0002 (-0.0000 to +0.0005) | 2/3 | -0.0003 (-0.0006 to +0.0001) | 1/2 |
| legacy:days_since | 10 | +0.0000 (-0.0001 to +0.0001) | 1/3 | -0.0002 (-0.0003 to -0.0000) | 1/2 |
| legacy:delta | 23 | +0.0001 (-0.0001 to +0.0002) | 3/3 | -0.0001 (-0.0003 to +0.0001) | 1/2 |
| legacy:first_run | 1 | -0.0000 (-0.0000 to +0.0000) | 2/3 | +0.0000 (-0.0000 to +0.0000) | 1/2 |
| legacy:head_to_head | 9 | +0.0001 (-0.0000 to +0.0002) | 3/3 | -0.0001 (-0.0002 to +0.0001) | 1/2 |
| legacy:historic | 703 | -0.0003 (-0.0012 to +0.0006) | 1/3 | -0.0044 (-0.0056 to -0.0031) | 0/2 |
| legacy:matchup_ratings | 4 | +0.0007 (+0.0005 to +0.0009) | 3/3 | +0.0005 (+0.0003 to +0.0008) | 2/2 |
| legacy:price_price_final | 11 | +0.0001 (-0.0001 to +0.0002) | 2/3 | -0.0000 (-0.0002 to +0.0001) | 0/2 |
| legacy:run_ratings | 8 | +0.0003 (+0.0001 to +0.0004) | 3/3 | +0.0002 (+0.0000 to +0.0004) | 2/2 |
| legacy:trap_position | 2 | +0.0000 (-0.0000 to +0.0001) | 3/3 | +0.0000 (-0.0000 to +0.0001) | 2/2 |

## Single variables on the frozen baseline (top 25 by panel gain)

Each variable alone, its coefficient fitted on the baseline's fixed index (a cheap screen: it ranks, the block fits above decide).

### Over step 2

| Variable | Family | Panel gain (95%) | Years | Walk-forward gain | Years |
|---|---|---|---|---|---|
| `hr_rw120_sum_ru_weight_kg_delta` | legacy:delta | +0.00030 (+0.00015 to +0.00045) | 3/3 | +0.00027 | 2/2 |
| `hr_rw120_mea_ru_weight_kg_delta` | legacy:delta | +0.00025 (+0.00011 to +0.00039) | 3/3 | +0.00018 | 2/2 |
| `hr_logadj_hr_rw7_sum_ra_prize_total_stated` | legacy:historic | +0.00024 (+0.00011 to +0.00037) | 3/3 | +0.00032 | 2/2 |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | +0.00023 (+0.00010 to +0.00036) | 3/3 | +0.00024 | 2/2 |
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | legacy:matchup_ratings | +0.00020 (+0.00008 to +0.00033) | 2/3 | +0.00006 | 1/2 |
| `ru_logdayssince_tr_track_id` | legacy:days_since | +0.00020 (+0.00008 to +0.00032) | 3/3 | +0.00019 | 2/2 |
| `hps_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00020 (+0.00008 to +0.00031) | 3/3 | +0.00020 | 2/2 |
| `hdkp_rw14_sum_ru_capmetresbehind` | legacy:historic | +0.00019 (+0.00008 to +0.00031) | 3/3 | +0.00019 | 2/2 |
| `hdkp_rw120_mea_ru_toptwo` | legacy:historic | +0.00019 (+0.00008 to +0.00031) | 3/3 | +0.00026 | 2/2 |
| `hs_rw120_sum_ru_nap` | legacy:historic | +0.00019 (+0.00007 to +0.00031) | 3/3 | +0.00021 | 2/2 |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00018 (+0.00006 to +0.00029) | 3/3 | +0.00013 | 2/2 |
| `hdkp_rw120_mea_ru_logfinishingposition` | legacy:historic | +0.00017 (+0.00006 to +0.00028) | 3/3 | +0.00025 | 2/2 |
| `hs_rw120_sum_ru_ctrcapawaytime` | legacy:historic | +0.00017 (+0.00006 to +0.00028) | 3/3 | +0.00019 | 2/2 |
| `hr_rw30_sum_ru_weight_kg_delta` | legacy:delta | +0.00017 (+0.00006 to +0.00028) | 3/3 | +0.00015 | 2/2 |
| `hr_logadj_hr_rw7_sum_ru_count` | legacy:historic | +0.00017 (+0.00005 to +0.00029) | 3/3 | +0.00019 | 2/2 |
| `hdgkp_rw120_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00016 (+0.00006 to +0.00027) | 3/3 | +0.00021 | 2/2 |
| `hdkr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00016 (+0.00004 to +0.00027) | 3/3 | +0.00005 | 1/2 |
| `hdr_rw7_sum_ra_sum_ru_countpositionchange` | legacy:historic | +0.00015 (+0.00004 to +0.00027) | 3/3 | +0.00010 | 2/2 |
| `hr_rw7_sum_ra_entropyrating` | legacy:historic | +0.00015 (+0.00003 to +0.00026) | 3/3 | +0.00009 | 2/2 |
| `hr_rw7_matchuprate_ru_nfp` | legacy:matchup_ratings | +0.00014 (+0.00004 to +0.00024) | 2/3 | +0.00003 | 1/2 |
| `hks_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00014 (+0.00005 to +0.00024) | 3/3 | +0.00017 | 2/2 |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00014 (+0.00004 to +0.00024) | 3/3 | +0.00009 | 2/2 |
| `hdkp_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | +0.00014 (+0.00004 to +0.00024) | 3/3 | +0.00019 | 2/2 |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | +0.00013 (+0.00003 to +0.00024) | 3/3 | +0.00013 | 2/2 |
| `hs_rw120_mea_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00013 (+0.00003 to +0.00023) | 3/3 | +0.00007 | 2/2 |

Variables with a panel interval above zero and better in every year: 59 of 818.

### Over step 6

| Variable | Family | Panel gain (95%) | Years | Walk-forward gain | Years |
|---|---|---|---|---|---|
| `hr_rw7_matchuprate_ru_logcapmetresbehind` | legacy:matchup_ratings | +0.00025 (+0.00012 to +0.00039) | 3/3 | +0.00017 | 2/2 |
| `hr_rw7_matchuprate_ru_nfp` | legacy:matchup_ratings | +0.00018 (+0.00007 to +0.00029) | 3/3 | +0.00012 | 2/2 |
| `hps_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00018 (+0.00007 to +0.00028) | 3/3 | +0.00016 | 2/2 |
| `hdkr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00017 (+0.00005 to +0.00028) | 3/3 | +0.00006 | 1/2 |
| `hs_rw120_sum_ru_nap` | legacy:historic | +0.00015 (+0.00004 to +0.00025) | 2/3 | +0.00016 | 2/2 |
| `hdkpr_rw0_min_ru_act_runnerage` | legacy:historic | +0.00014 (+0.00003 to +0.00025) | 3/3 | +0.00001 | 1/2 |
| `hdm_rw0_min_ru_act_runnerage` | legacy:historic | +0.00014 (+0.00004 to +0.00025) | 3/3 | +0.00007 | 1/2 |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00014 (+0.00004 to +0.00024) | 3/3 | +0.00009 | 2/2 |
| `hs_rw120_mea_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00013 (+0.00003 to +0.00023) | 3/3 | +0.00008 | 2/2 |
| `hs_rw120_sum_ru_ctrcapawaytime` | legacy:historic | +0.00013 (+0.00003 to +0.00023) | 2/3 | +0.00014 | 2/2 |
| `hks_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00012 (+0.00004 to +0.00021) | 3/3 | +0.00014 | 2/2 |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | legacy:historic | +0.00012 (+0.00003 to +0.00021) | 3/3 | +0.00012 | 2/2 |
| `ho_rw120_mea_ru_countpositionchange` | legacy:historic | +0.00011 (+0.00003 to +0.00020) | 3/3 | +0.00016 | 2/2 |
| `hkpr_rw120_mea_ru_nrap` | legacy:historic | +0.00011 (+0.00002 to +0.00021) | 3/3 | -0.00005 | 1/2 |
| `hs_rw120_mea_ru_nfp_plus_ru_ctradjfloorspeed` | legacy:historic | +0.00011 (+0.00002 to +0.00021) | 3/3 | +0.00006 | 2/2 |
| `hdt_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00011 (+0.00002 to +0.00019) | 3/3 | +0.00006 | 2/2 |
| `hrr_rw120_sum_ru_floorspeed_diff` | legacy:head_to_head | +0.00011 (+0.00002 to +0.00020) | 3/3 | +0.00011 | 2/2 |
| `hkr_rw7_sum_ru_countpositionchange` | legacy:historic | +0.00010 (+0.00002 to +0.00019) | 3/3 | +0.00004 | 2/2 |
| `hpr_rw120_mea_ru_countpositionchange` | legacy:historic | +0.00010 (+0.00002 to +0.00019) | 3/3 | +0.00016 | 2/2 |
| `hgpr_rw0_max_ru_dog_born_month_id` | legacy:historic | +0.00010 (+0.00001 to +0.00019) | 3/3 | -0.00007 | 1/2 |
| `hgr_rw7_mea_ru_nap` | legacy:historic | +0.00010 (+0.00002 to +0.00018) | 3/3 | +0.00011 | 2/2 |
| `ht_rw7_sum_ru_ctrlogcapmetresbehind` | legacy:historic | +0.00010 (+0.00001 to +0.00018) | 3/3 | +0.00007 | 2/2 |
| `hgpt_rw120_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm` | legacy:historic | +0.00009 (+0.00002 to +0.00016) | 3/3 | +0.00009 | 2/2 |
| `hs_rw90_runrate_ru_ctrlogcapmetresbehind` | legacy:run_ratings | +0.00009 (+0.00001 to +0.00017) | 3/3 | +0.00007 | 2/2 |
| `hgpt_rw120_mea_ru_floorspeed` | legacy:historic | +0.00009 (+0.00001 to +0.00017) | 3/3 | +0.00009 | 2/2 |

Variables with a panel interval above zero and better in every year: 33 of 818.
