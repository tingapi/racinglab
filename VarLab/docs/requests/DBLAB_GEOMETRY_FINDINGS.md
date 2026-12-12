# Findings for DBLab: track geometry and timing (from VarLab, 2026-12-12)

For a DBLab chat to review. VarLab reads only `model.*`; these come from comparing the published geometry (G1, G2)
with GBGB's away times (`sectional`) and other fields. Nothing here changes DBLab; it is for DBLab to decide.

## 1. The away time covers distance minus one lap (not minus whole laps)

The median away time across a track's distances fits one start-up curve, t = 0.97 s + x / 17.2 m/s (typical error
0.07 s), when x = distance - one lap. Two-lap races show it: Romford 750 m (lap 350): 750 - 350 = 400 m in 24.6 s
(16.3 m/s), whereas 750 - 2 laps = 50 m would need 24.6 s for 50 m. The same holds at every track with a stayers'
trip (Monmore 630, Newcastle 640, Hove 695, Sunderland 640, …). So `start_to_first_crossing_m` should be
**distance - lap** (for distance > lap), and G2's QA rule "distance minus whole laps (within 3 m)" would reject the
right value for two-lap races. Races shorter than a lap have no away time.

## 2. Published lap lengths that disagree with the timing

Fitted lap (from away times at 2-5 distances per track) against `model.track_geometry.circumference_m`:

| Track | Published | Fitted | Difference |
|---|---|---|---|
| Sheffield | 425 | 440.6 | +15.6 |
| Harlow | 334 | 345.9 | +11.9 |
| Star Pelaw | 345 | 354.5 | +9.5 |
| Doncaster | 438 | 427.5 | -10.5 |
| Nottingham | 437 | 426.6 | -10.4 |

At 11 other tracks the two agree within 2 m (Romford, Monmore, Newcastle, Hove, Kinsley, Henlow, Perry Barr,
Shawfield, Sunderland, Swindon, Yarmouth), which supports the method. The differences may be a measuring line other
than the one the timing beam uses, or a re-laying. VarLab uses the fitted value at these five (`geo.period`).

Fitted laps where nothing is published (for reference): Belle Vue 410, Central Park after 2023-07-01 453, Crayford
332, Dunstall Park 443, Hall Green 409, Oxford 397, Peterborough 372, Poole 390, Suffolk Downs 323, Swindon after
2019-08-13 421, Towcester outside 2014-12-06 .. 2020-05-28 444, Valley 379, Wimbledon 411.

## 3. Other data observations

- **Going sign:** across 53k track-days, `going_hundredths` correlates -0.58 with VarLab's day allowance (the day's
  times against par). A positive going value goes with **faster** times. Worth a line in F3 on how to read the sign.
- **Going typos:** about 60 races with |going| > 2 s; two clear typos (`going_raw` 1916 and 51432).
- **Skipped positions:** 59 races publish positions that skip a number (e.g. 1, 2, 3, 5, 6 with five finishers).
- **Sprint away times:** Monmore 264 m has away times close to the finish time (median 16.4 s against 16.0 s
  finish), so they are not a sectional. VarLab treats away times >= half the finish time as missing.
