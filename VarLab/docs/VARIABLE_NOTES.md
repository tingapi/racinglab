# Variable notes

The conventions every VarLab variable follows. The register of individual variables will be added here, one entry per variable, as they are agreed.

## Source
- **Database:** DBLab's DuckDB `E:\Claude\RacingLab\DBLab\data\gbgb.duckdb`, attached **read only** as `src` (`varlab.source.connect`). It is never copied.
- **Views:** only `src.model.*` views are read. DBLab's `docs/DATA_NOTES.md` explains every data quirk and rule. Variables cite its entries by ID (e.g. D3 pedigree from the dog record, S6 race-day trainer and `trainer_source`).
- **Contract:** `varlab.contract.check` runs first. It checks that the `model.contract` major version is supported, that the columns VarLab reads (`contract.EXPECTED`) exist with the expected types, and the DATA_NOTES rules VarLab relies on (`contract.RULES`). It stops on any failure.
- **Timing:** DBLab's update runs at 06:00 and locks the database while it runs. VarLab retries, then stops with a message.

## canon.event
- **One row per entry,** in the canonical schema (`docs/CANONICAL.md`), built by a source adapter; for GBGB from
  `model.run` joined to `model.race`, values passed through under canonical names (`runner_id` = `dog_id`,
  `venue_id` = `track_id`, `start_pos` = `trap` …).
- **Added columns:** `event_ts`, `event_seq`, `event_ts_estimated` (ordering, see below); `src_build_id`, the build it
  came from; `source`.
- **Every variable starts from this table** and reads canonical columns only, never `x_*` extras.
- **It holds the field only (store 0.8, the human, 2026-12-25):** the entries that took part (ran, dnf,
  disqualified) in races that counted. The screen's first rule, Q0 (`docs/DATA_QUALITY.md`), removes non-runners,
  void entries and every entry of a void or no-result race. They stay in `canon.event_raw` (the as-published record)
  and `qa.flag`. So every field, field size, mean, rank, share, normalisation and opponent is over the runners that
  took part, today's race included (root `CLAUDE.md`). `n_declared` is only in `canon.event_raw`. Supersedes the
  declared field of 2026-12-12 / 13. As-at: a non-runner is withdrawn before the off, so the field is known before
  it; `entry_status` itself is still a result, blanked by the harness for the race being predicted.

## meas.run: run measures (2026-12-12)
- **One row per run that took part** (`ran`, `dnf`, `disqualified`) in a resulted race, trials included
  (`varlab.measures`, `cli build-measures`). Canonical columns only. The bounded per-run measures every family
  aggregates: `place`, `nfp`, `cap_time_s`, `time_rel`, `time_capped`, `speed_mps`, `raw_speed_mps`, `behind_s`,
  `cap_early_s`, `early_rel`, `late_s`, `late_rel`, `early_rank`, `pos_gain`. Definitions in the module docstring.
- **Bounds:** finish time [0.9, 1.015] x the race's median finisher time, no time -> 1.015 x median (the human's rule);
  early time [0.9, 1.025] x the median early time (upper matched to the finish rule's share capped, 6.6%), early
  times <= 0 or >= the finish time treated as missing.
- **Place** is the finishers' rank by published position (59 races publish positions that skip, e.g. 1,2,3,5,6),
  dead heats sharing the mean place. NFP uses it, so it is always within -0.5 … +0.5.
- **Solo runs** (303k, nearly all trials): NFP NULL, every `*_rel` = 1. Compare their speed with a par instead.
- **As-at:** every measure depends only on its own race (tested), so a feature reads measures of earlier days only;
  the harness gets them with `asat.check(..., runs="meas.run")`.

## Features: store, catalog, names (2026-12-12)
- **Store:** one table per feature group in `feat` (`outputs/varlab.duckdb`), keyed `(source, race_id, runner_id)`,
  one row per race entry (trials are inputs, not targets), REAL values, NULL = not available.
  `python -m varlab.cli build-features [--tables ...]` (needs `canon.event` and `meas.run`).
- **Catalog:** `feat.catalog`, one row per feature: name, family, table, key, measure, agg, decay, capabilities,
  `since_2014`, description, coverage overall and in the selection years (2017-2019), mean there.
  `feat.skipped`: features the source can't supply, with the missing capabilities.
- **Names:** `{key}__{measure}__{agg}__{decay}` for aggregates, e.g. `rnr_trk__nfp__mean__hl120d` (a runner's NFP at
  today's track, half-life 120 days, shrunk), `rnr__run__n__all` (effective count), `rnr__nfp__sd__hl365d`,
  `rnr__nfp__delta__hl30d_hl365d`; sequence features `lst1__nfp`, `ds__race`, `chg__new_trainer`.
- **Keys** (all "past runs matching today's race"): `rnr` runner, `trk` track, `dst` distance, `trp` trap, `grd`
  grade, `trl` trials, `trn` trainer, `sir` sire, `dam` dam.
- **Signal screen:** `varlab.report.screen(con, tbl)`: per feature, a one-feature within-race conditional logit for
  the winner on the selection years; coverage, coefficient per sd, LL gain per race. A screen, not an assessment.

## E1 aggregates (2026-12-12; docs/PILOT.md step 1)
- **Engine** (`varlab.engine.kernels`, numba): one pass per key through a stream sorted by (key, day, kind, seq);
  a day's targets come before that day's history, so only earlier days count; targets never change the state
  (decay applied on read), so a value never depends on which other targets are computed.
- **Decayed means** are shrunk: `(sum w x + 3 prior) / (sum w + 3)`. The prior is the parent key's value for the
  same target, decay and measure (`rnr_trk` -> `rnr`, `rnr_trk_dst` -> `rnr_trk`, `trn_trk` -> `trn`), or a fixed
  warm-up mean for top keys (`e1.PRIORS`, races 2014-2016). A runner with no history gets the prior; read `n`.
- **Groups** (`e1.GROUPS`): `hist_rnr` (historic, consistency, delta; races), `trial_rnr` (trials only; trial NFP
  only for 3+ runners), `conn_trn`, `conn_sir`, `conn_dam` (connections; races), `ctx_trk` (track x distance x
  trap), `seq_rnr` (last run, days since, change events, trials since the last race).
- **Measures:** `run` (count), `nfp`, `win` (a dead heat for first counts), `top3`, `time_rel`, `early_rel`,
  `late_rel`, `pos_gain` (the last three need `sectionals`), `behind_s`, `slow` (time capped high or missing),
  `trial_nfp`.
- **Decays:** `hl14d`, `hl30d`, `hl120d`, `hl365d`, `all` (no decay), `hl4r` (half-life 4 runs of the key).

## Geometry (geo.*, 2026-12-12)
- **Away time = distance - one lap.** GBGB clocks the away time when the runners pass the finish line one lap
  before the finish, so the last section is exactly one lap; races shorter than a lap have none. Across a track's
  distances median away times fit t = 0.97 s + x / 17.2 m/s (error 0.07 s).
- **Lap length** per track and geometry period (`geo.period`, `varlab.geometry`): fitted from away times (common
  start-up curve, one offset per track x period); the published figure (DBLab G1) is used where it agrees within
  5 m (11 tracks), else the fitted one (5 tracks differ by 10-16 m; others have no published figure). Physical
  constants fitted once from all years (not form). Findings sent to DBLab: `docs/requests/DBLAB_GEOMETRY_FINDINGS.md`.
- **Per race** (`geo.race`): `lap_m`, `x_early_m` (= distance - lap), `laps`, `n_bends` (published, else
  floor(4 x distance / lap)), `dist_band` (sprint < 1 lap, standard < 1.35, middle < 1.7, stayer), `lap_band`
  (tight < 360 m, medium < 420, big), `hare`, `run_to_bend_m` (published).

## Speed vs par (meas.speed_par, 2026-12-12; docs/PILOT.md step 2)
- **What it is:** `speed_par` is a per-run speed number against par: 100 x par time (track x distance, previous 365
  days) adjusted for how fast the track ran that day / the dog's time. 100 = ran to par; higher = faster; 101 is
  about 1% faster (about 0.3 s over 480 m). `early_speed_par` is the same for the time to the first pass of the line,
  `late_speed_par` for the last lap. Until 2026-12-14 it was called `fig` ("speed figure"), renamed because "figure"
  is ambiguous (the human); DECISIONS.md lines before that date use the old name.
- `meas.speed_par` = `meas.run` + geometry + pars and speed_par (`varlab.speed_par`, `cli build-speed-par`). Definitions in the
  module docstring. Par per track x distance from races of the 365 days before the day (min 20; else all earlier,
  min 5); grade adjustment per track x grade (365 days, min 20); the **day allowance** from the day's own races.
- `speed_par` = 100 x par x (1 + allowance) / capped time (100 = par on a normal day); `early_speed_par`, `late_speed_par` (last
  lap); `lap_speed` = lap / last-lap time and `early_speed` = (distance - lap) / capped away time, in m/s.
- **As-at:** pars use days before D, the allowance day D: a speed_par is known from the day after and never changes
  later (tested, synthetic and live), so the harness uses `meas.speed_par` cut to earlier days. Features are built from
  `meas.speed_par`.
- **Trials** get race pars and that day's race allowance (`allowance_known` false on trial-only days). Trial
  speed_par run high: the next race within 28 days is lower by 0.405 (solo), 0.35 (two), 0.24 (3+), warm-up years;
  `speed_par_trl` adds these (`e1.TRIAL_SPEED_PAR_OFFSET`). Early speed_par showed no offset.
- **Going** is not in the speed_par: it correlates -0.58 with the allowance (positive going = faster times), and
  today's going may not be known before the off. Only past days' allowances are features (`ctx_allow`).

## Comments (meas.cmt, meas.feat, 2026-12-12; docs/PILOT.md step 3)
- Parsed per `docs/COMMENTS.md` (`varlab.comments`, `cli build-comments`): `cmt.token` (each distinct token), `meas.cmt`
  (per run; NULL when the run has no comment: unknown, not clean), `meas.feat` = `meas.speed_par` + comment measures +
  comment-qualified speed vs par. Features are built from `meas.feat`.
- As-at: comment measures depend only on the run's own race (race-level counts are within the race).
- Signal: `report.screen_set` fits several features jointly; comment features mostly add value jointly (with the
  speed_par), not alone.

## Field-relative features (feat.shp, h2h, mup; 2026-12-12; docs/PILOT.md step 4)
- `varlab.features.e4`. Today's field = the runners that took part (`canon.event` after Q0; store 0.8; it was
  every declared runner until 0.7). Inputs about today's runners are their stored as-at features (feat.*),
  combined within the race; the harness checks nothing else of today's race is read.
- Past pairs: runners that took part in the same past race (races only); `beat` = higher NFP. Head to head: key
  (me, opponent) over today's opponents, aggregated per runner. Match-up: key me over all past opponents, with the
  opponent's as-at speed_par rating at the meeting (`rnr__speed_par__mean__hl4r`).
- Crossing risk: for adjacent occupied traps (inside a, outside b): max(0, line_a - line_b) x exp(-|ep_a - ep_b| / 2)
  / trap gap; a runner's risk is the sum over its two neighbours. Line 0 rails .. 2 wide; ep = early speed_par.

## Ratings (feat.elo, massey, lsq, prk; 2026-12-12; docs/PILOT.md step 5)
- `varlab.features.e5`. **Glicko** (`elo`): Glicko-1 per runner from finishing order (NFP), every pair in a race a game
  weighted 1 / (n - 1); state updated after each day, a target reads the state at the start of its day; RD grows by
  c = 12.8 per sqrt(day) off (back to 350 after about two years), floor 30. Variants: races only; races + trials at
  half weight. Features: rating, RD, games, rating - 2 RD.
- **Weekly solves** (the human, 2026-12-12): the solve for the week starting Monday M uses runs before M (2-year
  window, half-life 365 days) and serves every race of that week; a run earlier in the same week is not used.
  **Massey** (`massey`): (M + I) r = p over pairs met (M_ii = decayed meetings, M_ij = -weight, p_i = sum of weight
  x NFP difference); a second right-hand side on speed_par differences; scipy conjugate gradients. **Run ratings**
  (`lsq`, the human's design): runner + trap-on-the-day + sire + dam = target (seconds behind the winner, negated so
  higher is better; and the speed_par), damped least squares (damp 1), solved exactly since 2026-12-14 (normal equations,
  Jacobi-preconditioned CG to 1e-7; lsqr had stopped at 200 iterations, short of convergence); today's trap term = the window mean
  of the track x trap's day effects. Features: runner, sire, dam, trap and their total, for each target.
- **PageRank / Keener** (`prk`, 2026-12-14): same weekly pairs, window and half-life as Massey; a pair met with weight w
  gives the winner w (dead heat w / 2 each). PageRank: each runner passes its rating to those who beat it (damping
  0.85; never beaten: to all). Keener: Perron vector of h((S_ij + 1) / (S_ij + S_ji + 2)) / games_i with a small
  teleport. **Reported per game:** raw PageRank mostly counts meetings (within-race corr 0.72 with log meetings; 0.0007
  nats alone), so `prk__pagerank_pg` = log(PageRank / what its games give with coin-flip results, (1 - 0.85) /
  runners + 0.85 x games / all games): 0.035 alone, the best weekly solve. Keener's vector concentrates on a few
  runners on this uneven schedule (1% hold 63% of the mass, converged), so `prk__keener_pg` is weak (0.008).
- **Weekly solves run in parallel** (worker processes, `e5.WORKERS`; one process for short runs such as the harness;
  results identical, tested). Build: lsq 424 s (was 9,049 s), prk 269 s.
- **Daily short-decay Massey** (`massey_s`, 2026-12-24, store 0.7; ModelLab's legacy ports round 2, block 3): for each
  race day D, (M + 0.001 I) r = p over pairs of runners that took part in races of days [D - window, D): every
  earlier day, nothing of D (no weekly rule). Weights 0.5^((D - day) / hl): half-life 7 days with a 56-day window
  (`hl7d`), 90 days with 450 (`hl90d`). Right-hand sides: NFP differences (`nfp`) and E20's `behind_lnc` differences
  (`bhd`). Solved over the runners met in the window only (the rest are uncoupled and stay 0), Jacobi-preconditioned
  CG to 1e-6, centred over those runners; NULL for a runner not met; `meetings` = the decayed meetings (0 if none).
  Higher = worse finishing / further behind, as `massey`. A runner's rating moves when its past opponents run again,
  even if it has not (tested). Day blocks of 28 run in worker processes, each cold-started then warm-started day to
  day (same values to the CG tolerance, tested). Build 346 s. Settings as tested in `tools/legacy_ports2` (not
  tuned); the store's 2017-2019 values equal the research columns (correlation 1.0000000; max difference 0.004,
  where the research solves, unpreconditioned and capped at 300 iterations, had stopped short).

## Market (feat.mkt_m060, vsm; 2026-12-13; docs/PILOT.md step 6)
- `varlab.features.e6`, reading the exchange views only through `varlab.market`. Built for decision lead 60 s; a
  table per lead (`mkt_<point>`) if other leads are added.
- **Probabilities:** q = 2 / (back + lay) where both prices exist, else 1 / back or 1 / lay; normalised over the
  runners priced at that point (B7: a missing price is not a drifting dog). The place market is normalised to k
  places, k = the rounded sum of its raw q. Exacta: q per trap pair, normalised over the priced pairs; a trap's
  win = its row sum, top two = row + column sums.
- **`mkt_m060`** (today's race; rule 2, `market.current_filter(60)`): Betfair win mid / back / lay probabilities,
  log mid, spread ln(lay / back), rank, book (overround), ln matched, share of the money shown at the best prices,
  drift from m120 and m090 (positive = shortened), sd of ln p over m120 ... m060, place probability and place vs
  win, Betdaq mid and Betdaq vs Betfair, exacta-implied win and top two and exacta vs win. NULL where not priced.
- **`vsm`** (past races against their market; rule 1; price roles below): per past run with a Betfair win price at
  the **off** of its race: ln(p x priced runners), win residual (won - p), place residual (placed in the top k -
  place p at the off), NFP - the NFP of its market rank, all at the off; and the moves: steam ln p(m060) -
  ln p(m120), late money ln p(off) - ln p(m060), the whole move ln p(off) - ln p(m120). Decayed means shrunk to 0
  with k = 3: runner (365 days, all, 4 runs), trainer (120, 365 days); the runner's priced-run count and its last
  priced run's ln(p x n) and steam. (Store 0.4 and earlier compared a past result with its m060 price.)
- **`vsm_m060`** (store 0.5; the human, 2026-12-24: both published, the consumer chooses): the measures that depend on
  the reference price, against the past race's **60 s** price instead (a pre-off view of the past race, as stores 0.3-0.4
  computed `vsm`): `vsm60__rnr__{lnpn, res_win, res_place, nfp_vs_mkt}__{hl365d, all, hl4r}`,
  `vsm60__trn__{res_win, nfp_vs_mkt}__{hl120d, hl365d}`, the count and the last ln(p x n). No moves (they are in
  `vsm`). Likewise `vsm_scope_m060` (`vsmv60__*`) beside `vsm_scope`. On store 0.5's benchmark the four `vsm`
  columns it uses score about 0.0001 better at 60 s than at the off (`docs/BENCHMARK.md`).

## As-at rules (2026-12-11)
A variable for a run in race R on day D, built for a **decision lead** L (seconds before R's advertised off), may use:

1. **Past races: earlier days only.** Everything about races with `race_date < D` (results, times, weights,
   prices at every point). **Nothing from day D:** not earlier races at the same meeting, not that morning's trials.
   Results are taken to be known only the day after.
2. **The race itself:** its runners (trap, dog, trainer … as declared) and its own **exchange market** at or before
   the decision point, nothing else. See "Exchange market" below.

Results of R itself (position, times, distances, SP, comments, prize) never feed R's variables (`asat.RESULT_COLUMNS`).
SP is set at the off, so it can be a model target or baseline but never an input for the same race.

### Ordering within canon.event
`event_seq` and `event_ts` order the events, but they no longer define "earlier" (rule 1 uses `race_date`).
- `event_seq` is the dense rank of (`event_ts`, `race_id`); every runner in a race shares one value.
- **`event_ts`:**

  | Run type | `event_ts` |
  |---|---|
  | race with an off time | `off_datetime_utc` |
  | trial (no off time) | 00:00 UK local on the day, i.e. before that day's races |
  | race without an off time (467 races with runners, whole meetings; DATA_NOTES T1) | 23:00 UK local + `race_no` minutes, i.e. after the day's timed races; `event_ts_estimated = true` |

## Exchange market (DATA_NOTES B5–B8)
- **Reader:** `varlab.market` is the only code that reads DBLab's exchange views (`model.bf_price`, `bf_market`,
  `bf_exacta`, `race_bf`); a test enforces it. `contract.py` only checks them.
- **Snapshot points** (`config.BF_POINTS`): `m120` … `m015` = 120 … 15 s and `sched` = 0 s before the advertised off.
  Allowed decision leads are exactly these values. Each point uses the latest loop at or before it.
- **Current race at lead L** (`market.current_filter`): `point` in the points with seconds ≥ L, **and**
  `offset_s <= -L`, **and** `loop_secs >= L`. So at L = 60: m120 … m060; never m045 … sched.
  - **Never `off`:** it is after the advertised off (B8). **Never `model.race_bf`** for the current race: its `*_off`
    flags, `bf_off_*` and `*_n_priced` come from the whole log.
  - The contract check verifies on the data that no snapshot row uses a loop after its point (B7). Checked 11 Dec
    2026: 0 such rows in all three views.
- **Past races:** every point, `off` included, and `race_bf`, for `race_date < D`. For strict `off` prices use
  `race_bf.bf_off_basis = 'suspended'` (B8).
- **Price roles (the human, 2026-12-24).** Every price feature states which of three roles its price plays:
  1. **Tradable** (the race being predicted): the price at the decision lead, 60 s now (`mkt_m060`, the benchmark's
     Betfair baseline). A proxy for what is on offer when the bet is decided; never later.
  2. **Looking back** (a past race against its market: residuals, how fancied, market rank): the **off** price,
     `point = 'off'`, the market's last word before the race. Never the decision-lead price: it is not what the
     market finally thought, and a residual against it partly measures the last minute's money, not the dog. All
     off bases are used: where the log stopped before a suspension (`log_end`) the off price may be a little early,
     but it still beats m060 (winner log p, fully priced races, 2017-19: +0.0077 nats per race where suspended,
     +0.0096 at log_end).
  3. **Movement** (how a past race's price moved before the off): named points, e.g. m120 -> m060, m060 -> off.
  ModelLab's test on store 0.5 (2026-12-24, `ModelLab/reports/past_prices.md`): the off set beats the 60 s set
  by +0.0003 nats per race on the panel (3/3 years) and +0.0004 walk-forward (2/2); the 60 s set adds nothing over the
  off set (-0.0002 / -0.0005); the movement measures carry the off set's panel gain (+0.0006, 3/3).
  - Exchange prices only: the bookmaker SP is not mixed in (the human, 2026-12-24).
- **Functions:** `market.as_at(con, day, lead_s, race_ids)` gives what a variable may see (past + current up to L);
  `current_race`, `past` and `full` (harness only) are the parts.
- **`canon.market_<point>`** (`varlab.cli build-market --lead 60`): one row per runner (races only) with the current
  race's market exactly at lead L: Betfair win and place best back/lay with volumes, Betdaq win best back/lay, the
  Betfair win market's matched total, `bf_name_ok`. NULL where not priced: missing is not drifting (B7).
- **Known limits:**
  - DBLab keeps prices only for runners that ran (`ran`, `disqualified`, `dnf`), so a withdrawal after the
    decision point is excluded with hindsight. `name_ok` compares with the dog as raced (B6). Both rare.
  - A past day's prices are only as complete as DBLab's last `update --mode all` (B5).

## Testing every variable
- **Harness:** `varlab.asat.check(con, fn, "canon.event", race_ids, lead_s=None)` computes the variable twice for
  each target race:
  - from everything (all events, all market rows, including day D and R's later snapshots);
  - from what the rules allow: events of earlier days plus R's runners with results blanked, past market rows, and
    R's own market up to `lead_s` (none when `lead_s` is None).

  Any difference is a leak.
- **Function signature:** `fn(con, inputs, race_ids) -> rows`, each row starting `(race_id, runner_id, ...)`.
  `inputs` (`asat.Inputs`) names the tables to read: `events`, `price`, `market`, `exacta`, `race`. The function
  applies the rules itself (e.g. `h.race_date < t.race_date`); the harness checks it did.
- **Required:** every variable gets a harness test on synthetic data and on live dates, at each lead it is built for.

## Within-race transforms (feat.trf; 2026-12-13; docs/PILOT.md step 7)
- `varlab.features.e7` on the core subset `features/core_set.py` (chosen by `varlab.features.core.select`: screened
  gain >= 0.002, greedy by gain with within-race |corr| <= 0.85; tables shp, h2h and mkt_m060 left out as already
  field-relative). Re-run the selection only on purpose: the list is frozen so builds are reproducible.
- Field = the runners that took part (`canon.event` after Q0; store 0.8). Over the runners where x is known:
  `trf_rank__x` percentile (0 lowest, 1 highest, ties averaged, 0.5 if one known), `trf_dm__x` x - field mean,
  `trf_z__x` (x - mean) / sample sd (NULL if fewer than two known or sd 0). Missing x stays missing.
- As-at: the harness recomputes every core input with its own module from the truncated inputs, then transforms.

## Event rates and trainer form (feat.bayes_rates, bayes_trainer; 2026-12-15; prototype tools/bayes_form)
- `varlab.features.e11` (`br__*`): per dog and event, decayed actual (A) and expected (E) counts over race runs (2+
  took part) on earlier days, Gamma-Poisson shrunk: ae = (a + A) / (a + E), p = min(today's expected x ae, 0.995).
  Expected: 1 / runners (win), 3 / runners (top3); otherwise the 365-day track x distance x trap base rate before the
  day, shrunk to the track x distance and all-tracks rates. Events by capability: win, top3 (core); led_early
  (sectionals); 9 comment flags (comments); a missing group skips only its events (feat.skipped). Field share and rank
  over the field for win, top3, led_early, break_slow. a and half-life per event fitted on 2015-2016
  (`e11.fit`), kept as `e11.PARAMS`.
- `varlab.features.e12` (`btf__*`, conn.trainer): a filter per trainer on its runners' E9 surprises
  (z = (figure - mu) / sd_pred, E9 recomputed inside), t runs; and the trainer's wins against E9 p_win, shrunk as
  E11. No trainer: the prior. Settings fitted on 2015-2016 (`e12.fit`); refit when E9 is refitted.
- Value (2017-2019): together +0.0013 / +0.0009 (clogit / LightGBM) over Betfair + core + comments + E9 + E10, 3/3
  years (docs/STATUS.md).

## Change of circumstance (feat.circumstance; 2026-12-16; prototype tools/change)
- `varlab.features.e13` (`cc__*`, 27 features), from the dog's races and trials of earlier days plus what is declared
  for the race (track, distance, grade). Today's weight is a result and never an input: target rows carry no weight
  and `weight_kg` is an as-at result column (DECISIONS 2026-12-16). Reads E9's incoming rating (feat.bayes_speed), so
  it builds after E9.
- Grade (16): a numeric level per track x grade = decayed (365 d) mean incoming E9 rating of the runners in its
  races on earlier days, shrunk (10 races) to a prior: the track x letter level plus a slope per class number
  (A -0.546, B -0.570, D -1.042, P -0.670, S -0.596, else -0.55; fitted 2015-2016 on neighbouring classes at one
  track), itself shrunk (20) to the letter x class level over all tracks, par 100 when nothing is known. Features:
  level and evidence, step from the last race and the last 3 (all levels as at today), class-number step within a
  track and letter, rise / drop (|step| > 0.25), rating vs grade, track level (its A grades) and step, to / from open,
  type open / HP / hurdle / inter-track.
- Distance (7): ratio to the last race and to the usual (decayed), band (0 sprint .. 3 marathon: the track x
  distance's most common grade letter in 2014-2016, D 0, A / B 1, S 2, E / M 3; else < 350 / 560 / 750 m) and its
  step, runs and first time at the band, speed figure at the band against overall (shrunk n / (n + 3)).
- Weight (4, capability weights): earlier races and trials, 15-50 kg only (0 and typos are missing): last weight vs
  the decayed usual, step since the one before, slope over the last 5, s.d. over the last 10.
- Settings (`e13.SLOPES`, `e13.BANDS`) constants from `e13.fit`; refit when E9 is refitted. Not adopted (tools/change):
  trap move / zone, trainer spell, lap / hare and count of changes (no gain; trap hurt LightGBM).
- Grade levels alone add nothing over Betfair + E9 + E10 (the market and the rating already carry class); they add
  in LightGBM alongside distance and weight. Weight carries about two thirds of the gain. Owner changes wait for
  the owner data clean-up (valid only after May 2020).

## Legacy ports (feat.age_rnr, pace_rank, pace_hl7, beh_trn, beh_rnr, vsm_scope; 2026-12-23; E20)
Built on ModelLab's request (`ModelLab/docs/requests/VARLAB_legacy_ports.md`) and published whatever VarLab's own
check shows (the human, 2026-12-23). Each idea comes from VarLabLegacy's columns but is designed here; `varlab.features.e20`.
- **Age (`age_rnr`, capability runner_state):** `age__years` from the first of the birth month; `age__rank` 0.5
  youngest ... -0.5 oldest and `age__vs_med` (years) over the field; `age__debut` (today's age for a
  debut), `age__career` (days since the first race, 0 for a debut), `age__first_trk`, `age__first_trk_dst` (age at
  the first race at today's track / track and distance; NULL if none). Only races of earlier days count.
- **Pace in rank form (`pace_rank`):** per past race, 0.5 - (rank - 1) / (n - 1) over the runners with a capped time
  (a runner with no early time sits at meas.run's cap, 1.025 x the median, tied with any others there), ties
  averaged, fastest +0.5: `early_nr` on the capped early time, `late_nr` on the home section (capped finish -
  capped early). Field-size free. Decayed means (shrunk to 0, k = 3) for rnr, rnr_trk, rnr_grd over 7, 30, 120 days
  and 4 runs. `pace_hl7`: the runner's capped `early_rel` / `late_rel` at a 7-day half-life.
- **Capped metres behind (`beh_trn`, `beh_rnr`):** distance x (1 - fastest capped time / own capped time) from
  meas.run's capped times (a non-finisher at the cap), ln(1 + metres) minus the race mean (`behind_lnc`). Trainer
  and trainer x track over 7, 14, 30, 120 days; runner, runner x track, runner x track x distance over 30, 120, 365
  days and 4 runs.
- **Market surprise at finer scopes (`vsm_scope`, `vsmv__`):** per past race, won - the Betfair win mid probability
  at the off (looking back; normalised over the race; 60 s in store 0.3 and 0.4), only where the market is valid: every runner that took part priced, back book
  in [1, 1 + 0.02 n], lay book in [1 - 0.02 n, 1) (at the off it passes 93% of priced races in 2017, 99.5% in 2018-19; at 60 s 90% and 98%). Means shrunk
  to 0 with k = 10 (legacy's; not tuned: Betfair prices start in 2017, so no warm-up years) for trn_trk,
  trn_trk_dst, trn_trp, rnr_trk_dst and, with the same check, rnr and trn (beside vsm's unchecked ones); 365 days
  and no decay; the count of valid races per key. History starts cold in 2017, like vsm.
- Not built: the track-day adjustment (speed_par v2's projection allowance already corrects a meeting by its
  runners' incoming ratings); grade groups, the 3-year lookback, mixed price points, weight (the request's "not to
  port").

## Legacy ports, round 2 (feat.vsm_short, beh_trn_s, beh_rnr_s; 2026-12-24; E20)
Built on ModelLab's second request (`ModelLab/docs/requests/VARLAB_legacy_ports_2.md`, blocks 1 and 2) and published
whatever VarLab's check shows (the human). `varlab.features.e20`; sums come from E1's `Group.sums`.
- **Decayed sums (E1, `__sum__`):** E1's decayed mean is (X + k prior) / (W + k), X the decayed sum of the measure and
  W of the weights, so X = mean (W + k) - k prior. A sum grows with how often the key ran recently; the mean does not.
- **Market surprise at short decays (`vsm_short`, block 1):** `vsm_scope`'s per-race surprise (won - win mid
  probability at the off, valid markets only) for trn, trn_trp, trn_trk, trn_trk_dst at half-lives of 7, 14 and 30
  days: `res_win` (shrunk to 0, k = 10), `res_win_sum` (decayed sum, prior 0) and `n` (decayed count of valid races).
- **Metres behind (`beh_trn_s`, `beh_rnr_s`, block 2):** `behind_lnc` as in `beh_trn` / `beh_rnr`. Trainer and
  trainer x track as decayed sums only (7, 14, 30 days); runner, runner x track, runner x track x distance as decayed
  means at 7 and 14 days. The rank form of behind was not built: it reproduces NFP.
- **VarLab's check** (`tools/legacy_ports2/check.py`; LightGBM, gain in nats per race over step 6 + the 71 E20 ports,
  2017-2019; panel = leave one year out, walk-forward = 2018 from 2017 and 2019 from 2017-18): `vsm_short` -0.0005
  panel (2017 and 2019 worse), -0.0001 walk-forward; behind +0.0004 panel (2 of 3 years), +0.0007 walk-forward (2 of
  2, 95% interval above 0); both -0.0005 / +0.0003. Fit-to-fit noise in these LightGBM fits is about 0.0003.
- **Block 3 (matchups and ratings at short decays), tested, not built in this round:** `mup` at 7 and 30 days
  -0.0004 panel / +0.0007 walk-forward (the schemes disagree: not built). Daily Massey ratings over pairs on NFP and
  on behind differences, at a 7-day half-life (56-day window) and a 90-day one (450 days) (`tools/legacy_ports2/research.py`):
  +0.0003 panel (2 of 3) / +0.0009 walk-forward (2 of 2, interval above 0); both schemes gain: built as E5's
  `massey_s` (store 0.7, see Ratings). Block 4 (race quality at a track): not now.

## Weight (feat.wt_field, wt_change, wt_rel, wt_brd; 2026-12-25; E21)
Built on ModelLab's third request (`ModelLab/docs/requests/VARLAB_weight_ports.md`) and published whatever VarLab's
check shows (the human). `varlab.features.e21`; the decayed means and sums are E1 groups over the run rows with the
E21 measures (`e21.runs_sql`), the minima / maxima and the field forms are E21's own kernels.
- **Weights:** canon.event's screened weights only (Q1 18-45 kg, Q1b jumps; blank otherwise). Today's weight is a
  result and never read: the dog's weight is from its earlier days (races and trials).
- **Per-run measures (each from its own race):** `wt_delta`, kg change from the dog's previous weighing (races and
  trials); `wt_rel`, weight / the race's median weight - 1, and `fld_wt`, the race's median weight (races with 2+
  weighed runners that took part). Priors (2014-2016): +0.012 kg, +0.0044, 29.735 kg.
- **`wt_field` (11):** the dog's last weight and its 30-day decayed mean weight (not shrunk), each against today's
  field (the runners that take part): minus the other runners' mean, / the field median - 1, minus the other runners'
  mean weighted by 1 / |trap difference|, and rank (0.5 heaviest .. -0.5 lightest, ties averaged); NULL with fewer
  than 2 weights. Plus the two weights (kg) and the field median of the last weights.
- **`wt_change` (6):** `rnr_wt__wt_delta__{mean, sum}__{hl7d, hl30d, hl120d}` (races and trials).
- **`wt_rel` (16):** decayed means (120, 365 days, all) of `wt_rel` and `fld_wt` for runner and runner x distance;
  minimum and maximum `wt_rel` over all past races.
- **`wt_brd` (24):** the same for sire, sire x distance and dam (their offspring's past races).
- **VarLab's check** (`tools/weight_ports/check.py`; LightGBM over step 6 + the 71 E20 ports, as ModelLab measured the
  legacy theme): `wt_field` -0.0002 panel / -0.0003 walk-forward, `wt_change` -0.0002 / -0.0003, `wt_rel` -0.0003 /
  -0.0003, `wt_brd` +0.0001 / -0.0004, all four -0.0002 / -0.0003; every interval spans 0 (se about 0.00025; noise
  0.0003). No gain, as the earlier weight-against-the-field check (tools/weight, 2026-12-17) found; ModelLab's legacy
  weight theme gained +0.0009 / +0.0008 on VarLabLegacy store 0.2, so what carries it is not reproduced here.
