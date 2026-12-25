# Data-quality screens

VarLab screens out impossible values before any measure or feature is built. DBLab publishes values as GBGB gives
them and leaves plausibility to VarLab (DBLab `docs/DECISIONS.md`, 2026-12-23; `DATA_NOTES.md` F3). Rules agreed with
the human on 2026-12-23 (`docs/DECISIONS.md`). Code: `src/varlab/quality.py`; tests: `tests/test_quality.py`; dry run:
`tools/quality/report.py` (read-only, counts per rule and year).

## Principles

1. **Impossible, not unusual.** A screen removes what cannot be true. Unusual but possible values (a dog eased to a
   crawl, a very long price) stay; `meas.run`'s race-relative caps already bound their weight.
2. **The smallest action.** Blank one field; or drop a run's times but keep its place; leave a race out of history
   only when its structure is broken. A race at 0 m still has a real winner.
3. **As-at.** A rule reads only the run's own race and the dog's earlier runs (never, e.g., the dog's career median
   weight). A test checks that the flags of earlier days never change when later days are added.
4. **Recorded.** Every flag is a row of `qa.flag` (race, runner or NULL for a race rule, rule, value); every build
   prints the counts per rule. `canon.event_raw` keeps the values as published.
5. **At the canonical layer.** `quality.screen` runs right after `canonical.build`: `canon.event` becomes the screened
   table every measure and feature reads, with a column `qa_time`.

## Rules (thresholds in `varlab.quality`)

Q0 runs first and removes every entry that is not in the field. The other rules see only the entries Q0 keeps
(store 0.8; until 0.7 Q1, Q5 and Q8 also screened every declared entry, because field features read non-runners).

| Rule | Level | Check | Action |
|---|---|---|---|
| Q0 | entry | not in the field: a non-runner or void entry, or any entry of a void or no-result race (the human, 2026-12-25; root `CLAUDE.md`, the field rule) | **row removed** from `canon.event`; it stays in `canon.event_raw` and `qa.flag` |
| Q1 | entry | weight outside 18-45 kg (0 = not given) | weight blank |
| Q1b | run | weight more than 4 kg from the median of the dog's last 3 valid weights, the latest within 60 days | weight blank |
| Q2 | race | distance outside 200-1,100 m (0 = not given; hand-slip trials of 60-150 m) | distance blank (no speed or par; times relative to the race and places kept) |
| Q3 | run | faster than 18.5 m/s (distance / finish time) | times invalid (`qa_time = 'invalid'`: no time measures for the run; its place stays) |
| Q3s | run | slower than 9 m/s | finish time blank: no time, which `meas.run` reads as well beaten (1.015 x the race median) |
| Q3b | race | the race's median finisher speed outside 13.5-18 m/s (the whole race mistimed, or at a wrong distance) | every run's times invalid |
| Q3c | race | the winning time over 10% faster or 15% slower than the median winning time of the earlier 365 days' races of the same kind at the track and distance (at least 20 races; as-at). A wrong distance, or a mistimed race, inside Q3b's band | every run's times invalid |
| Q5 | entry | age at the race under 14 months (GBGB's 15, less the birth month's precision) or over 8 years, or born after the race | birth month blank for the run |
| Q6 | race | a resulted race with no winner, two winners without a dead heat, under 2 runners, or a trap used twice | race_status `qa_excluded`: out of history (still a target) |
| Q7 | race | a finisher placed ahead of another but timed more than 0.05 s slower | every run's times invalid (places kept) |
| Q8 | entry | early (sectional) time <= 0 or >= the finish time | early time blank (`meas.run` did this already) |
| Q8f | entry | finish time <= 0 | finish time blank (`meas.run` already read 0 as no time) |
| Q9 | run | the dog ran earlier the same day | flag only (the as-at rule already handles it) |
| Q10 | run | sex differs from the dog's previous run | flag only |
| Q11 | race | going outside -2 .. +2 | going blank |
| Q12 | run | beaten more than 50 lengths | flag only (VarLab uses capped times, not lengths) |

## Market (`qa.market`, one row per race, exchange, market and point)

| Rule | Check | Action |
|---|---|---|
| M2 | every priced runner has a sane back and lay: 1.01 <= back <= lay <= 1,000 | the snapshot is not served |
| M1 | win markets: a crossed book, back book under 1 or lay book of 1 or more, over the runners priced at that point | the snapshot is not served |
| M3 | Betfair price far from SP (a wrong-dog link?) | to come: flag only, after the counts are seen |

- The runners priced, not the runners that took part: which dogs take part is a result of the current race.
  Past-race features may still require every runner that took part to be priced (vsm_scope does).
- A wide book is served (the human, 2026-12-23: option b): a thin market is real, and its width is a feature
  (`mkt__book`, `mkt__spread`). A 2% per-runner limit would have removed the market from 4,921 of the 112,264
  benchmark races (3,066 in 2017, 10.8% of that year), mostly thin but genuine. E20's `vsm_scope`, built to
  ModelLab's request, keeps its own 2% check on past races.
- A race whose own market fails at the decision point is **still scored, without a market** (the human: the market
  is the problem, not the result). Its market features are NULL; the models must handle a missing market.
- `varlab.market`, the only reader of the exchange views, serves only snapshots that pass.

## Dry-run counts (2026-12-23, store 0.3 / DBLab build 47; `outputs/reports/quality/`)

Runs that took part: 3,981,317 in races, 857,003 in trials. Flag rows (run rules per run, race rules per race):

| Rule | Races | Trials | Notes |
|---|---:|---:|---|
| Q1 | 2,755 | 2,965 | mostly 2014-2020 (weight 0) |
| Q1b | 363 | 706 | |
| Q2 | 122 | 29,860 | races at 0, 9, 37, 60, 100, 150 m |
| Q3 | 128 | 33 | |
| Q3s | 15 | 7 | |
| Q3b | 43 | 769 | |
| Q3c | 41 | 1,428 | added from DBLab's note |
| Q5 | 371 | 576 | 364 of the race runs in 2017-2019 |
| Q6 | 9 | 0 | |
| Q7 | 48 | 33 | |
| Q8 | 2,426 | 773 | runs that took part; on every entry (2026-12-23) 2,428 / 925 |
| Q8f | 0 | 20 | void and disqualified trial entries |
| Q9 | 147 | 287 | clustered in 2019 and 2024 |
| Q11 | 51 | 10 | e.g. 514.32 |
| Q12 | 64 | 29 | |

In the benchmark years (2017-2019 races, 1,039,662 runs that took part): 72 runs lose their times, 7 are in races
left out of history, 1,511 lose their weight and 368 their birth month.

Market at 60 s (Betfair win), crossed books (M1 as adopted): 1,285 of 405,473 snapshots (128 in 2017, 268 in 2018,
215 in 2019, under 140 a year since). Under the 2% per-runner limit that was not adopted: 6,354 snapshots; 4,921 of the 112,264 benchmark races (3,066 in
2017, 10.8% of that year). Most are thin markets, not nonsense: back books wider than 2% per runner (2017: 2,772).
Crossed books (back book under 1 or lay book of 1 or more) are 608 of the benchmark races. The tolerance per
runner against the benchmark races failing: 2% 4,921, 3% 3,812, 5% 2,645, 10% 1,417 (608 crossed at every level).

## Open

1. **The benchmark:** its race set requires a Betfair back and lay for every runner at 60 s
   (`docs/BENCHMARK.md`); races scored without a market need ModelLab's handling (a missing market) and a new
   benchmark version.

## DBLab's suggestions (`DBLab/docs/requests/VARLAB_data_screening.md`, 2026-12-23)

Information only; taken on their merits.

| DBLab found | Here |
|---|---|
| speed above 20 m/s (155 runs) / below 10 m/s (278) | Q3 / Q3s at 18.5 and 9 m/s (99.98% of timed runs are 13-18.5 m/s) |
| winner more than 10% faster / 15% slower than the track-and-distance median (24 / 17 races) | **adopted as Q3c**, against earlier races only (as-at) |
| sectional 0 (1,136) or at or above run_time (1,207) | Q8 |
| sectionals of 0 or longer than the finish time (VarLabLegacy's note, 2026-12-23) | Q8, extended to every entry (void and disqualified too: 154 more); finish times of 0 blanked as Q8f |
| distance 0, 60 / 100 / 150 m, 5,000 m | Q2 |
| btn_lengths above 50 | Q12 (flag only) |
| weight 0 or outside 18-45 kg | Q1 |

## Not screened (why)

- Early-section speed: no fixed bound; `meas.run` bounds early times to [0.9, 1.025] x the race median, and Q8
  removes impossible ones.
- Identity and linking (duplicate entries R3, the Betfair-to-GBGB link B6, race status R4): DBLab's, as they need
  the source.
