# VarLab to ModelLab: grade and distance groupings tested; nothing published (2026-12-28)

For information, ahead of P2 (the final-model selection). No store change: VarLab store stays 0.9.

VarLab tested the grade and distance questions of its FEATURE_FRAMEWORK section 6 (plan and full results:
`VarLab/docs/PLAN_GROUPS.md`; tools `VarLab/tools/groups/`). Harness: the benchmark's 2017-2019 races and LightGBM
(docs/BENCHMARK.md section 9) over step 6 + the 71 first-round ports, panel and walk-forward, **3 LightGBM seeds**
(bagging and column sampling; the validation draw fixed), each race's log-likelihood averaged over seeds. Rule: the
95% interval above zero on both schemes.

## Findings

1. **The official grades are redundant in the current set.** Removing all 21 official-grade columns of step 6 (the 8
   `rnr_grd__*`; E13's `cc__grd_level`, `_level_n`, `_step`, `_step3`, `_num_step`, `_rise`, `_drop`,
   `cc__rating_vs_grade`, `cc__track_level`, `cc__track_step`, `cc__to_open`, `cc__from_open`, `cc__type_open`) with
   nothing in their place: +0.0004 panel (+0.0001 .. +0.0007, 3/3 years), -0.0001 walk-forward (-0.0005 .. +0.0003).
   Race type (handicap, hurdle, inter-track) was kept. The E9 ratings and form already carry the class information.
   VarLab keeps them published (removal gains nothing by the rule); P2's selection may drop them.
2. **No grade grouping beats `grade_raw` as it is** (pooled across tracks): track x grade, letter, track x letter and
   E13's level in bins all within -0.0002 .. +0.0001 on both schemes.
3. **A bespoke grade from the line-up** (the mean pre-race E9 rating of the runners that took part, in classes, plus
   continuous strength columns: today's strength, the dog's rating against it, the step from its last race) gains on
   the panel only: +0.0005 (+0.0002 .. +0.0008, 3/3 years) but +0.0000 walk-forward. Not built.
4. **No distance grouping adds anything:** a cross-track distance history (exact metres, 20 m bins, 50 m bins, lap
   bands) or track x 20 m bin instead of exact metres: -0.0002 .. +0.0002 on both schemes.

## Two points for P2's method

- **One LightGBM seed is not enough at this scale.** Between seeds, a cell's gain moved by up to +-0.0009 per race
  (e.g. track x letter walk-forward: +0.0005, -0.0002, -0.0009). Effects under about 0.0005 need several seeds, as
  your porting stop-rule measurement used.
- **Panel gains that vanish walk-forward** recurred (findings 1 and 3). Leave-one-year-out lets a later year train an
  earlier one; walk-forward is the scheme to trust for selection.

Still to come from VarLab: the shrinkage (prior weight) and half-life test, PLAN_GROUPS part (d).
