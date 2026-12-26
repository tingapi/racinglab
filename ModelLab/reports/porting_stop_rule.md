# The porting stop rule on VarLab store 0.9

Made 2026-12-26 13:23 by `src/modellab/bench/stoprule.py`, for the root chat's request `docs/requests/MODELLAB_porting_stop_rule.md`. VarLab store 0.9 (built 2026-12-25T21:56:36.107769); VarLabLegacy store 0.2. LightGBM as VarLab's benchmark (BENCHMARK.md section 9), the benchmark's 111,656 races (2017-2019); panel 2017-2019 and walk-forward 2018-2019; gains in nats per race, paired by race with 95% intervals; nothing from 2020 on. Seeds 0, 1, 2 (LightGBM `seed`, which drives the row bagging (0.8) and the feature fraction (0.5)).

**Rule (root `docs/DECISIONS.md`, 2026-12-24):** porting closes when the 818 legacy columns add under +0.0003 per race walk-forward over VarLab's set, or that gain's interval includes zero.

## B, VarLab's set

| Part | Tables | Columns |
|---|---|---|
| step 6, as VarLab publishes it (its own 60 s market columns) | the benchmark's step-6 tables | 380 |
| the E20 ports | age_rnr, beh_rnr, beh_trn, pace_hl7, pace_rank, vsm_scope (the port columns only) | 71 |
| round-2 block 2 | beh_trn_s, beh_rnr_s | 12 |
| massey_s | massey_s | 6 |
| weight (store 0.9) | wt_field, wt_change, wt_rel, wt_brd | 57 |
| **B** | | **526** |

The off-price set (`vsm` / `vsm_scope` at the off) is not in B: on store 0.8 it no longer beat the 60 s set (`reports/past_prices.md`). The control is every other catalog feature: 1369 columns from 32 tables. Legacy: the 818 VarLabLegacy columns.

## Results

Gain: the seeds' race gains averaged, then paired. Seed spread: the range of the seeds' own mean gains.

| Comparison | Cols added | Panel (95%) | Years | Seed spread | Walk-forward (95%) | Years | Seed spread | Rule |
|---|---|---|---|---|---|---|---|---|
| B over step 6 | 146 | +0.0017 (+0.0013 to +0.0021) | 3/3 | +0.0015 to +0.0018 | +0.0009 (+0.0003 to +0.0014) | 2/2 | +0.0004 to +0.0011 |  |
| 2. legacy over B (the stop-rule number) | 818 | +0.0007 (+0.0001 to +0.0012) | 2/3 | +0.0002 to +0.0009 | +0.0013 (+0.0006 to +0.0019) | 2/2 | +0.0007 to +0.0016 | **not met** (walk-forward +0.0013, interval above 0) |
| 3. control: the rest of the catalog over B | 1369 | +0.0016 (+0.0010 to +0.0022) | 3/3 | +0.0014 to +0.0018 | +0.0018 (+0.0012 to +0.0025) | 2/2 | +0.0016 to +0.0021 |  |
| 4. legacy over B + the whole catalog | 818 | +0.0006 (+0.0001 to +0.0010) | 3/3 | +0.0001 to +0.0008 | -0.0002 (-0.0007 to +0.0004) | 1/2 | -0.0005 to +0.0003 | **met** (walk-forward -0.0002, interval includes 0) |
| legacy over B, less the control's gain (B+L - B+C) | 818 vs 1369 | -0.0010 (-0.0016 to -0.0003) | 0/3 | -0.0016 to -0.0005 | -0.0006 (-0.0013 to +0.0002) | 0/2 | -0.0014 to -0.0000 |  |

Per seed, walk-forward:

| Comparison | seed 0 | seed 1 | seed 2 |
|---|---|---|---|
| B over step 6 | +0.0004 | +0.0011 | +0.0011 |
| 2. legacy over B (the stop-rule number) | +0.0007 | +0.0016 | +0.0016 |
| 3. control: the rest of the catalog over B | +0.0021 | +0.0018 | +0.0016 |
| 4. legacy over B + the whole catalog | -0.0005 | +0.0003 | -0.0003 |
| legacy over B, less the control's gain (B+L - B+C) | -0.0014 | -0.0003 | -0.0000 |

## Item 6: the legacy columns that carry the gain

Share of the trees' gain (split gain at the best iteration), averaged over the fits and seeds, in B+L. Base measure: the innermost runner measure of the column's name (approximate).

### B+L

Legacy columns' total share: 61.0% of the model's gain (818 of 1344 columns).

| Theme | Cols | Share |
|---|---|---|
| finishing | 102 | 8.15% |
| speed_figures | 120 | 6.62% |
| comments | 104 | 6.45% |
| race_value | 78 | 5.50% |
| metres_behind | 57 | 4.65% |
| early_pace | 44 | 4.47% |
| price_history | 44 | 3.93% |
| opponents_beaten | 47 | 3.92% |
| market_surprise | 18 | 2.06% |
| weight | 29 | 2.04% |
| position_change | 22 | 2.03% |
| home_time | 24 | 1.85% |
| age | 20 | 1.66% |
| layoff_changes | 26 | 1.63% |
| trap | 25 | 1.37% |
| price_now | 11 | 1.32% |
| head_to_head | 9 | 1.08% |
| run_ratings | 8 | 0.74% |
| experience | 11 | 0.66% |
| run_time | 10 | 0.52% |
| matchup_ratings | 4 | 0.18% |
| race_shape | 5 | 0.17% |

| Base measure | Cols | Share |
|---|---|---|
| `exc_one_inc_liv_win_mid_pri_0_prob_norm` | 65 | 6.56% |
| `nfp` | 87 | 6.47% |
| `winner` | 49 | 3.97% |
| `ctrcapawaytime` | 25 | 2.55% |
| `floorspeed` | 48 | 2.26% |
| `nap` | 19 | 2.22% |
| `count` | 32 | 2.16% |
| `ctrlogcapmetresbehind` | 19 | 1.82% |
| `troublespeed` | 21 | 1.77% |
| `countpositionchange` | 19 | 1.71% |
| `com_tbl` | 23 | 1.64% |
| `clearspeed` | 30 | 1.63% |
| `act_runnerage` | 19 | 1.61% |
| `capmetresbehind` | 23 | 1.61% |
| `weight_kg` | 21 | 1.53% |
| `normcapmetresbehind` | 17 | 1.44% |
| `ntp` | 25 | 1.37% |
| `ra_exc_one_inc_liv_win_pool` | 14 | 1.30% |
| `exc_one_inc_liv_win_mid_pri_0_npp` | 11 | 1.22% |
| `ctrcaphometime` | 10 | 1.02% |

| Column | Theme | Share |
|---|---|---|
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | price_now | 0.65% |
| `hgr_rw7_mea_ru_nap` | early_pace | 0.48% |
| `hkr_rw7_sum_ru_countpositionchange` | position_change | 0.35% |
| `hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed` | speed_figures | 0.32% |
| `hrr_rw120_mea_ru_floorspeed_diff` | head_to_head | 0.30% |
| `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp` | finishing | 0.29% |
| `hr_rw7_mea_ru_ctrcapawaytime` | early_pace | 0.26% |
| `hr_rw7_mea_ru_nap` | early_pace | 0.24% |
| `ru_exc_one_inc_liv_pla_mid_pri_0_prob_norm_log` | price_now | 0.23% |
| `ho_rw120_mea_ru_countpositionchange` | position_change | 0.23% |
| `hr_rw120_sum_ht_rw120_mea_ru_nfp_beat` | opponents_beaten | 0.23% |
| `hrr_rw120_sum_ru_floorspeed_diff` | head_to_head | 0.23% |
| `hr_rw7_sum_ru_weight_kg_delta` | weight | 0.22% |
| `hr_rw30_mea_ru_com_rai_ru_trap_higher_plus_hr_rw30_mea_ru_com_wid_ru_trap_lower` | comments | 0.22% |
| `hdkt_rw7_sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10` | market_surprise | 0.22% |
| `hr_rw120_mea_ru_weight_kg_delta` | weight | 0.22% |
| `hm_rw90_runrate_ru_ctrlogcapmetresbehind` | run_ratings | 0.22% |
| `hkr_rw7_mea_ru_normcapmetresbehind` | metres_behind | 0.21% |
| `hpr_rw120_mea_ra_exc_one_inc_liv_win_pool` | race_value | 0.21% |
| `hdr_rw7_sum_ra_sum_ru_countpositionchange` | position_change | 0.20% |

## Reading (ModelLab, 2026-12-26)

- **Over B, the rule is not met:** legacy adds +0.0013 walk-forward (+0.0006 to +0.0019, 2/2 years; every seed
  +0.0007 or more).
- **The control explains it:** VarLab's own unused catalog features add more over B than legacy does (+0.0018
  walk-forward, +0.0016 panel). Legacy over B is below the control (-0.0006 walk-forward, -0.0010 panel, 0 of 3 and
  0 of 2 years). So the legacy gain over B is no more than what more columns give LightGBM here; it is not
  knowledge VarLab lacks.
- **Over B + the whole catalog, the rule is met:** legacy adds -0.0002 walk-forward (-0.0007 to +0.0004; seeds
  -0.0005 to +0.0003). Panel +0.0006 (3/3), but the rule is read walk-forward.
- **B is not the best VarLab set:** the full catalog beats B by +0.0018 walk-forward. Leaving catalog features out of
  "the current best" cost more than any port added. For the final model, start from the whole catalog.
- **Seed spread is about the size of the threshold:** up to 0.0009 between seeds on one comparison (legacy over B,
  walk-forward +0.0007 to +0.0016). Single-seed results near +0.0003, as in the 0.7 and 0.8 reruns, are not reliable.
- Item 6 is given above for B+L because comparison 2 is not met; the legacy share is spread (no theme above 8.2%),
  as before. Whether porting closes is the human's decision (root `docs/DECISIONS.md`).
