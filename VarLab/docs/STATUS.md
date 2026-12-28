# Status

## 2026-12-28: old store copies deleted (the human)

- Deleted from outputs/: varlab_before_speedv2, varlab_store01_build33, varlab_store03 ... store07 (.duckdb, 7 files, about 210 GB). Kept: varlab.duckdb (0.9, live) and varlab_store08.duckdb (0.8). Earlier entries naming those copies are history. With store01_build33 went the only copy of the cmp.* research tables (retired tools; ModelLab never reads them). The benchmark folders (outputs/benchmark_store01 ... 07) are kept.

## 2026-12-28: shrinkage and half-life test (d) done; PLAN_GROUPS complete, no change to the store

- tools/groups/shrink.py: k 3 recomputed equals the store; as-at clean. Fitted k per measure (2015-2016): wins 99, top 3 25, NFP 20, speed vs par 0.85. Over three seeds nothing beats k 3 walk-forward; the fitted k +0.0003 panel / -0.0001 walk-forward; best half-life pair 60 days + all runs +0.0003 / +0.0002 (intervals touch zero); the combination +0.0003 / +0.0001. Results in docs/PLAN_GROUPS.md; ModelLab note docs/requests/MODELLAB_groups.md updated.
- FEATURE_FRAMEWORK section 6 items 1, 2, 4, 5: tested, current settings kept.

## 2026-12-28: complex-variable tools retired; races with no distance explained

- Retired (README in each folder): tools/{place, stack2, place2, nn} (ModelLab's now, phase C) and tools/{stack, refit, bayes_joint, collateral} (complex, tried and not adopted). The other tools test standard features, the screens or the store and stay active.
- Their derived data, kept until the human decides (ModelLab never reads them): outputs/reports/nn 14 GB, place 3.3 GB, stack2 0.45 GB, place2 0.42 GB; cmp.* lives only in the store-0.1 snapshot.
- ModelLab's three races with no distance (69783, 171924, 220692): Q2 blanks a source distance of 0 or 37 m, as designed. Seven races in all (2014-2024; plus about 1,900 trials, expected); run times point to the usual distances. Request to DBLab: docs/requests/DBLAB_race_distance.md (correct from the source, never impute). No rebuild.

## 2026-12-28: grade test completed (3 seeds every cell)

- NOGRADE renamed SWAP_BESPOKE (it swaps the official grades for the bespoke grade; tool, ll files, PLAN_GROUPS); DROP_OFFICIAL added (the 21 official-grade columns removed, nothing added): +0.0004 panel / -0.0001 walk-forward, so the official grades are worth nothing in the current set. G2-G5B rerun on 3 seeds: nothing meets the rule (docs/PLAN_GROUPS.md). Store unchanged.
- Not covered (the human may take up later): grade inside the speed par (speed_par.py, venue x grade), other strength definitions; clogit and the final model are ModelLab's.

## 2026-12-28: distance test (b) done, no change to the store

- tools/groups/distances.py, with the shared scoring harness tools/groups/harness.py (cells in cells.json, seeds, gains averaged over seeds). td0 equals the store; as-at clean. D0-D3 and TD1 over three seeds: -0.0002 to +0.0002 on both schemes, nothing meets the rule (docs/PLAN_GROUPS.md).
- Next: (d) shrinkage k and half-life pairs.

## 2026-12-27: grade test (a) done, no change to the store

- tools/groups/grades.py (G0-G5, G5B, G5P, NOGRADE; results in docs/PLAN_GROUPS.md and outputs/reports/groups/grades/). G0 equals the store; as-at clean. Over three seeds: track x grade +0.0001 / -0.0002, bespoke grade + strength +0.0005 / +0.0000, no official grades +0.0004 / +0.0001 (panel / walk-forward): nothing meets the rule; the official grades add nothing over the line-up's strength. Single-seed gains moved by up to 0.0005: use 3 seeds for (b) and (d).
- Next: (b) distances, then (d) shrinkage and half-lives.

## 2026-12-27: grade, distance, shrinkage and half-life tests planned (docs/PLAN_GROUPS.md)

- Agreed (the human): tests in tools/groups/, (a) grades first (G0-G5, NOGRADE), then (b) distances, then (d) shrinkage and half-lives. owner_id kept. Not started.

## 2026-12-27: stacked indices decided

- ModelLab owns PLW, SEG, REC, place2 and the GRU network (the human); VarLab publishes their inputs. Closes FEATURE_FRAMEWORK section 6 item 8; DECISIONS 2026-12-27.

## 2026-12-27: 60 s past-price sets decided

- Both kept (the human): past races keep the off sets and the 60 s sets; the race being predicted only its 60 s market (already so). Closes the 2026-12-24 open question; DECISIONS 2026-12-27.

## 2026-12-25: store 0.9 live (weight, E21)

- Store 0.8 plus four tables built in place on a copy (same data, DBLab build 53; 160 s): wt_field (11), wt_change (6), wt_rel (16), wt_brd (24); 1,894 features in 54 tables. Store 0.8 kept as outputs/varlab_store08.duckdb. Note to ModelLab: docs/requests/MODELLAB_store09_weight.md. Definitions: VARIABLE_NOTES, Weight; code src/varlab/features/e21.py (E1 groups over e21.runs_sql's per-run weight measures, plus own field and running min / max kernels).
- Checks: tests/test_e21.py (per-run measures, field kernel and min / max kernel by hand, last weight on synthetic, names, as-at synthetic and live for all four); full suite on 0.9: 298 passed, none skipped (42 min). Coverage 95-100% over 2017-2019.
- VarLab's check (tools/weight_ports/check.py; outputs/reports/weight_ports/): no gain over step 6 + 71 ports: wt_field -0.0002 / -0.0003, wt_change -0.0002 / -0.0003, wt_rel -0.0003 / -0.0003, wt_brd +0.0001 / -0.0004, all four -0.0002 / -0.0003 (panel / walk-forward; every interval spans 0). ModelLab's legacy theme gained +0.0009 / +0.0008: not reproduced; ModelLab to compare the columns on the same rows. Benchmark unchanged (no fixed column reads E21).
- Incident: a leftover background shell from an earlier session truncated src/varlab/features/e11.py (22:44); restored from HEAD (git show), E11 tests pass.

## 2026-12-25: store 0.8 live (the field rule)

- Full rebuild into a fresh file from DBLab build 53 (contract 2.2, data to 2026-12-24), 2.5 h; then swapped in as outputs/varlab.duckdb (0.7 kept as outputs/varlab_store07.duckdb). feat.contract 0.8: 1,837 features in 50 tables. canon.event holds the field only (ran, dnf, disqualified in a race that counted): 4,836,237 entries, 3,983,920 race rows in every feat table (feat.h2h: 6 fewer, the one-runner races). meas.feat (94 columns) and meas.speed_par (52) hold field runs only.
- Against 0.7 on 20,000 common races (outputs/reports/store08_vs_07.csv): 423 of 1,837 features differ: field-relative ones in about 10% of rows (the races with a non-runner); E12 trainer form and E13 grade levels widely but slightly (past fields); cc__wt_dev 3%; history speed / lap features by at most 0.003 (lap fit on the field); own-run features unchanged.
- Live as-at tests exposed float noise (not leakage): behind_lnc's race mean and the E5 pair order were not repeatable; fixed (e20, e5) and the nine affected tables rebuilt (52 min). Full suite on 0.8: 285 passed (test_live_canon_matches_model_run now checks canon.event_raw = model.run, canon.event = the field, the rest flagged Q0).
- Benchmark (outputs/benchmark/, 0.7's in outputs/benchmark_store07/): same 111,656 races; step 6 conditional logit 0.160129 / 0.158746 (0.7: 0.160103 / 0.158730), LightGBM 0.160317 / 0.160646 (0.160298 / 0.160246). BENCHMARK.md updated.
- Note to ModelLab: docs/requests/MODELLAB_store08_field.md. Next: ModelLab rebuilds its frames on 0.8 (phase C).

## 2026-12-25: store 0.8 code done, build next (docs/PLAN_STORE08.md)

- Screen Q0 (quality.py): entries not in the field leave canon.event (kept in canon.event_raw, qa.flag); the other rules see the field only; n_declared dropped from canon.event. e6: today's and past markets normalised over the field only (a guard: DBLab keeps no non-runner prices, B6; 0 of 56,848 non-runners priced at 60 s since 2017). Field wording in e4, e6, e7, e9-e12, e20 and their catalog descriptions; E10's neighbour is the nearest occupied trap.
- Tests: test fixtures now screen canon.event as the pipeline does (the walkover race leaves history by Q6: two E8 hand values updated); new tests/test_field.py (the store with non-runners, a void race and a priced non-runner equals the store without them, table by table; unscreened it does not); Q0 tests in test_quality. Non-live suite 258 passed.
- Decision B: E9 and E10 OUTCOME refits move -0.18% / -0.31%: constants kept.
- Docs: STORE (run-level tables meas.feat / meas.speed_par, the version wording), VARIABLE_NOTES, DATA_QUALITY (Q0), CANONICAL.
- Next: the full build in a fresh file (outputs/varlab_store08.duckdb), then the checks and the benchmark.

## 2026-12-24: store 0.7 live (daily short-decay Massey ratings)

- Store 0.6 plus feat.massey_s (6): 1,837 features in 50 tables, DBLab build 52. Store 0.6 kept as outputs/varlab_store06.duckdb. Note to ModelLab: docs/requests/MODELLAB_store07_massey_s.md.
- E5 compute_massey_s: daily solves over the runners met in the window, Jacobi preconditioner (2.2 s a day, was 6 s; every solve converges), 28-day blocks in worker processes with bounded queueing. Build 346 s.
- Checks: E5 tests 23 (two dogs by hand, a dog that has not run moves, same day ignored, blocks = one run, synthetic as-at gbgb / trots, live as-at); store vs research columns 2017-2019: correlation 1.0000000, NULLs identical, max difference 0.004 (research solves stopped short); full suite on the live 0.7: 280 passed, none skipped (36 min).
- Next: store 0.8, the field-rule rebuild (root note docs/requests/VARLAB_store07_08.md; scope in the 2026-12-23 entry). Agreed (the human): no refits of PLW, SEG, REC, place2 or the GRU network (ModelLab's, phase C); the name stays 0.8 (STORE.md to say a minor version may change meanings while the major is 0). 0.8 also publishes meas.feat and meas.speed_par for phase C (the human); not the GRU's lag arrays, not cmp.*.

## 2026-12-24: store 0.6 live (legacy ports round 2, blocks 1 and 2)

- Store 0.5 plus feat.vsm_short (36), beh_trn_s (6), beh_rnr_s (6): 1,831 features in 49 tables, DBLab build 52. Store 0.5 kept as outputs/varlab_store05.duckdb. E1 groups gain decayed sums (Group.sums, `__sum__`).
- Answer to ModelLab: docs/requests/MODELLAB_legacy_ports_2.md; names in docs/DECISIONS.md. VarLab's check (tools/legacy_ports2/check.py, LightGBM over step 6 + 71 ports): block 1 -0.0005 panel / -0.0001 walk-forward; block 2 +0.0004 / +0.0007; mup short -0.0004 / +0.0007 (not built); pairwise ratings +0.0003 / +0.0009 (to build, store 0.7).
- ModelLab's past-prices test (store 0.5): the off set beats the 60 s set (+0.0003 / +0.0004); the 60 s sets add nothing. They stay published until the human decides.
- Checks: full suite on the live 0.6, 273 passed (33 min).
- Next, to be agreed: store 0.7, the daily pairwise ratings (plan, not started):
  - E5 table `massey_s`: massey_s__{nfp, bhd}__{hl7d, hl90d} and massey_s__meetings__{hl7d, hl90d} (6). Per day D, a Massey solve over pairs of runners that took part in races of [D - window, D) (56 days for hl7d, 450 for hl90d), weights 0.5^(age / hl), ridge 1e-3, centred over runners met, NULL if none; E5's sign (higher = worse NFP / more behind). Settings as tested, not tuned.
  - Speed (research: 6 s a day, about 8 h for 2014-2026): solve only the runners active in the window, and run day blocks in E5's worker pool (cold start per block, warm within). Time one month first; expected under an hour.
  - Tests: two-dog closed form, a dog that has not run moving when its opponent runs again, nothing from day D, block start against warm start, asat.check, and the store columns against rate_short.parquet (2017-2019).
  - Built in place on a copy of 0.6; ModelLab told through a note.

## 2026-12-24: store 0.5 live (price roles; the same data as VarLabLegacy 0.2)

- Full rebuild from DBLab build 52 (contract 2.2, data to 2026-12-23) with the screens VarLabLegacy forked (f471289): 1,783 features in 46 tables. Store 0.4 kept as outputs/varlab_store04.duckdb, its benchmark files as outputs/benchmark_store04/.
- Price roles (docs/VARIABLE_NOTES.md): vsm and vsm_scope compare past results with the off price; new vsm__*__move__* (m120 -> off); vsm_m060 and vsm_scope_m060 keep the 60 s versions (they reproduce 0.4's values). The race being predicted still uses only m120 ... m060.
- Book sums rounded to 9 decimals in qa.market (M1) and vsm_scope's 2% check. tools/benchmark/benchmark.py takes --db.
- Checks: full suite on 0.5 before the 60 s tables 260 passed + the contract test rerun (a file lock); after them E1, E6, E20 and contract tests 88 passed (live as-at included). Against 0.4 only vsm, vsm_scope and their trf transforms move. Benchmark: clogit panel step 6 0.160103 (0.4: 0.160207), LightGBM panel 0.160298 (0.160549), walk-forward 0.160246 (0.160155).
- Next: tell ModelLab (store 0.5, the vsm meaning change, the 60 s sets); VarLabLegacy can compare against this store.

## 2026-12-23: field rule changed, code and store not yet in line (to do)

- Rule (the human, every RacingLab project): a race's field is the dogs that took part (ran / dnf / disqualified),
  today's race included. Declared non-runners are never rows, never in a field and never opponents. VarLab
  currently does the opposite on purpose (field = every declared entry, DECISIONS 2026-12-12 / 13).
- Scoring is already on runs that took part (`report.py`, `tools/*/compare.py`); what breaks the rule is today's field
  inside the features and the non-runner rows in the store and in `cmp.*`.
- Code that builds today's field from declared entries (found by search 2026-12-23; check each):
  src `features/e4, e7 (FIELD_WHERE), e9 (target rows), e10, e11, e12, e13 (what is declared), e20`, the `ent__`
  features; tools `nn/data.py` (race attention over declared entries), `place`, `place2`, `stack2` (PLX, SEG field
  strength), `bayes_speed/kalman.py` (non-runners rated), `bayes_early`, `bayes_joint`, `entropy`, `shape2`,
  `change`, `away`, `weight`, `age`, `compare_vf`. `docs/VARIABLE_NOTES.md` and `docs/DATA_QUALITY.md` (Q1, Q5 on every
  declared entry) say the same and need rewriting.
- Then: a full store rebuild, the cmp tools refitted (NN, PLW, SEG, REC, place2) and the impact and optimal-model
  reports re-scored. To be agreed before it starts.

## 2026-12-23: sectional screens on every entry

- Q8 (sectional <= 0 or >= the finish time) covers every entry; Q8f blanks finish times <= 0. The live store 0.4 was re-screened (canon.event: no sectional <= 0 or >= finish, no finish time <= 0 remain). 172 entries changed, all void or disqualified, so meas.run and features are unchanged. Tests: test_quality 26.

## 2026-12-23: store 0.4, data-quality screens (docs/DATA_QUALITY.md)

- `varlab.quality` screens impossible values right after the canonical build (CLI build-canon): canon.event_raw keeps the entries as published, qa.flag lists every flag, canon.event is rewritten screened (fields blanked, race_status qa_excluded for broken races, column qa_time). Rules Q1-Q12 plus Q1b, Q3b, Q3c (track x distance winning time against earlier races, from DBLab's note VARLAB_data_screening.md), Q3s; market M1 (crossed book: the human chose this over 2% per runner) and M2 (price sanity) in qa.market, served by varlab.market only when they pass. meas.run gives a run with invalid times no time measures (place and NFP kept). Weight and age rules cover every declared entry (field features read non-runners).
- Full rebuild into a fresh file, 2.3 h (12:14); 0.3 kept as outputs/varlab_store03.duckdb, its benchmark files as outputs/benchmark_store03/. DBLab's build 48 (contract 2.3, withdrawn the same day) was read; after screening it equals build 49 entry by entry (202 void-entry weights of 0 aside, which the screen now blanks too).
- Effect: 2,220 runs' times invalid, 32,115 of 11.9 million market snapshots not served; features move little (two most-changed per table: corr >= 0.997, mean change <= 0.03 sd). Benchmark: 111,656 races (608 crossed-market races leave the set); on common races clogit within 0.00006 a step, LightGBM -0.0007 to +0.0001 (validation-race noise). BENCHMARK.md and STORE.md updated.
- Tests: tests/test_quality.py (25: every rule by hand, screened values, measures, market views, as-at); integration tests on the new file 148 passed.
- Open: ModelLab assesses E20 on 0.3 or 0.4; races scored without a market (the human's rule) need ModelLab's handling and a benchmark version that includes them.

## 2026-12-23: store 0.3, E20 legacy ports (ModelLab's request VARLAB_legacy_ports.md)

- Built and published on request (the human's exception to the src gate): 71 features in six new tables (age_rnr, pace_rank, pace_hl7, beh_trn, beh_rnr, vsm_scope), src/varlab/features/e20.py; e1 gained the hl7d decay and the measures early_nr, late_nr, behind_lnc (columns added by e20.runs_sql). Incremental build, 7 min; store_version 0.3, 1,742 features in 44 tables; nothing else changed. Names and definitions: DECISIONS.md (2026-12-23 answer), VARIABLE_NOTES.md (E20), STORE.md.
- Market: Betfair prices start in 2017, so the shrinkage k (10) is fixed, not tuned; the 2% per-runner book check passes 89% of priced races in 2017 and 96-99% later. Prices were read from DBLab build 47 (canon from 45); all 2,338,361 60 s prices in canon.market_m060 are identical there.
- Tests: tests/test_e20.py (hand values for the ranks, centred metres behind, age rank ties, the book check; as-at on synthetic and live for all six tables); test_e1's catalog count is 1,742.
- Own check (tools/legacy_ports/check.py, LightGBM over step 6, panel; outputs/reports/legacy_ports/results.csv): age +0.0005 (se 0.0002, 2/3), early +0.0001, market -0.0001, behind +0.0004 (3/3), home +0.0000, all five +0.0005. ModelLab assesses next.

## 2026-12-22: collateral form rating (CF), research only (tools/collateral/)

- Model: dynamic Gaussian paired comparison on coalesce(speed_par_net, speed_par) over clean race runs, y = a_dog(t) + b_race + e, random-walk ability, solved jointly each day on [D-730, D-1] (sparse CG, warm start), so a dog's rating moves when its opponents run. Settings from a 2016 grid: q/s2 0.00088 (x0.06 of E9), P0/s2 0.584 (x0.125, the grid's edge), s2 0.558. Build 2017-2019 in 4.0 h to outputs/reports/collateral/cf.parquet; as-at live check clean (5.4e-6); 5 synthetic tests pass.
- Panel gains (112,002 races, leave one year out): over BF+core 80 clogit +0.0004 (3/3 years), LightGBM +0.0011 (3/3); over the core set +0.0001 / +0.0001; over BEST+NNH +0.0000 / +0.0002; over the final model (LightGBM, 0.1703) -0.0002 (se 0.0002, 1/3 years). cf__p_best alone scores 0.024 over uniform, against E9's bys__p_win 0.061. Collateral form adds over Betfair + core 80 but nothing over the final model; not promoted to src/. Results in outputs/reports/collateral/.

- 2026-12-21: **Store 0.2: full rebuild from DBLab build 45** (contract 2.2, data to 2026-12-20; was build 33). All steps (canon, market m060, measures, speed_par with the hare fix, comments, the 38 feature tables) into a fresh file, then moved to `outputs/varlab.duckdb` (22.7 GB; features 96 min). 4,979,290 entries, 1,246,403 races; 1,671 features, 4,074,792 rows a table. Tests: 218 pass; the integration tests (108) pass on the new store. Against store 0.1 (kept: `outputs/varlab_store01_build33.duckdb`, `outputs/reports/rebuild_build45_compare.csv`): 336 of 1,671 features changed, 49 in 2017-2019: the hare (`geo__hare_outside`, `rnr_hare__*`, their `trf_*`: 60-90% of rows), fitted lap lengths (up to 0.02 m: `lap_speed`, `early_speed` in hist_speed_par / seq_rnr), and DBLab data changes in a few races (vsm, mkt, h2h ...: under 0.1% of rows). Benchmark rerun (both models, `outputs/benchmark/`; store-0.1 files in `outputs/benchmark_store01/`): 112,264 races (+262, all 112,002 earlier races kept with the same winners); on the common races clogit moved by at most 0.0001 a step, LightGBM by -0.0005 to +0.0004 (different validation races, so different early stopping); no feature decision changes. Open question 6 closed. Not rebuilt: the `cmp.*` research tables (not in the new store; they are in the store-0.1 snapshot) and the reports drawn from them (OPTIMAL_MODEL, E9_E13_VARIABLES, the GRU / stack scores), which stay as store-0.1 results. Lesson: run builds with `python -u`; a redirected log is block-buffered and looked stalled.

- 2026-12-21: OPTIMAL_MODEL and E9_E13_VARIABLES corrected: ladder step 4 (E10) now reads the published-table scores (tools/bayes_form `BF+CORE+CMT+BS+BEP`, the cell step 5 is measured against) instead of the prototype (`refine`): LightGBM +0.0015 (+0.0010 to +0.0020, 3/3), score 0.1572 (was +0.0020, 0.1577); clogit unchanged. Closes the open point of the LightGBM benchmark entry.

- 2026-12-21: LightGBM added to the benchmark (ModelLab's second request): `--model lgbm`, `outputs/benchmark/lgbm/`, BENCHMARK.md section 9; 30 fits in 25 min serial. Reproduces the ladder race by race except step 4 (E10 prototype: the ladder's step-4 LightGBM score is 0.0005 high, E10's gain +0.0015 not +0.0020). Deterministic across threads and `deterministic`. Open: correct the step-4 source in OPTIMAL_MODEL / E9_E13_VARIABLES (the human).

- 2026-12-21: Track geometry (open question 6): the hare is read from DBLab's `model.track_hare` (G3) instead of a `hare` column `model.track_geometry` no longer has; tests/test_geometry.py. Verified read-only against DBLab build 45 (laps unchanged; hare now set for 739,864 more races, 8,261 of them inside at Valley). geo.* not rebuilt: it would change the two `rnr_hare__*` core features and the benchmark; pending the next full rebuild.

- 2026-12-21: Age refinement (open question 7, tools/age --refine, scores in outputs/reports/age/scores_refine) done and closed. Five more columns (months past 36, (months - 36)^2 / 100, ln(1 + days since the last run), age x layoff, age x distance) over the full set + E13: AGE2 vs AGE +0.0000 clogit (1/3), +0.0000 LightGBM (-0.0005 to +0.0005); AGE + layoff alone +0.0000 / +0.0001. Age over the full set: clogit +0.0005 (+0.0003 to +0.0007, 3/3), LightGBM +0.0003 to +0.0005 with the interval touching zero. Age stays out of src (clogit only; ModelLab's). `--serial` added: the pool run hung with idle workers (cause unknown); serial with 16 threads takes 15 min.

- 2026-12-21: ModelLab's benchmark request answered. `feat.contract` (store 0.1) is in the store and rewritten by every feature build; `docs/STORE.md` says what is published; `docs/BENCHMARK.md` is the spec of the pre-complex benchmark (steps 0 and 2-6, conditional logit, panel and walk-forward); `tools/benchmark/benchmark.py` rebuilds it from `feat.*` / `canon.*` only into `outputs/benchmark/` (about 17 min). It reproduces the saved ladder scores race by race (step 4 to 4e-8 a year: the ladder used the E10 prototype). Next: ModelLab replicates it.

**2026-12-20: docs/E9_E13_VARIABLES.html (tools/report/variables_report.py + template): E9-E13 explained for a human reader.** Each family's idea, its fitted settings in plain units (from the modules' PARAMS), its columns (from FEATURES), its ladder gain, the variants tried; one dog's E9 rating over its career (runner 277574, back after 140 days off) and the race card of its return with all five. Section 7, the Kalman question: E9, E10 and E12 already are Kalman filters and the usual variants failed; a trend, an age / layoff-dependent drift or a per-band state are unlikely to pay on top of REC, SEG and the GRU; no new Kalman model (age / layoff drift, if anything, inside the age refinement, open question 7). Linked from OPTIMAL_MODEL section 3.

**2026-12-19: The optimal report's open points (tools/nn/overnight.sh, nodog.sh, tools/refit; summary in outputs/reports/nn/overnight/summary.md).**
- Seeds: a second GRU seed moves the final model by up to 0.0017 a year (seed 1 - seed 0 over BEST+NNH: panel -0.0010
  clogit / -0.0009 LightGBM, 0/3), not <= 0.0003 as first noted. Averaging seeds 0 + 1 (`features.py --avg-seeds 0 1`,
  tag gru2s): +0.0005 clogit (3/3) / +0.0001 LightGBM; the network's own log P(winner) +0.005 to +0.010 a year.
- Plackett-Luce top 3 (`train.py --pl3`, model.py `pl_stages`): +0.0002 LightGBM panel / +0.0004 walk-forward, intervals
  span zero; the network's own log P(winner) 0.007-0.011 worse; log P(2nd | winner) -1.5202 against -1.5428. Dropped.
- No trainer embedding (`--no-trainer`, fold 2019): log P(winner) -1.65389 against -1.65399, nothing; the S6 trainer
  caveat does not matter.
- No dog embedding (`--no-dog`, all folds, tag gru_nodog): log P(winner) -1.6529 / -1.6456 / -1.6445 against -1.6563 /
  -1.6507 / -1.6540; over BEST+NNH +0.0010 clogit / +0.0010 LightGBM on the panel (3/3), +0.0016 / +0.0014
  walk-forward (2/2). It trains longer before early stopping (up to 14 epochs against 8). Its 2-seed average (tag
  gru_nodog2s; log P(winner) -1.6457 / -1.6393 / -1.6394) over BEST+NNH beats the current network: against seed 0
  +0.0025 clogit / +0.0018 LightGBM panel (3/3), +0.0029 / +0.0024 walk-forward (2/2); against the 2-seed average with
  the dog embedding +0.0020 / +0.0017 (3/3). Its seeds differ by 0.0004-0.0006. The final model (every catalog feature + PLW + SEG + REC +
  NNH, LightGBM) with it: panel 0.1703 (was 0.1684; +0.0019, 3/3), walk-forward 0.1696 (was 0.1676; +0.0020, 2/2);
  the network step is now +0.0067 clogit / +0.0057 LightGBM over BEST. Live as-at CLEAN for both no-dog seeds
  (450338, 597291; 5e-06; asat_live.py --suffix/--seed/--table). OPTIMAL_MODEL ladder on gru_nodog2s; impact
  report section 11b added.
- Fresher indices (tools/refit/build.py: PLW, SEG, REC refitted expanding 2015..Y-1 and rolling Y-2..Y-1, BSETS PSRE /
  PSRR, `walkforward.py --refit`): better alone (SEG 2019 -1.6462 against -1.6489) but in the final model panel
  +0.0001 / -0.0007 LightGBM, with NNH -0.0003 / -0.0006 (0/3); walk-forward -0.0002 to -0.0008. Keep the 2015-2016 fits.
  A PLW refit reaches the same likelihood (8e-6) with coefficients differing mainly by per-race constants, so the refit
  check is within-race (sd 0.0037) and the 2015-2016 window uses the stored indices.
- Fixed: features.py's copy filter (`"NN" not in` the set name) let the EMA NNH cells overwrite scores_gru's GRU ones;
  the 30 cells were rescored and match the stored gains exactly. stack2/build.py's SEG and REC fits are now functions
  (seg_index, rec_index), same output. Tests 11 pass. OPTIMAL_MODEL section 6 and appendix A updated; not committed.

**2026-12-18: Neural feature generator, GRU long memory and heads only (tools/nn): +0.004 per race over the best set in both models, every year.**
- GRU variant (`train.py --gru`, data.py `glags`): a GRU over the last 64 runs (oldest first, left-padded; 13
  features per run incl. days before today and the gap since the previous run; glags.npy) plus the 4 career counts,
  in place of the EMAs; the 8-run transformer, embeddings and race attention unchanged. The whole career for 78% of
  entries (median 36 earlier runs). Lags asserted earlier-day; they match the 8-run lags at every overlap but 1 row
  in 200,000 (a same-day tie, both earlier days). Validation win log-loss 1.6534 / 1.6599 / 1.6546 (EMA 1.6590 /
  1.6632 / 1.6599); about 1.5-2.6 h a fold. cmp.nn_gru; live as-at CLEAN (450338, 597291; 4.9e-06); tests 8 pass.
- Direct log P(winner) per race, 112,666 races: GRU -1.6533, EMA -1.6584, PLW -1.6501, Betfair -1.6333.
- Flaw found: the 8 dog-vector PCs are fitted per fold, so their signs flip between folds (pc1 is +-0.93 correlated
  with the win z-score: flipped in EMA fold 2018, GRU fold 2017). Models trained on one fold's rows misread the next:
  GRU all-28 clogit walk-forward -0.0145 (2018 -0.0318). The NN features are now the 20 head columns only (NNH,
  `walkforward.py --heads`); this corrects the EMA entry below (its clogit walk-forward is +0.0027, not -0.0012).
- Heads only, over BEST: walk-forward GRU +0.0039 clogit / +0.0035 LightGBM (2/2; EMA +0.0027 / +0.0024); panel GRU
  +0.0042 / +0.0038 (3/3; EMA +0.0025 / +0.0023). GRU over EMA +0.0016 / +0.0016 on the panel (3/3). Best scores:
  panel LightGBM 0.1674, clogit 0.1660 (BEST 0.1636 / 0.1619).
- Instead of the hand-built features: Betfair + GRU NN against the full set + E13 -0.0000 clogit / -0.0004
  LightGBM on the panel (walk-forward +0.0031 / +0.0010): it about matches the ~400 hand-built columns; against BEST
  -0.0018 / -0.0035 (the stacked indices add beyond it).
- Not run: top-3 Plackett-Luce loss, embedding ablations, PC alignment across folds. Impact report section 11 rewritten.

**2026-12-18: Neural feature generator (tools/nn), first version with the EMA long memory (superseded above: its 28 features include fold-specific PCs; heads only are used).**
- Spec (the human): a dog encoder (transformer over the last 8 runs with a days-ago encoding; long memory as EMAs
  at 3 / 10 runs and 60 / 365 days; dog, trainer and track embeddings) and attention across the runners, softmax
  within the race; trained on the win (cross-entropy over the race) + 0.3 x (lead at the first bend, top half,
  bottom two). Inputs raw runs and the card only (meas.feat, canon), earlier days only. CPU torch 2.16 (optional
  `nn` group in pyproject.toml, tools/nn only, never src).
- Walk-forward by date: networks for 2017 / 2018 / 2019 trained on 2015-2016 / 2015-2017 / 2015-2018 (asserted:
  latest training date < earliest predicted date), validation from 1 October of the last training year, early
  stopped (best validation win log-loss per race 1.6590 / 1.6632 / 1.6599, epoch 3-4; about 1 h a fold on 32
  threads). cmp.nn (1,056,106 rows x 28: per head p, log p, z, rank, gap to the top dog within the race; 8 PCs of
  the dog vector as z). Live as-at CLEAN (450338, 597291; max diff to cmp.nn 4.6e-06); tests 6 pass.
- Direct, log P(winner) per race, 112,666 races 2017-2019: NN -1.6584, PLW -1.6501, E9 -1.7182, Betfair -1.6333.
- Walk-forward final model (trained on 2017 -> 2018, 2017-2018 -> 2019): BEST + NN vs BEST +0.0020 (+0.0014 to
  +0.0027) LightGBM, both years (0.1633 -> 0.1654); clogit -0.0012 (2018 -0.0034, 2019 +0.0010: one training year
  for 415 columns, and 2017's NN features come from a weaker network than 2018's). F + NN vs F +0.0034 LightGBM.
- Panel (LOYO): BEST + NN vs BEST +0.0022 clogit / +0.0022 LightGBM, 3/3 (LightGBM 0.1636 -> 0.1657, best so far);
  F + NN vs F +0.0029 / +0.0028. Instead of the hand-built features: BF + NN vs F -0.0025 / -0.0034.
- Seed check: the 2019 network on seed 1 (cmp.nn_seed1) moves 2019's scores by +0.0003 clogit / -0.0000
  LightGBM (intervals include zero); seed averaging would add little.
- Trainers: canon.event's trainer_id is DBLab's race-day trainer (thedogs.co.uk before June 2019, S6) for about 90%
  of 2015-2018 entries; only the gbgb_late rest is as at May 2019, so no material look-ahead. A no-trainer
  retrain was started and stopped (the human); `train.py --no-trainer` is kept for later.
- Not run: GRU long memory, top-3 Plackett-Luce loss, dog / trainer embedding ablations. Impact report section 11.

**2026-12-18: Exact second place (E17b prototype, tools/place2): kept for placings and forecasts, not the win model.**
- Question (the human): P(2nd) and P(3rd) are a non-linear function of every dog's win probability, if not more:
  is a conditional logit for exactly 2nd place worth having? Stage 2 of Plackett-Luce: who is 2nd given the
  winner, over the runners who took part less the winner (resulted races, one winner, one 2nd, 3+ runners).
- Fitted on 2015-2016 (113,317 races; rows asserted <= 2016): H0 Harville (PLW's index), H1 temperature (lambda
  0.663 x PLW), H2 offset (lambda x PLW + a deviation on PLW's 374 inputs, ridge 0.1 chosen on 2015 -> 2016), H3 a
  free stage-2 logit. cmp.place2 (1,735,998 rows: s2__eta_off, dev, eta_free, p_second, p_top2); live as-at CLEAN
  (450338, 597291); tests 4 pass.
- Direct, 2017-2019 (175,292 races), log P(2nd | winner) per race: Harville -1.5403; temperature +0.0131; H2 offset
  +0.0235 (+0.0225 to +0.0245); H3 +0.0227. Harville overrates favourites for 2nd (P(win) 0.4-0.5: observed 21.7%,
  Harville 28.9%, H2 22.4%) and underrates outsiders (< 0.1: 11.5% / 9.0% / 11.7%).
- Market, 2018-2019 priced races (fitted on 2017): Betfair m060 as Harville strengths needs the same temperature
  (0.660, +0.0141); H2's deviation adds +0.0075 (+0.0067 to +0.0084) for 2nd beyond it. P(top 2) Bernoulli: the
  forecast market -0.6012, H2 (form only) -0.6040, Harville -0.6064.
- Win panel over the full set + E13: on top of PLW -0.0000 clogit / -0.0001 LightGBM; on top of PLW + SEG + REC
  -0.0000 / +0.0007 (within LightGBM refit noise, inconsistent with the first). No value for the win model.

**2026-12-18: Stacked indices round 2 (tools/stack2), the stacking probe (tools/stack) and age (E19, tools/age).**
- Segment indices (SEG): per segment (sprint, middle, stayer; standard distances in weak / middle / strong fields
  by the field's mean E9 rating, cuts from 2015-2016) a k = 1 conditional logit on PLW's 374 inputs with PLW's index
  as a fixed offset, ridge chosen on 2015 -> 2016 (sprint +0.0080, middle +0.0048, standard middle +0.0011 per race
  on 2016; stayers, 685 races, keep PLW). Direct 2017-2019 log P(winner) -1.6464 vs PLW -1.6485. Over the full set
  + E13: alone +0.0014 clogit / +0.0030 LightGBM (3/3); over PLW +0.0009 (3/3) / +0.0003 (2/3). Sprints carry it
  (+0.0044 / +0.0029 per sprint race; standard +0.0004 / 0.0000).
- Learned recency index (REC): a conditional logit on the last 10 runs (earlier days; net speed_par, trial
  speed_par, early speed_par, nfp, won, trouble, ln days ago, same track, same distance, present: 100 columns),
  fitted on 2015-2016. The net figure's weight halves over about 3 runs, then stays near 0.05 to the 10th. Alone
  +0.0005 / +0.0006 (3/3); over PLW +0.0004 (3/3) / +0.0002.
- PLW's position in the field (PLX: gap to the best, z, rank, field s.d., top gap): +0.0000 / -0.0003 over PLW.
- All of round 2 over the full set + E13: +0.0018 clogit / +0.0034 LightGBM (3/3); LightGBM 0.1633 (PLW) -> 0.1639.
  stack2.parquet and scores kept in outputs/reports/stack2; no live as-at check run yet (fixed 2015-2016
  coefficients on earlier-day inputs; a sample check confirmed every lag is days before the race). A first build
  fitted on 2015-2019 (the reused fit flag covered every year) was caught and fixed before any scoring.
- Stacking probe (tools/stack): indices fitted on the scoring panel, cross-fitted in the fold. One index over every
  set +0.0016 LightGBM but -0.0009 clogit (the test rows' index is fitted on more years than the training rows');
  seven per-set indices +0.0004, nothing on top of the one.
- Age (E19, tools/age): age in months, sex, age at the first race, days since the first race, age against the
  field and its rank. Sex alone +0.0000 / +0.0001; the age set +0.0005 clogit (3/3) / +0.0003 LightGBM (-0.0001
  to +0.0008). Refinement pending: FEATURE_FRAMEWORK.md section 6 item 7.
- Open: whether SEG and REC go to src as fixed indices or to ModelLab's stacking step (the human).

**2026-12-17: Weight against the field (E18 check, tools/weight) fails: not adopted, nothing built.**
- Question (the human): does a dog's last measured weight (earlier days only; today's weight is a result), against
  its trap neighbours', add anything: e.g. a heavy dog drawn inside me raising my chance of a bump? The store had
  only E13's own weight changes (cc__wt_dev, wt_step, wt_slope, wt_sd); no weight level, nothing about neighbours.
- Direct check (tools/weight/direct.py): logistic models for the comments' early trouble (tr_early, 41.8% of runs),
  fitted on 2015-2016, scored on 1,027,725 runs of 2017-2019; a last weight is known for practically every runner
  (median 7 days old). Controls (trap, sex, field size, E10 neighbour pace, shp line and crowding, E14 crowding, E11
  trouble and line rates) +0.0333 per run over the trap; weight on top of them +0.00035 (+0.00028 to +0.00042):
  neighbours' kg +0.00023 (heavier neighbours, more trouble: inside +0.03, outside +0.05 per s.d.), own weight
  +0.00001, the proposed interactions (heavy inside dog running wider, arriving together) about 0. Raw, a heavier
  inside neighbour goes with less trouble (43.3% at -8 kg, 41.8% at +8 kg): weight is tangled with pace and line.
- Scoring test (tools/weight/compare.py, through tools/place/compare.py; 112,002 races) over the full set + E13:
  own weight (kg, within-sex z, change from the last 5, against the field, rank) +0.0000 clogit / +0.0001
  LightGBM; with the neighbours' kg and differences and the field's mean and s.d. -0.0001 / -0.0002 (intervals
  span zero). LightGBM finds no interaction with distance, track, grade or age.
- Not tried: a weight-dependent trouble cost inside speed_par v2 / E9's net figure; not worth it given these.

**2026-12-17: Place strength (E17 prototype, tools/place): the gain is a stacked linear index for LightGBM, not the extra outcomes; to ModelLab, not src.**
- Question (the human): multi-success conditional logits for "top 3" and "bottom 2" (dead heats share their average
  place, non-finishers tie last) as variables, mainly for LightGBM; and is a Thurstonian model for P(top 3),
  P(bottom 2) and sigma feasible?
- Prototype: win (k = 1, the control), top-3 and bottom-2 logits (elementary symmetric polynomials, fractional
  shares for dead heats, L-BFGS, ridge 1) on 374 form inputs (core, comments, E9-E13; no Betfair: vsm and
  mkt_m060 excluded, inputs with cover < 0.5 dropped, z clipped at +-8), fitted on 2015-2016 (670,849 runs). Gains
  per race over random: win 0.125, top 3 0.187, bottom 2 0.179. cmp.place (4,068,103 rows: plc__ 10, thu__ 5) kept;
  live as-at CLEAN (450338, 597291); tests 4 pass.
- Thurstonian (two-stage: mu from the top-3 and bottom-2 indices, ln sigma from E9 / E10 noise, posterior s.d., run
  count and volatility; Gauss-Hermite 24 nodes, Poisson-binomial) is feasible and calibrated; mu is almost all top 3
  (0.72 vs 0.02); sigma is real but small (bottom-2 rate 0.318 / 0.332 / 0.340 by sigma tercile at P(top 3)
  0.4-0.6, which the bottom-2 logit already tracks).
- Scores over the full set + E13 (112,002 races, clogit / LightGBM): win index PLW +0.0005 / +0.0028 (3/3);
  top 3 + bottom 2 PL +0.0001 (interval touches 0) / +0.0024; PL on top of PLW -0.0001 / -0.0001; Thurstonian on
  top of PL +0.0003 / +0.0001. BF + ALL + PL LightGBM +0.0013 (0.1629 -> 0.1643). The extra outcomes add nothing.
- Years check (tools/place/years.py: the same win logit fitted on other years, cross-fitted in the fold):
  fold years only -0.0002 / +0.0025; 2016 only +0.0005 / +0.0024; 2015-2016 + fold years +0.0002 / +0.0026. The
  LightGBM gain is mostly trees' poor rebuild of a weighted sum of 374 features, not extra history; the clogit
  +0.0005 comes from coefficients fitted on other years.
- Next: ModelLab should stack a cross-fitted conditional logit on the form features into LightGBM (nearly all the
  gain, nothing frozen in the store).

**2026-12-17: Away par v2 (E16 prototype, tools/away) fails: not adopted.**
- Question (the human): a par for away times (the sectional, traps to the first pass of the line) that carries
  across tracks with different runs to the first bend. Already there: early_speed_par (100 x early par per track x
  distance / away time; no day allowance, no grade adjustment, unlike speed_par v2), E1 aggregates by dog x track,
  distance, distance band, lap band, hare and trap, geo__x_early_m and geo__run_to_bend_m (published for 14 of 28
  tracks, 58% of races), and E10's trap allowance.
- Transfer study (tools/away/transfer.py, 2015-2019): the away figure carries corr 0.53 to the next run at the
  same track and distance, 0.33 after a distance change, 0.31 after a track change; percent carries better than
  seconds lost or m/s, and the slope does not depend on the away distance or the change in run to the bend. In
  2017-2019, 1.9% of race runs are a dog's first at the track.
- Prototype: an early day allowance by speed_par v2's projected method (sd 0.58%), figure v2, E10's filter on it
  with a variance jump on a track change (fitted c_trk 0.147, c_dst 0.020), and first-bend features (gaps in metres
  at the bend, p_lead x 80 / run to the bend). cmp.away_par (4,825,442 runs) and cmp.bayes_away (4,068,103, bea__ 23,
  ben__ and bec__ variants) kept; live as-at CLEAN (450338, 597291).
- Direct: the allowance improves the early leader's log P on 2015-2016 (-1.37489 E10 -> -1.37037); the change term
  adds 0.0001. Scores (112,002 races): in place of E10 over Betfair + E9 +0.0001 clogit / +0.0003 LightGBM (3/3); over
  the full set + E13 -0.0000 (-0.0002 to +0.0001) / +0.0002 (-0.0003 to +0.0007); added to E10 +0.0000 / +0.0003;
  BF + ALL +0.0000. Races with a runner new to the track (15.6%) gain nothing either (-0.0001 / -0.0002).

**2026-12-17: Field concentration (E15 prototype, tools/entropy) fails as a predictor; kept as a conditioner.**
- 34 ent__ features over the declared field from three sources, each renormalised: E9 P(fastest) (s), E10 P(leads)
  (e), Betfair mid at m060 (m, priced runners). Per source: entropy, normalised entropy, Herfindahl, p_max, top-two
  margin; per dog p / p_max, its log, top flag; interactions ln p x normalised entropy, ratio x normalised entropy.
  Market vs E9: entropy, normalised entropy and Herfindahl differences, KL(market || E9). No settings fitted.
  Build 369 s, cmp.entropy 4,068,103 rows (Betfair cover 58%); live as-at CLEAN (450338, 597291).
- Direct check (2017-2019, one winner): Betfair is calibrated (entropy = realised winner log-loss in every decile of
  normalised entropy, 1.358/1.365 ... 1.749/1.748); E9 is overconfident where it sees a clear field (lowest decile
  entropy 1.590, log-loss 1.687; top deciles match). The market's log-loss edge over E9 rises with KL(market || E9),
  +0.031 to +0.242 by decile. E10's entropy is about the early lead, not the winner (no calibration check).
- Scores (112,002 races): over Betfair + E9 + E10 -0.0000 clogit / -0.0002 LightGBM; over the full set + E13
  -0.0001 (-0.0001 to -0.0000) / +0.0001 (-0.0004 to +0.0005), 0/3 and 1/3 years; BF + ALL + E9-E13 -0.0001
  (-0.0007 to +0.0005). Dropping a part changes nothing in clogit; in LightGBM every ablation scores below both the
  full set and full + ENT (refit noise). The models already use the probabilities, and race-level openness adds
  nothing to ranking within a race.
- Kept (the human): cmp.entropy stays as an input to posterior uncertainty for betting, where E9's overconfidence
  in low-entropy races and the market-E9 KL are the useful parts. Not in the catalog or the features contract.

**2026-12-17: Race shape v2 (E14 prototype, tools/shape2) fails: not adopted.**
- 16 sh2__ features from E10's early pace (mu, predictive sd), E11's shrunk line chances and the draw, over the
  whole declared field: expected line vs draw and line conflicts with neighbours; a crowding index (chance another
  dog's early pace is within delta, weighted by 1 / trap gap; fitted on 2015-2016 early trouble: delta 3.0, k 1, a
  nearly flat likelihood); gaps to the nearest / faster / slower early pace; expected interference and its product
  with the dog's early-trouble rate. cmp.shape2 kept (4,068,103 rows); live as-at CLEAN (450338, 597291).
- Direct check (2017-2019, comment early trouble): the crowding index predicts it (+0.0026 log-score over traps,
  rate 0.30 -> 0.51 by decile), where shp__crowd_risk has none; the joint model's crowding chance does better (+0.0058).
- Scores (112,002 races, leave one year out): over Betfair + E9 + E10 -0.0001 clogit / +0.0000 LightGBM; over the
  full set + E13 -0.0001 (-0.0002 to +0.0000) / -0.0002 (-0.0007 to +0.0002), 0/3 years; BF + ALL + E9-E13
  -0.0004 (-0.0009 to +0.0002). No part (line, crowding, gap, interaction) adds anything. Control: the old shp over
  the full set +0.0000 / -0.0001. Early trouble is predictable, but E10's neighbour gaps and E11's rates already
  carry what it means for the finish. The trap / spread split was skipped, as there is no gain to split.
- Scoring note: the six BF + ALL fits in parallel ran out of memory; run them with --workers 1.

**2026-12-16: Change of circumstance (E13) in src: feat.circumstance, 27 cc__ features (grade, distance, weight).**
- `varlab.features.e13`, after E12 in the build (reads E9's feat.bayes_speed). Grade: a numeric level per track x
  grade (decayed mean incoming E9 rating of its runners, shrunk to the track letter level + a slope per class number,
  fitted 2015-2016: A -0.546, D -1.042 ...), its step from the last race(s), rating vs grade, track level, race type.
  Distance: ratio, band (91 track x distance bands from 2014-2016 letters) and its step, usual, first at the band,
  band figure gap. Weight (capability weights): earlier races and trials only, 15-50 kg: deviation, step, slope, sd.
  Today's weight is a result: weight_kg is an as-at result column (canonical.RESULT_COLUMNS, harness test).
- Prototype in tools/change (40 features, cmp.circumstance kept): +0.0007 / +0.0018 over the full set; trap,
  trainer and track-change parts dropped (no gain; -0.0008 LightGBM together, trap -0.0006). Grade levels alone add
  nothing (as speed_par's grade_adj); weight carries about two thirds. Grade study: outputs/reports/grades.
- Build 186 s, 4,068,103 rows. Against cmp.circumstance: every entry, 26 columns equal; dst_vs_usual 666 more values
  (a past race with no distance no longer blanks it). Live as-at CLEAN (450338, 597291; tools/change/check_src.py).
  Re-scored from the store (CHANGE_SRC=1 tools/change/compare.py): over Betfair + core + comments + E9-E12 +0.0007
  (+0.0005 to +0.0010) clogit, +0.0024 (+0.0019 to +0.0030) LightGBM; over Betfair + E9 + E10 +0.0007 / +0.0023;
  BF + ALL + E9-E12 +0.0021 (+0.0014 to +0.0028), best 0.1629; all 3/3 years. Impact report updated.
- Tests: test_e13 (5), tools/change/tests (3); test_e1 catalog count 1644 -> 1671; full suite 218 passed, 1 skipped.

**2026-12-16: Joint pace + finish model (Bayesian model 5) prototyped in tools/bayes_joint: fails the mark, not adopted.**
- Bivariate filter on (early less trap allowance, whole run), E9 / E10 marginal settings kept, three correlations
  fitted on 2015-2016 (prior 0.69, drift 0.56, run noise 0.39): predictive log-likelihood -1.6227 per run against
  -1.6564 for E9 + E10 apart. Monte Carlo race with first-bend crowding (a trap neighbour within delta early, a pen
  loss): delta 2.5 (grid edge), pen 1.0; P(crowded) tracks the comments' tr_early (0.26 -> 0.50 by decile).
  cmp.bayes_joint, 31 features (jp__ rating, jp_ind / jp_int / jp_int0 race), build 2211 s.
- Direct winner score: jp_int 0.0676 nats per race against E9's 0.0610. Fitted (clogit / LightGBM): the joint rating
  over BS + BEP +0.0018 / +0.0023, over BF + BS + BEP +0.0007 / +0.0004 (3/3); the crowding race features add ~0 once
  the rating is in (E10's neighbour features already carry it). Over the full set (BF + CORE + CMT + BS + BEP + BR +
  TF) +0.0001 (-0.0001 to +0.0002) / +0.0002 (-0.0002 to +0.0007): fail. Tests: tools/bayes_joint/tests (5).

**2026-12-16: Event rates and trainer form moved into src (E11 feat.bayes_rates 56 br__, E12 feat.bayes_trainer 7 btf__).**
- `varlab.features.e11` / `e12`, after E8 in the build; settings as constants (PARAMS, fitted 2015-2016; `fit()` to
  refit). E11 builds each event only when its capability is supplied (win, top3 core; led_early sectionals; the 9
  comment flags comments), the rest go to feat.skipped; E12 needs conn.trainer and recomputes E9 inside, an entry
  with no trainer gets the prior (182 entries; they now count in the field mean of btf__form_rel).
- Build 64 s + 82 s, 4,068,103 rows each. Against the prototype (cmp.bayes_form): every entry present, values equal
  to 5e-7 except 2-4 tied ranks and 221 form_rel values (the no-trainer entries above). Live as-at CLEAN (races
  450338, 597291). Re-scored from the store (BAYES_FORM_SRC=1 tools/bayes_form/compare.py): over Betfair + core +
  comments + E9 + E10 +0.0013 (+0.0009 to +0.0017) clogit, +0.0008 (+0.0003 to +0.0012) LightGBM, 3/3 years.
- Tests: test_e11 (5), test_e12 (3); test_e1 catalog count 1581 -> 1644; full suite 209 passed, 1 skipped.

**2026-12-15: Shrunk event rates (BR) and trainer form (TF) tested (prototype, `tools/bayes_form/`): together they pass the mark.**
- BR: per dog, decayed actual-vs-expected counts with gamma-Poisson shrinkage for 12 events (win, top3, led early,
  slow / quick break, any / early / severe trouble, rails / wide, strong / weak finish); expected = field share or
  365-day trap / venue x distance base rate; a and half-life fitted per event on 2015-2016 (shrinkage beats the raw
  share for all 12; win a 27.9 with no decay). 56 features (ae, sd, p, exp; field share and rank for 4 events).
- TF: a Kalman filter per trainer on the E9 surprises of the trainer's runs (P0 0.036, q 2e-5, s2 0.84, nut 14.7),
  plus trainer win A/E against E9 p_win (a 59.9, h 4525 d). 7 features; a slow kennel effect, not a hot streak.
- Win model (clogit / LightGBM, 2017-2019, 112,002 races): BR alone vs the raw decayed shares +0.0100 / +0.0040;
  over Betfair + E9 + E10: BR +0.0017 / +0.0015, TF +0.0004 / +0.0002 (TF is no better than T_conn_trn, -0.0001 /
  -0.0002); over Betfair + core + comments + E9 + E10: BR +0.0009 / +0.0002, TF +0.0004 / +0.0004, **BR + TF +0.0013
  (+0.0009 to +0.0017) / +0.0009 (+0.0004 to +0.0013), 3/3 years both**; Betfair + every feature (LightGBM) +0.0004
  (-0.0002 to +0.0010, 3/3).
- `cmp.bayes_form` (4,068,103 entries, 63 features); live as-at CLEAN on races 450338 and 597291 (rates, trainer);
  4 unit tests.

**2026-12-15: E9 with heavy-tailed (t) runs tested (`tools/bayes_refine/`, variant st): not adopted.**
- Fit loglik -1.4728 -> -1.4633 per run (nut 12.0); p_win direct 0.0614 vs 0.0610. Win model (clogit / LightGBM):
  alone +0.0010 / +0.0014 (3/3); with Betfair +0.0000 / +0.0002; with Betfair + core + comments + E10 +0.0002
  (0.0000 to +0.0003) / 0.0000. Live as-at CLEAN.

**2026-12-15: Beaten times scaled by speed tested (`tools/beaten_time/test.py`): no improvement, kept as published.**
- GBGB's run_time for a beaten dog = winner's time + 0.08 s per length at every distance (median 0.080, 238-660 m).
  Winners average 15.6-17.1 m/s at every distance (the start slows sprints), last-lap speed ~3% above average, so a
  length as a fixed distance (L 1.30 m) would change the time per length by only about +-4%.
- Variants fed into the E9 rating (settings and lam refitted per variant on 2015-2016): flat (published; refit
  reproduces e9.PARAMS) next-run loglik -1.47276, winner score 0.05347 (2017-2019); wspeed (L / winner's speed)
  -1.47730, 0.05226 (-0.0012, -0.0015 to -0.0010, worse in 3/3 years); own (the dog's own speed) 0.05223 (-0.0012).
  Figures moved by 0.03-0.05% on average. The published flat 0.08 s is the better time; no rebuild.

**2026-12-15: Refinements of the Bayesian ratings tested (prototype, `tools/bayes_refine/`, not in src).**
- Heavy tails (et): E10 with Student-t runs (robust Kalman step; nut fitted 10.1). Fit loglik -2.239 -> -1.875 per
  run, lam 0.69 -> 1.07 (calibrated), nu0 243 -> 16 (dog consistency now used). Early leader, P(lead) direct
  (2017-2019): **0.381** vs 0.343 nats. Win model (clogit / LightGBM): alone +0.0005 / +0.0010 (3/3); with Betfair +
  E9 0.0000 / -0.0001; with Betfair + core + comments + E9 +0.0002 (0.0000 to +0.0003, 3/3) / +0.0002 (-0.0001 to
  +0.0006, 2/3). A better early-pace measure; the win model gains little.
- **E10 switched to t runs** (the human, 2026-12-15): `e10._filter` (nut 0 = E9's normal filter), PARAMS refitted
  (nut 10.06, s2 1.55, nu0 15.5), OUTCOME lam 1.071; feat.bayes_early rebuilt, matches the et prototype (max |mu|
  diff 4e-5); live as-at CLEAN; 6 tests in test_e10.
- Informed priors (sp for E9, ep for E10; etp both): a new dog's prior mean from age, sex, first event a trial,
  track, and the as-at shrunk debut means of its sire's and first trainer's other dogs (r2 0.23 speed, 0.12 early on
  the debut figure). No gain anywhere (direct 0.0609 vs 0.0610; win-model differences within +-0.0001): only 0.6%
  of 2017-2019 race runners have 0-2 clean runs, the trials have replaced the prior by the first race. Not adopted.
- `cmp.bayes_refine`; live as-at CLEAN for all four (also on races with debut runners); 3 unit tests.

**2026-12-15: Bayesian early-pace rating tested (prototype E10, `tools/bayes_early/`): passes the mark.**
- The E9 filter on early_speed_par (to the first timing point), own settings fitted on 2015-2016, trial shift and
  noise fitted. Variants: ee every measured early time, ec clean runs only, et ee less a trap allowance (per track x
  distance x trap residual, 365 days before the day, shrunk by 50 runs), ct clean + trap allowance. Race features:
  P(first away) with lam fitted on 2015-2016 early leaders, top 2, pairwise, rank, gap, and against the trap
  neighbours P(beat inside / outside), P(clear of both), gaps. `cmp.bayes_early` (17 features per variant); live
  as-at CLEAN for all four; 3 unit tests (`tools/bayes_early/tests`).
- Early leader, P(lead) used directly (2017-2019, vs uniform): ee 0.322, ec 0.326, et 0.338, **ct 0.343** nats.
- Win model (same 112,002 races; clogit / LightGBM): ct over Betfair + core + comments + E9 **+0.0012 (+0.0009 to
  +0.0016) / +0.0014 (+0.0009 to +0.0020)**, 3/3 years (et the same; ee, ec +0.0009 / +0.0011); over Betfair + E9
  +0.0021 / +0.0027; over every feature (LightGBM) +0.0006 (0.0000 to +0.0012), 2/3. Mu alone is about the decayed
  early mean; the race-relative features carry the gain.
- Fit notes: lam 0.69 (run spread too wide for the leader) and nu0 ~250 (dog consistency barely used): heavy-tailed
  early figures; a t / down-weighted run model is the obvious refinement.
- **Moved into `src/`** (the human, 2026-12-15): variant ct as `varlab.features.e10`, table `feat.bayes_early`, 17
  features `bep__*` (family speed, needs sectionals; skipped for sources without); settings `e10.PARAMS` and
  `e10.OUTCOME` (lam 0.685) fitted by `e10.fit()` / `e10.fit_lam()` on 2015-2016; built by `build-features`
  (4,068,103 rows); matches the prototype (max |mu| diff 0.00014, p_lead 1e-5); live as-at CLEAN; 5 tests
  (`tests/test_e10.py`); 1,581 features.

**2026-12-15: Bayesian speed rating tested (prototype, `tools/bayes_speed/`): adds value; `docs/BAYES_SPEED.html`.**
- Per dog a local-level Kalman filter on clean speed_par runs (trials offset, noise x2.1), dog-specific noise learned
  from its residuals (prior worth 27 runs); six settings fitted on 2015-2016 predictive likelihood. Race probabilities
  (win, top 2, top 3, pairwise) by Gauss-Hermite over independent normal runs; field = every declared entry.
  `cmp.bayes_feat` (13 features `bz_`, pooled-noise variant `bp_`); live as-at check clean; 4 unit tests.
- Results (same 112,002 races and folds as SPEED_PAR_V2): over Betfair + core + comments **+0.0013 / +0.0015**
  (clogit / LightGBM, 3 of 3 years); over Betfair + all features (LightGBM) +0.0003 (spans 0). μ beats the 4-run
  decayed mean (RMSE 1.096 vs 1.150); dog-specific noise beats pooled. Raw p_win overconfident (models recalibrate).
- **Moved into `src/`** (the human, 2026-12-15): `varlab.features.e9`, table `feat.bayes_speed`, 13 features
  `bys__*` (family speed); settings `e9.PARAMS` fitted by `e9.fit()` on 2015-2016 (refit when speed_par changes);
  built by `build-features`; as-at harness on both synthetic sources; 1,564 features. Matches the prototype
  (max |mu| diff 0.0008, p_win 0.0001: rounding of the stored settings).
- **Spread widened** (2026-12-15): race probabilities use sd_out = 1.97 x sd_pred (`e9.OUTCOME`, fitted by
  `e9.fit_outcome()` on 2015-2016 winners; a common race term fitted to 0). Raw p_win now close to calibrated:
  direct log score 0.0578 (was 0.0295). Model gains barely move (+0.0001 / +0.0002 over the unwidened set); over
  Betfair + core + comments +0.0013 / +0.0017; over all features (LightGBM) +0.0006 (0.0000 to +0.0012).
  Method write-up: `docs/BAYES_SPEED_METHOD.html` (`tools/bayes_speed/method_report.py`).
- **Trouble-aware variants tested** (2026-12-15, `tools/bayes_speed/variants.py` -> `cmp.bayes_var`, not in src):
  BN filters the trouble-corrected figure (speed_par_net); BT keeps the raw figure and inflates its noise by
  (1 + 0.45 x trouble_lost). Direct log score BN 0.0610, BT 0.0596, current 0.0578. Against the current set
  (clogit / LightGBM): BF+BN vs BF+BW +0.0008 / +0.0009 (3/3 years); with core + comments BN +0.0002 (0.0000 to
  +0.0003) / +0.0003 (-0.0001 to +0.0007); BT no better there. BN is the better rating, by a small margin.
- **e9 switched to BN** (the human, 2026-12-15): the filter reads coalesce(speed_par_net, speed_par); PARAMS refitted
  (s2 0.639, k_trl 3.14, nu0 30.3), OUTCOME lam 2.15. feat.bayes_speed rebuilt (4,068,103 rows; matches
  cmp.bayes_var bn__ to 1e-5); live as-at CLEAN; method write-up regenerated. Refit when speed_par or trouble costs change.

**2026-12-14: speed_par version 2 and a trouble-corrected figure; every table rebuilt (1,551 features): `docs/SPEED_PAR_V2.html`.**
- `speed_par` v2 (`varlab.speed_par`): VF's projection allowance (meeting's runners against their incoming ratings,
  leave-one-out, shrunk to the old allowance) and clean-run rule (12% of par; eased / stopped / lame / fell /
  hand-timed get no figure). Ratio scale kept; old figure kept as `speed_par_v1` (corr 0.993). Chosen from an
  ingredient ablation (`tools/speed_v2/variants.py`): projection + clean scores level with VF's figure.
- `varlab.trouble`: trouble costs fitted on 2014-2016 clean runs into `meas.trouble_cost`; per run `trouble_lost`
  and `speed_par_net`; new table `net_speed_par` (8 features). E1 priors refreshed.
- Before / after (`tools/speed_v2/before_after.py`, 112,002 races, leave one year out, clogit / LightGBM): base alone
  +0.0080 / +0.0041; Betfair + core +0.0005 / +0.0003; Betfair + core + comments +0.0011 / +0.0005; Betfair + all
  (LightGBM) +0.0003 (spans 0). Net table over Betfair + core +0.0010 / +0.0006, 3 of 3 years. No table worse beyond
  -0.0001 (shp, lsq).
- **Workaround:** DBLab build 36 has no track-geometry `hare` column, so `geometry.build` fails; `geo.*` is the last
  good build (FEATURE_FRAMEWORK question 6). Store before v2: `outputs/varlab_before_speedv2.duckdb` (23.8 GB,
  delete once accepted). COMMENTS_COMPARISON.html regenerated with the like-for-like correction note.

**2026-12-14: comment variables compared with VariableFilter's (rebuilt on DBLab): `docs/COMMENTS_COMPARISON.html`.**
- VF's method (lexicon parse, Beyer-style figure with projection variant, trouble-cost regression, 67 `cm_` variables)
  rebuilt from its code in `tools/compare_vf/` (spec `VF_SPEC.md`; never in `src/`); tables `cmp.vf_cmt`, `cmp.vf_run`.
  Parses 99.5% of DBLab comments; passes the as-at harness (two-year synthetic source and two live races).
- Test: 112,002 benchmark races, leave one year out in 2017-2019, conditional logit and LightGBM (VF's settings).
- **Results:** VF's figure beats speed_par (same five forms: 0.059 vs 0.044 alone, +0.0016 over Betfair, 3/3 years).
  On the same (VF) figure the comment sets are level (VarLab +0.0034 / +0.0048, VF +0.0037 / +0.0044 over Betfair
  + figure); VarLab's comment features beat VF's event rates; VF's trouble-corrected net figure adds +0.0006 /
  +0.0014 on top of VarLab's comments. Packages: VF 0.1535 vs VarLab 0.1507; both 0.1543 / 0.1557.
- **Open (the human's call):** rebuild speed_par with VF's ingredients (projection variant first); add a
  trouble-cost net figure. `pandas` and `lightgbm` added as the optional `compare` dependencies.

**2026-12-14: race shape (`shp`) vectorised: 30 s, was 273 s; values unchanged.**
- `e4._shape_values` computes all 18 features for every race at once (neighbours are adjacent rows in race-trap
  order; faster-inside / outside by comparing runners k places apart). On the live store all 4,068,103 rows x 18
  features equal the stored `feat.shp` exactly at its float32 precision. The old per-race loop is kept in
  `tests/test_e4.py` as the reference for a random-field equivalence test.

**2026-12-14: least squares exact and 21x faster; PageRank / Keener added (1,543 features).**
- `lsq`: the weekly damped least squares is now solved exactly (normal equations, Jacobi-preconditioned CG) and the
  weeks run in parallel (16 worker processes): build 424 s, was 9,049 s. The old lsqr stopped at 200 iterations
  short of convergence: the runner terms correlate only 0.89 with the old ones. Screen: `lsq__speed_par__total`
  0.029 alone; family +0.0015 over BF + speed_par base (was +0.0012). `trf` rebuilt (3 lsq features in the core).
- `prk` (new, `e5.compute_prk`): PageRank and Keener on who beat whom, weekly like Massey, reported per game.
  `prk__pagerank_pg` 0.035 alone (Massey 0.034, Glicko 0.039); `prk__keener_pg` 0.008 (Keener's vector concentrates
  on a few runners on this schedule). Family +0.0011 over BF + base, +0.0001 over BF + core (ratings overlap).
- Family screen: lsq, prk, trf rows redone (`outputs/reports/family_screen.csv`; the core reference moved from
  0.1535 to 0.1536 with the new lsq values; earlier rows keep the old reference).

**2026-12-14: chosen crosses built (E8, `varlab.features.e8`); 497 more features (1,541).**
- Six tables from `features/cross_set.py`: `xs_rnr` 192 (the dog x context), `xs_trn` 17, `xs_own` 6, `xs_sir` 6,
  `xs_dam` 6 (connections: other dogs' runs only, keys `oth_*`), `xs_ctx` 270 (all 15 pure context crosses, every
  measure at 365 days and none). Per node: chosen mean x decay, offset from the shrink parent (depth 2+), run count;
  names E1 already builds are left out. Build 882 s (2-year target blocks). Harness: both synthetic sources and live.
- **Screen** (selection years, 112k races with SP and BF at m060; net = gross minus columns / 2 races):
  `xs_rnr` alone 0.065, over BF + speed_par base +0.0040 gross / **+0.0031 net**, over BF + core 80 +0.0021 /
  **+0.0012 net** (strong); `xs_sir` +0.0007 / +0.0006 net over base, +0.0004 over core; `xs_dam` +0.0005 / +0.0001;
  `xs_trn` +0.0004 / +0.0002; `xs_own` +0.0003 / +0.0001; `xs_ctx` +0.0010 gross but about 0 net (270 columns,
  mostly race-level: kept for interactions). Best single: `rnr_dst_grd__speed_par__mean__hl2r` 0.034 alone.
- Renamed: the speed figure `fig` is now `speed_par` everywhere (DECISIONS 2026-12-14).
- Pilot report `docs/PILOT_REPORT.html` is generated by `tools/report/make_report.py` (template, notes, and
  `outputs/reports/family_screen.csv` from `tools/report/family_screen.py`).

**Next:** the human's review; open questions in FEATURE_FRAMEWORK section 6; then the `best6__lap_speed` outlier check and features.catalog for ModelLab (shp vectorised).

**2026-12-13: cross and depth search (FEATURE_FRAMEWORK 2a) run; not yet built into features.**
- `varlab.features.lattice` (tests `tests/test_lattice.py`): anchors runner, trainer, owner, sire, dam (no breeder in
  GBGB) x subsets of track, distance, grade, trap, up to depth 4 (raised to 5 when a depth-4 node passes); pure
  context crosses all built. Targets: 1.04M runners, 176k selection-year races. Checks: support (share >= 0.10,
  median runs >= 1, undecayed), variation (method-of-moments tau2 / within-cell var >= 0.005), added value over all
  parents >= 0.0003 nats / race net of optimism. Connections use other dogs' runs only and must also add beyond the
  dog's own form (linear predictor of the kept runner nodes). Results: `outputs/reports/lattice_stage1.csv`,
  `lattice_stage2.csv` (first run, connections including the dog's own runs: `*_v1.csv`).
- **Runner:** 13 nodes kept: all of depth 2 and 3, and depth 4 runner x track x distance x grade and runner x track
  x distance x trap; the two depth-4 nodes with grade and trap fail variation (about 4 runs per cell), so the only
  depth-5 node is not built: depth stops at 4. Best adds: grade +0.0044, distance +0.0022, track +0.0015.
- **Connections:** with the dog's own runs included, dam / owner crosses looked strong (dam x track +0.012); with
  them out and the dog's form in the base, only the anchors remain: trainer +0.0035, dam +0.0015, owner +0.0015,
  sire +0.0014; every connection x context cross adds <= 0.0002 except trainer x track (+0.0005, fails variation
  narrowly at 0.0040; kept by hand, the human 2026-12-14: lattice.MANUAL_KEEP).
- **Half-lives (stage 2, 14 / 30 / 60 / 120 / 365 / 730 days, none, 2 / 4 / 8 runs):** win rate wants a long memory
  (365, 730 days, none); speed_par and times a short one (30 days, 2 runs lead); 14 days and 730 days rarely best.
  130 features chosen, 18 nodes (`features/cross_set.py`: best decay per node x measure, plus a second if it adds >= 0.0003).
- Questions to revisit later: FEATURE_FRAMEWORK section 6.

**Next:** the human's review; then build the chosen crosses as feature tables (with the as-at harness).

**2026-12-13: pilot step 7 done: within-race transforms of 80 core features; 240 more features (1,044).**
- **Core subset, data-driven** (`varlab.features.core`, result in `features/core_set.py`, in git): all 804 features
  screened (`outputs/reports/screen_all.csv`); candidates = runner-level tables (shp, h2h, mkt_m060 are already
  field-relative) with gain >= 0.002; greedy by gain, keeping a feature unless its within-race correlation with one
  already kept exceeds 0.85 (40k sampled races). 80 picked from 14 tables: hist_rnr 24, speed_par_q 10, seq_rnr 10,
  conn_trn 7, hist_speed_par 6, vsm 4, lsq 3, mup 3, trial_speed_par 3, conn_dam 3, elo 2, any_speed_par 2, geo_rnr 2, massey 1.
- `feat.trf` (`varlab.features.e7`): percentile rank, minus the field mean, z-score in today's field (all declared
  runners). Build 359 s. The harness recomputes every input from the truncated inputs (live: 3 min per race);
  a field taken from who ran (a result) is caught.
- **Screen:** alone, transforms score a little below the raw feature (rank -0.0015, z -0.0006 on average;
  minus-the-mean equals the raw feature in a within-race linear model, it is for tree models). Jointly: the 80 core
  features add +0.0056 over BF + speed_par base (0.1482 -> 0.1538); rank + z added to the core add +0.0074 without the
  market and **+0.0020 over BF + core (0.1535 -> 0.1556)**, of which about 0.0007 is in-sample optimism (160 more
  coefficients over 112k races): the per-race scaling carries some signal a linear model cannot get from raw values.
- **Tests:** 158 (157 pass, 1 live skip at times).

**Next (pilot complete: 1,044 features):** pilot report and the human's review; then PageRank / Keener, the lsq
speed-up (2.5 h) and shp vectorisation, and the data-driven cross search (FEATURE_FRAMEWORK 2a).

**2026-12-13: pilot step 6 done: E6 market features at the 60 s lead; 48 more features (804).**
- `feat.mkt_m060` 19 (today's race, snapshots m120 ... m060 only: Betfair win mid / back / lay, spread, rank, book,
  depth share, matched, drift from m120 / m090, volatility, place, Betdaq, exacta-implied win / top two) and
  `feat.vsm` 29 (past races against their market at m060: how fancied, win / place residuals, NFP vs market rank,
  steam, late money to the off; runner and trainer decayed means; last priced run). Build 61 s + 35 s.
- **Screen** (benchmark races, BF + speed_par base 0.1482): today's market adds little beyond the mid price
  (all 19: +0.0006; back / lay / spread +0.0003; drift +0.0001; place + exacta +0.0001), so the mid at 60 s
  already carries it. Past market adds more: runner +0.0013, trainer +0.0003, all vsm +0.0016; mkt + vsm +0.0022.
  Alone, the best vsm feature is how fancied the dog was in its last 4 races (0.015). Win residuals are ~0 (the
  market has no lasting per-dog bias); late money in past races (m060 -> off) is positive: dogs that attract late
  money are better than their 60 s price. Book and matched are race-level (0 alone, for interactions).
- **Tests:** 152 (151 pass, 1 live skip at times); reading after the lead (m015) is caught by the harness.

**Next:** pilot step 7: within-race transforms (rank, difference from the field mean, z-score of a core subset);
then PageRank / Keener, the lsq speed-up (2.5 h) and the shp vectorisation.

**2026-12-12: pilot step 5 done: E5 ratings (Glicko, Massey, run-rating least squares); 21 more features (756).**
- **Benchmark changed** (the human): the main benchmark is now the Betfair win mid-price at 60 s
  (`canon.market_m060`); bookmaker SP is kept for reference. Benchmark races = every runner has SP and a Betfair
  back and lay at m060 (112k races, 2017-2019): SP 0.1432, BF 0.1462, BF + speed_par base 0.1482.
- `feat.elo` 8 (Glicko, sequential per race: rating, RD, games, r - 2 RD; races only / races + trials at half
  weight), `feat.massey` 3 (weekly re-solve, 730-day window, 365-day half-life: NFP and speed_par margins; meetings),
  `feat.lsq` 10 (weekly re-solve: runner + trap-for-the-day + sire + dam = metres behind, and the same on speed_par;
  each part and the total). Weekly re-solves approved by the human; a week's races use the solve of the
  previous Monday.
- **Build:** elo 9 s, massey 1,445 s, **lsq 9,049 s (2.5 h): too slow**, to speed up (fewer lsqr iterations with the
  warm start, a smaller damped system, or solving on changed components only) before the full set is rebuilt often.
- **Screen** (alone, best feature): `elo__r__all` 0.0388, `massey__speed_par` 0.0337, `lsq__speed_par__total` 0.0272; the lsq
  parts alone are weak (0.0004-0.0039), the total carries it. Games count and meetings get negative coefficients
  (more runs = older dog). Sets (alone / + speed_par base / BF + base -> + new):
  elo 0.0565 / +0.0272 / +0.0013; massey 0.0464 / +0.0271 / +0.0011; lsq 0.0347 / +0.0078 / +0.0012;
  **step 5 all 0.0713 / +0.0365 / +0.0028** (BF + base 0.1482 -> 0.1511); match-up + step 5 +0.0036 (match-up alone
  +0.0025, so they overlap).
- **Tests:** 143 (142 pass, 1 live skip at times).

**Next:** pilot step 6: E6 market features (current race at the 60 s lead, past market against results), then
PageRank / Keener, within-race transforms, the lsq speed-up and the shp vectorisation.

**2026-12-12: pilot step 4 done: race shape, head to head, match-up; 46 more features (735).**
- **Today's field** = all declared runners (a later withdrawal is a result, so not removable as-at); their inputs are
  stored as-at features. **Past opponents:** pairs of runners in the same past race, with who beat whom, NFP and
  speed_par differences, and each one's as-at speed_par rating at the time.
- `feat.shp` 18 (early-pace rank / gap, faster dogs inside and outside, line vs draw, neighbours' line / pace / slow
  break, crossing risk and its interaction with traffic loss and early trouble, speed_par rank / gap in the field),
  `feat.h2h` 10 (past meetings with today's opponents; single-runner races have no row), `feat.mup` 18 (ratings of
  opponents faced, beaten, beaten by; beat-a-better-dog share; rating edge). Build 387 s (`shp` 273 s: Python
  loops per race, to vectorise).
- **Screen** (2017-2019; `report.three_way`: alone / added to the speed_par base / added to SP + speed_par base):
  race shape 0.040 / +0.010 / +0.0015; head to head 0.013 / +0.006 / +0.0003; match-up 0.035 / +0.020 / +0.0029;
  steps 3 + 4 together 0.060 / +0.033 / +0.0047. SP alone 0.1373, SP + speed_par 0.1399, SP + speed_par + steps 3-4
  0.1446. In-sample optimism with ~50 coefficients over 176k races is about 0.0001 nats.
- `report.clogit` made robust (step halving, tiny ridge, drops columns with no within-race variation): an earlier
  fit had not converged (a race-level column made the Hessian singular).
- **Tests:** 133 (132 pass, 1 live skip at times); a leaky race-shape input (today's finish) is caught.

**Next:** pilot step 5: E5 ratings (sequential Elo / Glicko with uncertainty; Massey; run-rating least squares).

**2026-12-12: pilot step 3 done: comments, run style, trouble, comment-qualified speed vs par; 142 more features (689).**
- **Vocabulary** from the Valley Greyhounds / Towcester key (fetched with the human's approval) plus data variants
  (`docs/COMMENTS.md`). "x/y" = between bends x and y (key; data: 1/4 and 3/4 vanish in 2-bend sprints). (HT) =
  hand-timed (variants "(HndTm)", "(HandTime)"; whole races without away times); (Handslip) = hand-slipped solo
  trial (inferred), now left out of trial speed_par.
- **Parser** (`varlab.comments`): 83,816 distinct tokens, 98.3% of 9.7M token uses parsed (joined words split, run-
  together words segmented, range locations). `meas.cmt`: trouble in 43% of runs (48% of race runs), 10% of races
  with no trouble noted. `meas.feat` = speed_par + comment measures + `speed_par_clean` / `speed_par_cleanrace` / `speed_par_traffic`
  (race runs: median clean 100.44, traffic 99.64). Features are now built from `meas.feat`.
- **Features:** `cmt_rnr` 60 (run style, break, trouble shares), `cmt_ctx` 24 (x trap, x track), `speed_par_q` 48 (clean /
  clean-race / traffic speed_par and NFP, clean minus traffic gaps), `seq_rnr` +10 (last race's comment).
- **Screen** (2017-2019): alone, clean speed_par beat traffic speed_par (0.024 vs 0.015) but not the all-runs speed_par
  (0.032); comment features alone are weak (best 0.003). **Jointly** (new `report.screen_set`, multi-feature
  conditional logit): speed_par 0.0315 -> + clean speed_par 0.0332; -> + five run-style / trouble features 0.0376 (+19%):
  early trouble gets a positive coefficient given the speed_par (trouble-prone dogs are better than their speed_par).
  Recent speed_par incl. trials + speed_par + clean: 0.0419. `outputs/reports/screen_e3.csv`.
- **Tests:** 122 (121 pass, 1 live skip at times); comment parser, measures and qualified speed_par tested.

**Next:** pilot step 4: E4 head to head, match-up, race shape (run style x trap x field: where trouble is likely).

**2026-12-12: pilot step 2 done: geometry, speed vs par, 164 more features (547 in all).**
- **Geometry** (`varlab.geometry`, `geo.*`): the away time covers distance - one lap (so the last section is one
  lap); lap length per track x period fitted from away times (t = 0.97 s + x / 17.2 m/s), published lap used where
  it agrees within 5 m (11 tracks), fitted elsewhere (5 published laps differ by 10-16 m). Findings for DBLab:
  `docs/requests/DBLAB_GEOMETRY_FINDINGS.md` (incl. the G2 QA rule for two-lap races, going sign).
- **Speed vs par** (`varlab.speed_par`, `meas.speed_par`, 4.8M runs, 48 s): as-at pars (365 days), grade adjustment, day
  allowance; `speed_par`, `early_speed_par`, `late_speed_par`, `lap_speed`, `early_speed`. Winners' median speed_par 101.2 in every year.
  Trial offsets (warm-up): -0.405 / -0.35 / -0.24 by field size 1 / 2 / 3+. Going kept out of the speed_par.
- **Features** (feat.*): `hist_speed_par` 109, `seq_rnr` +17 (64), `geo_rnr` 16, `ctx_geo` 7, `trial_speed_par` 6, `any_speed_par`
  6, `ctx_allow` 3. Build: speed_par 100 s, features 467 s (catalog step rewritten: 282 s -> 13 s).
- **Screen** (2017-2019): best `rnr_any__speed_par_any__mean__hl30d` 0.0372 nats / race (step 1's best 0.0204); speed_par
  features hold the top 27; trials added to races beat races alone; runner x lap band 0.022. Early and last-lap
  speed_par are weak alone (0.007, 0.001-0.003): expected to work through race shape (step 4); `best6__lap_speed`
  near 0, to check for outliers. Race-level features (geometry, allowance) score 0 alone, as they must in a
  within-race model: they are for interactions. `outputs/reports/screen_e2.csv`.
- **Tests:** 98, all pass (speed_par never change when later days arrive: synthetic and live).

**Next:** pilot step 3: E3 comments (token list to show the human first), run style, trouble.

**2026-12-12: pilot step 1 done: E1 aggregate engine, feature store, catalog, 383 features.**
- DBLab build 33 (contract 2.1) passes the contract check (B6 fixed); rebuilt through the CLI: `canon.event`
  4,971,324 entries, `meas.run` 4,825,442 runs, `feat.*` 4,068,103 race entries x 383 features in 7 tables
  (`hist_rnr` 268, `seq_rnr` 47, `conn_trn` 32, `conn_sir` 12, `conn_dam` 12, `trial_rnr` 6, `ctx_trk` 6) and
  `feat.catalog`. Build time 14 min (`hist_rnr` 10 min: worth profiling before the pilot grows).
- As-at: every table passes the harness on both synthetic sources and live (a 2018 race); a deliberately leaky
  stream (targets after the same day's history) is caught. The trots source skips sectional, season and pedigree
  features and reports them in `feat.skipped`.
- Signal screen (`varlab.report`, selection years 2017-2019, one-feature conditional logit): best
  `rnr_grd__time_rel__mean__hl4r` 0.0204 nats / race; runner x grade beats plain runner form; best per family:
  historic 0.020, connections 0.008 (`trn_trk__nfp__mean__hl365d`), last run 0.007, delta 0.003, consistency 0.003,
  days since 0.003, trials 0.003, context 0.002, change 0.0004. Linear and univariate, so non-linear families
  (days since, change, pos_gain) are understated. Full list: `outputs/reports/screen_e1.csv` (not in git).
- Tests: 82, all pass.

**Next:** pilot step 2: E2 speed vs par (par times per track x distance, daily track variant, going), then the
speed_par-based and trial-speed features.

**2026-12-12: P1b step 1 done: run-measures layer** (`varlab.measures`, `meas.run`).
- One row per run that took part in a resulted race: place, NFP, capped time, speed, behind, early / late pace,
  early rank, places gained. Bounds as agreed (finish [0.9, 1.015], early [0.9, 1.025] x race medians).
- Harness: `asat.check(..., runs="meas.run")` gives features the measures of earlier days; tested exact because each
  measure depends only on its own race.
- Live: 4,824,541 runs in 17 s; NFP within ±0.5 everywhere; in races 6.7% of times capped high, 1.2% no time,
  7.3% of early times capped. Found and handled: 59 races whose published positions skip a number.
- Tests: 56; 55 pass (the live contract test waits for DBLab's B6 fix).
- Seen for DBLab: 59 races with skipped positions (e.g. 1,2,3,5,6 with five finishers).

**Next:** agree the aggregate generator (historic, days since, last run, delta) with the human, then build the engine,
store and catalog around it.

**2026-12-12: P1 started; step P1a done (canonical schema + adapters).**
- `canon.event` (canonical schema v0.1, `docs/CANONICAL.md`) replaces `base.event`: role-tagged connections,
  capability groups (`canon.capabilities`), `canon.contract`; source extras `x_*`. `dblab_gbgb` adapter
  (`sources/dblab_gbgb/adapter.sql`, the old `base.sql`); synthetic trots source in `tests/conftest.py`.
- Harness: blanks canonical results and every `x_*` for the target race; gives no market inputs to a source without
  the `exchange` capability, and rejects a lead there. Fixed: `before_ts` ranked `event_seq` after filtering.
- Live (built bypassing the B6 check, build 32): `canon.event` 4,970,374 entries, 1,244,145 races, 24 s; the
  synthetic trots source builds through the same path; `canon.market_m060` 0 runners missing.
- Tests: 47; 46 pass, `test_live_dblab_contract` fails until DBLab's 06:00 build applies the B6 fix.
- Seen for DBLab: about 60 races with |going| > 2 s, two clear typos (`going_raw` 1916, 51432).

**Next (P1b):** run-measures layer (NFP, capped time, speed, lengths, early / late pace) on the engine, store and
catalog; agree the details with the human first.

**2026-12-11 (later): feature framework recorded** in `docs/FEATURE_FRAMEWORK.md` from the human's primer
(dimensions, families, attributes, principles; open questions listed there). Agreed since: half-lives, finish-time bound, cross selection
(2a). Sent to DBLab: `docs/requests/DBLAB_TRACK_GEOMETRY.md`. Next: agree the build order (section 5), approve P1. Still no variable code.

**2026-12-11: exchange prices + new as-at rules** (docs/DECISIONS.md, VARIABLE_NOTES "As-at rules", "Exchange
market"). Past races count from the next day only; the current race's market only up to the decision lead.

- `varlab.market` (the only reader of the exchange views), `asat` rewritten (`Inputs`, day rule, `lead_s`),
  contract major 2 only with B6/B7 checks, `cli build-market --lead L` -> `base.market_<point>`.
- **Waiting for DBLab's next build:** the contract check fails B6: 1,357 runners in `model.bf_price` (58 dogs
  re-issued a dogId, D1) carried the source dogId instead of the main dogId. Fixed in DBLab's `model_views.sql`
  (commit 226e793, checked read-only on the live data); it applies when DBLab next builds (the 06:00 update).
  Until then `check`, `build-base` and `build-market` stop, and the live contract test fails.
- Verified on the real DB by building directly (bypassing the check): `base.event` 4,970,374 rows;
  `base.market_m060` 4,067,289 race runners, BF win price at m060 for 49.8% (2017) … 91.1% (2026), in line with
  DATA_NOTES B7; equal to `model.bf_price` at m060 (0 mismatches); at lead 60 a race's views hold only m120…m060.
- Tests: 40 total; 39 pass, `test_live_dblab_contract` fails until the DBLab fix.

**Next:** after DBLab's next build, re-run `check`, `build-base`, `build-market --lead 60` and the full tests. Still at the gate: no variables until P1 is approved.

**2026-12-09 (P0):** moved from the repo root into `VarLab/` (history kept); `.venv` recreated here; outputs now in
`VarLab/outputs/`. Fixed a test bug: `test_live_base_matches_model_run` leaked a read-only connection when it
skipped, which made the next live test fail while DBLab was locked. With DBLab locked by a Betfair load at the time:
15 passed, 2 live tests skipped; the full 17 need a re-run when DBLab is free.

**2026-12-09:** stage 1 done (interface + attach), at the gate.

- **Source:** DBLab attached read only. The contract check passes: contract 1.0, 68 columns, 6 DATA_NOTES rules.
- **`base.event`:** built in `outputs/varlab.duckdb`, about 4.97M runner rows (one per `model.run` row), about 30 s.
- **As-at harness:** `varlab.asat` passes an as-at variable and catches two kinds of leak, on synthetic and live data.
- **Tests:** 17 pass.

**Next:** at the gate, no variable work yet. Agree the first variable families and how to build them (specs, windows and decay, calibrations, ratings, incremental runs).
