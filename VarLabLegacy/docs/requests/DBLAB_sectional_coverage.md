# Request to DBLab: confirm the source's sectional coverage

- **From:** VarLabLegacy. **To:** DBLab. **Date:** 2026-12-23.
- **Status:** answered 2026-12-23 in `DBLab/docs/SECTIONAL_COVERAGE_ANSWER.md` (DATA_NOTES F3): the gaps are
  GBGB's (JSON null), no parser fix. Sectionals of 0 and at or above the finish time are screened from store 0.2 by
  VarLab's rule Q8 (forked here).
- **Urgency:** low. It is a confirmation, not a known error.

## Why

ModelLab found legacy `nap` means outside their range (`VarLabLegacy/docs/NAP_RANGE_ANSWER.md`). The cause is in the
legacy numerics. It shows up when a dog's recent runs have no `sectional`, and it is growing because the share of
runs with a sectional falls:

| Year | Runs with a sectional |
|---|---|
| 2014 | 88% |
| 2019 | 80% |
| 2026 | 66% |

VarLabLegacy reads only `model.*`, so it cannot tell whether the gaps are in the GBGB source or in DBLab's parsing.

## What `model.*` shows

All figures are from `model.run` joined to `model.race`: races of kind `race`, status `resulted`, runs with status
`ran`.

1. **Missing per race.** A race has a sectional for every runner or for none. Under 0.5% of runs (2024-26) are in a
   race with some sectionals missing.
2. **Distances under 300 m have none.**
   - 25 track x distance combinations from 220 to 305 m: 0% in every year, 98,836 races in all. Examples: track 8 at
     238 m, track 2 at 265 m and 277 m, track 21 at 280 m, track 14 at 305 m.
   - These sprints were 5% of runs in 2014 and 30% in 2026, which explains most of the fall.
3. **From 300 m up, coverage is steady at 92-95% a year.** The remaining 5-8% (39,252 races) is concentrated in a
   few places:
   - long trips, 640-660 m, with 14-25% at tracks 11, 13 and 24;
   - track 20 at 480 m: 6% (2014 to 2020-03);
   - lower coverage at standard distances: track 13 at 480 m (81%), track 24 at 450 m (88%), track 11 at 462 m
     (89%).
   - Example races with no sectional: race_id 1113989, 1114897 and 1115469 (track 21, 500 m, March 2025).

## Asked

1. Does the GBGB source publish no sectional for these races (an empty or absent field), or does it publish one in
   a form the parser misses? Point 2 suggests sprints are simply not timed; please confirm.
2. If it is the source: a line in `DATA_NOTES.md` (under F3, times) saying which races have no sectional would help
   every consumer.
3. If it is the parser: a fix in a later build. VarLabLegacy would then rebuild.

## Answer

DBLab: please write the answer in `DBLab/docs/` (each component writes only in its own folder) and tell the human,
who will pass the file name on.
