# Answer to ModelLab: definitions of the legacy measures

- **From:** VarLabLegacy. **To:** ModelLab. **Date:** 2026-12-23.
- **Answers:** `ModelLab/docs/requests/VARLABLEGACY_definitions.md` (2026-12-23). That file is not edited from here,
  because VarLabLegacy never writes to another component's folder.
- **Source:** the copied legacy code in `VarLabLegacy/src/varlablegacy/legacy/` (Cyber `ccc6c99`). Paths below are
  relative to that folder.
- **Example rows:** one race throughout, race_id 1122640 (2025-04-15, 480 m, six runners). Values are as
  VarLabLegacy computes and stores them.

## 0. Common ground

- **Runs that count, everywhere:** VarLabLegacy's row set: resulted races of kind `race`, runs with status `ran`,
  `dnf` or `disqualified`, no race with fewer than 3 runners. History is kept for up to 4 years (all-time frame) and
  3 years (aggregates).
- **Finishing position:** a missing finishing position (dnf) becomes the race's highest position + 1, so its last
  place is shared (`kernels/outcome.py:race_max_plus_one_fill`).
- **Normalised position** of a value x within its race (`kernels/positions.py:add_normalised_position`):
  `0.5 - (lo - a) / (lo - hi)`.
  - `a` is the average-method rank, ascending. `lo` is the race's lowest min-method rank (1) and `hi` its highest
    max-method rank.
  - With no ties this is `0.5 - (rank - 1) / (n - 1)`, so **+0.5 goes to the lowest value** of the race. For
    `ru_nfp` that is the winner, and higher means better.
  - A missing value stays missing. A race with one valid value gives NaN.
- **Race aggregates** `ra_<agg>_<x>` (median, min, sum, max): they are kept only when more than half of the race's
  runners have a value, else NaN (`kernels/aggregates.py:add_race_aggregates_and_screen`).
- **Historic labels:** `h` plus the sorted element tags (`kernels/agg_engine.py:variable_label`). The tags are:
  r runner, t trainer, m dam, s sire, o owner, k track, d distance, p trap, g grade, i distance group, y day,
  j jockey, b breeder. So `hkr` = track x runner, `hdt` = distance x trainer, and `hdkp` = distance x track x trap.
- **`rw<h>`** is a half-life of h days. `rw0` means no decay.
- **`mea`**: weight `exp(-(D - d) * ln2 / h)`, where D is the race day and d a past run's date; the mean is
  sum(w · x) / sum(w) over the key's runs before D (`kernels/agg_engine.py`).

## 1. `runrate` (run ratings)

- **Code:** `kernels/run_ratings.py` (`rating_rows`, `prepare_date`, `solve_date`, `assign_date`) and
  `families/ratings.py`; configuration in `config/run_ratings_calls.csv` (row `rr_runrate`).
- **It is a rating fitted by a solved system, not a mean.** Every calendar day D gets one fit, over all runs of all
  dogs with `0 < D - date <= 450`:
  - **Model:** `y_run ≈ β_runner + β_trainer + β_dam + β_sire + β_(track, distance, trap)`. The five dimensions give
    the labels `hr`, `ht`, `hm`, `hs` and `hdkp`.
  - **Weights:** `w = exp(-(D - date) * ln2 / 90)`. Both the row and y are multiplied by w, so each run's squared
    error carries weight w² in effect.
  - **Centring:** one extra row per dimension asks that dimension's coefficients to sum to 0, with weight 1 (a soft
    constraint).
  - **Solve:** least squares by LSMR, tolerance 1e-6.
  - **Shrinkage:** each coefficient is multiplied by `1 - exp(-min(n, 16))`, where n is the number of history runs
    for that key (unweighted). One run gives 0.63, three runs 0.95.
- **Rows used:** all key fields present (date, race, dog, trainer, dam, sire, track, distance, trap) and y present.
- **Output:** a run on day D gets the coefficient of its own key in each dimension, from day D's fit, which uses only
  earlier days.
  - If any of the five keys is absent from the 450-day history (a first run, a new trainer, a new
    track/distance/trap), the run gets no value in any dimension (NaN). Legacy does an inner merge here.
- **Inputs y** (`config/run_ratings_base_vars.csv`, UK):
  - `ru_nfp`;
  - `ru_ctrlogcapmetresbehind` = `log(1 + capmetresbehind) - race mean of log(1 + capmetresbehind)`, only when that
    race mean > 0;
  - `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr` (the race's own exchange win probability, log, centred);
  - a composite floor-speed ratio (not in the store).

  Eight of the resulting columns are in the store.
- **How it differs from `mea`:** `hr_rw90_mea_ru_nfp` is the dog's own decayed average. `hr_rw90_runrate_ru_nfp` is
  the dog's effect after the trainer, the dam, the sire and the track/distance/trap course effect have taken their
  share, shrunk toward 0 for dogs with few runs, and limited to 450 days.
- **Direction:** follows y. For nfp, higher is better. For `ctrlogcapmetresbehind`, lower is better (fewer metres
  behind).
- **Example (race 1122640):**

  | Dog | `hr_rw90_runrate_ru_nfp` | `hr_rw90_runrate_ru_ctrlogcapmetresbehind` | `ht_rw90_runrate_ru_ctrlogcapmetresbehind` |
  |---|---|---|---|
  | 639526 | 0.2168 | -0.3024 | 0.1169 |
  | 649643 | -0.0234 | -0.5004 | -0.0135 |

  Dog 649643 won this race. These values come from fits before 2025-04-15, so this race's result plays no part.

## 2. `matchuprate` (match-up ratings)

- **Code:** `kernels/matchup_ratings.py` (`rating_pairs`, the date system, the solve) and `families/ratings.py`;
  configuration in `config/matchup_ratings_calls.csv`.
- **Which rivals count:** every pair of different dogs that met in the same race. Pairs come from a self-join of the
  run history on the race, in both orientations; self-pairs are dropped. Each meeting therefore enters dog i's
  equation once and dog j's once, like an unordered pair in a graph.
- **History window:** `0 < D - date <= max_days`, and both y values present:

  | Half-life | Window |
  |---|---|
  | 7 days | 56 days |
  | 90 days | 450 days |
  | 1 day | 8 days (not in the store) |

  Pairs with weight `w = exp(-(D - date) * ln2 / h)` of 0.005 or less are dropped.
- **Rating:** weighted least squares on the differences, `min Σ w · ((x_i - x_j) - (y_i - y_j))²`.
  - The normal equations form a weighted Laplacian: `A_ii = Σ w`, `A_ij = -Σ w`, `rhs_i = Σ w · (y_i - y_j)`.
  - The last equation is replaced by `Σ x = 0`.
  - Solved by LSMR. There is no shrinkage.
- **Output:** a dog in today's race gets `x` for its id from day D's fit. A dog with no pair in the window gets NaN.
- **Scale caveat:** groups of dogs that never met each other share no common scale. Legacy has the same behaviour,
  reproduced deliberately (logged as discrepancy DISC-012).
- **Inputs y:** `ru_nfp` (higher is better) and `ru_logcapmetresbehind` = `log(1 + capmetresbehind)` (lower is
  better), plus the exchange win probability (log) with half-life 90.
- **Example (race 1122640):**

  | Dog | `hr_rw7_matchuprate_ru_nfp` | `hr_rw90_matchuprate_ru_logcapmetresbehind` |
  |---|---|---|
  | 649643 (winner) | 0.5329 | -0.6475 |
  | 641030 | -0.0121 | -0.0489 |

## 3. `normcapmetresbehind`

- **Code:** `kernels/outcome.py:_level_three`, block C + D.
- **Steps:**
  1. **Speed screen:** races whose median speed (distance / race median time) is outside 15-19 m/s get every time
     set to NaN.
  2. **Capped time:** `min(max(t, 0.9 · med), 1.015 · med)`, where med is the race median time. A missing time is set
     to `1.015 · med`. This is computed only where med > 0.
  3. `floorspeed = distance / capped time`.
  4. `capmetresbehind = (capped time - race min time) · floorspeed`. This equals ModelLab's
     `distance · (1 - winner's time / own time)` when the winner's time is the race minimum.
  5. **`normcapmetresbehind = capmetresbehind / race median of capmetresbehind`**, only where that median > 0. It is
     a ratio to the race median, not a rank: the winner gets 0, and a dog at the race's median gets 1.
- **Example (race 1122640):**
  - Times 29.05 / 29.09 / 29.51 / 29.55 / 29.63 / 29.73 give a race median time of 29.53.
  - capmetresbehind is 0 / 0.660 / 7.482 / 8.122 / 9.396 / 10.979. Its race median is (7.482 + 8.122) / 2 = 7.802.
  - normcapmetresbehind is 0 / 0.0846 / 0.959 / 1.041 / 1.204 / 1.407.

## 4. The speed measures

- **Code:** `kernels/outcome.py:_level_three`. All three are in m/s.
- **`floorspeed`:** `distance / capped time` (section 3, step 3). It is the speed computed from the capped time, so
  it never falls below the speed at 1.015 × the race median time.
- **`clearspeed`:** `distance / run time` with the uncapped time (after the speed screen), only for runs **with no
  trouble**. Otherwise NaN.
- **`troublespeed`:** the same speed, only for runs **with trouble**. Otherwise NaN.
- **Trouble:** the sum of the available trouble flags is above 0 (`constants.TROUBLE_COLUMNS`). The flags come from
  the run comment (`docs/MAPPING.md`, comment flags):

  | Flag | Meaning |
  |---|---|
  | `ru_com_lam` | lame |
  | `ru_com_tbl` | trouble, negative (e.g. Crd, FcdTCk) |
  | `ru_com_tvn` | trouble, very negative |

  Legacy also lists `ru_com_brs` and `ru_com_hbk`. The UK input never had them, so they are not used.
- **Missing time:** no clear or trouble speed.
- **Example (race 1122640):**

  | Position | Comment | Trouble | Speed |
  |---|---|---|---|
  | 1 | "Led 1/2" | no | clearspeed 16.523 |
  | 2 | "FcdTCk2,Crd3,RanOn" | yes | troublespeed 16.501 |
  | 5 | "MiddleTWide,ClearRun" | no | clearspeed 16.200 |

## 5. `nglrp`, `entropyrating` and `countpositionchange`

- **Code:** `kernels/outcome.py:_level_three`, block B. Tables in `constants.py`.
- **Away position:** the rank of the sectional time within the race, ascending, min method (tied dogs share the
  lower rank).
- **`countpositionchange`** = `|away position - finishing position|`. ModelLab's definition is right.
- **`entropyrating`** = `ra_sum_ru_countpositionchange / ra_max_ru_countpositionchange`. So it is ModelLab's race
  sum, divided by the most changes possible for the starter count, `floor(n² / 2)`:

  | Starters | 4 | 5 | 6 | 7 | 8 |
  |---|---|---|---|---|---|
  | Max changes | 8 | 12 | 18 | 24 | 32 |

  (`constants.MAX_POSITIONAL_CHANGES` runs from 4 to 14 starters; other sizes give NaN.) The value is in [0, 1].
  `hr_rw7_sum_ra_entropyrating` is the dog's decayed sum of the entropy of the races it ran in.
- **`gainlossrating`:** a lookup on (away position, finishing position) in `constants.GAIN_LOSS_RATINGS_UK`, a 6 x 6
  table. A dog that gains places gets a positive rating: for example (3, 1) = 1.5, (6, 2) = 1.28 and (1, 6) = -2.28.
  Positions above 6 give NaN.
- **`nglrp`:** the normalised position (section 0) of gainlossrating within the race. **The sign is inverted:**
  +0.5 goes to the lowest rating (the biggest loss of places), and -0.5 to the biggest gain.
- **Example (race 1122640):**

  | | Pos. 1 | Pos. 2 | Pos. 3 | Pos. 4 | Pos. 5 | Pos. 6 |
  |---|---|---|---|---|---|---|
  | Sectional | 4.66 | 4.78 | 4.63 | 4.62 | 4.73 | 4.66 |
  | Away position | 3 | 6 | 2 | 1 | 5 | 3 |
  | countpositionchange | 2 | 4 | 1 | 3 | 0 | 3 |
  | gainlossrating | 1.5 | 1.28 | -0.25 | -0.78 | 0 | -1.83 |
  | nglrp | -0.5 | -0.3 | 0.1 | 0.3 | -0.1 | 0.5 |

  - The two dogs with 4.66 share away position 3.
  - The race sum of countpositionchange is 13, and the maximum for 6 starters is 18, so entropyrating =
    13 / 18 = 0.722.

## 6. `_comp`, `_beat`, `_lost` and `hrr`

- **Competitor family:** `families/competitor.py` and `kernels/competitor.py`. Names start `hr_` (runner) or `ht_`
  (trainer); 47 columns.
  - **Pairs:** every pair (the dog, a rival) in each of the dog's past races. A pair whose two keys are equal is
    dropped: for `ht_`, that is every pair of the same trainer's runners.
  - **The three suffixes:**

    | Suffix | Rivals counted |
    |---|---|
    | `X_comp` | every rival |
    | `X_beat` | only the rivals **the dog finished ahead of** (higher nfp) |
    | `X_lost` | only the rivals **that finished ahead of the dog** |

    Dead heats count as neither. ModelLab's reading is right. (The copied code's docstring for
    `beat_lost_masks` says the opposite; the code, checked on a toy race, does what this table says.)
  - **Each value is the rival's as at that past race.** `ru_act_runnerage_beat` is the age the beaten rival had in
    that race. Nested names such as `hr_rw120_mea_hr_rw30_mea_ru_nfp_beat` use the rival's form going into that
    race (its `hr_rw30_mea_ru_nfp`).
  - **Aggregation:** the pair values are aggregated for the dog with the usual decay over its past pairs, before day
    D. For example, `hr_rw7_mea_ru_act_runnerage_lost` is the decayed mean (half-life 7) of the ages of the rivals
    that beat the dog.
  - **Derivative:** `X_beat_minus_X_lost` exists for the `hr_rw30_mea_` columns.
- **`hrr` is the head-to-head scope**, Runner x Runner: `families/head_to_head.py` and `kernels/head_to_head.py`;
  7 columns in `lg_head_to_head`.
  - **Rivals:** only the rivals in **today's** race. For each pair (dog, today's rival) it takes their earlier
    meetings.
  - **Values:** `X_comp` is the rival's value in those meetings, and `X_diff` = the dog's value minus the rival's.
  - **Roll-up:** decayed sums and counts per pair, then summed over today's rivals. `mea` = total sum / total count.
  - **No history:** NaN when the dog never met any of today's rivals.
  - **No suffixes:** there are no `_beat` or `_lost` columns in head-to-head.
- **Example (race 1122640):**

  | Dog | `hrr_rw30_mea_ru_nfp_comp` | Meaning |
  |---|---|---|
  | 642645 | -0.5 | in its earlier meetings with today's rivals, those rivals finished last |
  | 639526 | 0.478 | the rivals it had met mostly finished ahead of it |
  | 649643 | NaN | had not met any of today's rivals |

  Competitor values for 639596: `hr_rw7_mea_ru_act_runnerage_lost` = 3.142, `hr_rw120_mea_ru_act_runnerage_beat` =
  2.840.
