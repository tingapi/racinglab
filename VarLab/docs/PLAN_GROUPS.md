# Plan: grade groups, distance groups, prior weight and half-lives (agreed 2026-12-27)

The human, 2026-12-27, on FEATURE_FRAMEWORK section 6 items 1-5:
- (1) grades: test groupings, including a **bespoke grade** built from the line-up alone (the official grades may be
  unreliable and could be ignored);
- (2) distances: test groupings (is 405 m the same race as 410 m?);
- (3) owners: `owner_id` kept as it is (no test);
- (5) and (4): test combinations of prior weight (shrinkage) and half-lives.

Research only, in `tools/groups/`; nothing in `src/` until a variant earns it. A winner goes into the store as a new
minor version (0.10) with a note to ModelLab.

## What the store does now

- Grades: `rnr_grd` (E1 `hist_rnr`) keys on `grade_raw` alone, so A1 is pooled across every track; `lst1__same_grd`
  and `chg__first_grd` likewise. E13 gives each track x grade a numeric level (`cc__grd_level`: the decayed mean
  incoming E9 rating of its runners), comparable across tracks.
- Distances: `rnr_trk_dst` (exact metres at a track) and `rnr_dstb` (four bands by laps); no cross-track distance key.
- Shrinkage: every decayed mean is shrunk toward its parent key (or a fixed prior) with `SHRINK_K = 3` runs, the same
  for every measure. Half-lives fixed per group.
- In the step-6 base (380 columns): 8 `rnr_grd__*`, 7 `rnr_trk_dst__*`, 30 history columns in all (`hist_rnr` 24,
  `hist_speed_par` 6), and E13's 8 grade columns (`cc__grd_*`, `cc__rating_vs_grade`).

## Harness and judging

As `tools/weight_ports/check.py`: the benchmark's 2017-2019 races and rows (docs/BENCHMARK.md), LightGBM as the
benchmark's, over the base step 6 + the 71 first-round ports; panel (leave one year out) and walk-forward (2018 <- 2017,
2019 <- 2017-2018); gains paired by race against the cell's control. A variant counts only if its 95% interval is above
zero on both schemes. Anything fitted (bin cut-points, a fitted shrinkage) is fitted on 2015-2016 only. Every variant
column is built as-at (days < D; the field = runners that took part) and passes `asat.check` on a sample before scoring.

## (a) Grades

Each variant rebuilds the 8 base `rnr_grd` columns (same measures and decays) under its own key, plus the two flags
(`same_grd`, `first_grd`), and swaps them for the base's 8. Control G0 = the current key, recomputed the same way.

| Cell | Key |
|---|---|
| G0 | `grade_raw` across tracks (now) |
| G1 | track x `grade_raw` (each grade on its own) |
| G2 | grade letter (A, B, D, S, E, M, OR ...) across tracks |
| G3 | track x letter |
| G4 | E13's level (`cc__grd_level`) in 8 bins, cut-points from 2015-2016 races: the same scale at every track |
| G5 | **bespoke grade**: the race's line-up strength, no official grade (below) |

**Bespoke grade (G5).** The strength of race r: the mean pre-race E9 rating (`bys__mu`, as-at by E9's harness) of the
runners that took part, NULL with fewer than 3 rated. Classes: 8 quantile bins (and 16, cell G5b), cut-points fitted on
2015-2016 races. Columns: the 8 history columns and the two flags keyed by (runner, class); and continuous ones (cell
G5+): today's strength, the dog's rating minus it, today's strength minus the dog's last race's and minus its decayed
usual (hl365d), rise / drop flags by more than one class.

**Swap the official grades for the bespoke grade (cell SWAP_BESPOKE, first run as NOGRADE, renamed 2026-12-28):**
the base without any official-grade column (the 8 `rnr_grd__*`, E13's grade levels, steps, track level, to / from
open, open type: 21), plus G5+. If it is not worse than G0, the official grades carry nothing the line-up does not.
**Remove them (cell DROP_OFFICIAL, added 2026-12-28):** the same 21 removed, nothing in their place: what the official
grades are worth in the current set.

## (b) Distances

Each variant adds a cross-track distance history beside the base: the same measures and decays as the 7 base
`rnr_trk_dst` columns, keyed by (runner, distance group). Control = the base.

| Cell | Group |
|---|---|
| D0 | exact metres |
| D1 | 20 m bins (405 and 410 together) |
| D2 | 50 m bins |
| D3 | the four lap bands (`dist_band`) |
| TD1 | swap: the 7 `rnr_trk_dst` columns keyed by track x 20 m bin instead of exact metres |

## (d) Prior weight and half-lives

The 30 base history columns (`hist_rnr`, `hist_speed_par`) rebuilt and swapped. Control = k 3, recomputed.

- Shrinkage: k = 0, 1, 3, 6, 10, and K_EB: k per measure fitted on 2015-2016 (within-dog run variance / between-dog
  variance of the decayed means).
- Half-life pairs, added as sets (both means and their delta) for NFP and speed vs par on the runner key: 7 + 365 days,
  14 + 120, 30 + 365, 60 + all, 4 runs + all.
- Then the best k with the best pairs together.

## Order and time

(a) first, then (b), then (d). One cell is timed first; a rough guess is 25 cells of 4 LightGBM fits each, several
hours in all, in logged background runs (`python -u`), never during DBLab's 06:00 update.

## Results (a): grades, 2026-12-27 (completed 2026-12-28)

`tools/groups/grades.py`, outputs in `outputs/reports/groups/grades/` (results_seeds.json, summary_seeds.log: every
cell, seeds 0-2; results.json: seed 0, the first run). G0 recomputed equals the store's `rnr_grd` columns exactly;
as-at check clean (2 races); bespoke grade known for 98.4% of rows. Gain per race over G0, nats, mean of 3 seeds, 95%
interval:

| Cell | Panel | Walk-forward |
|---|---|---|
| G1 track x grade | +0.0001 (-0.0001 .. +0.0003) | -0.0002 (-0.0004 .. +0.0001) |
| G2 letter | -0.0000 (-0.0002 .. +0.0002) | +0.0001 (-0.0002 .. +0.0004) |
| G3 track x letter | -0.0002 (-0.0005 .. -0.0000) | -0.0002 (-0.0005 .. +0.0001) |
| G4 E13 level, 8 bins | -0.0001 (-0.0003 .. +0.0001) | -0.0001 (-0.0004 .. +0.0001) |
| G5 bespoke, 8 classes | +0.0003 (+0.0000 .. +0.0005) | -0.0002 (-0.0005 .. +0.0001) |
| G5B bespoke, 16 classes | -0.0002 (-0.0004 .. +0.0001) | +0.0000 (-0.0003 .. +0.0003) |
| G5P bespoke + strength | +0.0005 (+0.0002 .. +0.0008), 3/3 years | +0.0000 (-0.0004 .. +0.0004) |
| SWAP_BESPOKE (21 official columns out, bespoke + strength in) | +0.0004 (+0.0001 .. +0.0007), 3/3 years | +0.0001 (-0.0004 .. +0.0005) |
| DROP_OFFICIAL (21 official columns out, nothing in) | +0.0004 (+0.0001 .. +0.0007), 3/3 years | -0.0001 (-0.0005 .. +0.0003) |

Single seeds moved by up to +-0.0009 (G3 walk-forward: +0.0005, -0.0002, -0.0009); seed 0 alone overstated G1-G3.
Conclusions:
- No grouping of the official grades beats the current key; how A1 is pooled across tracks does not matter here.
- The bespoke grade and strength gain on the panel only, not walk-forward: below the rule, not built.
- The official grades are worth nothing in the current set: removing all 21 columns with no replacement is not worse
  on either scheme. The rest of the set (E9 ratings, form, the other history keys) already carries the class
  information. The store keeps them (removal gains nothing by the rule, and would force refits downstream);
  ModelLab's walk-forward selection can drop them.
- A pattern across (a): panel gains that vanish walk-forward (G5P, SWAP_BESPOKE, DROP_OFFICIAL).

## Results (b): distances, 2026-12-28

`tools/groups/distances.py` (scoring in `tools/groups/harness.py`, 3 seeds), outputs in
`outputs/reports/groups/distances/`. td0 recomputed equals the store's `rnr_trk_dst` columns exactly; as-at check
clean (2 races). The 20 m bins join what they should (2017-2019: 460 = 450 / 460 / 462 m, 480 = 470 ... 483 m,
260 = 250 ... 268 m). Gain per race over BASE, nats, mean of 3 seeds, 95% interval:

| Cell | Panel | Walk-forward |
|---|---|---|
| D0 exact metres, across tracks | -0.0002 (-0.0004 .. +0.0001) | -0.0000 (-0.0004 .. +0.0003) |
| D1 20 m bins | +0.0001 (-0.0002 .. +0.0004) | +0.0001 (-0.0002 .. +0.0005) |
| D2 50 m bins | -0.0002 (-0.0005 .. +0.0001) | +0.0002 (-0.0002 .. +0.0005) |
| D3 the four lap bands | -0.0001 (-0.0004 .. +0.0002) | +0.0000 (-0.0003 .. +0.0004) |
| TD1 track x 20 m bin (swap) | -0.0000 (-0.0003 .. +0.0003) | -0.0002 (-0.0005 .. +0.0002) |

Single seeds moved by up to +-0.0009. Conclusion: no distance grouping adds anything; a cross-track distance history
repeats the dog's general and track form, and grouping 405 with 410 m at a track neither helps nor hurts (a track
rarely runs both). Store unchanged.

## Results (d): prior weight and half-lives, 2026-12-28

`tools/groups/shrink.py` (3 seeds), outputs in `outputs/reports/groups/shrink/`. k 3 recomputed equals the store's 30
history columns exactly; as-at check clean (2 races).

Fitted prior weight (eb.json; 2015-2016 races, dogs with 5+): k = within-dog run variance / between-dog variance of
the true means. Fitted value, then the grid value tested: wins 98.9 (100), top 3 25.2 (30), NFP 20.5 (20), relative
time 16.0 (15), behind 14.3 (15), slow 11.7 (10), late sectional 10.7 (10), early speed vs par 2.9 (3), speed vs par
0.85 (1). Results measures are mostly noise run to run (grading evens them out); speed figures are not.

Gain per race over K3 (the store's k 3), nats, mean of 3 seeds, 95% interval:

| Cell | Panel | Walk-forward |
|---|---|---|
| K0 (no shrinkage) | +0.0001 (-0.0001 .. +0.0004) | -0.0003 (-0.0006 .. -0.0000) |
| K1 | +0.0002 (-0.0001 .. +0.0004) | -0.0002 (-0.0005 .. +0.0001) |
| K6 | +0.0001 (-0.0002 .. +0.0003) | -0.0002 (-0.0005 .. +0.0001) |
| K10 | +0.0001 (-0.0001 .. +0.0004) | +0.0000 (-0.0002 .. +0.0003) |
| KEB (fitted k per measure) | +0.0003 (+0.0001 .. +0.0006) | -0.0001 (-0.0004 .. +0.0002) |
| HL_7_365 | +0.0000 | -0.0002 |
| HL_14_120 | -0.0000 | -0.0000 |
| HL_30_365 | -0.0001 | -0.0002 |
| HL_60_ALL | +0.0003 (-0.0000 .. +0.0006) | +0.0002 (-0.0001 .. +0.0005) |
| HL_4R_ALL | +0.0000 | +0.0001 |
| KEB_HL_60_ALL (the combination) | +0.0003 (-0.0000 .. +0.0005) | +0.0001 (-0.0003 .. +0.0004) |

Conclusions: k 3 is as good as any uniform or fitted prior weight (no shrinkage at all is slightly worse
walk-forward); the fitted k gains on the panel only. No half-life pair adds anything beyond the current decays;
the nearest is 60 days + all runs (+0.0003 / +0.0002, both intervals touching zero). Store unchanged.

## Summary of the plan (a, b, d)

Nothing tested meets the rule; store 0.9 stands. The current settings (grade_raw as the key, track x exact distance,
k 3, the current half-lives) are as good as every alternative tried. Two findings for ModelLab: the official grades
are redundant in the current set, and one LightGBM seed is not enough for effects under about 0.0005.
