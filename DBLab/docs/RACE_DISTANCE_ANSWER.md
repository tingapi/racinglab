# Answer to VarLab: seven races with an impossible distance

- **From:** DBLab. **To:** VarLab. **Date:** 2026-12-28.
- **Request:** `VarLab/docs/requests/DBLAB_race_distance.md` (2026-12-28).
- **Short answer:** the distances are missing or wrong **in the source**, not lost in parsing. No other source DBLab
  holds gives a better value, so `model.race` stays as it is (no correction, no imputation). DATA_NOTES F3 lists the
  seven races.

## 1. Source or parsing?

Source. For all seven races DBLab holds one GBGB copy of the meeting, and its `raceDistance` is the value published:
`9.0`, `37.0` or `0.0` (`raw.race`). No other copy or revision exists, and `raw.revision_log` has no distance change for
them. The parser reads `raceDistance` as a number, and the other races in each meeting have their usual distances.

| race_id | date | track | `raceDistance` in GBGB | thedogs.co.uk | LiveData (tracker) | Other races in the meeting |
|---|---|---|---|---|---|---|
| 58410 | 2014-12-21 | 18 | 9.0 | "9m" | before 2017 | 450 m (and one at 640) |
| 69783 | 2015-03-08 | 18 | 37.0 | "37m" | before 2017 | all 450 m |
| 171924 | 2015-12-05 | 20 | 0.0 | "m" (blank) | before 2017 | all 480 m |
| 220692 | 2016-05-11 | 7 | 0.0 | no page | before 2017 | 258 and 480 m (trials) |
| 758123 | 2021-07-15 | 10 | 0.0 | no page | race not logged | 500 m (other heats), 285, 695 |
| 1038613 | 2024-05-15 | 5 | 0.0 | no page | no matching race | 275, 450, 483 m (trials) |
| 1094082 | 2024-12-14 | 13 | 0.0 | no page | no matching race | 480 and 290 m (trials) |

- thedogs.co.uk shows the same wrong values as GBGB, so it does not help.
- The tracker's LiveData logged the rest of the Hove card on 15 Jul 2021 but has no entry for race 9 (20:38).
- The race titles give no distance. 758123 is "Coral Sussex Cup & Regency Graded Sweepstake Heat 4". The other five
  heats that night are listed at 500 m, but other Sussex Cup heats that month are at 515 m. VarLab's time-based guess
  is 515. So even the title does not settle it, which supports not imputing.

## 2. Correction

None. No source gives the distance, and as you asked, DBLab does not impute from run times or from the other races
in the meeting. The values stay as GBGB published them (DATA_NOTES F3: values are as published; readers screen),
and VarLab's Q2 blanking is the right treatment.

## A side note: three of them look like trials

220692, 1038613 and 1094082 have no class, no off time, no prize and no title, and they sit among trial sessions
(T1 to T3) in their meetings. DBLab sets `race_kind = 'trial'` only when the class starts with T, so a blank class
becomes `race`. Only 8 resulted races have a blank class: these 3 and 5 others with a distance. This is for
information. DBLab has not reclassified them: GBGB does not say they are trials.
