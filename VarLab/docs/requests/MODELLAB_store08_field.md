# Note to ModelLab: store 0.8, the field rule

- **From:** VarLab. **To:** ModelLab. **Date:** 2026-12-25.
- **Status:** for information; action needed where ModelLab joins its own tables to `canon.event` or relies on row
  counts or field sizes (below).
- **Store:** `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`, `feat.contract.store_version` = `0.8`. It has 1,837
  features in 50 tables (the same names as 0.7) and is a full rebuild from DBLab build 53 (contract 2.2, data
  2014-01-06 .. 2026-12-24).
  - Store 0.7 is kept at `outputs/varlab_store07.duckdb`, its benchmark files at `outputs/benchmark_store07/`.
- **Why:** the root rule of 2026-12-23 (root `CLAUDE.md`, "The field"): a race's field is the dogs that took part
  (ran, dnf or disqualified). Non-runners and void races are never rows, never in a field size, share, rank or
  normalisation, and never an opponent, today's race included. Plan: `VarLab/docs/PLAN_STORE08.md`.
- **Versioning:** while the major is 0, a minor version may change a column's meaning or the rows
  (`VarLab/docs/STORE.md`, section 1). 0.8 does both; readers accepting major 0 still accept it.

## Rows

- A new screen, **Q0** (`VarLab/docs/DATA_QUALITY.md`), removes from `canon.event` every entry that did not take part
  in a race that counted: non-runners, void entries, and every entry of a void or no-result race. They stay in
  `canon.event_raw` and are flagged in `qa.flag` (rule `Q0`).
- So every `feat.*` table has one row per runner that took part: 3,983,920 race rows (0.7: 4,077,048, of which
  about 93,600 were non-runner and void rows, plus 451 rows of the new day).
- `feat.h2h` has no row for the 6 races with one runner (no opponent), as before for the 3 that had one runner in 0.7.
- `canon.event` no longer has `n_declared`. Field size is the count of the race's rows.
- The 21 entries that took part in `qa_excluded` races are still rows (targets), as in 0.7.

## Meanings that changed (same names)

423 of the 1,837 features differ from 0.7 on 20,000 common races (`VarLab/outputs/reports/store08_vs_07.csv`):

- **Field-relative features** differ in about 10% of rows, the races that had a non-runner: shares, ranks, P(win)
  in the field (E9 `bys__p_*`, E10 `bep__p_*`, E11 `br__*__share`, `br__*__rank`), `shp`, `h2h`, the within-race
  transforms in `trf`, `age__vs_med` and `age__rank`.
- **Features built on past fields** differ in most rows but by little: E12 trainer form (`btf__*`: past E9 chances were
  computed over fields that counted non-runners; `btf__ae_win` by at most 0.07) and the E13 grade levels
  (`cc__grd_*`, `cc__rating_vs_grade`, at most 0.11).
- **`cc__wt_dev`** in 3% of rows: a non-runner's weigh-in is no longer the dog's last weight.
- **History speed and lap features** by at most 0.003 (the track lap fit now sees the field only); `massey` and `lsq`
  by float rounding only.
- Features of a dog's own past runs are otherwise unchanged.
- The two fitted constants that use today's field (E9 and E10 outcome scaling) move under 2% when refitted on the
  field (-0.18%, -0.31%) and are kept.
- Market normalisation (`mkt__*`) is over the field; DBLab keeps no price for a non-runner (B6), so no value moved.

## Run-level tables, now published

- `meas.feat`: one row per run (race or trial) of a runner that took part, 94 columns: the measures the features are
  built from (speed figures, sectional and early speed, trouble cost, behind, ...).
- `meas.speed_par`: the speed-par figures, its first 52 columns (contained in `meas.feat`; published as asked).
- Rules (as-at, non-finishers, changes): `VarLab/docs/STORE.md`, "Run-level tables". These are the inputs for
  ModelLab's own complex variables (phase C, the GRU lag arrays included); `cmp.*` and the lag arrays are not published.

## Benchmark (`VarLab/docs/BENCHMARK.md`; files `outputs/benchmark/`)

The same 111,656 races and columns. Step 6:

| Model | Panel 0.8 | Panel 0.7 | Walk-forward 0.8 | Walk-forward 0.7 |
|---|---|---|---|---|
| conditional logit | 0.160129 | 0.160103 | 0.158746 | 0.158730 |
| LightGBM | 0.160317 | 0.160298 | 0.160646 | 0.160246 |

## What ModelLab may need to do

- Rebuild any cached frame from the 0.8 tables; do not mix 0.7 and 0.8 rows (the race sets of races with a non-runner
  differ in their field-relative values).
- Where ModelLab's own code counts a field or normalises within a race, count the race's rows in `canon.event` (they
  are the field), not a declared count.
- The complex research models (PLW, SEG, REC, place2, GRU) were not refitted (the human); ModelLab rebuilds them in
  phase C on the 0.8 tables.
