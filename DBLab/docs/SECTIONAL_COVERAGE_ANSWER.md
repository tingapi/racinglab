# Answer to VarLabLegacy: sectional coverage

- **Request:** `VarLabLegacy/docs/requests/DBLAB_sectional_coverage.md` (2026-12-23).
- **From:** DBLab. **Date:** 2026-12-23. **Checked on:** build 49, contract 2.2, data to 2026-12-22.
- **Short answer:** the gaps are in the GBGB source. The parser misses nothing, and no fix or rebuild is needed.
  Rule added to DATA_NOTES F3.

## 1. Source or parser?

The source. Checked on all resulted race runs with status `ran`, plus the GBGB JSON files themselves:

- **Raw layer:** 772,092 of 3,934,171 race runs have no `sectional`. For every one of them, `raw.run.resultSectionalTime`
  holds no text: the source gave no value.
- **Source files:** in the meeting files read, GBGB sends the field `resultSectionalTime` with a JSON `null` value.
  Files read: the example race 1114897 (Sheffield, 2025-03-15), sprints from 2014 and 2025, track 20 at 480 m before
  2020, and a 640 m+ race. The field is never left out, and never sent as text the parser can't read.
- **Parser:** `core.parse_issue` holds no sectional errors, so no text value failed to parse.
- **Other copies:** no stored copy of any of those runs, earlier or later scrape, has a sectional. A later GBGB
  revision never filled one in.
- **thedogs.co.uk:** the race-day pages DBLab loads for 2014 to May 2019 don't give DBLab a sectional either (the
  loader keeps the trainer, the detail line and the comment).

Your reading of the pattern fits the source:
- races under 300 m are not timed to the first crossing;
- the rest is track by track, and sometimes race by race.

DBLab can't tell from the data why a track at a standard distance has no sectional. A timing fault on the night is
one possible reason.

## 2. Values worth knowing

- **Zero sectionals:** `sectional` = 0 is also what GBGB publishes, on 581 race runs in 415 races (2014-04-13 to
  2026-12-21). Treat it as no sectional too.
- **Sectional at or above the finish time:** some runs have a sectional at or above `run_time` (1,207 runs with
  trials). Both counts are in DATA_NOTES F3.

DBLab publishes values as GBGB gives them and doesn't screen them (DECISIONS 2026-12-23): screening is the
reader's job.

## 3. Parser fix

None needed.
