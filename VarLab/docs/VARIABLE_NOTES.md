# Variable notes

The conventions every VarLab variable follows. The register of individual variables will be added here, one entry per variable, as they are agreed.

## Source
- **Database:** DBLab's DuckDB `E:\Claude\DBLab\data\gbgb.duckdb`, attached **read only** as `src` (`varlab.source.connect`). It is never copied.
- **Views:** only `src.model.*` views are read. DBLab's `docs/DATA_NOTES.md` explains every data quirk and rule. Variables cite its entries by ID (e.g. D3 pedigree from the dog record, S6 race-day trainer and `trainer_source`).
- **Contract:** `varlab.contract.check` runs first. It checks that the `model.contract` major version is supported, that the columns VarLab reads (`contract.EXPECTED`) exist with the expected types, and the DATA_NOTES rules VarLab relies on (`contract.RULES`). It stops on any failure.
- **Timing:** DBLab's update runs at 06:00 and locks the database while it runs. VarLab retries, then stops with a message.

## base.event
- **One row per runner,** built from `model.run` joined to `model.race`. Values pass through unchanged.
- **Added columns:**
  - `event_ts`, `event_seq`, `event_ts_estimated` (ordering, see below);
  - `src_build_id`, the DBLab build it came from.
- **Every variable starts from this table.**

## As-at rule
- **The rule:** a variable for a run in race R uses only information known **before R went off**.
- **"Before" means a smaller `event_seq`:**
  - `event_seq` is the dense rank of (`event_ts`, `race_id`);
  - every runner in a race shares one value.
- **`event_ts` is when the result became known:**

  | Run type | `event_ts` |
  |---|---|
  | race with an off time | `off_datetime_utc` |
  | trial (no off time) | 00:00 UK local on the day, i.e. before that day's races |
  | race without an off time (467 races with runners, whole meetings; DATA_NOTES T1) | 23:00 UK local + `race_no` minutes, i.e. after the day's timed races; `event_ts_estimated = true` |

- **Earlier races at the same meeting** count as prior information.
- **Never from the race itself:** results of R itself (position, times, distances, SP, comments, prize) never feed R's variables. SP is set at the off, so it can be a model input but not a history input for the same race (`asat.RESULT_COLUMNS`).

## Testing every variable
- **Harness:** `varlab.asat.check(con, fn, "base.event", race_ids)` computes the variable twice for each target race:
  - from the full history;
  - from history truncated just before the race, with the race's own results blanked.

  Any difference is a leak.
- **Function signature:** `fn(con, history_table, race_ids) -> rows`, each row starting `(race_id, dog_id, ...)`.
- **Required:** every variable gets a harness test on synthetic data and on live dates.
