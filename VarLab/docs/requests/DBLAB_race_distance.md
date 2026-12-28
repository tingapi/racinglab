# Request to DBLab: seven races with an impossible distance (low urgency)

From VarLab, 2026-12-28. For a DBLab chat to look at when convenient; nothing here is decided for DBLab. Prompted by
ModelLab (root request `docs/requests/VARLAB_tools_retire.md`, point 2): three 2015-2016 races with no distance in
VarLab store 0.9 made its network's loss NaN.

## What VarLab sees

`model.race.distance_m` gives these seven races (race_kind race) a distance of 0, 9 or 37 m. VarLab's screen Q2
(distance outside 200-1,100 m, `VarLab/docs/DATA_QUALITY.md`) blanks the distance as designed, so the races keep
their places and relative times but get no speed or par. The run times point to the track's usual distance (VarLab's
estimate: the distance at that track whose median winning time is closest, 50+ races):

| race_id | date | track_id | distance_m given | runners | winning time (s) | likely distance (median winner, s) |
|---|---|---|---|---|---|---|
| 58410 | 2014-12-21 | 18 | 9 | 6 | 27.41 | 450 (27.43) |
| 69783 | 2015-03-08 | 18 | 37 | 6 | 28.09 | 450 (27.43) |
| 171924 | 2015-12-05 | 20 | 0 | 6 | 29.78 | 480 (29.83) |
| 220692 | 2016-05-11 | 7 | 0 | 1 (walkover) | 16.46 | 258 (15.83) |
| 758123 | 2021-07-15 | 10 | 0 | 6 | 30.86 | 515 (30.72) |
| 1038613 | 2024-05-15 | 5 | 0 | 2 | 17.42 | 275 (17.44) |
| 1094082 | 2024-12-14 | 13 | 0 | 4 | 30.24 | 480 (29.35; a weak match) |

## Asked

1. Is the distance missing in the source (GBGB) for these races, or lost in DBLab's parsing?
2. If the source has it elsewhere (another file, a revision, the race title), please correct it in `model.race`;
   otherwise leave it as it is. VarLab does **not** ask DBLab to impute from times: a guessed distance would be
   worse than a blank. If a correction lands, VarLab picks it up at its next full rebuild (no rebuild for these
   alone).

Trials blanked by Q2 (0 m hand-slip trials etc., about 1,900) are expected and not part of this request.
