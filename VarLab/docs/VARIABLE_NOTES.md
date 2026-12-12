# Variable notes

The conventions every VarLab variable follows. The register of individual variables will be added here, one entry per variable, as they are agreed.

## Source
- **Database:** DBLab's DuckDB `E:\Claude\RacingLab\DBLab\data\gbgb.duckdb`, attached **read only** as `src` (`varlab.source.connect`). It is never copied.
- **Views:** only `src.model.*` views are read. DBLab's `docs/DATA_NOTES.md` explains every data quirk and rule. Variables cite its entries by ID (e.g. D3 pedigree from the dog record, S6 race-day trainer and `trainer_source`).
- **Contract:** `varlab.contract.check` runs first. It checks that the `model.contract` major version is supported, that the columns VarLab reads (`contract.EXPECTED`) exist with the expected types, and the DATA_NOTES rules VarLab relies on (`contract.RULES`). It stops on any failure.
- **Timing:** DBLab's update runs at 06:00 and locks the database while it runs. VarLab retries, then stops with a message.

## canon.event
- **One row per entry,** in the canonical schema (`docs/CANONICAL.md`), built by a source adapter; for GBGB from
  `model.run` joined to `model.race`, values passed through under canonical names (`runner_id` = `dog_id`,
  `venue_id` = `track_id`, `start_pos` = `trap` …).
- **Added columns:** `event_ts`, `event_seq`, `event_ts_estimated` (ordering, see below); `src_build_id`, the build it
  came from; `source`.
- **Every variable starts from this table** and reads canonical columns only, never `x_*` extras.

## meas.run: run measures (2026-12-12)
- **One row per run that took part** (`ran`, `dnf`, `disqualified`) in a resulted race, trials included
  (`varlab.measures`, `cli build-measures`). Canonical columns only. The bounded per-run measures every family
  aggregates: `place`, `nfp`, `cap_time_s`, `time_rel`, `time_capped`, `speed_mps`, `raw_speed_mps`, `behind_s`,
  `cap_early_s`, `early_rel`, `late_s`, `late_rel`, `early_rank`, `pos_gain`. Definitions in the module docstring.
- **Bounds:** finish time [0.9, 1.015] x the race's median finisher time, no time -> 1.015 x median (the human's rule);
  early time [0.9, 1.025] x the median early time (upper matched to the finish rule's share capped, 6.6%), early
  times <= 0 or >= the finish time treated as missing.
- **Place** is the finishers' rank by published position (59 races publish positions that skip, e.g. 1,2,3,5,6),
  dead heats sharing the mean place. NFP uses it, so it is always within -0.5 … +0.5.
- **Solo runs** (303k, nearly all trials): NFP NULL, every `*_rel` = 1. Compare their speed with a par instead.
- **As-at:** every measure depends only on its own race (tested), so a feature reads measures of earlier days only;
  the harness gets them with `asat.check(..., runs="meas.run")`.

## As-at rules (2026-12-11)
A variable for a run in race R on day D, built for a **decision lead** L (seconds before R's advertised off), may use:

1. **Past races: earlier days only.** Everything about races with `race_date < D` (results, times, weights,
   prices at every point). **Nothing from day D:** not earlier races at the same meeting, not that morning's trials.
   Results are taken to be known only the day after.
2. **The race itself:** its runners (trap, dog, trainer … as declared) and its own **exchange market** at or before
   the decision point, nothing else. See "Exchange market" below.

Results of R itself (position, times, distances, SP, comments, prize) never feed R's variables (`asat.RESULT_COLUMNS`).
SP is set at the off, so it can be a model target or baseline but never an input for the same race.

### Ordering within canon.event
`event_seq` and `event_ts` order the events, but they no longer define "earlier" (rule 1 uses `race_date`).
- `event_seq` is the dense rank of (`event_ts`, `race_id`); every runner in a race shares one value.
- **`event_ts`:**

  | Run type | `event_ts` |
  |---|---|
  | race with an off time | `off_datetime_utc` |
  | trial (no off time) | 00:00 UK local on the day, i.e. before that day's races |
  | race without an off time (467 races with runners, whole meetings; DATA_NOTES T1) | 23:00 UK local + `race_no` minutes, i.e. after the day's timed races; `event_ts_estimated = true` |

## Exchange market (DATA_NOTES B5–B8)
- **Reader:** `varlab.market` is the only code that reads DBLab's exchange views (`model.bf_price`, `bf_market`,
  `bf_exacta`, `race_bf`); a test enforces it. `contract.py` only checks them.
- **Snapshot points** (`config.BF_POINTS`): `m120` … `m015` = 120 … 15 s and `sched` = 0 s before the advertised off.
  Allowed decision leads are exactly these values. Each point uses the latest loop at or before it.
- **Current race at lead L** (`market.current_filter`): `point` in the points with seconds ≥ L, **and**
  `offset_s <= -L`, **and** `loop_secs >= L`. So at L = 60: m120 … m060; never m045 … sched.
  - **Never `off`:** it is after the advertised off (B8). **Never `model.race_bf`** for the current race: its `*_off`
    flags, `bf_off_*` and `*_n_priced` come from the whole log.
  - The contract check verifies on the data that no snapshot row uses a loop after its point (B7). Checked 11 Dec
    2026: 0 such rows in all three views.
- **Past races:** every point, `off` included, and `race_bf`, for `race_date < D`. For strict `off` prices use
  `race_bf.bf_off_basis = 'suspended'` (B8).
- **Functions:** `market.as_at(con, day, lead_s, race_ids)` gives what a variable may see (past + current up to L);
  `current_race`, `past` and `full` (harness only) are the parts.
- **`canon.market_<point>`** (`varlab.cli build-market --lead 60`): one row per runner (races only) with the current
  race's market exactly at lead L: Betfair win and place best back/lay with volumes, Betdaq win best back/lay, the
  Betfair win market's matched total, `bf_name_ok`. NULL where not priced: missing is not drifting (B7).
- **Known limits:**
  - DBLab keeps prices only for runners that ran (`ran`, `disqualified`, `dnf`), so a withdrawal after the
    decision point is excluded with hindsight. `name_ok` compares with the dog as raced (B6). Both rare.
  - A past day's prices are only as complete as DBLab's last `update --mode all` (B5).

## Testing every variable
- **Harness:** `varlab.asat.check(con, fn, "canon.event", race_ids, lead_s=None)` computes the variable twice for
  each target race:
  - from everything (all events, all market rows, including day D and R's later snapshots);
  - from what the rules allow: events of earlier days plus R's runners with results blanked, past market rows, and
    R's own market up to `lead_s` (none when `lead_s` is None).

  Any difference is a leak.
- **Function signature:** `fn(con, inputs, race_ids) -> rows`, each row starting `(race_id, runner_id, ...)`.
  `inputs` (`asat.Inputs`) names the tables to read: `events`, `price`, `market`, `exacta`, `race`. The function
  applies the rules itself (e.g. `h.race_date < t.race_date`); the harness checks it did.
- **Required:** every variable gets a harness test on synthetic data and on live dates, at each lead it is built for.
