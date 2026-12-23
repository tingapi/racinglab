# VarLab store: what is published

For consumers (ModelLab). The store is `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`. Attach it **read-only**;
never write to it or copy it. VarLab may rewrite it at any time it is not in use (never during DBLab's 06:00 update).

## 1. Check `feat.contract` first

One row. Accept `store_version` major 0 only; the major changes when the layout or a column's meaning changes.
It is rewritten by every feature-table build (`varlab.store.record`).

| Column | Meaning |
|---|---|
| `store_version` | `0.4` (0.1 was built from DBLab build 33; 0.2 from build 45, 2026-12-21; 0.3, 2026-12-23, is 0.2 plus the six E20 tables; 0.4, 2026-12-23, a full rebuild with the data-quality screens, `docs/DATA_QUALITY.md`) |
| `data_from`, `data_to` | the first and last race date in `canon.event` (2014-01-06 .. 2026-12-22 now) |
| `variables`, `tables` | features in `feat.catalog` and the tables that hold them (1,742 in 44 now) |
| `dblab_contract_version`, `dblab_builds` | the DBLab `model.contract` version and build `canon.event` was built from (2.3, 48 now: see below) |
| `canonical_version`, `source` | the `canon.*` version (`docs/CANONICAL.md`, 0.1) and the source adapter (`dblab_gbgb`) |
| `decision_lead_s` | 60: the current race's exchange prices are those 60 s before the off |
| `built_at` | when the contract was last written |

## 2. Published (read these only)

| Table | What |
|---|---|
| `feat.<tbl>`, for every `tbl` in `feat.catalog` | features, one row per `(source, race_id, runner_id)`; REAL, NULL = not available. Every value is as-at: earlier days only, and of the race itself only its exchange market at or before the decision lead (`docs/VARIABLE_NOTES.md`) |
| `feat.catalog` | one row per feature: `name`, `family`, `tbl`, `key`, `measure`, `agg`, `decay`, `capabilities` (the source groups it needs, e.g. `comments`), `description`, `built_at`, `rows`, `coverage` and, over 2017-2019, `coverage_sel`, `mean_sel` |
| `feat.skipped` | features a source cannot supply, with the missing capability groups |
| `feat.contract` | above |
| `canon.event` | one row per entry (runner in a race or trial), the canonical columns: race, date, kind, status, trap, finish, SP ... (`docs/CANONICAL.md`), **screened** (store 0.4): impossible values blank, `race_status` `qa_excluded` for a broken race, and a column `qa_time` (`invalid`: the run's times are not used) |
| `canon.event_raw`, `qa.flag`, `qa.market` | the entries as published before the screen; every flag (race, runner, rule, value); each market snapshot's check (`fail` NULL = served). Rules: `docs/DATA_QUALITY.md` |
| `canon.market_m060` | each runner's exchange prices 60 s before the off: Betfair win back / lay (`bf_win_back0`, `bf_win_lay0`) and volumes, place back / lay, Betdaq win back / lay |
| `canon.contract`, `canon.capabilities` | the canonical build (version, source, DBLab build and contract version, counts) and the capability groups the source supplies |

**Store 0.4 (2026-12-23): data-quality screens.** A full rebuild in a fresh file (`varlab.quality`, `docs/DATA_QUALITY.md`): the same 1,742 features in 44 tables, every value as-at as before. Against 0.3 nearly every feature moves a little, because the day allowance, the trouble-cost fit and the ratings see slightly different runs: on a 5% sample of 2017-2019 runners the two most-changed features of each table correlate 0.997 or more with their 0.3 values and move 0.03 sd or less on average (the trainer late-money vsm columns most, then the market drift / volatility). DBLab's build 48 (contract 2.3, withdrawn by DBLab the same day) was the live build when `canon.event` was made; it differs from the current build 49 (2.2) only in weights of 0 or outside 18-45 kg being NULL, which the screen blanks anyway: compared entry by entry, the screened tables differed only in 202 weights of 0 on void entries, which the screen now blanks too (its weight and age rules cover every declared entry). Store 0.3 is kept as `outputs/varlab_store03.duckdb` and its benchmark files as `outputs/benchmark_store03/`.

**Store 0.3 (2026-12-23): the E20 legacy ports**, built on ModelLab's request (`ModelLab/docs/requests/VARLAB_legacy_ports.md`); definitions in `docs/VARIABLE_NOTES.md` (E20) and `src/varlab/features/e20.py`. 71 features in six tables: `age_rnr` (7: `age__*`), `pace_rank` (24: `*__early_nr__*`, `*__late_nr__*`), `pace_hl7` (2: `rnr__early_rel__mean__hl7d`, `rnr__late_rel__mean__hl7d`), `beh_trn` (8) and `beh_rnr` (12: `*__behind_lnc__*`), `vsm_scope` (18: `vsmv__*`). Their market prices were read from DBLab build 47; every 60 s price in `canon.market_m060` (build 45) is identical there.

Every feature in `feat.*` is built from the source data by fixed rules or by settings fitted once on 2015-2016 (E9-E13:
`docs/E9_E13_VARIABLES.html`). The model-derived (complex) features of `docs/OPTIMAL_MODEL.html` (PLW, SEG, REC, the
GRU network) are **not** in `feat.*`.

## 3. Internal (not published, may change or vanish without notice)

`cmp.*` (comparison and prototype tables, the complex features), `meas.*` (per-run measures), `geo.*`, `cmt.*`,
and everything else in `outputs/` except `outputs/benchmark/` (the benchmark reference files: `docs/BENCHMARK.md`).
