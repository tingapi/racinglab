# Status

**2026-12-22: store 0.2, LightGBM, legacy test with both models (awaiting the human's review).**
- VarLab store 0.2 (DBLab build 45): benchmark 112,264 races, 665,926 rows. Clogit re-matched: every race within
  5e-11 (`reports/varlab_benchmark.md`). Panel 0.146127 / 0.154956 / 0.156435 / 0.157846 / 0.159141 / 0.159879;
  walk-forward 0.148089 / 0.154523 / 0.155867 / 0.156922 / 0.157618 / 0.158328.
- LightGBM (`src/modellab/lgbm.py`, `bench/varlab_lgbm.py`, `modellab bench-varlab lgbm-run|lgbm-compare`; LightGBM
  4.7.0 pinned): 35 of 36 folds identical to VarLab race by race (within 1e-11); one race (539097, step 5, 2019 fold)
  differs by 2.2e-3, traced to a 2-ulp difference in the Betfair start coefficient flipping a tied missing-value
  direction; with VarLab's coefficient it matches within 9e-16 (`reports/varlab_benchmark_lgbm.md`).
- Legacy test rerun on 0.2 (clogit, `reports/legacy_assessment.md`, `reports/legacy_followup.md`) and with LightGBM
  (`modellab bench-legacy lgbm-run|lgbm-report`, `reports/legacy_lgbm.md`). Over step 6, panel / walk-forward:
  all 818 clogit -0.0004 / -0.0059, LightGBM +0.0018 / +0.0016 (3/3, 2/2; historic family +0.0019 / +0.0014);
  matchup + run ratings clogit +0.0009 / +0.0007, LightGBM +0.0000 / -0.0004; in-fold top 50 clogit +0.0021 /
  +0.0015, LightGBM +0.0013 / +0.0012. Legacy columns take 68% of the trees' gain when all are added.
- Tests: 34 pass. Committed 148bd28.
- Porting list (`src/modellab/bench/porting.py`, `modellab bench-porting themes|r2|fit|report`,
  `reports/legacy_porting.md`; cache `outputs/legacy_porting`): 818 legacy columns grouped into 22 ideas; each idea
  added alone to step 6 with LightGBM (all 5 folds), plus gain share, in-fold picks, clogit singles and R^2 on the
  1,671 catalog features. Only early pace has a panel interval above zero in 3/3 years (+0.0007, walk-forward
  +0.0005); then age +0.0006, market surprise +0.0005, metres behind +0.0005, finishing +0.0005 (intervals touch
  zero). No idea alone comes near all 818 (+0.0018): the value is spread. Weight, trap and price history lose.
  Step 1 done: `docs/LEGACY_DEFINITIONS.md` (grammar, scope letters t/m/s confirmed and k/d/g/p strong from the
  values; `rw<n>` is decay, not a window). Step 2 under way (`src/modellab/bench/rebuild.py`,
  `reports/legacy_rebuild.md`): history scope and the 3-year lookback found; 10 columns match 99.96-100% (counts,
  birth month, nfp, nap, age, nrap, capped centred away time, position change, current price). Legacy rules are for
  matching only (the human), not the method for VarLab.
  Step 2 loose ends (2026-12-23): price validity = both books within 2% per runner (the human; explains 82% of the
  store's NULL-price races, no false NULL); history probability at the off, its log at the off for same-month runs and
  60 s for earlier months (a build artefact); the "no sectional" rows were a ModelLab builder bug (fixed); metres
  behind (cap 1.015 x race median time, missing times at the cap), weight and one track-day `ky` column decoded
  (98.6-100% at runner level); `normrunnerweight` and `nhp` from the human's definitions (100% / 97.9% of single
  runs). Open: the speed measures, nglrp / entropyrating.
  Step 3 (2026-12-23): porting request written, `docs/requests/VARLAB_legacy_ports.md` (open): age (VarLab has
  none), early pace in rank and capped form, market surprise by trainer and place with the 2% per-runner market
  check, capped metres behind, home pace, optional track-day adjustment; not to port: grade groups, the 3-year
  lookback, mixed price points, weight / trap / price history.
  Ports assessed on store 0.4 (`reports/legacy_ports.md`, `src/modellab/bench/ports.py`): baseline re-matched first
  (clogit MATCH, LightGBM within 2.2e-11, 111,656 races). The 71 ports add +0.0009 panel (3/3; 94% of the legacy
  gain, now +0.0010) and +0.0005 walk-forward (34% of +0.0014); legacy still adds +0.0010 / +0.0012 over step 6 +
  ports. Early, market and behind match or beat their legacy themes; age and home pace fall short.
  What is left (`reports/legacy_ports_left.md`): no theme carries it alone (each +0.0005 or less over step 6 + ports);
  market surprise and metres behind still add walk-forward (+0.0008, intervals above zero): short-decay trainer x
  track x distance sums and the behind rank form, which the ports left out; matchup ratings too (+0.0008, but -0.0002
  on the panel: uncertain); then finishing's race-quality idea.
  Second request written: `docs/requests/VARLAB_legacy_ports_2.md` (open): short decays and sums for market surprise
  and metres behind, the behind rank form, short-decay matchups (lower priority), optional race quality per track.
  Definitions request to VarLabLegacy: `docs/requests/VARLABLEGACY_definitions.md` (open): runrate, matchuprate,
  normcapmetresbehind, the speed measures, nglrp / entropyrating, the _comp / _beat / _lost suffixes.
  Both VarLabLegacy requests answered 2026-12-23 (`VarLabLegacy/docs/LEGACY_DEFINITIONS_ANSWER.md`,
  `NAP_RANGE_ANSWER.md`); checked (normcapmetresbehind 99.5-99.98%, entropyrating 100%, floorspeed 97.8-99.9%) and
  recorded in `docs/LEGACY_DEFINITIONS.md` section 5. The nap range is float32 underflow in legacy's 7-day means;
  until store 0.2, treat out-of-range values of three rw7 mean columns as missing.
  VarLabLegacy store 0.2 published 2026-12-24 (contract OK: built 14:36, VarLab's screens f471289, DBLab 2.2 builds
  51-52, 3,966,902 rows): the three rw7 means have no value outside +-0.5 beyond float32 rounding, so the workaround
  is retired. ModelLab's legacy matrices (`outputs/legacy_assessment`, `legacy_porting`, `legacy_ports`) still hold
  store 0.1's columns; not yet rerun on 0.2.
  VarLab store 0.5 (2026-12-24, past prices at the off, a 60 s set beside them): benchmark re-matched (clogit
  MATCH, LightGBM within 1.3e-11; same 662,588 rows as 0.4; reference made from an earlier 0.5 build, loaded with
  --allow-drift). VarLab's suggested test (`reports/past_prices.md`, `src/modellab/bench/prices.py`; base = step 6
  without its four vsm columns + 53 non-market ports): off set over the 60 s set +0.0003 panel (3/3) / +0.0004
  walk-forward (2/2); 60 s adds nothing over the off set (-0.0002 / -0.0005); movement carries the off set's panel
  gain (+0.0006, 3/3). Base + the 52 off columns beats step 6 + 71 ports by +0.0003 / +0.0003 (3/3, 2/2).
  Grade test (LightGBM, step 6): legacy's grade groups not proven of value; no grade scope does as well or better
  (`reports/legacy_rebuild.md`); the human keeps the group code back unless that changes.

**2026-12-21: VarLabLegacy assessment, clogit (store 0.1; superseded by the 0.2 rerun above).** `src/modellab/bench/legacy.py`,
`modellab bench-legacy load|run|report|followup|followup-report`; reports `reports/legacy_assessment.md` and
`reports/legacy_followup.md`; caches in `outputs/legacy_assessment` and `outputs/legacy_followup` (including all
1,671 VarLab catalog features for the benchmark rows, loaded while VarLab was idle). Same races, folds and fit as the
replication; baselines steps 2 and 6 (step 6 decides porting).
- All 818 legacy variables together lose (over step 6: panel -0.0004, walk-forward -0.0060): overfitting with the
  light ridge. Consistent family gains: matchup ratings and run ratings; together (12 columns) over step 6 panel
  +0.0009, walk-forward +0.0007, every year.
- Top-k chosen inside each fold by training-year single gain: over step 6, top 25 of all +0.0015 panel / +0.0011
  walk-forward, top 50 +0.0022 / +0.0015, every year. 15 of the top 25 are picked in at least 3 of 4 folds.
- Overlap with VarLab: within-race R^2 of each candidate on step 6 and on the whole catalog. Little explained
  (catalog R^2 under 0.25): market-surprise history (`*_winner_minus_..._prob_norm`), position change
  (`*_countpositionchange`), some floorspeed history. Mostly explained: head-to-head floorspeed (0.96 vs `h2h__speed_par_diff`), sire-level
  metres behind (0.89). The 7-day matchup ratings are only partly explained (0.67-0.74).
- Next: the human's review; a porting list for VarLab; LightGBM test once VarLab answers the LightGBM request.

**2026-12-21: LightGBM request to VarLab** (`docs/requests/VARLAB_benchmark_lgbm.md`, open, not yet passed on):
LightGBM added to the benchmark (steps 0 and 2-6, panel and walk-forward), with its spec and reference outputs, so
ModelLab's LightGBM can be matched before the legacy test uses it.

**2026-12-21: part B, the clogit replication of VarLab's pre-complex benchmark: MATCH (awaiting the human's review).**
- Written from `VarLab/docs/BENCHMARK.md` and the published store only (VarLab's script not read):
  `src/modellab/clogit.py` (Newton, ridge, step halving, no-variation drop), `scoring.py`, `folds.py`
  (walk-forward check; leave-one-year-out only with `benchmark_only`), `bench/varlab.py` (`modellab bench-varlab
  load|run|compare`). Tests: 29 pass.
- Load (store open about 2 min, VarLab idle): 664,363 rows, 112,002 races, as the spec; no feature rows missing; no
  contract drift since VarLab made its reference. Cache in `outputs/varlab_benchmark/data`.
- Steps 0 and 2-6, panel and walk-forward, every fold: every race's log P(winner) within 8.6e-11 of VarLab's
  (target 1e-6); scores equal to 5e-14; same races, field sizes, winners, kept/dropped columns, iterations;
  coefficients within 2.3e-8; standardisation and E9-E13 fills identical. Panel 0.146242 / 0.155102 / 0.156586 /
  0.158003 / 0.159313 / 0.160061; walk-forward 0.148257 / 0.154673 / 0.156032 / 0.157082 / 0.157804 / 0.158523.
- Report: `reports/varlab_benchmark.md`. Fits: about 13 min in all (24 distinct fits, up to 64 s each).

**2026-12-19: part A, the connection layer (approved by the human ahead of P2).**
- Python project: `pyproject.toml` (duckdb, numpy, pandas; pytest), `.venv` on Python 3.12 (duckdb 2.0.1).
- Input layer `src/modellab/inputs.py`, stores in `src/modellab/config.py`: `open_stores(...)` attaches DBLab
  (`model.contract`, major 2), VarLab (`feat.contract`, major 0) and VarLabLegacy (`legacy.contract`, major 0)
  read-only in an in-memory connection, checks each contract first (one row, supported major), refuses unpublished
  schemas (`Inputs.table`), returns the contract rows for provenance, and closes on exit. A store held by a writer
  raises StoreBusy. `modellab check` prints each contract; it opens the real files, so run it only when no build or
  update is running.
- Tests: 21 pass, on dummy stores only (including a writer in another process: StoreBusy, the writer unaffected).
- Real check 2026-12-19 (DBLab and VarLabLegacy idle): dblab OK, contract 2.2, build 43, data to 2026-12-18;
  varlablegacy OK, store 0.1, data 2014-01-06..2026-11-30, built from DBLab contract 2.1, builds 36-37 (a snapshot,
  not refreshed daily). The first run found DBLab's model.contract is a view: the check now accepts a view.
  2026-12-21, all three OK: dblab 2.2 build 45 (data to 2026-12-20); varlab store 0.1 (data 2014-01-06..2026-12-11,
  1,671 variables in 38 tables, built from DBLab contract 2.1 build 33); varlablegacy 0.1 as before.
- Request to VarLab: `docs/requests/VARLAB_benchmark.md`, answered 2026-12-21 (VarLab commit `fdba52d`):
  `feat.contract` store 0.1, `VarLab/docs/STORE.md`, `VarLab/docs/BENCHMARK.md`, reference files in
  `VarLab/outputs/benchmark/`. Reference scores, steps 0 and 2-6: panel 0.1462 / 0.1551 / 0.1566 / 0.1580 / 0.1593 /
  0.1601; walk-forward 0.1483 / 0.1547 / 0.1560 / 0.1571 / 0.1578 / 0.1585.

**Next:** part B (awaiting the human's approval):
the clogit replication of the ladder's steps 0 and 2-6, panel and walk-forward (`docs/DECISIONS.md`, 2026-12-19).

**2026-12-09:** folder created in P0 (rules, docs, settings only).
