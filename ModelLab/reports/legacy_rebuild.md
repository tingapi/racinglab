# Step 2: legacy columns rebuilt from DBLab and matched to the store

Made 2026-12-22, loose ends 2026-12-23, by ModelLab (`src/modellab/bench/rebuild.py`; the test scripts are not kept). Inputs:
- DBLab build 46 (contract 2.2), read once into `outputs/legacy_rebuild/` through `modellab.inputs`;
- VarLabLegacy store 0.1 values on the 665,926 benchmark rows (2017-2019), cached in `outputs/legacy_assessment`.

The store was built from DBLab builds 36 and 37, so a few runs can differ through data alone. "Match" is the share
of rows where both have a value and they agree within 1e-4 (relative above 1); the store is float32.

**What this is (the human, 2026-12-22):** the legacy rules and code here describe how the historic values were
computed, so ModelLab can match and understand them. They are not a statement of the right way to compute a
feature: a port to VarLab is designed on its merits, and keeps a legacy rule only where it earns its place.

## History: what legacy reads

| Rule | Evidence |
|---|---|
| Past runs: races only (no trials), resulted, status ran / dnf / disqualified | adding trials breaks every count |
| Races with fewer than 3 such runs are left out of history (as out of the store's rows) | a 1-runner walkover was the extra run behind a dog's +1 count |
| Window: runs on or after (first day of the previous month) - 1095 days, before the race day. The human: kept for computing time and memory, not accuracy | course counts plateau; this start matches every target month, 99.6-100% |
| `rw<n>`: weight 0.5^(days ago / n) | 7- and 120-day counts exact |

## Columns

| Column | Rebuilt as | Match | Corr |
|---|---|---|---|
| `hr_inv_hr_rw0_sum_ru_count_plus_1` | 1 / (runs in the window + 1) | 100.00% | 1.000000 |
| `hr_rw120_sum_ru_count`, `hr_logadj_hr_rw7_sum_ru_count` | decayed counts | 97.7-100% (before the window was found) | 0.99999 |
| `hdkp_logadj_hdkp_rw0_sum_ru_count` | ln(1 + runs at this distance, track, trap) | 99.9% from 2019-04, 100% a month with the exact window start | |
| `hkr_rw0_max_ru_dog_born_month_id` | birth month as days from 1899-12-30 | 100.00% | 1.000000 |
| `hr_rw120_mea_ru_nfp` | nfp = 0.5 - (rank - 1) / (n - 1): rank by position, ties averaged, dnf / disqualified last; n = runs in the race | 100.00% | 1.000000 |
| `hr_rw7_mea_ru_nap` | the same on sectional time (fastest first), n = runners with a sectional; none without one | 100.00% | 1.000000 |
| `hdkpr_rw0_min_ru_act_runnerage` | (race date - birth month) in days / 365 | 100.00% | 1.000000 |
| `hkpr_rw120_mea_ru_nrap` | nrap: rank by age, youngest first, ties averaged, n = runners with an age | 100.00% | 1.000000 |
| `hr_rw7_mea_ru_ctrcapawaytime` (and `_sum_`) | the human's code: away time clipped to [0.9, 1.05] x race median, 1.05 x median when missing; minus the race median of the raw away times | 99.98% | 0.99993 |
| `hkr_rw7_sum_ru_countpositionchange` | per runner: abs(away rank - finish rank), ties at the lowest rank. The race "entropy" is the `ra_sum_` of it | 99.96% | 0.999996 |
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` (current race) | ln of (2 / (back0 + lay0)) normalised over the race; Betfair win, 60 s before the off; NULL for the race unless both books are within 2% per runner (below) | 100.00% | 1.000000 |
| `hr_rw0_max_ru_..._prob_norm`, `hdkr_rw7_sum_ru_winner_minus_ru_..._prob_norm` (history) | the probability at the **off**, same 2% rule; won - probability | 99.84%, 98.65% | 0.9997, 0.9982 |
| `hko_rw0_min_`, `hr_rw7_sum_`, `hkr_rw120_sum_ru_..._prob_norm_log` (history) | ln probability: at the off for past runs **in the target's month**, 60 s for earlier months (below) | 99.6%, 94.6%, 84.0% | 0.9996, 0.9976, 0.9990 |
| `hkr_rw0_max_ru_logcapmetresbehind` | ln(1 + metres behind); metres = distance x (1 - winner's time / own time), own time capped at 1.015 x the race median run time, a missing time (dnf, disqualified) at the cap | 98.9% (single-run rows 100%) | 0.9949 |
| `hkr_rw0_max_ru_ctrlogcapmetresbehind` | the same minus the race **mean** of it (not the median) | 99.6% | 0.9978 |
| `hdp_`, `hdkp_`, `hm_` metres-behind columns over many runners | the same | 0.5-56%, median relative error 0.02-0.05%, 95% within 1% | 0.995-0.9995 |
| `ru_weight_kg`, `ra_med_ru_weight_kg`, `ru_weight_kg_delta` (8 columns) | weight; race median; change from the dog's previous history run | 99.8-100%; delta 98-100% | 1.000 |
| `ru_normrunnerweight` (the human: weight / race median weight - 1, from the prior run) | in history, the past run's own weight over its race's median | 98.3-100% (single runs 100%) | |
| `ru_nhp` (the human: normalised home position) | 0.5 - (rank - 1) / (n - 1) on home time = capped run time - capped away time (the two caps above), float32, ties in finishing order | single runs 97.9%; columns 18-91% | 0.996-0.998 |
| `hr_rw30_mea_[X + ky_mea(hr_rw30_mea X) - ky_mea(X)]`, X = capped away time / `hdk_rw120_mea_ra_min` of it | the track-distance mean is over runs (a race counts by its runners); each ky mean is over the track-day's runs that have the value | 98.59% | 0.99984 |

## Rules found 2026-12-23

- **Price validity (the human: 2% per runner, for fields of any size):** a race's Betfair prices count only if every
  runner is priced, the back book sum(1/back) is in [1, 1 + 0.02 n] and the lay book sum(1/lay) in [1 - 0.02 n, 1).
  On the current price this NULLs 4,921 of the store's 6,004 NULL races and no race the store prices; in every field
  size the widest race kept sits just inside it (5 runners: 1.0995 / 0.9005). A flat 12% fits 6-runner races only.
  The other 1,083 NULL races look normal at 60 s and at every other point: probably builds 36/37 data.
- **History prices at two points:** the probability (`prob_norm`, and won minus it) is at the off throughout. The log
  of it is at the off only for past runs in the target race's own calendar month (100% of single-run rows) and at
  60 s for earlier months (99%), whatever the off basis. It looks like an artefact of a month-by-month build (the
  current month recomputed from post-race data, earlier months kept as stored), not a rule to port.
- **The 12,812 "no sectional" rows were ModelLab's bug, not data:** `rebuild.windowed` dropped a history whose decayed
  weight was below 1e-12 (a 7-day half-life and a last run 9 months back). Presence now comes from an unweighted
  count; `hr_rw7_mea_ru_nap` has 0 store-only rows (99.98%). No question for VarLabLegacy.
- **Metres behind** as in the table. Many-runner scopes stay below 60% within 1e-4 while single runs match 100%: small
  per-run input differences add up over thousands of runs (build 46 vs 36/37 run times), not a formula gap.

## Open

1. **Grade (g):** legacy's grade groups; not needed unless shown to add value (grade test below).
2. **`nhp` near-ties:** 2% of single runs differ where two home times are equal or a float rounding apart; legacy's
   precision decided them, so columns over many runs match less (corr stays 0.996+). Not worth chasing.
3. The 1,083 current-price NULL races and the remaining ~1-5% of history price rows: most likely input differences.
4. Not decoded: the speed measures inside the other `ky` columns (floorspeed, clearspeed, troublespeed), home time,
   `nglrp`, `entropyrating`.
5. DBLab has some weights of 0.0 kg (seen in dogs' histories; a race median of 0 makes `normrunnerweight` infinite in
   the store too): worth a DBLab note before any weight port.

## Grade test (2026-12-22): are legacy's grade groups worth having?

The human holds legacy's grade groups but expects them to be sub-optimal; they are wanted only if proven to add value.
LightGBM over step 6 (VarLab's benchmark set and fit), panel folds 2017-2019 and walk-forward 2018; gain in nats
per race, paired by race (95%).

- **Builder check:** the general builder (`rebuild.build`) on the 95 non-grade columns with decoded measures: 65 at
  99.9% or better, median 100%; weakest prize won (median 94%, corr 0.9995), so the rebuild is faithful.
- **The groups differ from DBLab's grade:** the 39 rebuildable grade columns with `class_raw` match the store on
  7-69% of rows (corr 0.64-0.99), and the store has values on up to 72,000 rows where `class_raw` has no history:
  legacy's groups are much broader.

| Block | Panel | Years | Walk-forward 2018 |
|---|---|---|---|
| 39 grade columns, stored (legacy groups) - BASE | +0.0006 (+0.0000 to +0.0012) | 3/3 | -0.0002 |
| the same with DBLab's raw grade - BASE | +0.0003 (-0.0002 to +0.0008) | 2/3 | -0.0009 |
| the same with no grade in the scope - BASE | **+0.0009** (+0.0003 to +0.0015) | 3/3 | +0.0003 |
| legacy groups - no grade | -0.0003 (-0.0009 to +0.0002) | 0/3 | -0.0005 |
| no grade - raw grade | +0.0006 (+0.0001 to +0.0011) | 3/3 | +0.0012 (+0.0002 to +0.0023) |
| all 818 - all 818 without the 188 grade-scoped columns | +0.0000 (-0.0006 to +0.0006) | 2/3 | +0.0008 (-0.0003 to +0.0018) |

**Reading:** legacy's grade groups are not proven to add value. On the rebuildable columns, taking grade out of the
scope does as well or better in every year (panel -0.0003 for the groups, 0/3). Scoping by DBLab's raw grade is
worse than both (the history gets too thin). Removing all 188 grade-scoped columns from the full set costs nothing on
the panel (+0.0000); walk-forward 2018 leans to the groups (+0.0008) but its interval includes zero and it is one
year. A new grade approach for VarLab should first beat "no grade scope". Limits: 39 of 188 grade columns were
rebuilt (3.8% of the 13.7% of gain the grade columns carry); one walk-forward year.
