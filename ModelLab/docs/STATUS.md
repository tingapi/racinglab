# Status

Dated entries, newest first. Each entry says what was done, where it is, and what it leaves open.

**Now (2026-12-28):** inputs are VarLab store 0.9 and VarLabLegacy store 0.2. The benchmark is re-matched on 0.9. The porting stop-rule measurement is done (`reports/porting_stop_rule.md`); the decision is the human's.
Requests: `VARLAB_weight_ports.md` on hold (VarLab built it anyway, store 0.9); `DBLAB_zero_weights.md` open, low.
Phase C done (9b26023, accepted 2026-12-28). P2, the final model: started 2026-12-28 on the revised plan (`docs/PLAN_FINAL_MODEL.md`; 2025-26 protected for the human's simulations, selection on 2018-2024).

## 2026-12-28: P2, the final model (in progress)

- The network's data for 2015-2026: `build nndata_all` -> `outputs/complex/nn/data_all` (3,656,995 rows, 15 GB).
  Its 2015-2019 rows equal `nn/data`, except 4 lag rows (a dog with two runs on one earlier day: the ASOF order
  quirk).
- `nn_train`: folds continued to 2026 (each trained on 2015 to the year before); each fold loads only its rows
  (2015 to its year); the long-history standardising runs in chunks (the same values). The first launch (two
  processes of 77 GB each, paging) was stopped for this.
- **Running (this chat):** the network's folds, two seeds, logs in `outputs/complex/`:
  - seed 0: fold 2020 done (log `nn_p2_seed0.log`); stopped at fold 2021 as below and restarted with the fix; **done** 2026-12-30 ~06:15 (folds 2021-2024). Was:
    `nn_train --folds 2021 2022 2023 2024 --seed 0 --threads 17` (PID 12008, launcher 24136, log
    `nn_p2b_seed0.log`).
  - seed 1: fold 2020 done; stopped at fold 2021 (one 2021 race has no distance: its NaN card failed the
    finite check). Fixed (races with no distance are not predicted either: 1 of 2021, 2 of 2024; no network heads
    there) and restarted 2026-12-28 ~23:20; **done** 2026-12-30 04:10 (folds 2021-2024). Was `nn_train --folds 2021 2022 2023 2024 --seed 1 --threads 17` (PID 33008,
    launcher 55964, log `nn_p2b_seed1.log`).
- SEG and REC for every year from 2015 (`build lags_late segrec_all load`): phase C's 2015-2016 fits applied on;
  REC's lags for 2020 on are new, 2015-2019 keep phase C's; 2015-2019 equal phase C (largest difference 4e-10).
  Direct 2017-2024: PLW -1.63570, SEG -1.63350, REC -1.67899. `complex.duckdb` reloaded (seg_rec 3,656,995 rows).
- `nnfeat` takes every fold that exists (later folds carry race and runner ids); its direct check never covers 2025
  on. Rerun on folds 2017-2019: identical to phase C (`nnh_phase_c.parquet` kept for the comparison).
- `src/modellab/final/`: `guard` (2025 on refused), `rows` (2017-2024 by the benchmark rule: 1,835,953 rows,
  313,908 races; every catalog column raw + bf; checks 2017-2019 against the benchmark), `fit` (walk-forward
  2018-2024, 3 seeds, the benchmark's validation draw, float32 LightGBM). Tests `tests/test_final.py`.
  Built (`outputs/final_model/data`, 2.6 h): 2017-2019 rows and bf identical to the benchmark's; no dog priced at
  60 s that did not take part; validation draw identical to VarLab's for 2018 and 2019.
- 2026-12-30, on 2018-2019 (`outputs/final_model/runs/`): `phase_c_check` (seed 0, phase C's all-years fill)
  0.1719 against phase C's 0.1715, paired +0.0004 (-0.0002 to +0.0010; 2018 -0.00005, 2019 +0.0009 with 291
  rounds against 467): a match. `step0_1819` (no fill, seeds 0-2 averaged) 0.1716, -0.0002 (-0.0006 to +0.0002)
  against `phase_c_check`; seed spread up to 0.0003 a year.
- 2026-12-30: `nnfeat load` over folds 2017-2024 (2,460,757 rows; 2017-2019 as phase C; NN beats PLW by
  0.020-0.026 a year in 2020-2024). Step 0 over 2018-2024, 3 seeds (`runs/step0`, 3.0 h): 0.1823; by year 0.1705,
  0.1728, 0.1733, 0.1766, 0.1880, 0.1948, 0.1981; 2018-2019 identical to `step0_1819`. The base for C1-C8.
- C1, the 336 official-grade columns out (`runs/c1_grades_out`): -0.00015 (-0.00033 to +0.00003), 1/7 years
  better; fails the removal rule (point under -0.0001). C1b, all but `cc__grd_step`, `cc__grd_step3`, `ds__grd`
  out (`runs/c1b_grade_steps_only`): -0.00002 (-0.00019 to +0.00015), 3/7 years; **adopted** (333 columns out,
  1,561 catalog columns + 27 complex). The base for C2.
- C2 over C1b: (a) `c2a_off_only` (the 36 60 s columns out) +0.00012 (-0.00005 to +0.00028), 4/7 years;
  (b) `c2b_60s_only` (the 100 off columns out) -0.00006 (-0.00023 to +0.00011), 3/7. Both pass the removal rule, but
  (a) beats (b) directly, +0.00018 (+0.00001 to +0.00035), 5/7: not a tie, so **(a) adopted**: the off set for past
  races, the 60 s sets out (1,525 catalog columns + 27 complex). The base for C3.
- C3 pruning over C2a (`runs/c3.json`; gain share = each fit's share of its split gain, summed over the 21 fits;
  complex columns not pruned): (a) the 10 zero-gain columns out -0.00004 (-0.00019 to +0.00011), adopted; (b) the
  lower half, 1,515 -> 758, +0.00007 (-0.00009 to +0.00023), adopted; (c) a quarter more, 758 -> 569, +0.00012
  (-0.00004 to +0.00028), adopted. `c3c_quarter`: 569 catalog columns + 27 complex, 0.1825; +0.00024 (+0.00006 to
  +0.00042, 5/7 years) over step 0; a fit takes a third of step 0's time.
- C4 over C3c: (b) the network's win head + PLW + SEG + REC (12 complex columns) -0.00012 (-0.00029 to +0.00004),
  1/7 years; (c) no SEG / REC (22) -0.00012 (-0.00029 to +0.00005), 2/7. Both fail the removal rule (point under
  -0.0001): **all 27 complex columns stay**. C3c remains the base.
- C5 over C3c (`runs/c5.json`): learning rate 0.02 +0.00071 (+0.00058 to +0.00085), 7/7 years, **adopted**;
  31 leaves -0.00041 (-0.00058 to -0.00024), 0/7; min_data_in_leaf 500 -0.00006 (-0.00021 to +0.00010), 4/7;
  feature_fraction 0.3 -0.00016 (-0.00031 to -0.00001), 2/7. Best two (lr 0.02 + min_data 500) +0.00004
  (-0.00007 to +0.00015) over lr 0.02 alone: not adopted. Model now 0.1833. Best iterations reach 3,436 of the
  4,000 cap (2023). Noted for after P2: a learning rate under 0.02 (outside the fixed grid; would need a higher cap).
- `fit.walk` now also writes `ll_ens<k>`: the ensemble of the first k seeds (race softmax of their mean score).
- C6 over C5 (`runs/c6_seeds5`, 5 seeds; `runs/c6.json`): the 3-seed ensemble +0.00042 over one seed (7/7
  years; it gains in every race, as averaging the scores in log space must: Jensen); 5 seeds +0.00013 (+0.00008 to
  +0.00018, 6/7) over 3. **Adopted: the 5-seed ensemble**, 0.1838 over 2018-2024 (one seed 0.1833).
- `fit.walk_blocks` / `fit.run_blocks`: refits by calendar block, each on every race before it; 2 tests
  (`tests/test_final.py`, 8 pass).
- C7 quarterly (`runs/c7_quarterly`): +0.00063 (+0.00043 to +0.00084) over yearly, 5/5 years (2020 +0.0005,
  2021 +0.0012, 2022 +0.0002, 2023 +0.0008, 2024 +0.0005); each year's first quarter is the yearly fit itself (gain
  exactly 0), and the gain grows through the year as the yearly fit ages: **quarterly adopted** over yearly.
- Running (this chat): C7, the refit schedule, log `outputs/final_model/c7.log`, record `runs/c7.json`: quarterly
  then monthly refits over 2020-2024 (3 seeds), each against the yearly folds by the 3-seed ensemble. About 8 h +
  24 h.
- Next: step 0 needs the network's 2020-2024 heads; meanwhile a phase C comparison on 2018-2019 when memory allows.

## 2026-12-26/27: phase C build (done)

- Code: `src/modellab/complex/` (copies of VarLab `tools/{place, place2, stack2, nn}` at `a2e1f56`: `place.py`,
  `place2.py`, `stack.py`, `nn_data.py`, `nn_model.py`, `nn_train.py`; driver `build.py`), ladder
  `src/modellab/bench/ladder.py`, tests `tests/test_complex.py` (synthetic as-at). Input layer: `meas.feat` and
  `meas.speed_par` readable (table-level; the rest of `meas` refused). Outputs `outputs/complex/` (logs there).
- Years as VarLab: PLW every year (one fit on 2015-2016), SEG / REC / place2 2015-2019, NNH 2017-2019.
- Done: prepare (3,983,920 race entries x 375 inputs); PLW 374 inputs (dropped `lst1__line_pos`), direct 2017-2019
  -1.64846 (VarLab -1.6501); SEG -1.64627 (VarLab -1.6464); REC -1.69435; the network's data (1,710,503 targets).
- place2 direct 2017-2019: Harville -1.54035 (VarLab -1.5403), H2 +0.02353 over it (VarLab +0.0235).
- REC lags as-at, live (earlier days + blanked card) on VarLab's races 450338, 597291 and 4 more: identical.
- Found: 3 races of 2015-2016 (69783, 171924, 220692) have no `distance_m` in store 0.9; their NaN card made the
  network's loss NaN from the first batch. They are left out of the network's fit and validation races (never
  predicted); every input is now asserted finite. The first launch (17:12) was stopped for this.
- Done: the network, two seeds, folds 2017-2019 (finished 2026-12-27 ~01:00); `build nnfeat load` (NN direct
  -1.6467 / -1.6368 / -1.6381 by year, VarLab -1.6457 / -1.6393 / -1.6394); `complex.asat` CLEAN on 10 races
  (network probs within 2.4e-7); ladder load and clogit done.
- Done: the ladder's LightGBM; `reports/phase_c.md`. Steps 7-9 within VarLab's intervals, both models, panel
  and walk-forward (clogit +0.0005 / +0.0013 / +0.0068; LightGBM +0.0031 / +0.0003 / +0.0058). Step 10 above
  VarLab's (+0.0018 vs +0.0010 panel; +0.0016 vs +0.0004 walk-forward), final 0.1713 / 0.1715 vs 0.1703 / 0.1696:
  store 0.9's 1,894 catalog features against VarLab's 1,551. Database `outputs/complex.duckdb` (schema `complex`:
  plw, seg_rec, place2, nnh, meta; file and schema share the name, so qualify as `complex.complex.<t>`).
- Kept from VarLab: when a dog ran twice on one earlier day the ASOF lag join may take either run (rare; not measured).
- No jobs running.

## 2026-12-26: phase C plan written and approved (the human: same years, VarLab's seeds, no gate); build started

- Request: root `docs/requests/MODELLAB_phase_c.md`. Plan: `docs/PLAN_PHASE_C.md` (PLW, SEG, REC, place2 and the
  no-dog GRU network's 20 heads, rebuilt on VarLab store 0.9 under the field rule; ladder steps 6-10 as the test).
  VarLab's `tools/{place, stack2, place2, nn}` read at commit `a2e1f56` under the root exception of 2026-12-26.
  Nothing built. Found: `meas` must be added to the input layer's readable schemas; PLW's 374 inputs come from the
  published step-6 columns (375 non-market before the coverage rule); VarLab's as-at harness is outside the exception,
  so ModelLab writes its own.
- Porting closed and VarLabLegacy frozen (the human, root `docs/DECISIONS.md` 2026-12-26).

## 2026-12-26: the porting stop-rule measurement (done; the decision is the human's)

- Asked by the root chat (`docs/requests/MODELLAB_porting_stop_rule.md`, repo root), run on the human's go-ahead.
  Code `src/modellab/bench/stoprule.py`; `legacy.lgbm_run` gained `params` (the seed). Outputs `outputs/stop_rule`
  (`C.npy`: the 1,515 catalog columns outside step 6; `seed0..2/`), report `reports/porting_stop_rule.md`; logs
  `outputs/varlab_benchmark/rerun_store09.log`, `outputs/stop_rule/run.log`.
- Benchmark re-matched on store 0.9 against VarLab's 0.8 reference (0.9 only adds four tables): clogit MATCH,
  LightGBM MATCH (1.1e-11); rows identical to 0.8. 0.8 benchmark files in `outputs/varlab_benchmark/store08`,
  `data_store08`.
- B = step 6 as published (its own 60 s market columns, no off-price set) + the 71 ports + round-2 block 2 (12) +
  `massey_s` (6) + the four weight tables (57) = 526 columns; control C = the other 1,369 catalog columns; legacy L =
  818. Seeds 0, 1, 2; 60 fits. Walk-forward (panel), seeds averaged:
  - B over step 6: +0.0009 (+0.0017).
  - 2. L over B: **+0.0013** (+0.0006 to +0.0019; +0.0007), seeds +0.0007 to +0.0016: rule not met.
  - 3. C over B: +0.0018 (+0.0016): the control beats legacy (B+L - B+C: -0.0006 / -0.0010).
  - 4. L over B + C: **-0.0002** (-0.0007 to +0.0004; +0.0006), seeds -0.0005 to +0.0003: rule met.
- Reading: the legacy gain over B is what more columns give; over the whole catalog legacy adds nothing walk-forward.
  The full catalog beats B by +0.0018. Seed spread reaches 0.0009 on one comparison.
- The request file is in the repo root's `docs/requests/`, outside ModelLab: its status line is for the root chat to
  set.

## 2026-12-26: legacy and current-best assessments rerun on VarLab store 0.8

- Current-best comparisons (the human; 0.7 results in each folder's `store07/`; log `outputs/legacy_rerun08/run.log`).
  The ranking moved by more than the usual noise:
  - 71 ports over step 6: +0.0008 / +0.0002 (0.7: +0.0006 / +0.0005). All 818 legacy: +0.0021 / +0.0014.
  - Off prices over the 60 s base: -0.0002 / -0.0000 (0.5: +0.0003 / +0.0004); the off set no longer helps.
  - Round 2 block 2: +0.0005 / -0.0003 (0.7: +0.0003 / +0.0001). Block 1 still nothing.
  - `massey_s` over the current best + block 2: +0.0002 / **+0.0009** (interval above zero; 0.7: +0.0002 / -0.0002).
  - Weight theme over step 6 + ports: +0.0004 / +0.0001 (0.7: +0.0009 / +0.0008); the weight request's case
    weakened; request put on hold (the human). Finishing +0.0006 / +0.0005 and layoff changes +0.0004 / +0.0006 lead.
- Legacy assessments on 0.8 (clogit, follow-up, LightGBM baselines 2 and 6, porting themes), log
  `legacy_rerun08/legacy.log`; 0.7-based results in `legacy_assessment|legacy_followup|legacy_lgbm/store07`.
  All 818 over step 6, LightGBM: +0.0021 / +0.0014 (0.7: +0.0025 / +0.0018). Each theme alone over step 6 is now at
  or below zero walk-forward (0/2 or 1/2 years) except early pace (+0.0007 / +0.0003, 2/2); weight +0.0003 / -0.0003.
  Clogit matchup and run ratings still gain both ways (+0.0005 / +0.0004, +0.0004 / +0.0004).
- The regenerated reports have no hand-written Reading sections (the 0.7 ones were stale). Committed e3218fe.
- VarLab store 0.9 (2026-12-25, `MODELLAB_store09_weight.md`): the four weight tables (57 features) built from the
  weight request; VarLab's own check finds no gain over step 6 + ports. They go into the stop rule's B.

## 2026-12-25: VarLab store 0.8, the field rule; benchmark re-matched

- Non-runner and void rows removed by screen Q0; 423 features change meaning; `meas.feat`, `meas.speed_par`
  published (VarLab note `MODELLAB_store08_field.md`). ModelLab's code already used only runners that took part and
  the race's row count as field size.
- Benchmark re-matched on 0.8 (the human): same 111,656 races / 662,588 rows, in the same order as 0.7; clogit MATCH,
  LightGBM MATCH (max |ll| diff 1.1e-11). Step 6: clogit panel 0.160129, walk-forward 0.158746; LightGBM panel
  0.160317, walk-forward 0.160646 (0.7: 0.160298 / 0.160246). 0.7 benchmark files in `outputs/varlab_benchmark/store07`.

## 2026-12-25: weight request (now on hold)

- `docs/requests/VARLAB_weight_ports.md` (the human; on hold 2026-12-26, the human): weight against today's field
  (plain and trap-neighbour weighted), weight change at short and long decays, past relative weight, breeding
  (lower priority). `prox` decoded: field mean weighted by 1 / trap distance (88.8%, LEGACY_DEFINITIONS).

## 2026-12-24/25: VarLabLegacy store 0.2; VarLab stores 0.5-0.7; legacy assessments rerun on 0.2

- VarLabLegacy store 0.2 published 2026-12-24 (contract OK: built 14:36, VarLab's screens f471289, DBLab 2.2 builds
  51-52, 3,966,902 rows): the three rw7 means have no value outside +-0.5 beyond float32 rounding, so the nap
  workaround is retired.
- VarLab store 0.5 (past prices at the off, a 60 s set beside them): benchmark re-matched (clogit MATCH, LightGBM
  within 1.3e-11; same 662,588 rows as 0.4; reference made from an earlier 0.5 build, loaded with --allow-drift).
  VarLab's suggested test (`reports/past_prices.md`, `src/modellab/bench/prices.py`; base = step 6 without its four
  vsm columns + 53 non-market ports): off set over the 60 s set +0.0003 panel (3/3) / +0.0004 walk-forward (2/2);
  60 s adds nothing over the off set (-0.0002 / -0.0005); movement carries the off set's panel gain (+0.0006, 3/3).
  Base + the 52 off columns beat step 6 + 71 ports by +0.0003 / +0.0003 (3/3, 2/2). (Superseded on 0.8, above.)
- VarLab store 0.6 answers `docs/requests/VARLAB_legacy_ports_2.md` (blocks 1-2: 48 features). Assessed over the
  current best (`reports/legacy_ports_2.md`, `src/modellab/bench/ports2.py`): block 1 (market surprise, short decays)
  -0.0001 / -0.0002, nothing; block 2 (behind, short decays and sums) +0.0003 panel (3/3) / +0.0001 (2/2), beats the
  legacy behind theme (+0.0005, 3/3).
- VarLab store 0.7 (`feat.massey_s`, completes block 3): assessed over the current best + block 2
  (`reports/massey_s.md`, `src/modellab/bench/massey.py`): +0.0002 / -0.0002, nothing. (Reversed on 0.8, above.)
- Legacy assessments rerun on VarLabLegacy store 0.2, done 2026-12-25 (log `outputs/legacy_rerun02/run.log`; store
  0.1 results in each folder's `store01`; the catalog R^2 in the follow-up is blank: the cached VarLab catalog is on
  store 0.2's rows). All 818 legacy over step 6: LightGBM +0.0025 panel / +0.0018 walk-forward; the 71 ports +0.0006
  / +0.0005, a quarter of it. Over step 6 + ports, weight led (+0.0009 / +0.0008), then layoff changes (+0.0006).

## 2026-12-23: porting rounds 1 and 2, legacy definitions

- Step 2 loose ends: price validity = both books within 2% per runner (the human; explains 82% of the store's
  NULL-price races, no false NULL); history probability at the off, its log at the off for same-month runs and 60 s
  for earlier months (a build artefact); the "no sectional" rows were a ModelLab builder bug (fixed); metres behind
  (cap 1.015 x race median time, missing times at the cap), weight and one track-day `ky` column decoded (98.6-100% at
  runner level); `normrunnerweight` and `nhp` from the human's definitions (100% / 97.9% of single runs). Open: the
  speed measures, nglrp / entropyrating.
- Step 3: porting request `docs/requests/VARLAB_legacy_ports.md` (answered, E20): age, early pace in rank and capped
  form, market surprise by trainer and place with the 2% per-runner market check, capped metres behind, home pace,
  optional track-day adjustment; not to port: grade groups, the 3-year lookback, mixed price points, weight / trap /
  price history.
- Ports assessed on store 0.4 (`reports/legacy_ports.md`, `src/modellab/bench/ports.py`): baseline re-matched first
  (clogit MATCH, LightGBM within 2.2e-11, 111,656 races). The 71 ports add +0.0009 panel (3/3) and +0.0005
  walk-forward; legacy still adds +0.0010 / +0.0012 over step 6 + ports. Early, market and behind match or beat
  their legacy themes; age and home pace fall short. What is left (`reports/legacy_ports_left.md`): no theme carries
  it alone.
- Second request `docs/requests/VARLAB_legacy_ports_2.md` (answered, stores 0.6 / 0.7): short decays and sums for
  market surprise and metres behind, the behind rank form, short-decay matchups, optional race quality per track.
- Definitions request to VarLabLegacy `docs/requests/VARLABLEGACY_definitions.md`, answered
  (`VarLabLegacy/docs/LEGACY_DEFINITIONS_ANSWER.md`, `NAP_RANGE_ANSWER.md`); checked (normcapmetresbehind
  99.5-99.98%, entropyrating 100%, floorspeed 97.8-99.9%) and recorded in `docs/LEGACY_DEFINITIONS.md` section 5.
- Grade test (LightGBM, step 6): legacy's grade groups not proven of value; no grade scope does as well or better
  (`reports/legacy_rebuild.md`); the human keeps the group code back unless that changes.

## 2026-12-22: VarLab store 0.2, LightGBM matched, legacy test with both models, porting list

- VarLab store 0.2 (DBLab build 45): benchmark 112,264 races, 665,926 rows. Clogit re-matched: every race within
  5e-11 (`reports/varlab_benchmark.md`). Panel 0.146127 / 0.154956 / 0.156435 / 0.157846 / 0.159141 / 0.159879;
  walk-forward 0.148089 / 0.154523 / 0.155867 / 0.156922 / 0.157618 / 0.158328.
- LightGBM (`src/modellab/lgbm.py`, `bench/varlab_lgbm.py`, `modellab bench-varlab lgbm-run|lgbm-compare`; LightGBM
  4.7.0 pinned): 35 of 36 folds identical to VarLab race by race (within 1e-11); one race (539097, step 5, 2019 fold)
  differs by 2.2e-3, traced to a 2-ulp difference in the Betfair start coefficient flipping a tied missing-value
  direction; with VarLab's coefficient it matches within 9e-16 (`reports/varlab_benchmark_lgbm.md`).
- Legacy test rerun on 0.2 (clogit, `reports/legacy_assessment.md`, `reports/legacy_followup.md`) and with LightGBM
  (`modellab bench-legacy lgbm-run|lgbm-report`, `reports/legacy_lgbm.md`). Over step 6, panel / walk-forward: all
  818 clogit -0.0004 / -0.0059, LightGBM +0.0018 / +0.0016; matchup + run ratings clogit +0.0009 / +0.0007, LightGBM
  +0.0000 / -0.0004; in-fold top 50 clogit +0.0021 / +0.0015, LightGBM +0.0013 / +0.0012. Tests: 34 pass. Committed
  148bd28.
- Porting list (`src/modellab/bench/porting.py`, `modellab bench-porting themes|r2|fit|report`,
  `reports/legacy_porting.md`): 818 legacy columns grouped into 22 ideas, each added alone to step 6 with LightGBM.
  No idea alone comes near all 818: the value is spread.
- Legacy definitions step 1: `docs/LEGACY_DEFINITIONS.md` (grammar, scope letters; `rw<n>` is decay, not a window).
  Step 2 (`src/modellab/bench/rebuild.py`, `reports/legacy_rebuild.md`): history scope and the 3-year lookback
  found; 10 columns match 99.96-100%. Legacy rules are for matching only (the human), not the method for VarLab.

## 2026-12-21: VarLabLegacy assessment, clogit (store 0.1; superseded)

- `src/modellab/bench/legacy.py`, `modellab bench-legacy load|run|report|followup|followup-report`; reports
  `reports/legacy_assessment.md` and `reports/legacy_followup.md`. Same races, folds and fit as the replication;
  baselines steps 2 and 6 (step 6 decides porting).
- All 818 legacy variables together lose (over step 6: panel -0.0004, walk-forward -0.0060): overfitting with the
  light ridge. Consistent family gains: matchup ratings and run ratings; together (12 columns) over step 6 panel
  +0.0009, walk-forward +0.0007, every year.
- Top-k chosen inside each fold by training-year single gain: over step 6, top 25 of all +0.0015 panel / +0.0011
  walk-forward, top 50 +0.0022 / +0.0015, every year.
- Overlap with VarLab: within-race R^2 of each candidate on step 6 and on the whole catalog. Little explained:
  market-surprise history, position change, some floorspeed history. Mostly explained: head-to-head floorspeed (0.96
  vs `h2h__speed_par_diff`), sire-level metres behind (0.89).

## 2026-12-21: LightGBM request to VarLab

- `docs/requests/VARLAB_benchmark_lgbm.md` (answered): LightGBM added to the benchmark (steps 0 and 2-6, panel and
  walk-forward), with its spec and reference outputs, so ModelLab's LightGBM can be matched.

## 2026-12-21: part B, the clogit replication of VarLab's pre-complex benchmark: MATCH

- Written from `VarLab/docs/BENCHMARK.md` and the published store only (VarLab's script not read):
  `src/modellab/clogit.py` (Newton, ridge, step halving, no-variation drop), `scoring.py`, `folds.py` (walk-forward
  check; leave-one-year-out only with `benchmark_only`), `bench/varlab.py` (`modellab bench-varlab
  load|run|compare`). Tests: 29 pass.
- Steps 0 and 2-6, panel and walk-forward, every fold: every race's log P(winner) within 8.6e-11 of VarLab's (target
  1e-6); same races, field sizes, winners, kept/dropped columns, iterations; coefficients within 2.3e-8. Report:
  `reports/varlab_benchmark.md`.
- Request to VarLab `docs/requests/VARLAB_benchmark.md`, answered 2026-12-21 (VarLab commit `fdba52d`).

## 2026-12-19: part A, the connection layer (approved by the human ahead of P2)

- Python project: `pyproject.toml` (duckdb, numpy, pandas; pytest), `.venv` on Python 3.12.
- Input layer `src/modellab/inputs.py`, stores in `src/modellab/config.py`: `open_stores(...)` attaches DBLab
  (`model.contract`, major 2), VarLab (`feat.contract`, major 0) and VarLabLegacy (`legacy.contract`, major 0)
  read-only in an in-memory connection, checks each contract first (one row, supported major), refuses unpublished
  schemas (`Inputs.table`), returns the contract rows for provenance, and closes on exit. A store held by a writer
  raises StoreBusy. `modellab check` prints each contract; it opens the real files, so run it only when no build or
  update is running.
- Tests: 21 pass, on dummy stores only (including a writer in another process: StoreBusy, the writer unaffected).

## 2026-12-09

- Folder created in P0 (rules, docs, settings only).
