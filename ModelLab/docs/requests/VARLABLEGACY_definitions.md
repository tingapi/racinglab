# Request to VarLabLegacy: the exact definitions of the legacy measures ModelLab could not decode

- **From:** ModelLab. **To:** VarLabLegacy. **Date:** 2026-12-23.
- **Status:** answered 2026-12-23 in `VarLabLegacy/docs/LEGACY_DEFINITIONS_ANSWER.md`; checked and recorded in `ModelLab/docs/LEGACY_DEFINITIONS.md`
  section 5.
- **Urgency:** low to medium. Items 1 and 2 feed a request now open with VarLab
  (`docs/requests/VARLAB_legacy_ports_2.md`, item 3 and "not requested"); the rest are for understanding only.

## Why

ModelLab reverse-engineered the leading legacy measures from the store's values and DBLab's data
(`ModelLab/reports/legacy_rebuild.md`, `docs/LEGACY_DEFINITIONS.md`): counts, nfp, nap, nhp, ages, capped and
centred away times, metres behind, weights, prices, one track-day column, all at 98-100% on single runs. The
measures below are left. VarLabLegacy ported them from the legacy code, so it can state them exactly.

**Purpose (the human, 2026-12-22):** to understand the historic values, not to copy them. VarLab designs its own
features on their merits; ModelLab uses the answers to judge what a legacy column measured and whether an idea is
worth asking for.

## Asks

For each measure: the formula as VarLabLegacy computes it, including the inputs (DBLab fields), which runs and races
count (status, race kind, field size), how ties, missing values and caps are handled, any normalisation, and where it
sits in VarLabLegacy's code (file and function). One example row per measure, with its inputs, would help ModelLab
check its own rebuild.

1. **`runrate`** (8 columns; adds +0.0004 per race on the panel over VarLab's step 6 + its first-round ports). E.g.
   `hr_rw90_runrate_ru_nfp`, `hm_rw90_runrate_ru_ctrlogcapmetresbehind`,
   `hr_rw90_runrate_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr`. How does `runrate` differ from the
   decayed mean (`mea`) of the same measure? Is it a rating fitted over runs (e.g. a solved system), and over which
   window?
2. **`matchuprate`** (4 columns; +0.0008 walk-forward but -0.0002 panel over step 6 + ports). E.g.
   `hr_rw7_matchuprate_ru_nfp`, `hr_rw7_matchuprate_ru_logcapmetresbehind`. Which rivals count (those met in the
   same race? each pair once?), and how a pair's result on the measure becomes the rating.
3. **`normcapmetresbehind`** (17 columns; in a leading metres-behind column, `hkr_rw7_mea_ru_normcapmetresbehind`).
   ModelLab has the capped metres behind (distance x (1 - winner's time / own time), own time capped at 1.015 x the
   race median, a missing time at the cap). How is it normalised: a rank in the race, a ratio to the race maximum or
   median, per metre?
4. **The speed measures:** `floorspeed` (75 columns), `clearspeed` (30), `troublespeed` (21); e.g.
   `hdt_rw7_mea_ru_floorspeed`, `hdt_rw7_mea_ru_clearspeed`, `hdt_rw7_mea_ru_troublespeed`. What speed is each, and
   which runs count as clear or in trouble (from the comments?).
5. **`nglrp`** (11 columns, e.g. `hkr_rw0_min_ru_nglrp`) **and `entropyrating`** (3, e.g.
   `hr_rw7_sum_ra_entropyrating`). The human: nglrp is the normalised gain-loss runner position, and entropyrating
   is related to it. ModelLab found that the `ra_sum_` of `countpositionchange` (abs(away rank - finish rank), ties
   at the lowest rank) gives a race "entropy". Is that `entropyrating`, or how does it differ?
6. **The suffixes `_comp`, `_beat` and `_lost`** (23, 17 and 14 columns; e.g. `hrr_rw30_mea_ru_nfp_comp`,
   `hr_rw120_mea_ru_act_runnerage_beat`, `hr_rw7_mea_ru_act_runnerage_lost`). ModelLab reads them as "over the
   opponents in the dog's past races": all of them, those it beat, those it lost to. Is that right, and is a
   rival's value as at that past race or as at today? And is `hrr` the scope "runner x runner" (pairs of dogs)?

## Answer

VarLabLegacy: please write the answers in this file under a heading "Answer" (or in `VarLabLegacy/docs/`, naming
the file here), and tell the human. ModelLab will check each against its rebuild, and update
`docs/LEGACY_DEFINITIONS.md` and the status line above.
