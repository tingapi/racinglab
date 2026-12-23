# The VarLabLegacy store (for consumers)

`E:\Claude\RacingLab\VarLabLegacy\outputs\varlablegacy.duckdb` holds the legacy variables (the code ported in
Cyber `ccc6c99`), computed from DBLab's GBGB data: 818 variables per runner, 2014-01-06 to 2026-11-30.
Its layout is VarLab's (`feat.*`, `feat.catalog`, `feat.skipped`), so it can be joined to VarLab's store.

## Reading it

1. Attach it **read-only** under its own alias, e.g.
   `ATTACH '...\VarLabLegacy\outputs\varlablegacy.duckdb' AS varlablegacy (READ_ONLY)`.
   A running `build-legacy` holds the write lock; the attach then fails, and should be retried later.
2. **Check `varlablegacy.legacy.contract` first** (one row). Accept `store_version` major 0 only; it changes when the
   layout or the meaning of a column changes.

   | Column | Meaning |
   |---|---|
   | `store_version` | `0.1` |
   | `data_from`, `data_to` | the first and last race date with features |
   | `variables`, `tables`, `rows` | 818, 10, 3,966,917 (rows per table) |
   | `decision_lead_s` | 60: the current race's exchange prices are those 60 s before the off |
   | `dblab_contract_version`, `dblab_builds` | the DBLab contract (2.1) and builds (36, 37) the build read |
   | `canonical_version`, `legacy_code` | `canon.*` version (0.1); the legacy code's origin |
3. Read only `feat.*`, `feat.catalog`, `feat.skipped` and `canon.*`. Everything else in `outputs/` is internal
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

## What a row knows (as-at)

- A runner's variables use races before the race day only (`race_date < D`), plus the current race's runners
  (results blanked) and, for the 11 current-race price variables, its exchange prices 60 s before the off.
- Checked by the as-at harness on six days from 2014 to 2026: rebuilding with the later data removed gives identical
  values for all 818 variables.

## Known limits

- **Rows:** the runners that ran (resulted races; runs `ran`, `dnf`, `disqualified`). Races with 1-2 runners are
  absent (legacy drops them: 59 races, 112 runs). A race's field and starter count exclude non-runners withdrawn
  before the off; VarLab counts all declared runners (open question Q3 in `docs/QUESTIONS.md`).
- **Coverage builds up:** about 0.75 mean non-null share in 2014, 0.80 in 2015-16, 0.90 in 2017, 0.94 from 2018.
  The price variables are empty before 2017 (no exchange prices in DBLab), 0.43 in 2017, 0.8-0.9 from 2021.
- **No racing in April-May 2020** (no rows).
- **7-day means can be noise when the key's values are all old (store 0.1).** For a half-life of 7 days a run's
  float32 weight is subnormal after 882 days, and history is kept for 1,095 days. A 7-day mean resting only on such
  runs is sum / count of subnormal numbers: about 0.1% of `hr_rw7_mea_ru_nap`, mostly dogs whose recent runs have
  no sectional. 97 values in the store fall outside -0.5..+0.5 (`hr_rw7_mea_ru_nap` 66, `hgr_rw7_mea_ru_nap` 14,
  `hgkt_rw7_mea_ru_nglrp` 17). Half-lives of 14 days and more are not affected. Decided fix (Q4): these means become NaN
  in store 0.2, at the next rebuild (`docs/DECISIONS.md`, 2026-12-23; details in `docs/NAP_RANGE_ANSWER.md`).
- **Legacy choices kept:** grade groups and comment flags are legacy's (open questions Q1, Q2). Exchange pool
  totals at the off are DBLab's snapshot, slightly below legacy's later totals (`docs/MAPPING.md` section 7).
- **Snapshot:** the store is built to 2026-11 and is not updated daily. A rebuild (`build-legacy`, about 14 h of
  build time, resumable) and `publish` refresh it.
