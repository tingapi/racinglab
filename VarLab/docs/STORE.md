# VarLab store: what is published

For consumers (ModelLab). The store is `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`. Attach it **read-only**;
never write to it or copy it. VarLab may rewrite it at any time it is not in use (never during DBLab's 06:00 update).

## 1. Check `feat.contract` first

One row. Accept `store_version` major 0 only. While the major is 0 (the human, 2026-12-24), a minor version may also
change a column's meaning or the rows (0.5: `vsm` against the off; 0.8: the field rule); every such change is listed
in that version's note to ModelLab (`docs/requests/MODELLAB_*.md`) and in the version paragraphs below. Major 1 will
mark the point where meanings settle; from then a change of meaning raises the major.
It is rewritten by every feature-table build (`varlab.store.record`).

| Column | Meaning |
|---|---|
| `store_version` | `0.9` (0.1 was built from DBLab build 33; 0.2 from build 45, 2026-12-21; 0.3, 2026-12-23, is 0.2 plus the six E20 tables; 0.4, 2026-12-23, a full rebuild with the data-quality screens, `docs/DATA_QUALITY.md`; 0.5, 2026-12-24, a full rebuild from build 52 with the price roles: past results against the off, and 60 s sets beside them; 0.6, 2026-12-24, is 0.5 plus three tables of legacy ports, round 2; 0.7, 2026-12-24, is 0.6 plus the daily short-decay Massey ratings; 0.8, 2026-12-25, a full rebuild from build 53 with the field rule: `canon.event` and every `feat.*` table hold only the runners that took part, and the run-level tables `meas.feat` and `meas.speed_par` are published; 0.9, 2026-12-25, is 0.8 plus the four E21 weight tables) |
| `data_from`, `data_to` | the first and last race date in `canon.event` (2014-01-06 .. 2026-12-24 now) |
| `variables`, `tables` | features in `feat.catalog` and the tables that hold them (1,894 in 54 now) |
| `dblab_contract_version`, `dblab_builds` | the DBLab `model.contract` version and build `canon.event` was built from (2.2, 53 now) |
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
| `canon.event` | one row per runner that took part in a race or trial (store 0.8: ran, dnf or disqualified, in a race that counted; non-runners and void races are removed by screen Q0), the canonical columns: race, date, kind, status, trap, finish, SP ... (`docs/CANONICAL.md`), **screened** (store 0.4): impossible values blank, `race_status` `qa_excluded` for a broken race, and a column `qa_time` (`invalid`: the run's times are not used) |
| `canon.event_raw`, `qa.flag`, `qa.market` | every declared entry as published before the screen (non-runners and void races included); every flag (race, runner, rule, value); each market snapshot's check (`fail` NULL = served). Rules: `docs/DATA_QUALITY.md` |
| `canon.market_m060` | each runner's exchange prices 60 s before the off: Betfair win back / lay (`bf_win_back0`, `bf_win_lay0`) and volumes, place back / lay, Betdaq win back / lay |
| `canon.contract`, `canon.capabilities` | the canonical build (version, source, DBLab build and contract version, counts) and the capability groups the source supplies |

**Store 0.9 (2026-12-25): weight (E21)**, built on ModelLab's third request (`ModelLab/docs/requests/VARLAB_weight_ports.md`) and published whatever VarLab's own check shows (the human); definitions in `docs/VARIABLE_NOTES.md` (Weight). Store 0.8 plus 57 features in four tables, built in place on a copy of 0.8 (same data, DBLab build 53); every other table is unchanged. `wt_field` (11: `wtf__*`, the dog's last weight and 30-day mean weight against today's field: minus the others' mean, ratio to the median, minus the trap-neighbour-weighted mean, rank; the weights and the field median), `wt_change` (6: `rnr_wt__wt_delta__{mean, sum}__{hl7d, hl30d, hl120d}`), `wt_rel` (16: relative weight and field weight in past races for runner and runner x distance, decayed means, minimum and maximum), `wt_brd` (24: the same for sire, sire x distance and dam). Weights are screened and always from earlier days (today's is a result). VarLab's check over step 6 + the 71 E20 ports finds no gain (all four -0.0002 panel / -0.0003 walk-forward, every interval spanning 0). Store 0.8 is kept as `outputs/varlab_store08.duckdb`; the benchmark's fixed columns do not include the new tables, so its scores are 0.8's.

**Store 0.8 (2026-12-25): the field rule** (the root rule of 2026-12-23: a race's field is the runners that took part; plan `docs/PLAN_STORE08.md`). A full rebuild in a fresh file from DBLab build 53 (contract 2.2; data to 2026-12-24). Screen Q0 (`docs/DATA_QUALITY.md`) removes from `canon.event` every entry that did not take part in a race that counted (non-runners, void entries, every entry of a void or no-result race); they stay in `canon.event_raw` and `qa.flag`, and `n_declared` is dropped from `canon.event`. So every `feat.*` table now has one row per runner that took part (3,983,920 race rows; 0.7 had 4,077,048 with the non-runner and void rows), and no field size, share, rank, normalisation or opponent counts a non-runner, today's race or a past one. `feat.h2h` has no row for the 6 one-runner races (no opponent). Features and counts are 0.7's (1,837 in 50 tables); the meanings of the field-relative ones change. Against 0.7, on 20,000 common races (`outputs/reports/store08_vs_07.csv`): 423 features differ. Field-relative features (shares, ranks, P(win) in the field, `shp`, `h2h`, the within-race `trf` transforms, age against the field) differ in about 10% of rows, the races that had a non-runner; E12 trainer form and the E13 grade levels (built on past fields' E9 chances and runners) differ in most rows but little (`btf__ae_win` by at most 0.07); `cc__wt_dev` in 3% (a non-runner's weigh-in is no longer the last weight); the history speed and lap features by at most 0.003 (the track lap fit sees the field only); features of a dog's own past runs are unchanged. The two fitted constants that use today's field (E9 and E10 outcome scaling) move under 2% when refitted on the field (-0.18%, -0.31%) and are kept (the human's 2% rule). The run-level tables `meas.feat` and `meas.speed_par` are published (below). Benchmark (`outputs/benchmark_store08/`; same 111,656 races), step 6: conditional logit 0.160129 panel / 0.158746 walk-forward (0.7: 0.160103 / 0.158730), LightGBM 0.160317 / 0.160646 (0.160298 / 0.160246). Store 0.7 is kept as `outputs/varlab_store07.duckdb` and its benchmark files as `outputs/benchmark_store07/`.

**Store 0.7 (2026-12-24): daily short-decay Massey ratings** (ModelLab's legacy ports round 2, block 3; definitions in `docs/VARIABLE_NOTES.md`, Ratings). Store 0.6 plus one table, built in place on a copy of 0.6 (same data, DBLab build 52); every other table is unchanged. `massey_s` (6): `massey_s__{nfp, bhd}__{hl7d, hl90d}`, daily Massey ratings on NFP and on capped-metres-behind differences over pairs of runners that took part, half-life 7 days (56-day window) and 90 days (450), higher = worse, NULL for a runner not met in the window (coverage 95% and 98%), and `massey_s__meetings__{hl7d, hl90d}`. Store 0.6 is kept as `outputs/varlab_store06.duckdb`; the benchmark's fixed columns do not include the new table, so its scores are 0.5's.

**Store 0.6 (2026-12-24): legacy ports, round 2**, built on ModelLab's second request (`ModelLab/docs/requests/VARLAB_legacy_ports_2.md`) and published whatever VarLab's own check shows (the human); definitions in `docs/VARIABLE_NOTES.md` (E20, round 2). Store 0.5 plus 48 features in three tables, built in place on a copy of 0.5 (same data, DBLab build 52); every other table is unchanged. `vsm_short` (36: `vsmv__{trn, trn_trp, trn_trk, trn_trk_dst}__{res_win, res_win_sum, n}__{hl7d, hl14d, hl30d}`: market surprise at the off with short half-lives, the shrunk mean, the decayed sum and the decayed count of valid races); `beh_trn_s` (6: `{trn, trn_trk}__behind_lnc__sum__{hl7d, hl14d, hl30d}`: decayed sums of capped metres behind, no means); `beh_rnr_s` (6: `{rnr, rnr_trk, rnr_trk_dst}__behind_lnc__mean__{hl7d, hl14d}`). A decayed sum is the mean times (weight + k) minus k times the prior, so it grows with how often the key ran. Store 0.5 is kept as `outputs/varlab_store05.duckdb`; the benchmark's fixed columns do not include the new tables, so its scores are 0.5's.

**Store 0.5 (2026-12-24): price roles, and the same data as VarLabLegacy's store 0.2.** A full rebuild in a fresh file from DBLab build 52 (contract 2.2; data to 2026-12-23), with the data-quality screens of commit f471289 (the ones VarLabLegacy forked) and book sums rounded to 9 decimals (a book of exactly 1 no longer flips with the summing order). Past races are compared with their market at the **off** (`docs/VARIABLE_NOTES.md`, price roles: tradable, looking back, movement): `vsm` (34: residuals, how fancied and market rank at the off; steam m120 -> m060, late money m060 -> off, and the new whole move m120 -> off, `vsm__*__move__*`, 5 features) and `vsm_scope` (18: `vsmv__*` at the off, 2% book check at the off). Beside them, the same measures against the past race's 60 s price, as stores 0.3-0.4 computed them: `vsm_m060` (18: `vsm60__*`: ln(p x n), win and place residuals, NFP vs market rank, the count and the last run; no moves) and `vsm_scope_m060` (18: `vsmv60__*`); both are published, the consumer chooses (the human). Against 0.4, only `vsm`, `vsm_scope` and their within-race transforms in `trf` move (correlation 0.86-0.97); the 60 s sets reproduce 0.4's values (at most 0.09% of 2017-2019 values differ, from DBLab's later fixes); every other table is unchanged. The benchmark (its fixed columns use four `vsm` features, chosen on the 60 s definitions) scores 0.0001 lower in conditional logit (panel step 6 0.160103 against 0.160207) and -0.0003 / +0.0001 in LightGBM (panel / walk-forward); `docs/BENCHMARK.md`. Store 0.4 is kept as `outputs/varlab_store04.duckdb` and its benchmark files as `outputs/benchmark_store04/`.

**Store 0.4 (2026-12-23): data-quality screens.** A full rebuild in a fresh file (`varlab.quality`, `docs/DATA_QUALITY.md`): the same 1,742 features in 44 tables, every value as-at as before. Against 0.3 nearly every feature moves a little, because the day allowance, the trouble-cost fit and the ratings see slightly different runs: on a 5% sample of 2017-2019 runners the two most-changed features of each table correlate 0.997 or more with their 0.3 values and move 0.03 sd or less on average (the trainer late-money vsm columns most, then the market drift / volatility). DBLab's build 48 (contract 2.3, withdrawn by DBLab the same day) was the live build when `canon.event` was made; it differs from the current build 49 (2.2) only in weights of 0 or outside 18-45 kg being NULL, which the screen blanks anyway: compared entry by entry, the screened tables differed only in 202 weights of 0 on void entries, which the screen now blanks too (its weight and age rules cover every declared entry). Store 0.3 is kept as `outputs/varlab_store03.duckdb` and its benchmark files as `outputs/benchmark_store03/`.

**Store 0.3 (2026-12-23): the E20 legacy ports**, built on ModelLab's request (`ModelLab/docs/requests/VARLAB_legacy_ports.md`); definitions in `docs/VARIABLE_NOTES.md` (E20) and `src/varlab/features/e20.py`. 71 features in six tables: `age_rnr` (7: `age__*`), `pace_rank` (24: `*__early_nr__*`, `*__late_nr__*`), `pace_hl7` (2: `rnr__early_rel__mean__hl7d`, `rnr__late_rel__mean__hl7d`), `beh_trn` (8) and `beh_rnr` (12: `*__behind_lnc__*`), `vsm_scope` (18: `vsmv__*`). Their market prices were read from DBLab build 47; every 60 s price in `canon.market_m060` (build 45) is identical there.

Every feature in `feat.*` is built from the source data by fixed rules or by settings fitted once on 2015-2016 (E9-E13:
`docs/E9_E13_VARIABLES.html`). The model-derived (complex) features of `docs/OPTIMAL_MODEL.html` (PLW, SEG, REC, the
GRU network) are **not** in `feat.*`.

### Run-level tables (from store 0.8; the human, 2026-12-24)

For ModelLab's phase C (rebuilding the complex variables): the per-run measures every VarLab feature is built from.
ModelLab builds its own history windows from them (the GRU network's lags, for example: the last 8 or 64 runs per
dog, any columns it chooses).

| Table | What |
|---|---|
| `meas.feat` | one row per entry that **took part** in a **resulted** race or trial (the field; `canon.event` after Q0, less `qa_excluded` races): 94 columns. The ids and card (`race_id`, `runner_id`, `race_date`, `event_seq`, `race_kind`, `venue_id`, `distance_m`, `grade_raw`, `start_pos`, `entry_status`, `n_took_part`); the result and capped times (`place`, `nfp`, `cap_time_s`, `time_rel`, `behind_s`, `cap_early_s`, `early_rel`, `late_s`, `late_rel`, `early_rank`, `pos_gain` ...); geometry (`lap_m`, `laps`, `n_bends`, `run_to_bend_m`, `hare` ...); pars and the speed figures (`par_s`, `allowance`, `speed_par`, `early_speed_par`, `late_speed_par`, `clean_run` ...); the comment flags (`break_*`, `led_*`, `line_*`, `tr_*` ...); and the trouble-corrected figures (`speed_par_clean`, `speed_par_net`, `nfp_clean`, `trouble_lost` ...). Definitions: `docs/VARIABLE_NOTES.md` (meas.run, Speed vs par, Comments) |
| `meas.speed_par` | the same rows, the first 52 columns of `meas.feat` (no comment flags or trouble corrections) |

- **As-at:** a run row is usable only for races on **later days** (`race_date < D`), never the same day. Each row
  depends only on its own race and earlier days (pars on days before it, the day allowance on its own day), so it is
  final from the day after and never changes later.
- **Non-finishers:** a dnf or disqualified run is a row (it took part) with no time; `meas.run`'s caps read it as
  well beaten. Non-runners and void entries are never rows.
- **Changes:** a column added, removed or changed in meaning is a store version, listed in the note to ModelLab, as
  for `feat.*`. Columns prefixed `x_` are source extras and may change.

## 3. Internal (not published, may change or vanish without notice)

`cmp.*` (comparison and prototype tables, the complex features), `meas.*` other than `meas.feat` and `meas.speed_par`
(`meas.run`, `meas.cmt`, `meas.trouble_cost`), `geo.*`, `cmt.*`,
and everything else in `outputs/` except `outputs/benchmark/` (the benchmark reference files: `docs/BENCHMARK.md`).
