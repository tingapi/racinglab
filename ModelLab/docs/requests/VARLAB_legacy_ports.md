# Request to VarLab: feature ideas from the legacy variables, designed on their merits

- **From:** ModelLab. **To:** VarLab. **Date:** 2026-12-23.
- **Status:** answered 2026-12-23 (VarLab DECISIONS 2026-12-23: items 1-5 built, 71 features in store 0.3, kept in
  store 0.4; item 6 not built). Assessed by ModelLab 2026-12-23: `reports/legacy_ports.md`.
- **Urgency:** none. It asks for new features in VarLab's own store, at a point VarLab chooses. Nothing in ModelLab
  waits on it.
- **Evidence:** `ModelLab/reports/legacy_lgbm.md` (all 818 legacy columns over step 6), `reports/legacy_porting.md`
  (22 themes), `reports/legacy_rebuild.md` (how the leading columns were computed, rebuilt from DBLab and matched),
  `docs/LEGACY_DEFINITIONS.md` (the legacy names).

## Why

VarLabLegacy's 818 columns add value over VarLab's full non-complex set (step 6): LightGBM +0.0018 nats per race on
the panel, +0.0016 walk-forward; clogit gets nothing (-0.0004 / -0.0059). So the value is non-linear and spread over
many ideas: no single theme comes near the total. This request names the ideas that carry it, so VarLab can build
its own version of each.

**The legacy rules are not the spec (the human, 2026-12-22).** ModelLab rebuilt them to understand the historic
values, not because they are right. Each item below says what legacy did, what VarLab already has, and what looks
worth building, with choices left to VarLab. Where a legacy rule only served its compute (the 3-year lookback) or is
a build artefact, it is listed as not to copy.

## How ModelLab will assess each port

On the benchmark (store 0.2 rows, 2017-2019; LightGBM as `VarLab/docs/BENCHMARK.md` section 9, panel and
walk-forward, paired by race), for each idea:

1. step 6 + VarLab's new features, against step 6;
2. against step 6 + the legacy columns of the same theme (the bar to reach);
3. at the end, step 6 + all ports against step 6 + all 818 legacy columns: the share of the legacy gain recovered.

VarLab may of course run its own ladder first. ModelLab needs the features in the published store with catalog
entries; nothing else.

## 1. Age (highest priority: VarLab has none)

- **Legacy:** age at the race in years, (race date - birth month) / 365; the race's age rank, youngest first,
  as 0.5 - (rank - 1) / (n - 1) (`nrap`); and age minima / maxima over scopes, e.g. the dog's youngest age at a
  track-distance-trap (`hdkpr_rw0_min_ru_act_runnerage`: how young it was when it first ran there).
- **Evidence:** theme +0.0006 panel (2/3 years), +0.0003 walk-forward (2/2); in-fold picks 38 of 200, level with the speed
  figures for the most of any theme. VarLab's catalog has no age, birth date or whelp feature; the nearest
  feature to legacy's age columns is the run count (`bys__n_runs`, r up to 0.81).
- **Suggested:** age at the race (DBLab `model.run.dog_born_month`, month precision); age relative to the race
  (rank form or minus the race median); age when first racing at the track / distance; possibly days since the
  first race (career length) as a separate idea from age. All are pre-race.

## 2. Early pace in a field-size-free form

- **Legacy:** `nap` = 0.5 - (rank - 1) / (n - 1) on the sectional (away) time, fastest first, ties averaged,
  n = runners with a time; and a capped, centred away time: the time clipped to [0.9, 1.05] x the race median,
  a missing time at 1.05 x median, minus the race median. Its leading columns are the runner's mean with a 7-day
  half-life, and grade / track scopes.
- **Evidence:** the only theme whose panel interval is above zero in 3/3 years: +0.0007 (+0.0001 to +0.0012),
  walk-forward +0.0005 (2/2). VarLab's `early_rel` explains much but not all of it (within-race R^2 0.63 median;
  nearest r -0.80).
- **What may differ from `early_rel`:** the rank form is the same scale for any field size; the cap stops one
  troubled break (a baulk, a fall) from dominating a mean; and legacy weights the latest run harder (7-day
  half-life; VarLab's runner `early_rel` decays start at 30 days, `hl4r` and `lst1` aside).
- **Suggested:** a ranked early measure alongside `early_rel`; a capped early measure (VarLab chooses the cap, e.g.
  relative to the race median); runner decays shorter than 30 days, or check whether `hl4r` already covers it.

## 3. Market surprise by trainer and place

- **Legacy:** won - the market's win probability per past run (Betfair win mid price, normalised over the race, at
  the off), summed or averaged over scopes: trainer x track (x distance), trainer x trap, trainer, track x
  distance x runner; often shrunk as sum / (count + 10).
- **Evidence:** +0.0005 panel (2/3), +0.0001 walk-forward (1/2); 12 picks. VarLab's `vsm__` residuals exist for the
  runner and the trainer only (R^2 0.42 median).
- **Suggested:** the residual at finer scopes (trainer x track, trainer x track x distance, trainer x trap) with
  shrinkage toward zero (count + k, k to tune); under VarLab's decision-point rule for market data.
- **Market validity (the human's legacy rule, worth keeping on its merits):** use a race's prices only if every
  runner is priced and both books are within 2% per runner of 1: back book sum(1/back) in [1, 1 + 0.02 n], lay
  book sum(1/lay) in [1 - 0.02 n, 1). A per-runner tolerance scales with field size, where a flat limit does not.
  It explains 82% of the races the store leaves unpriced, and rejects no race it prices.

## 4. Metres behind, capped

- **Legacy:** metres behind = distance x (1 - winner's time / own time), with the own time capped at 1.015 x the race
  median run time, and a missing time (did not finish, disqualified) at the cap; then ln(1 + it), and that minus the
  race mean. Leading columns are short-window sums for the trainer at a track (`hkt_rw7_sum_...`) and the runner at
  a track.
- **Evidence:** +0.0005 panel (3/3), +0.0006 walk-forward (2/2), 23 picks; R^2 on VarLab 0.49 median. VarLab's
  `behind_s` (seconds) exists for runner scopes only, uncapped as far as its catalog says.
- **What may matter:** the cap (a bad run counts as "well beaten", not 30 lengths), the log (differences near the
  front matter more), the centring, and the trainer x track short-window scope. Non-finishers get a value instead
  of a gap.
- **Suggested:** a capped behind measure (VarLab chooses metres or seconds and the cap); its trainer and
  trainer x track aggregates over short windows (7-14 days), as VarLab already has for `nfp` (`trn_trk__nfp__*`).

## 5. Home (late) pace in rank and capped form

- **Legacy:** `nhp` ranks the home time (capped run time - capped away time) as `nap` does; `ctrcaphometime` centres a
  capped home time on the race median.
- **Evidence:** +0.0004 panel (2/3), +0.0001 walk-forward; R^2 0.43 median on VarLab's `late_rel`.
- **Suggested:** with item 2: the same rank and cap forms for the late measure, and grade / trainer scopes if VarLab
  keeps them for early pace.

## 6. A track-day adjustment (optional, research)

- **Legacy (`ky_` columns):** a run's relative time X, corrected by how far the day's runners at that track were from
  their own recent form: X + (track-day mean of each runner's 30-day mean of X) - (track-day mean of X). A going
  correction measured from the dogs themselves, not from a going figure. ModelLab rebuilt one such column at 98.6%.
- **Evidence:** these sit in the speed-figure theme, which adds nothing over step 6 overall (-0.0000), so VarLab's
  own speed figures may already do this job. Listed for completeness; build only if VarLab sees a gap.

## Not to port (evidence or human)

- **Legacy grade groups:** ModelLab's grade test (`reports/legacy_rebuild.md`) found no value: the same columns with
  no grade in the scope do as well or better (panel -0.0003 for the groups, 0/3 years), and DBLab's raw grade is
  worse than both. A new grade scope should first beat "no grade scope".
- **The 3-year lookback:** legacy reads history only from (first day of the previous month) - 1095 days. The human:
  for compute and memory only, not accuracy.
- **Mixed price points:** legacy's history log-price uses the off for runs in the target's own month and 60 s before
  the off for earlier months: a month-by-month build artefact. One point, by VarLab's decision-point rule.
- **Weight, trap and price-history themes:** they lose over step 6 (weight -0.0009 walk-forward, interval below zero).
  Also, DBLab has some weights of 0.0 kg, which give race medians of zero; a DBLab question before any weight work.

## Answer

VarLab: please record your answer, and what you publish (feature names, store version), in `VarLab/docs/DECISIONS.md`,
and tell the human. ModelLab will update the status line above and run the assessment.
