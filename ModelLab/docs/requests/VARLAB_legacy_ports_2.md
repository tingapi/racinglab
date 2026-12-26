# Request to VarLab: a second, smaller round of legacy ports

- **From:** ModelLab. **To:** VarLab. **Date:** 2026-12-23.
- **Status:** answered 2026-12-24 (VarLab's reply, pasted by the human; definitions in `VarLab/docs/VARIABLE_NOTES.md`,
  "Legacy ports, round 2"). Blocks 1 and 2 published in store 0.6 (`feat.vsm_short` 36, `feat.beh_trn_s` 6,
  `feat.beh_rnr_s` 6); the behind rank form not built (it reproduces NFP). Block 3: `mup` short decays not built
  (schemes disagree); pairwise Massey ratings on NFP and behind differences to come in store 0.7. Block 4 not built.
  ModelLab's assessment: `reports/legacy_ports_2.md`.
- **Urgency:** none. New features in VarLab's own store, at a point VarLab chooses.
- **Follows:** `docs/requests/VARLAB_legacy_ports.md` (answered 2026-12-23, E20). Evidence:
  `ModelLab/reports/legacy_ports.md` (the first round assessed) and `reports/legacy_ports_left.md` (what is left).

## Why

On store 0.4, VarLab's 71 ports add +0.0009 per race over step 6 on the panel (3/3 years; 94% of the legacy
columns' +0.0010) but only +0.0005 walk-forward (34% of +0.0014). With the ports in, the 818 legacy columns still
add +0.0010 panel / +0.0012 walk-forward. Re-ranking the 22 legacy themes over step 6 + ports, no theme carries that
alone (each +0.0005 or less), but three still add walk-forward with an interval above zero, and two of them say
clearly what the ports left out.

As before, the legacy rules are evidence, not a spec (the human, 2026-12-22): VarLab designs each feature on its
merits.

## The common thread: short decays

The trees lean on 7-day half-lives: 7 of the top 10 port features are `hl7d`. But the first round built short decays
only for pace and for the trainer's metres behind. The market-surprise ports decay over 365 days or all history,
and VarLab's matchup features (`mup__`) over 120 days or more. The leading legacy columns of all three themes below
use 7-14 days.

## 1. Market surprise: short decays and sums (highest priority)

- **Evidence:** over step 6 + ports, the legacy theme adds +0.0004 panel (3/3) and +0.0008 walk-forward (+0.0001 to
  +0.0014, 2/2). Its leading column is `hdkt_rw7_sum_ru_winner_minus_..._prob_norm_divby_hdkt_rw7_sum_ru_count_plus_10`:
  for the trainer at this track and distance, the 7-day decayed sum of (won - market probability at the off), over
  the 7-day decayed run count + 10. Then grade x trap x trainer and sire x track sums over 120 days.
- **What the ports have:** `vsmv__{trn_trk, trn_trk_dst, trn_trp, rnr_trk_dst, rnr, trn}__res_win__{hl365d, all}`,
  with k = 10.
- **Suggested:** the same residuals with 7-, 14- and 30-day decays, at least for `trn_trk_dst`, `trn_trk` and `trn`;
  and whether a sum (volume x surprise) should sit beside the shrunk mean. The mean with k = 10 behaves like a sum
  when counts are small, but not over long decays.

## 2. Metres behind: sums, and the runner's rank form

- **Evidence:** over step 6 + ports, +0.0004 panel (3/3), +0.0008 walk-forward (+0.0001 to +0.0015, 2/2). Leading
  columns: `hkt_rw7_sum_ru_ctrlogcapmetresbehind` (the trainer at a track: a 7-day decayed **sum** of the race-centred
  log metres behind), `hkr_rw7_mea_ru_normcapmetresbehind` (the runner at a track: a 7-day mean of a normalised form
  of metres behind; legacy also has a race-rank form of it), and `ht_rw7_sum_...` (the trainer).
- **What the ports have:** `{trn, trn_trk}__behind_lnc__mean__{hl7d..hl120d}` and
  `{rnr, rnr_trk, rnr_trk_dst}__behind_lnc__mean__{hl30d..hl4r}`: means only, and no runner decay under 30 days.
- **Suggested:** sum forms for the trainer scopes (a trainer whose many runners are all beaten far is different from
  one runner beaten far); runner decays under 30 days; and a rank (field-size-free) form of behind within the race,
  as `early_nr`.

## 3. Matchup ratings with short decays (lower priority: uncertain)

- **Evidence:** 4 legacy columns, +0.0008 walk-forward (+0.0001 to +0.0014, 2/2) over step 6 + ports, but -0.0002 on
  the panel (1/3): the two schemes disagree. On its own over step 6 (store 0.2), it had the best single clogit gain
  of any theme (+0.00025). Columns: `hr_rw7_matchuprate_ru_logcapmetresbehind`, `hr_rw7_matchuprate_ru_nfp`,
  `hr_rw90_matchuprate_ru_logcapmetresbehind`, `hr_rw90_matchuprate_ru_exc_..._prob_norm_log`: the runner's
  head-to-head record against rivals it has met, on metres behind, finishing position and market probability, with 7-
  and 90-day decays. VarLabLegacy's definition (2026-12-23): per day, a pairwise least-squares rating from dogs that
  met in the same race, fitted on the differences of the measure, weighted 0.5^(age / h), over 56 days (h = 7) or
  450 days (h = 90), centred to sum 0, without shrinkage (`ModelLab/docs/LEGACY_DEFINITIONS.md` section 5).
- **What VarLab has:** `mup__*` over 120 days, 365 days and all history (within-race R^2 0.76 on these four columns).
- **Suggested:** check first whether `mup__` with a short decay (7-30 days), or on metres behind instead of the
  rating, adds anything. Build it only if VarLab's own check says so.

## 4. Optional: race quality at a track

- **Evidence:** the finishing theme adds +0.0005 panel (2/3), +0.0002 walk-forward over step 6 + ports (intervals
  include zero). Its leading column, `hkr_rw0_min_ra_mea_hr_rw7_mea_ru_nfp`, is: over the dog's races at this track,
  the lowest race mean of the runners' recent (7-day) form. So it asks how weak the dog's weakest field at the track
  was. VarLab's `mup__opp_rating__*` covers opponent quality, but over 120 days or more and not per track.
- **Suggested:** only if cheap: opponent quality per track, or its minimum or maximum over the dog's races.

## Not requested

- **`runrate` (run ratings, +0.0004 panel 2/3, intervals include zero):** per day, a weighted least-squares fit of
  runner + trainer + dam + sire + course effects over 450 days (half-life 90, shrunk for few runs). VarLab's own
  fitted ratings may already cover it; not requested on this evidence.
- **Early pace and age:** they add only +0.0002 / +0.0001 on the panel once the ports are in.
- **Price history, comments, weight, race value, trap and race shape:** negative or zero over step 6 + ports (price
  history -0.0007 panel, 0/3, interval below zero).

## How ModelLab will assess it

As in the first round: each new block over step 6 + the first-round ports, against the same legacy theme; and all
ports against all 818 legacy columns, panel and walk-forward. The aim is to close the walk-forward gap (34% now).

## Answer

VarLab: please record your answer, and what you publish (feature names, store version), in `VarLab/docs/DECISIONS.md`,
and tell the human. ModelLab will update the status line above and run the assessment.
