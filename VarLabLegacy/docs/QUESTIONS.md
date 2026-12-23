# Open questions (to revisit)

Questions the human wants to come back to. Each records what we do now, the alternative, and what would decide it.
When one is decided, move it to `docs/DECISIONS.md` (dated) and mark it closed here.

## Q1. Grade groups: keep legacy's, or move to an optimised grouping? (open, 2026-12-14)

- **Now:** legacy's fixed lookup of the published grade (`model.race.class_raw`) to its grade group
  (`mapping/grade_groups.csv`, 95 grades from the legacy MySQL; grades without a group, and grades not seen there,
  give NULL). This keeps the legacy variables as they were (gate V3a).
- **Alternative:** a data-driven grouping (track-specific grade ladders, groups chosen by how alike they are as
  predictors), possibly shared with VarLab's open question on grade groups (VarLab `docs/FEATURE_FRAMEWORK.md`
  section 6).
- **To decide:** ModelLab's comparison of the legacy-grouped variables with re-grouped ones; how many runs fall in
  NULL-group grades; new grades since the legacy table.

## Q2. Comment flags: keep the legacy comment mapping, or move to an optimised one? (open, 2026-12-14)

- **Now:** the 12 legacy flags (middle, rails, lame, wide, clear run, trouble negative / very negative, start positive
  / negative, attributes positive / negative, finish positive) from the legacy comment lookup
  (`mapping/comment_flags.parquet`, covers 99.86% of DBLab race-run comments), with a token rule for unseen comments
  (`mapping/comment_tokens.csv`) (gate V3a, option 2(a)).
- **Alternative:** an optimised mapping, e.g. from a full comment parser (like VarLab's `varlab.comments`, which
  parses 98.3% of tokens) with flags chosen and checked for predictive value, and consistent across years.
- **To decide:** ModelLab's value of the legacy flags against re-derived ones; the per-year coverage of the lookup
  (lowest 2017, 99.1%); how stable the legacy flag rules are across years.

## Q3. Field = runners that ran, or all declared runners? (open, 2026-12-14)

- **Now:** legacy's row set: the runners that ran (DBLab status ran / dnf / disqualified). Field-level variables (the
  starter count, places paid, within-race ranks and normalised prices) see the final field. A withdrawal is usually
  known before the off (vet / reserve), but not always at the decision lead.
- **Alternative:** VarLab's rule: today's field = all declared runners (a later withdrawal is a result), which needs
  the legacy code to carry non-runners through its batch-row step.
- **To decide:** how often a runner is withdrawn after the decision lead (DBLab non-runners with a price at m060),
  and ModelLab's view of the difference.

## Q4. 7-day means whose weight has fallen below float32's normal range: keep, or set to NaN? (open, 2026-12-23)

- **Now:** legacy's numerics. Aggregates are float32 with weights `exp(-Δ·ln2/h)`. For a half-life of 7 days a
  weight is subnormal after 882 days, and the history is kept for 1,095 days. When a key's only values are that old,
  its 7-day mean is sum / count of subnormal numbers, which is noise (ModelLab's request on `nap`; answer in
  `docs/NAP_RANGE_ANSWER.md`). That is about 0.1% of `hr_rw7_mea_ru_nap`, rising as DBLab's sectional coverage falls
  (88% of runs in 2014, 66% in 2026: races under 300 m have none, and sprints rose from 5% to 30% of runs). 97 values in the store are outside -0.5..+0.5. Half-lives of 14 days and more
  are not affected.
- **Proposed fix** (a deviation from legacy, for the next store version): a mean is NaN when its decayed count is
  below float32's smallest normal number (2^-126), at `kernels/agg_engine.py:479` and the other mean sites. Only
  values that are noise today change.
- **Alternative:** a practical floor, e.g. NaN when the decayed count is below 1e-6 runs, which also removes means
  resting on negligible, but still precise, weights. Or float64 sums, a larger departure from legacy.
- **To decide:** the threshold; when the next rebuild is due (about 14 h).
