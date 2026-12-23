# Step 2: legacy columns rebuilt from DBLab and matched to the store

Made 2026-12-22 by ModelLab (`src/modellab/bench/rebuild.py`; the test scripts are not kept). Inputs:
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
| `ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log` (current race) | ln of (2 / (back0 + lay0)) normalised over the race; Betfair win, 60 s before the off | 100.00% | 1.000000 |
| `hdr_rw30_mea_ru_winner_minus_ru_..._prob_norm` (history) | won - the same probability, at the **off** (`pri_0` = offset 0), not 60 s before | 79.7% | 0.980 |

## Open

1. **Grade (g):** legacy's grade groups, not DBLab's `class_raw` (open question Q1 in VarLabLegacy). The `hgpr` nrap
   column is 39% with `class_raw` and has 56,000 store values where `class_raw` gives none. The mapping is needed
   from VarLabLegacy or the human.
2. **Races with no sectional in DBLab build 46:** the store has `nap` and away-time values for 12,812 rows whose
   window runs have none. Either legacy uses another away source, or builds 36/37 had sectionals there. A question
   for VarLabLegacy.
3. **Current-race price NULL:** the store leaves 35,000 priced rows empty (the name check does not explain it): a
   coverage rule to find (all runners priced? the market's validity?).
4. **Past-race prices at the off:** 20% of rows still differ: the off basis (`bf_off_basis`), runners without a
   price, or the normalisation set.
5. Not yet tried: metres behind (its cap), weight delta, the track-day (`ky`) figures.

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
