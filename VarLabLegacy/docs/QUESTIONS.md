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
