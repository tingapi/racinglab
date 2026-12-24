# The VarLabLegacy store (for consumers)

`E:\Claude\RacingLab\VarLabLegacy\outputs\varlablegacy.duckdb` holds the legacy variables (the code ported in
Cyber `ccc6c99`), computed from DBLab's GBGB data after VarLab's data-quality screens: 818 variables per runner,
2014-01-06 to 2026-11-30. Store 0.2 (2026-12-24); 0.1 is kept as `outputs/varlablegacy_store01.duckdb`.
Its layout is VarLab's (`feat.*`, `feat.catalog`, `feat.skipped`), so it can be joined to VarLab's store.

## Reading it

1. Attach it **read-only** under its own alias, e.g.
   `ATTACH '...\VarLabLegacy\outputs\varlablegacy.duckdb' AS varlablegacy (READ_ONLY)`.
   A running `build-legacy` holds the write lock; the attach then fails, and should be retried later.
2. **Check `varlablegacy.legacy.contract` first** (one row). Accept `store_version` major 0 only; it changes when the
   layout or the meaning of a column changes.

   | Column | Meaning |
   |---|---|
   | `store_version` | `0.2` (0.1: 2026-12-15, unscreened) |
   | `data_from`, `data_to` | the first and last race date with features |
   | `variables`, `tables`, `rows` | 818, 10, 3,966,902 (rows per table) |
   | `decision_lead_s` | 60: the current race's exchange prices are those 60 s before the off |
   | `dblab_contract_version`, `dblab_builds` | the DBLab contract (2.2) and builds (51, 52) the build read |
   | `canonical_version`, `legacy_code` | `canon.*` version (0.1); the legacy code's origin |
   | `screens` | the data-quality rules applied (VarLab's, forked at VarLab commit f471289) |
3. Read only `feat.*`, `feat.catalog`, `feat.skipped`, `canon.*` and `qa.*`. Everything else in `outputs/` is internal
   (the saved build state, logs).

## Layout

- `feat.lg_<family>`, one table per legacy family: `lg_historic` (703 variables), `lg_competitor` (47), `lg_delta`
  (23), `lg_price_price_final` (11), `lg_days_since` (10), `lg_head_to_head` (9), `lg_run_ratings` (8),
  `lg_matchup_ratings` (4), `lg_trap_position` (2), `lg_first_run` (1).
- Key `(source VARCHAR, race_id BIGINT, runner_id BIGINT)` = `('dblab_gbgb', DBLab race_id, DBLab dog_id)`; one row per
  runner; every table has the same rows. Values are FLOAT; NULL means not available (e.g. no history yet).
- The key is the same as VarLab's (`canon.event` is built by the same adapter), so the two stores join on
  `(source, race_id, runner_id)`. Table names (`lg_*`) do not clash with VarLab's.
- `feat.catalog`: one row per variable. `name` (as the legacy grammar generates it), `family` (`legacy:<family>`),
  `tbl`, and from the grammar where it applies: `key` (the name's prefix, the grouping), `agg`, `measure`, `decay`
  (the `rw<n>` part as `<n>d`, `none` for `rw0`). `capabilities` is `exchange` for variables that read exchange
  prices. `rows`, `coverage` (non-null share), and `coverage_sel` / `mean_sel` over 2017-2019 (VarLab's selection
  years).
- `feat.skipped` is empty: every legacy variable is computable from DBLab.

## Data-quality screens (store 0.2)

The legacy variables are computed from the same screened data as VarLab's (the human, 2026-12-23), so a legacy
variable is not judged on bad inputs. The rules are VarLab's (`VarLab/docs/DATA_QUALITY.md`), copied here, never
imported; the flag counts equal VarLab's rule by rule. The calculations themselves stay legacy's.

- `qa.flag`: one row per flag (race, runner or NULL for a race rule, rule, value). `canon.event` is screened (with
  `qa_time`); `canon.event_raw` keeps the values as published. `qa.market`: the book check of every price snapshot.
- What each rule does to the legacy inputs:

  | Rule | Legacy input |
  |---|---|
  | Q1, Q1b (weight impossible, or a jump of over 4 kg) | weight blank |
  | Q2 (distance outside 200-1,100 m) | distance blank: no speeds, no distance group for the race |
  | Q3, Q3b, Q3c, Q7 (impossible or mistimed times) | finish time and sectional blank; the place stays |
  | Q3s (slower than 9 m/s), Q8f (finish time <= 0) | finish time blank (missing; VarLab reads Q3s as well beaten) |
  | Q8 (sectional <= 0 or >= the finish time) | sectional blank |
  | Q5 (impossible age) | birth month blank |
  | Q6 (no winner, two winners without a dead heat, a trap used twice) | race dropped (3 races of 4-6 runners) |
  | M1, M2 (crossed book, nonsense prices) | the price snapshot is not used (current race and past races) |
  | Q9, Q10, Q11, Q12 | none (flag only, or not read by legacy) |

- Effect against store 0.1: coverage per year within 0.0003 to 2024; 2025 -0.0011 and 2026 -0.0016, mostly
  sectional-based variables of sprint keys (grade x sire, track x distance x trap), which in 0.1 rested on
  sectionals of 0 (404 of the 412 sprint runs with a sectional in 2025-26). In 2018, 421 of the 818 variables are
  unchanged and 6.3% of values differ, mostly time-based (run ratings, away and home time ratios), by little
  (e.g. `hr_rw90_runrate_ru_ctrlogcapmetresbehind`: correlation with 0.1 0.99995).

## What a row knows (as-at)

- A runner's variables use races before the race day only (`race_date < D`), plus the current race's runners
  (results blanked) and, for the 11 current-race price variables, its exchange prices 60 s before the off.
- Checked by the as-at harness on six days from 2014 to 2026 (store 0.2 again on 2019-06-15 and 2025-04-15): rebuilding with the later data removed gives identical
  values for all 818 variables.

## Known limits

- **Rows:** the runners that ran (resulted races; runs `ran`, `dnf`, `disqualified`). Races with 1-2 runners are
  absent (legacy drops them: 59 races, 112 runs), and the 3 races Q6 drops. A race's field and starter count are
  the runners that ran, the rule in every RacingLab project (Q3, decided 2026-12-23): 6 declared, 5 ran = 5 runners.
- **Coverage builds up:** about 0.75 mean non-null share in 2014, 0.80 in 2015-16, 0.90 in 2017, 0.94 from 2018.
  The price variables are empty before 2017 (no exchange prices in DBLab), 0.43 in 2017, 0.8-0.9 from 2021.
- **No racing in April-May 2020** (no rows).
- **7-day means whose weights underflow are NaN (Q4, store 0.2), a deliberate deviation from legacy.** For a
  half-life of 7 days a run's float32 weight is subnormal after 882 days (history is kept 1,095 days); a mean
  resting only on such weights was noise in 0.1 (97 values out of -0.5..+0.5). From 0.2 a mean whose decayed count
  is below float32's smallest normal number is NaN; every other mean is unchanged. 14 of ModelLab's 15 reported rows
  are now NaN. Values of exactly +-0.50000006 (7 in the store, one of them the 15th row) are float32 rounding of
  a mean of values all at +-0.5, not errors (`docs/NAP_RANGE_ANSWER.md`).
- **Legacy choices kept:** grade groups and comment flags are legacy's (Q1, Q2, decided 2026-12-23: VarLabLegacy
  replicates legacy; optimising is VarLab's). Exchange pool
  totals at the off are DBLab's snapshot, slightly below legacy's later totals (`docs/MAPPING.md` section 7).
- **Snapshot:** the store is built to 2026-11 and is not updated daily. A rebuild (`build-legacy`, about 16 h of
  build time, resumable) and `publish` refresh it; `build-canon` first (it screens).
