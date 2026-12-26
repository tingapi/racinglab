# Open questions (to revisit)

Questions the human wants to come back to. Each records what we do now, the alternative, and what would decide it.
When one is decided, move it to `docs/DECISIONS.md` (dated) and mark it closed here.

**Frozen 2026-12-26:** no questions open; Q1-Q4 were all decided before the freeze. No new ones are taken.

## Q1. Grade groups: keep legacy's, or move to an optimised grouping? (closed, decided 2026-12-23)

- **Decided by the human (2026-12-23):** keep legacy's grade groups. VarLabLegacy replicates what the legacy system
  calculated, on DBLab's data; it does not optimise. An optimised grouping belongs to VarLab. Recorded in
  `docs/DECISIONS.md`.

- **Now:** legacy's fixed lookup of the published grade (`model.race.class_raw`) to its grade group
  (`mapping/grade_groups.csv`, 95 grades from the legacy MySQL; grades without a group, and grades not seen there,
  give NULL). This keeps the legacy variables as they were (gate V3a).
- **Alternative:** a data-driven grouping (track-specific grade ladders, groups chosen by how alike they are as
  predictors), possibly shared with VarLab's open question on grade groups (VarLab `docs/FEATURE_FRAMEWORK.md`
  section 6).
- **To decide:** ModelLab's comparison of the legacy-grouped variables with re-grouped ones; how many runs fall in
  NULL-group grades; new grades since the legacy table.

## Q2. Comment flags: keep the legacy comment mapping, or move to an optimised one? (closed, decided 2026-12-23)

- **Decided by the human (2026-12-23):** keep the legacy comment mapping, for the same reason as Q1. Recorded in
  `docs/DECISIONS.md`.

- **Now:** the 12 legacy flags (middle, rails, lame, wide, clear run, trouble negative / very negative, start positive
  / negative, attributes positive / negative, finish positive) from the legacy comment lookup
  (`mapping/comment_flags.parquet`, covers 99.86% of DBLab race-run comments), with a token rule for unseen comments
  (`mapping/comment_tokens.csv`) (gate V3a, option 2(a)).
- **Alternative:** an optimised mapping, e.g. from a full comment parser (like VarLab's `varlab.comments`, which
  parses 98.3% of tokens) with flags chosen and checked for predictive value, and consistent across years.
- **To decide:** ModelLab's value of the legacy flags against re-derived ones; the per-year coverage of the lookup
  (lowest 2017, 99.1%); how stable the legacy flag rules are across years.

## Q3. Field = runners that ran, or all declared runners? (closed, decided 2026-12-23)

- **Decided by the human (2026-12-23):** only runners that ran, in every RacingLab project. Who was declared is of no
  interest: a race with 6 declared and 5 that ran is a 5-runner race. The current row set stays. Recorded in
  `docs/DECISIONS.md`.

- **Now:** legacy's row set: the runners that ran (DBLab status ran / dnf / disqualified). Field-level variables (the
  starter count, places paid, within-race ranks and normalised prices) see the final field. A withdrawal is usually
  known before the off (vet / reserve), but not always at the decision lead.
- **Alternative:** VarLab's rule: today's field = all declared runners (a later withdrawal is a result), which needs
  the legacy code to carry non-runners through its batch-row step.
- **To decide:** how often a runner is withdrawn after the decision lead (DBLab non-runners with a price at m060),
  and ModelLab's view of the difference.

## Q4. 7-day means whose weight has fallen below float32's normal range: keep, or set to NaN? (closed, decided 2026-12-23)

- **Decided by the human (2026-12-23):** a mean is NaN when its decayed count is below float32's smallest normal
  number, applied at the next rebuild (store 0.2). Recorded in `docs/DECISIONS.md`.
- **Background:** for a half-life of 7 days a float32 weight is subnormal after 882 days, and the history is kept for
  1,095 days. A 7-day mean of a key whose only values are that old is sum / count of subnormal numbers, which is
  noise: about 0.1% of `hr_rw7_mea_ru_nap`, and 97 values in store 0.1 are outside -0.5..+0.5
  (`docs/NAP_RANGE_ANSWER.md`). Half-lives of 14 days and more are not affected.
- **Not chosen:** a practical floor (it would change correct means of old data, a modelling choice for ModelLab);
  float64 sums (they would move every aggregate away from the checked legacy numerics); keeping legacy's values.
