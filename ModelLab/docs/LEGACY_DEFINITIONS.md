# Legacy variable definitions (reverse-engineered, plan A)

Step 1 of the porting plan (`reports/legacy_porting.md`): what the VarLabLegacy names mean, from the names, the
published store (`feat.*`, `feat.catalog`, `VarLabLegacy/docs/STORE.md`) and tests on its values over the benchmark
rows (2017-2019). No legacy code or VarLabLegacy internals were read. Step 2 rebuilds the leading columns from
DBLab's data and checks them value by value; anything that fails there goes to the human for the legacy code.

**What this is (the human, 2026-12-22):** the legacy rules and code here describe how the historic values were
computed, so ModelLab can match and understand them. They are not a statement of the right way to compute a
feature: a port to VarLab is designed on its merits, and keeps a legacy rule only where it earns its place.

Confidence: **confirmed** (a test on the values settles it), **strong** (several independent signs), **guess**
(the name only). Definitions from the human (2026-12-21, 2026-12-22) are marked **given**.

## 1. The grammar

`h<scope>_rw<n>_<agg>_<measure>`: aggregate `measure` over the past runs that share the current run's `scope`,
weighted by `rw<n>`.

### Scope letters

The last letter is the entity whose history is read; the letters before it narrow it to past runs with the same
context as today's race. A scope with no entity letter (`hdkp`, `hdgkp`, ...) reads every runner's history in that
context (a course baseline).

| Letter | Meaning | Confidence | Evidence |
|---|---|---|---|
| r | the runner | confirmed | `hr_*` differs between any two runners (agreement 0.000) |
| t | the trainer | confirmed | runners in one race with the same trainer agree on every `*t_*` column (1.000; random pairs 0.07) |
| m | the dam | confirmed | same-dam pairs agree on every `*m_*` column (1.000) |
| s | the sire | confirmed | same-sire pairs agree on every `*s_*` column (1.000) |
| o | the owner | given (2026-12-22) | same-dam pairs agree 0.44, same-trainer 0.19, random 0.01: owners keep litters and trainers |
| k | the track | strong | nearest VarLab features of `hkr_*` are `rnr_trk__*` (18 of 41) |
| d | the distance | strong | `hdkr_*` nearest `rnr_trk_dst__*` (12 of 20); `hdkp_*` nearest `trk_dst_trp__*` |
| g | the grade | strong | `hgr_*` nearest `rnr_grd__*` (13 of 31) |
| p | the trap | strong | `hpr_*` nearest `rnr_trp__*` (12 of 20); every scope without an entity has p, and none is constant within a race |
| rr, tt | runner vs runner, trainer vs trainer | guess | 7 and 2 columns |

Other prefixes: `ky_<agg>_<x>` an aggregate of x over all runs on one track on one day (given: `ky_mea_ra_max_runspeed`
= the mean winning speed at track X on day Y), so a track-day variant; `ru_` a value of the runner's run; `ra_` a race-level value, or `ra_<agg>_` an aggregate over the
runners of one race (`ra_mea_hr_rw30_mea_ru_nfp` = the field's mean form); a name nests these, read from the outside
in.

### Weights `rw<n>`

| Part | Meaning | Confidence |
|---|---|---|
| `rw0` | all past runs, unweighted | confirmed: `rw0_sum_ru_count` is always a whole number |
| `rw<n>`, n = 7, 14, 30, 90, 120 | **exponential decay with a half-life of n days over all past runs, not an n-day window**: weight 0.5^(days ago / n) | given (2026-12-22); fits the values (`hr_rw7_*` present for 95% of runners, `hr_rw120_sum_ru_count` fractional) |

**History scope (found in step 2, 2026-12-22):** past runs are races only (no trials), resulted, status ran / dnf /
disqualified, in races with 3 or more such runs; and only runs on or after (first day of the previous month) - 1095
days. So `rw0` is a 3-year lookback, not all history. The human: the lookback was for computing time and memory only,
not for accuracy, so a port need not keep it; the rebuild keeps it only to match the store.

The catalog's `decay` column writes these as `7d`, `120d`; VarLab's `hl<n>d` is a half-life too, so `rw120` and `hl120d`
weight runs the same way (the day count and its origin are for step 2 to match).

### Aggregates

| Agg | Meaning | Confidence |
|---|---|---|
| `sum` | weighted sum (`rw0`: plain sum) | strong |
| `mea` | weighted mean | strong |
| `max`, `min` | over the past runs (`rw0` only in the top columns) | strong |
| `med` | median (in `ra_med_`) | guess |
| `runrate`, `matchuprate` | rating fits (run ratings, matchup ratings families) | guess |

### Operators inside a measure

| Part | Meaning | Confidence |
|---|---|---|
| `logadj_<x>` | ln(1 + x) (a count of 1 gives 0.6931) | confirmed |
| `inv_<x>_plus_1` | 1 / (x + 1) (max 0.5) | confirmed |
| `<a>_divby_<b>_plus_<c>` | a / (b + c): a rate shrunk by c pseudo-runs (`_plus_10`, `_plus_1`) | strong |
| `<a>_minus_<b>`, `<a>_by_<b>` | a - b, a x b (`winner_by_ra_prize_total_stated` = prize money won) | strong |
| `ctr` | centred in the race: minus the race's median in that run (e.g. `ctrcap<time>` = capped time minus the race median capped time) | given (2026-12-22); step 2 checks whether the median is of capped values |
| `norm` | rescaled to the race (positions to -0.5..+0.5) | strong |
| `log` | natural log | strong |
| `_delta` | change from the previous value (last run, or the same variable one run earlier) | guess |
| `_comp`, `_beat`, `_lost` | the same measure over the opponents met, beaten, lost to | strong (values); exact pairing in step 2 |
| `rank_norm`, `_low_`, `_lowest_`, `_highest_` | the runner's rank in today's race, normalised; is it the lowest / highest | guess |
| `_eq_05` | `nfp_eq_05`: nfp = 0.5 (a win) | guess |

## 2. The leading measures

Signs from the correlation with winning over 2017-2019.

| Measure | Meaning | Confidence |
|---|---|---|
| `nfp` | normalised finish position, -0.5 last to +0.5 winner | given; sign confirmed (higher wins) |
| `nap` | normalised away position: as nfp, at the first crossing of the finish line | given; range -0.5..+0.5. Values outside it are errors (given): 15 rows in 2017-2019 in store 0.1, float32 underflow, NaN from store 0.2 (section 5) |
| `nhp` | normalised home position: the runner's rank in the race on home time (the time from the away point to the finish), -0.5..+0.5; the dog that ran the home section fastest is at the good end | given |
| `nglrp` | normalised gain-loss runner position: the runner's rank in the race on positions gained or lost between the away point and the finish | given (exact formula needs the legacy code) |
| `ntp` | normalised trap (`low_ru_ntp`: drawn on the inside?) | guess |
| `nrap` | normalised rank of the runner's age in the race, -0.5..+0.5; **+0.5 is the youngest** (it moves with the birth month) | given; side confirmed |
| `act_runnerage` | age in years at the run (median 2.1; some negative values: bad birth dates) | strong |
| `dog_born_month_id` | birth month as a day number from 1899-12-30 (93 values, 40,000-43,370 = 2009-2018) | strong |
| `cap` | capped, so one troubled run cannot skew an average: e.g. a run time capped at X times the race's or the winner's median. X and the reference per measure are for step 2 | given (the idea) |
| `capawaytime`, `caphometime` | capped away time (start to the first crossing) and home time (away point to finish); lower wins | given / strong |
| `capmetresbehind` | capped metres behind the winner at the finish (0 for the winner; max 284 in a mean, so the cap is relative, not a fixed number) | strong |
| `countpositionchange` | the runner's position changes over the timing points to the finish; `ra_sum_` of it is the race's total, the race "entropy" the human describes; per-runner maximum in a race is usually 18, race totals average about 8.7 | given (race total) / strong (per runner) |
| `entropyrating` | a race-level disorder score related to nglrp, 0 to about 1.1 | given (relation); formula needs the legacy code |
| `exc_one_inc_liv_win_mid_pri_0_prob` | the exchange win probability from the mid price 60 s before the off (`decision_lead_s` 60); `norm` scaled to sum to 1 over the race; `bac`: back price | strong |
| `winner_minus_<prob>` | won (0/1) minus the market's normalised probability: winning above the market | strong |
| `prize_total_stated`, `exc_..._win_pool` | the race's stated total prize; the exchange win pool | strong |
| `weight_kg` | the runner's weight | strong |
| `count` | runs | confirmed |

## 3. The leading columns decoded

| Column | Reading |
|---|---|
| `hr_rw7_mea_ru_nap` | the runner's recent mean away position (7-day decay) |
| `hgr_rw7_mea_ru_nap` | the same, over its past runs in today's grade |
| `hr_rw7_mea_ru_ctrcapawaytime` | its recent mean away time relative to each race's field |
| `hdkpr_rw0_min_ru_act_runnerage` | its youngest age when running this distance, track and trap: the age at its first such run |
| `hgpr_rw120_mea_ru_nrap` | its mean age rank in past runs in this grade and trap |
| `hkr_rw0_max_ru_dog_born_month_id` | its birth month (a constant per dog; max = the value) |
| `hkt_rw120_sum_ru_winner_minus_..._prob_norm` | the trainer's wins above the market at this track, 120-day decay |
| `hkt_rw7_sum_ru_ctrlogcapmetresbehind` | the trainer's recent log metres behind at this track, relative to each field |
| `hkr_rw7_sum_ru_countpositionchange` | the runner's recent position changes at this track |
| `ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime_plus_ky_mea_<A>_minus_ky_mea_<B>` | the run's away time as a ratio to the course's typical fastest away time (distance and track, 120-day decay), corrected by the track-day variant: plus the day's mean expected ratio (from the runners' 30-day form) minus the day's mean actual ratio. A going-adjusted away figure (given: the variant uses the whole day, to rate the run against the track's average that day); the home-time twin is the same on home time |
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` | log market probability now (the top LightGBM column; VarLab has it as `bf`) |

## 4. To settle in step 2

Settled 2026-12-23 (`reports/legacy_rebuild.md`): decay in whole days, race day excluded; `ctrcapawaytime` centres on
the race median of the raw times, `ctrlogcapmetresbehind` on the race mean of the log; metres behind caps the time at
1.015 x the race median run time; Betfair prices need both books within 2% per runner (the human); one track-day
(`ky`) column rebuilt (98.6%); `countpositionchange` = abs(away rank - finish rank); `nhp` ranks home time (capped run
time - capped away time), ties in finishing order (97.9%); `normrunnerweight` = weight / race median weight - 1 (given;
100%). Item 6 answered by VarLabLegacy (section 5).

1. The decay's day count: whole days between race dates, and today's race day excluded (as-at says so).
2. `ctr`: whether the race median is of the capped or the raw values, and how runners without a time count.
3. The cap per measure (X, and race vs winner median); the track-day variant uses the whole day (given), so it can only apply to past days' runs; step 2 checks that.
4. `nhp` ties and the normalisation (rank, or scaled time).
5. `countpositionchange`: which timing points (DBLab's sectional positions), and absolute moves or swaps.
6. Needs the legacy code (the human has it): the exact `nglrp` and `entropyrating` formulas. Neither is in a
   leading column, so they wait.

## 5. VarLabLegacy's definitions (answered 2026-12-23)

From `VarLabLegacy/docs/LEGACY_DEFINITIONS_ANSWER.md` (the copied legacy code, Cyber `ccc6c99`), checked by ModelLab
against the store where its inputs allow. As before: for understanding the historic values, not a spec.

**Common rules (new to ModelLab):**
- The normalised position is `0.5 - (lo - a) / (lo - hi)`: `a` is the average rank, ascending, and `lo` / `hi` are the
  race's lowest min-rank and highest max-rank. So +0.5 goes to the lowest value, and ties are averaged. A dnf's finishing
  position is the race's highest + 1, shared.
- A race aggregate (`ra_median`, `ra_min`, `ra_sum`, `ra_max`) is kept only when more than half the race's runners have
  a value.
- **Speed screen:** a race whose median speed (distance / race median time) is outside 15-19 m/s gets every time set
  to NaN. Capped time = `min(max(t, 0.9 med), 1.015 med)`, and a missing time is set to 1.015 med.
- More scope letters: i distance group, y day, j jockey, b breeder.

| Measure | Definition | ModelLab's check |
|---|---|---|
| `floorspeed` | distance / capped time (m/s) | 97.8-99.9% (2 columns) |
| `capmetresbehind` | (capped time - race min time) x floorspeed; = distance x (1 - min / capped) | as rebuilt before |
| `normcapmetresbehind` | capmetresbehind / race median of it (where > 0): winner 0, median dog 1 | 99.5%, 99.98% (with the screen, the 0.9 cap and the half rule) |
| `clearspeed`, `troublespeed` | distance / uncapped time, for runs without / with a trouble flag from the comment (`ru_com_lam`, `ru_com_tbl`, `ru_com_tvn`) | not checked (comment flags not rebuilt) |
| `entropyrating` | race sum of `countpositionchange` / floor(n^2 / 2), 4-14 starters; in [0, 1] | 100% (`hr_rw7_sum_ra_entropyrating`) |
| `gainlossrating`, `nglrp` | a 6 x 6 lookup on (away position, finishing position), positive for places gained; `nglrp` = its normalised position, **inverted**: +0.5 = the biggest loss of places | not checked (the table is in VarLabLegacy's code) |
| `runrate` | per day D, a weighted least-squares fit over runs 1-450 days old: y = runner + trainer + dam + sire + (track, distance, trap), weight 0.5^(age / 90), effects softly centred to sum 0, each shrunk by 1 - exp(-min(n, 16)); a run with any key new to the window gets NaN | not checked (a solved system) |
| `matchuprate` | per day D, a pairwise rating from dogs that met in the same race: least squares on (x_i - x_j) = (y_i - y_j), weighted 0.5^(age / h), window 56 days (h = 7) or 450 (h = 90), sum of x = 0, no shrinkage; groups that never met share no scale | not checked |
| `_comp` / `_beat` / `_lost` | over the dog's past races: every rival / the rivals it finished ahead of / the rivals that finished ahead of it (dead heats neither), each rival's value as at that race | ModelLab's reading confirmed |
| `hrr` | head-to-head: only today's rivals, from past meetings with them; `X_comp` = the rival's value, `X_diff` = the dog's minus the rival's | |

**The `nap` range (`VarLabLegacy/docs/NAP_RANGE_ANSWER.md`):** legacy's means are float32. With a 7-day half-life, a
weight leaves float32's normal range after 882 days. So a mean resting only on runs 882-1,095 days old is rounding
noise. That gives 97 out-of-range values in the store and about 0.1% of `hr_rw7_mea_ru_nap` unreliable; half-lives of
14 days or more are safe. It also explains ModelLab's 0.02% of `rw7` mismatches, where ModelLab's float64 values are
the true means. VarLabLegacy's store 0.2 (2026-12-24) makes a 7-day mean resting only on underflowed weights NaN.
Checked by ModelLab on 0.2: no value of `hr_rw7_mea_ru_nap`, `hgr_rw7_mea_ru_nap` or `hgkt_rw7_mea_ru_nglrp` lies
outside +-0.5 beyond float32 rounding (7 values at 0.50000006, none higher; 97 out of range in 0.1). No workaround is
needed from store 0.2 on. Runs without a sectional are mostly races under 300 m (DBLab asked to confirm).

**`ru_prox_mea_<x>` (ModelLab, 2026-12-25):** for today's race, the dog's value of `<x>` minus the mean of the other
runners' values, each weighted by 1 / |trap difference| (runners with no value left out). Checked on
`ru_prox_mea_hr_rw30_mea_ru_weight_kg` with `<x>` rebuilt from ModelLab's unscreened history (DBLab build 46): 88.8%
of values within 1e-3, correlation 0.993; the plain field mean gives 0.969, half-life weights in trap distance less.
The remainder is likely the weight screen of store 0.2.
