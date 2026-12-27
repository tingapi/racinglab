# Plan: phase C, the complex variables (for the human to approve)

- **Request:** root `docs/requests/MODELLAB_phase_c.md` (2026-12-26). **Date:** 2026-12-26. **Status:** draft;
  nothing is built until the human approves.
- **Sources read (read-only, root `docs/DECISIONS.md` 2026-12-26):** `VarLab/tools/{place, stack2, place2, nn}` at
  VarLab commit `a2e1f56` (the last commit touching them, 2026-12-19); VarLab `docs/OPTIMAL_MODEL.html`,
  `docs/STATUS.md` (2026-12-17 to 2026-12-19) and `docs/STORE.md`. Code copied into `ModelLab/src` keeps that commit
  in its module docstring.

## 1. What is built

Only what the recommended model uses (OPTIMAL_MODEL, 2026-12-19):

| Variable | Columns | Fit | Notes |
|---|---|---|---|
| PLW | `plw__eta`, `plw__p` | win conditional logit (k = 1), ridge 1, L-BFGS, on 2015-2016, frozen | VarLab fits top-3 / bottom-2 logits and a Thurstonian beside it in the same script; the final model uses only the win index, so those are **not** built |
| SEG | `seg__eta`, `seg__p`, `seg__dev` | per segment (sprint, middle, stayer; standard distances by field-strength tercile), a k = 1 logit on PLW's inputs with PLW as offset, ridge chosen 2015 -> 2016, refitted on 2015-2016 | PLX (PLW's field extras) is not built: it added nothing |
| REC | `rec__eta`, `rec__p` | k = 1 logit on the last 10 runs x 10 measures, 2015-2016 | |
| place2 | `s2__eta_off`, `s2__dev`, `s2__eta_free`, `s2__p_second`, `s2__p_top2` | stage-2 Plackett-Luce: temperature x PLW + ridge deviation (H2), and a free logit (H3), 2015-2016 | for placings and forecasts; not in the win model |
| NNH | 20: per head (win, top half, bottom two, lead) p, log p, z, rank, gap | the GRU network, no dog embedding, walk-forward by year (2017 <- 2015-16, 2018 <- 2015-17, 2019 <- 2015-18), validation from 1 October of the last training year, early stopping; **two seeds averaged** | the dog-vector PCs are never used (their signs flip by fold) |

Years as VarLab's builds (the human, 2026-12-26): PLW for every year (one fit on 2015-2016, applied to every race
entry, as `tools/place/build.py`), SEG / REC / place2 for 2015-2019 (`tools/place/years.py`'s keys), NNH for 2017-2019
(the walk-forward folds).

## 2. Inputs: VarLab's published store only

- `canon.event` (the field after screen Q0), `feat.*` and `feat.catalog`, `canon.market_m060`, `meas.feat`. Never
  `cmp.*`, `meas.run` or other internals.
- **Input layer change (first piece of work):** `meas` is published since store 0.8 but `src/modellab/config.py`
  lists VarLab's readable schemas as `feat, canon` only. Add `meas`, limited to the tables `meas.feat` and
  `meas.speed_par`, with a test.
- **PLW's inputs without VarLab's input lists.** VarLab builds the 374 inputs from lists in `tools/speed_v2` and
  `src/varlab/features`, which the exception does not cover. They are the step-6 benchmark columns less the Betfair
  column and the market tables (`vsm`, `mkt_m060`), then less inputs set for under half the 2015-2016 runs: the
  published step-6 list gives 375 before the coverage rule. ModelLab derives the list that way and records it; a
  count other than 374, or a mismatch with VarLab's description, is reported, not forced.
- **Built by ModelLab from those rows** (model design, VarLab 2026-12-24): REC's 10-run lag matrix, the network's
  8-run and 64-run lag arrays and career counts, every outcome share, SEG's segments (distance band from
  `meas.feat`, field strength from `bys__mu`).
- The columns VarLab's code reads from `meas.feat` (`speed_par_net`, `speed_par`, `early_speed_par`,
  `late_speed_par`, `nfp`, `place`, `n_took_part`, `behind_s`, `led_early`, `break_*`, `line_pos`, `tr_*`,
  `start_pos`, `early_rank`, `event_seq`, `dist_band`) are checked against the published table first; any that are
  missing become a request to VarLab.

## 3. Deliberate differences from VarLab's versions

- **The field rule.** VarLab built on the declared field: every declared entry got values, `n_decl` was the field size
  in the network's card, PLW / SEG field means and the network's attention ran over declared entries. ModelLab's
  rows are the runners that took part (`canon.event` after Q0), so the field size is the race's row count, and every
  share, mean, softmax and attention is over those rows. Values differ from `cmp.*` in races that had a non-runner
  (about 10% of races).
- **Store 0.9 instead of the stores of 2026-12-17/19:** every input feature moved a little since (screens of 0.4,
  price roles of 0.5, the field rule of 0.8), so PLW's coefficients and the network's weights will not match VarLab's.
- **Scoring harness:** VarLab's ladder used its own panel (`tools/place/compare.py`, 112,002 races, fitters in
  `tools/compare_vf`). ModelLab scores with its benchmark harness (`bench/varlab.py` clogit, `bench/varlab_lgbm.py`
  LightGBM), already matched to VarLab's benchmark on store 0.9 (111,656 races). Step 6 there is VarLab's ladder
  step 6.
- **As-at harness:** VarLab's is `src/varlab/asat.py`, outside the exception. ModelLab writes its own (section 6).
- **Seeds:** as VarLab: the ladder's LightGBM fits use seed 0 only, as VarLab's single fits did, and the network
  averages two seeds, as VarLab's did (the human, 2026-12-26: replicate, do not extend). The several-seed averaging of
  root `docs/DECISIONS.md` (2026-12-26) applies to the final-model work after phase C.

## 4. Order of work, with a check after each

| # | Piece | Check before going on | Estimate |
|---|---|---|---|
| 0 | input layer (`meas`), dependencies (scipy, numba, CPU torch), code layout, tests on dummy stores | tests pass | half a day |
| 1 | PLW: inputs, standardisation (2015-2016 moments, NaN -> 0, z clipped at +-8), win logit | direct log P(winner) 2017-2019 near -1.6501; ladder step 7 | about 1 h of fitting |
| 2 | SEG and REC | direct -1.6464 (SEG); ladder step 8 | about 1 h |
| 3 | place2 | log P(2nd given the winner) 2017-2019 near VarLab's H2 (Harville -1.5403, H2 +0.0235 over it) | under 1 h |
| 4 | the network's data (8-run lags, 64-run GRU lags, counts, card, outcomes) | as-at assertions in the builder; spot check of lags against `meas.feat` | about 1 h |
| 5 | the network: 3 folds x 2 seeds, no dog embedding | per-fold validation win log-loss; direct log P(winner) near -1.6457 / -1.6393 / -1.6394 (2-seed average) | **the long step: about 12-24 h of CPU** (VarLab: 1.5-2.6 h a fold with the dog embedding, which stopped sooner); two folds at a time, 16 threads each |
| 6 | as-at checks, live and synthetic, every variable | clean | a few hours |
| 7 | the ladder and the final model, `reports/phase_c.md` | acceptance (section 5) | about half a day of fitting |

Steps 1-3 are reported to the human (a short STATUS entry) before the network run starts, since 5 holds the machine
for about a day. Long runs are recorded in `docs/STATUS.md` (command, log, process id) and stopped by this chat
before it ends (root `docs/DECISIONS.md`, 2026-12-26).

## 5. Acceptance (the request's tests)

1. **The ladder**, steps 6 to 10, each step's paired gain over the step before, clogit and LightGBM, panel 2017-2019
   and walk-forward 2018-2019, against VarLab's (OPTIMAL_MODEL section 2 and 4):

   | Step | VarLab clogit panel | VarLab LightGBM panel | VarLab walk-forward (clogit / LightGBM) |
   |---|---|---|---|
   | 6. step 6 (score) | 0.1601 | 0.1605 | 0.1585 / 0.1601 |
   | 7. + PLW | +0.0005 (+0.0004 to +0.0007) | +0.0028 (+0.0021 to +0.0034) | together with 8: +0.0018 / +0.0032 |
   | 8. + SEG + REC | +0.0013 (+0.0010 to +0.0016) | +0.0003 (-0.0002 to +0.0007) | (with 7) |
   | 9. + NNH | +0.0067 (+0.0059 to +0.0074) | +0.0057 (+0.0049 to +0.0065) | +0.0068 / +0.0059 |
   | 10. every catalog feature (LightGBM) | | +0.0010 (+0.0005 to +0.0016) | +0.0004 |

   A step passes if ModelLab's gain lies in VarLab's interval, or the gap is explained (field rule, store changes,
   seed noise). Our step 6 already sits at 0.1601 / 0.1603 (clogit / LightGBM panel, store 0.9).
2. **The final model** (every catalog feature + PLW + SEG + REC + NNH, LightGBM): close to VarLab's panel 0.1703 /
   walk-forward 0.1696, judged by the same paired intervals. "Every catalog feature" is store 0.9's 1,894, not the
   1,551 VarLab had; the difference is noted.
3. **Direct checks:** PLW -1.6501; the network's 2-seed average about -1.645 a year; place2 as in step 3 above.
4. **As-at:** clean for every variable.

If a step falls short beyond its interval and the differences of section 3 do not explain it, ModelLab may ask VarLab
for a one-off export of the matching `cmp.*` columns (the request allows it).

## 6. As-at checks

- **Construction:** every lag and history row asserted to be on an earlier day than the race (`race_date < D`); the
  network's folds asserted to train only on dates before the predicted year; PLW / SEG / REC / place2 coefficients
  from 2015-2016 rows only (asserted on the fit rows' dates).
- **Live (per variable, a sample of races including VarLab's two, 450338 and 597291):** recompute the race's values
  from the store cut to rows before its day plus its own card (results, times, comments and today's weight blanked);
  they must equal the stored values (within float32 rounding).
- **Synthetic:** change every same-day and later row of a sample of dogs (results, times, prices after the 60 s
  lead); no value on or before that day may move.

## 7. Outputs

- `ModelLab/outputs/complex.duckdb` (not in git): one table per variable keyed `(source, race_id, runner_id)`, plus a
  `complex.meta` table (VarLab store version and build, VarLab code commit, fit windows, seeds). Internal to
  ModelLab: no contract until another component reads it.
- Code: `src/modellab/complex/` (`inputs.py`, `plw.py`, `seg.py`, `rec.py`, `place2.py`, `nn/` with data, model and
  training, `asat.py`, `ladder.py`); tests on dummy data in `tests/`.
- `reports/phase_c.md`: the rebuilt ladder against VarLab's, the final model, the direct checks, the as-at results.
- When the human accepts: a note to VarLab that its `tools` copies of the five are retired; the exception to read
  VarLab's code ends; the ROADMAP row is closed by the root chat.

## 8. Decisions (the human, 2026-12-26)

Phase C moves VarLab's functionality into ModelLab; it does not extend it. Extensions come later.

1. **Years:** the same years as VarLab's builds: PLW every year, SEG / REC / place2 2015-2019, NNH 2017-2019.
2. **Seeds:** as VarLab did: two seeds averaged for the network; seed 0 for the ladder's LightGBM fits.
3. **Gate:** none; run straight through, and check in only if an issue comes up (a check missed beyond its
   interval and not explained by section 3, or anything that would need a choice).
