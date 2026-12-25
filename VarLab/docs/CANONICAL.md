# Canonical schema v0.1

VarLab's source-agnostic form of race results. Every feature is written on these columns, so a new source (US
greyhounds, Australian trots …) needs only a new adapter, never feature changes. Code: `varlab/canonical.py`
(columns, validation, build), `varlab/sources/<name>/` (adapters).

## Tables (in `outputs/varlab.duckdb`, schema `canon`)

| Table | What |
|---|---|
| `canon.event` | one row per entry (runner in a race), canonical columns in the order below, then source extras `x_*` |
| `canon.capabilities` | per capability group: `supplied` by the source, and a note |
| `canon.contract` | `canonical_version`, `source`, `src_build_id`, `built_at`, `entries`, `races`, `src_contract_version` (the source's contract version, e.g. DBLab 2.1) |
| `canon.market_<point>` | dblab_gbgb only: each runner's exchange prices at one decision lead (`varlab.market`) |

Build: `python -m varlab.cli build-canon` (checks DBLab's contract first). Key: `(source, race_id, runner_id)`, one
row per runner per race (validated).

## Columns

`core` is required of every source. Other groups are optional: when a source lacks a group its columns are present
but NULL (validated), and a feature needing that group is skipped and reported.

| Group | Columns |
|---|---|
| core: ordering | `source`, `src_build_id`, `event_seq` (dense rank of `event_ts`, `race_id`; added by the builder), `event_ts` (UTC), `event_ts_estimated` |
| core: race | `meeting_id`, `race_id`, `race_date` (local racing day: the as-at day rule), `race_no`, `off_utc`, `off_local`, `venue_id`, `race_kind` (race / trial), `race_status` (resulted / void / no_result), `distance_m`, `grade_raw`, `obstacle` (flat / hurdle / NULL), `handicap`, `going_raw`, `going_value`, `n_declared`, `n_ran`, `prize_1st`, `prize_total` |
| core: entry and result | `runner_id`, `entry_status` (ran / dnf / disqualified / non_runner / void), `finish_pos`, `dead_heat`, `lengths_behind_prev`, `lengths_behind_winner`, `win_margin_lengths`, `finish_time_s`, `prize_won` |
| start | `start_pos` (trap / post), `start_row` (barrier row, NULL for single-row starts), `start_handicap_raw` |
| sectionals | `early_time_s` (first timing point; where it is depends on the source) |
| comments | `comment_raw` (as published; parsing writes new columns) |
| weights | `weight_kg` |
| runner_state | `sex`, `colour`, `born_month`, `origin` |
| season | `season_status`, `season_date` |
| conn.trainer, conn.owner, conn.breeder, conn.jockey, conn.driver, conn.sire, conn.dam | `trainer_id`, `owner_id`, `breeder_id`, `jockey_id`, `driver_id`, `sire_id`, `dam_id` |
| sp | `sp_decimal`, `sp_fav`, `sp_rank`, `sp_n`: set at the off, a target or baseline, never an input for the same race |
| exchange | no columns: the current race's market through `varlab.market` |

**Results** (blanked for the target race by the as-at harness, `canonical.RESULT_COLUMNS`): `race_status`, `n_ran`,
`win_margin_lengths`, `entry_status`, `finish_pos`, `dead_heat`, both lengths, `finish_time_s`, `prize_won`,
`early_time_s`, `comment_raw`, the `sp` group, and every `x_*` extra.

**Extras** `x_*`: source-only columns kept for audit and adapters. Features never read them.

## Adapters

An adapter (`canonical.Adapter`) gives a SELECT of every canonical column except `event_seq`, the capability groups it
supplies (with notes), a build id and an optional contract check. `canonical.build` checks the source, ranks
`event_seq`, and validates: every column with its type, extras prefixed `x_`, enum values, NULL columns for undeclared
groups, `source` on every row, one row per `(race_id, runner_id)`. The canonical table holds every declared entry;
the screen (`varlab.quality`, `docs/DATA_QUALITY.md`) keeps it as `canon.event_raw` and rewrites `canon.event` with
the field only (rule Q0: entries that took part in races that counted) and without `n_declared` (store 0.8).

| Adapter | Where | Supplies |
|---|---|---|
| `dblab_gbgb` | `sources/dblab_gbgb/` (`adapter.sql`) | everything except breeder, jockey, driver |
| `synthetic_trots` | `tests/conftest.py` | start (post + barrier row, distance handicaps), runner_state, trainer, driver, sire, dam; no comments, sectionals, weights, SP or exchange |

**dblab_gbgb mapping** (DATA_NOTES ids): `runner_id` = `dog_id` (main dogId, D1); `venue_id` = `track_id`;
`grade_raw` = `class_raw`; `obstacle` from `race_type` (Flat / Hurdles, else NULL); `going_value` =
`going_hundredths / 100` (seconds, sign as published, F3); `entry_status` = `status` with `no_race` -> `void` (R2);
lengths: `btn_lengths` -> behind the dog in front, `cum_btn_lengths` -> behind the winner (F1); `early_time_s` =
`sectional`, at the first crossing of the finish line (F3); pedigree and sex / colour / birth month from the dog
record (D3); `trainer_id` race-day (S6); `owner_id` = `owner_group_id`. `event_ts`: off time; trials 00:00 UK local;
untimed races 23:00 + `race_no` minutes (T1).
