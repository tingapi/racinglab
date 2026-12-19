# Decisions

One dated line per decision, newest last.

- 2026-12-07: Project created, independent of all earlier work on this machine. Source of truth: local files only
  (location to be decided). No database, no `newcalc`, no legacy frames.
- 2026-12-09: Source of truth is DBLab's DuckDB (`E:\Claude\DBLab\data\gbgb.duckdb`), attached read-only; no
  copies of the data. This replaces "local files only / no database" for that one database. Read `model.*` only and
  check `model.contract` (version 1.x supported).
- 2026-12-09: Every variable is as-at the off: only races that went off before the race in question (ordered by
  `off_datetime_utc`, `race_id`; trials first on their day; earlier races at the same meeting count).
- 2026-12-09: Stage 1 = interface + attach + `base.event` + as-at test harness only. Gate: no variable work until the
  human approves the next stage.
- 2026-12-09: Support DBLab `model.contract` major 2 as well as 1. DBLab 2.0 replaced its Betfair views (LiveData
  source: `model.race_bf`, `model.bf_price`, new `model.bf_market` / `model.bf_exacta`); VarLab reads none of them.
- 2026-12-11: **As-at rule replaced (the human):** a past race's data (results, times, weights, prices, everything)
  is known only **from the day after** it ran. A variable for race R on day D uses races with `race_date < D`: no
  intra-day results, not earlier races at the same meeting, not that morning's trials. Supersedes the 2026-12-09
  "went off before R" rule; `event_seq` stays for ordering only.
- 2026-12-11: **Current-race market (the human):** VarLab may read DBLab's exchange views. For the race itself only
  its market (prices, volumes, matched amounts), and only from snapshots at or before the **decision point**, a lead
  L of 120 … 15 or 0 s before the advertised off: a feature set built for L = 60 never sees a snapshot with less than
  60 s to go. Never the `off` point and never `model.race_bf` for the current race. `varlab.market` is the only
  reader of the exchange views; the as-at harness checks both rules.
- 2026-12-11: Contract major 2 only (1.x has no exchange views). The contract check now also verifies on the data that
  no snapshot uses a loop after its point (DATA_NOTES B7), the guarantee the decision-point filter relies on.
- 2026-12-11: Scope of this step: interface + `base.market_<point>` (one row per runner at one lead). No features
  until P1 is approved.
- 2026-12-11: Features are built in the framework of `docs/FEATURE_FRAMEWORK.md` (the human's primer, guidance not
  rules), plus independent VarLab families marked [VarLab] there.
- 2026-12-11: Half-lives in days 14, 30, 60, 120, 365 and none; also in runs 2, 4, 8 and none, to compare (the human).
- 2026-12-11: Finish time bounded to [0.9, 1.015] x the race's median finisher time; no time -> 1.015 x median. Not
  driven by trouble comments (coverage not reliable) (the human).
- 2026-12-11: Crosses and their depth are chosen from the data (support, variation, added value on early years only),
  each cross shrunk toward its parents; method in FEATURE_FRAMEWORK 2a (the human).
- 2026-12-11: Track geometry to be sourced online by DBLab behind its contract (the human approved); request in
  `docs/requests/DBLAB_TRACK_GEOMETRY.md`, with a question on GBGB bend positions.
- 2026-12-12: P1 approved (the human): canonical schema, `dblab_gbgb` adapter, synthetic second source, engine,
  store and catalog, then families in the order of FEATURE_FRAMEWORK section 5, each family agreed before it is built.
- 2026-12-12: Canonical schema v0.1 (`docs/CANONICAL.md`): one wide `canon.event` row per entry; optional capability
  groups whose columns are NULL when not supplied; connections as role columns; source extras `x_*`, never read by
  features. Replaces `base.event`. Key `(source, race_id, runner_id)`.
- 2026-12-12: Run measures (`meas.run`) as proposed: NFP with dnf / disqualified = -0.5, finish time [0.9, 1.015] and
  early time [0.9, 1.025] x race medians, place = finishers' rank by published position (the human).
- 2026-12-12: Pilot of about 900 features across all families (`docs/PILOT.md`). Trials are a separate run type,
  never in race placing features. History from 2014; warm-up 2014-2016; selection years 2017-2019; 2020 on left for
  ModelLab (the human).
- 2026-12-12: Geometry: away time = distance - one lap (found in the data); lap length fitted from away times, the
  published lap used where within 5 m; fitted laps are track constants from all years (not form). Figures: as-at
  365-day pars, day allowance from the day's races, trial offsets from the warm-up years; going left out of the
  figure and today's going not used as a feature (may not be known before the off).
- 2026-12-12: Comments: the Valley Greyhounds / Towcester key (web fetch approved by the human) plus data variants;
  "x/y" = between bends x and y; (HT) = hand-timed (never a clean figure); (Handslip) = hand-slipped solo trial, left
  out of trial figures. Figures qualified by comments (the human's principle): clean, clean-race and traffic figures.
- 2026-12-12: Field-relative features use all declared runners of today's race and their stored as-at features; match-up
  uses opponents' ratings as at the meeting (the 'improves later' effect is left to the step 5 global ratings). Each step
  is screened three ways: alone, added to the figure base, added to SP + figure base (SP a benchmark only).
- 2026-12-12: The main screening benchmark is the Betfair win mid-price at the 60 s decision lead (`canon.market_m060`);
  bookmaker SP stays as a reference only (the human). Ratings (step 5) are re-solved weekly (Massey, run-rating least
  squares); a week's races use the previous solve; Glicko is sequential per race (the human approved weekly re-solves).
- 2026-12-13: Market features (step 6): built for the 60 s lead from today's snapshots m120 ... m060 only; past races are
  compared with their own m060 market (late money may use their 'off' point, rule 1). Missing prices stay NULL, never
  treated as a drift (B7); probabilities are normalised over the runners priced at that point.
- 2026-12-13: Transforms (step 7): the core subset is chosen from the data (top by one-feature gain, within-race
  |corr| <= 0.85, runner-level tables only) and frozen in features/core_set.py; transforms use all declared runners
  as the field (as step 4). Rank, minus the field mean and z-score for each core feature.
- 2026-12-13: Questions to revisit later recorded in FEATURE_FRAMEWORK section 6: grade groups, distance groups, owner cleanliness, half-lives in combination (the human).
- 2026-12-13: Cross search thresholds: support share >= 0.10 and median runs >= 1 (undecayed); variation tau2 / within-cell variance >= 0.005 (best measure); added value >= 0.0003 nats / race net; an anchor node is built only if all its anchor parents were kept; measures NFP, win, time_rel, figure, early_rel.
- 2026-12-13: Connection crosses (trainer, owner, sire, dam) use other dogs' runs only, half-lives in days only, and must add beyond the dog's own form (the human).
- 2026-12-14: Trainer x track kept by hand in the cross set (adds +0.0005 beyond the dog's form; fails variation narrowly) (the human).
- 2026-12-14: The speed figure 'fig' is renamed 'speed_par' everywhere (code, feature and table names, store, docs): 100 x day-adjusted par time / the dog's time, 100 = par, higher = faster. 'Figure' was ambiguous (the human). Lines above use the old name.
- 2026-12-14: E8 builds the cross set as six tables (xs_rnr, xs_trn, xs_own, xs_sir, xs_dam, xs_ctx): mean per chosen decay, offset from the shrink parent, run count; connection keys prefixed oth_ (other dogs' runs).
- 2026-12-14: Run-rating least squares solved exactly (normal equations + preconditioned CG) instead of lsqr capped at 200 iterations; weekly solves run in parallel worker processes.
- 2026-12-14: PageRank and Keener (table prk) on the Massey pairs, reported per game: PageRank against its coin-flip expectation for the runner's games; Keener against relative games. Raw versions dropped (they measure meetings, not ability).
- 2026-12-14: Fifth question to revisit added to FEATURE_FRAMEWORK section 6: weight values by the run count behind them (the human).
- 2026-12-14: Race shape computed for all races at once (e4._shape_values) instead of a Python loop per race; same values, the old loop kept as the test reference.
- 2026-12-14: Isolation exception, VarLab only (the human): read `E:\Claude\VariableFilter` code and docs, read-only, to rebuild its comment variables and Beyer speed rating from DBLab data for a comparison with VarLab's comment variables. No VariableFilter data, pickles, precomputed frames or old-database access; nothing copied verbatim; the rebuild lives in `VarLab/tools/compare_vf/`, outside `VarLab/src/`. Writes to VariableFilter stay denied. Every other component keeps full isolation from it.
- 2026-12-14: VariableFilter comparison (the human approved VF_SPEC section 7): VF's base model not rebuilt (both sets on VarLab bases); leave one year out within 2017-2019 (2020 on stays ModelLab's); VF's trouble-cost fit and shrinkage targets on 2014-2016; no par for a track x distance without an earlier year; REQUL variant not rebuilt; VF's figure compared both as its own forms and against speed_par in the same forms.
- 2026-12-14: speed_par version 2 (the human: carry out the three steps): keep VarLab's comment features; speed_par gets VF's projection allowance (meeting's other runners against their incoming 30-day-half-life ratings, >= 1.5 effective earlier runs, leave-one-out, shrunk to the old allowance with 12 pseudo-runs) and its clean-run rule (took part, not hand-timed / eased / stopped / lame / fell, within 12% of par; otherwise no figure). Ratio scale kept (log added nothing). The old figure stays as speed_par_v1. Chosen from the ingredient ablation in tools/speed_v2/variants.py.
- 2026-12-14: Trouble costs (varlab.trouble): 12 trouble types plus break and line terms, severity-weighted from cmt.token, fitted once on 2014-2016 clean runs (dog x quarter fixed effects, trap x track) into meas.trouble_cost. trouble_lost covers every run with a comment (as VF); speed_par_net = speed_par + coalesce(trouble_lost, 0). New table net_speed_par (8 features). build-comments fits the costs when meas.trouble_cost is missing.
- 2026-12-14: CLI order: build-speed-par = geometry, comments, speed_par; build-comments = comments, trouble fit, combine. E1 priors refreshed from the 2014-2016 version-2 build.
- 2026-12-14: DBLab build 36's track geometry has no `hare` column, so varlab.geometry fails; geo.* keeps the last good build and the version-2 rebuild ran the later steps directly. Why, and the fix on VarLab's side, are FEATURE_FRAMEWORK question 6 (the human).
- 2026-12-15: Bayesian speed rating prototyped in tools/bayes_speed (the human approved the plan): Kalman filter per dog with dog-specific noise, settings fitted on 2015-2016, race probabilities over the declared field from independent normal runs; pass mark = gain over Betfair + core + comments with intervals above 0 in both models and 3 of 3 years (met: +0.0013 / +0.0015).
- 2026-12-15: The Bayesian speed rating moves into src (the human): varlab.features.e9, table feat.bayes_speed (13 bys__ features: mu, sd_post, sd_noise, sd_pred, n_runs, p_win, log_p_win, p_top2, p_top3, p_beat_mean, p_beat_min, mu_rank, mu_gap), dog-specific noise only; its six settings are constants (e9.PARAMS) fitted on 2015-2016 by e9.fit(), like E1's priors, and refitted when speed_par changes.
- 2026-12-15: E9 race probabilities use a widened outcome spread sd_out = sqrt(lam^2 sd_pred^2 + tau^2), fitted by e9.fit_outcome() on 2015-2016 winners (the human: widen the spread): lam 1.97, tau 0 (a common race term does not help). Raw p_win calibrated; direct log score 0.0578 vs 0.0295 on the benchmark races. bys__sd_pred itself unchanged. Method write-up docs/BAYES_SPEED_METHOD.html (tools/bayes_speed/method_report.py).
- 2026-12-15: Trouble-aware E9 variants tested (the human): filtering speed_par_net (BN) beats the raw figure: direct 0.0610 vs 0.0578, BF+BN vs BF+BW +0.0008 / +0.0009, over BF + core + comments +0.0015 / +0.0020 vs +0.0013 / +0.0017; trouble-scaled noise (BT) helps less. e9 unchanged until the human decides.
- 2026-12-15: E9 filters the trouble-corrected figure coalesce(speed_par_net, speed_par) (the human: switch to BN); PARAMS and OUTCOME (lam 2.15) refitted on 2015-2016; feat.bayes_speed rebuilt.
- 2026-12-15: Bayesian early-pace rating prototyped in tools/bayes_early (the human approved the plan): E9's filter on early_speed_par with a trap allowance (track x distance x trap, 365 days before, shrunk 50) and clean runs (variant ct), P(lead) fitted on early leaders, trap-neighbour probabilities; passes the mark (+0.0012 / +0.0014 over Betfair + core + comments + E9, 3/3 years).
- 2026-12-15: The Bayesian early-pace rating moves into src (the human): variant ct as varlab.features.e10, table feat.bayes_early (17 bep__ features), capability sectionals; PARAMS / OUTCOME constants fitted on 2015-2016, refitted when early_speed_par, clean_run or the trap allowance change.
- 2026-12-15: Bayesian refinements tested in tools/bayes_refine (the human): heavy-tailed (t) early runs give a much better early-pace rating (early leader 0.381 vs 0.343 nats, lam calibrated) but little in the win model (+0.0002); informed priors for new dogs give nothing (the trials replace the prior before the first race) and are not adopted.
- 2026-12-15: E10 uses heavy-tailed (Student-t) early runs (the human: switch to heavy tails); PARAMS (nut 10.06) and OUTCOME (lam 1.071) refitted on 2015-2016; feat.bayes_early rebuilt. E9 keeps normal runs (not tested with t).
- 2026-12-15: Beaten dogs' times stay as published (winner + 0.08 s per length): scaling a length by the winner's or the dog's own speed made the E9 rating worse (winner score -0.0012, 3/3 years; tools/beaten_time, the human's question).
- 2026-12-15: E9 keeps normal runs: t runs improve the rating alone (+0.0010 / +0.0014) but not with Betfair (+0.0000 / +0.0002) or the full set (+0.0002 / 0.0000) (tools/bayes_refine variant st).
- 2026-12-15: Shrunk event rates and trainer form prototyped in tools/bayes_form (the human approved the plan): together +0.0013 / +0.0009 over Betfair + core + comments + E9 + E10, 3/3 years, interval above zero (pass); not in src yet.
- 2026-12-16: Event rates and trainer form move into src (the human): varlab.features.e11 (feat.bayes_rates, 56 br__) and e12 (feat.bayes_trainer, 7 btf__), settings fitted on 2015-2016 as constants; an entry with no trainer gets the prior and counts in the field.
- 2026-12-16: The joint pace + finish model (model 5, tools/bayes_joint) is not adopted: the joint rating adds +0.0007 / +0.0004 over Betfair + E9 + E10 but only +0.0001 / +0.0002 over the full set (interval spans zero); the first-bend crowding simulation adds nothing to fitted models.
- 2026-12-16: Today's weight is a result: not known to us until after the race, so never an input for the same race; weight_kg is to be added to the as-at result columns (the human).
- 2026-12-16: Owners and owner changes are only valid after May 2020 (the human); no owner-change features until the owner input data is cleaned up.
- 2026-12-16: E13 change of circumstance adopted into src (the human): varlab.features.e13 (feat.circumstance, 27 cc__: grade level, distance, weight from earlier days only); trap, trainer and track-change features not adopted; settings (class slopes, track x distance bands) fitted on 2014-2016 as constants.
- 2026-12-17: Race shape v2 (E14, tools/shape2: line vs draw, a fitted crowding index, gaps to the nearest early pace over the whole field) is not adopted: -0.0001 clogit / -0.0002 LightGBM over the full set + E13, no part adds anything; race shape is covered by E10 and E11.
- 2026-12-17: Field concentration (E15, tools/entropy: entropy, normalised entropy, Herfindahl, ratio to max from E9, E10 and Betfair m060, market vs E9 KL) is not adopted as model features (-0.0001 clogit / +0.0001 LightGBM over the full set + E13); cmp.entropy is kept as a conditioner for posterior uncertainty in betting (the human).
- 2026-12-17: Away par v2 (E16, tools/away: an early day allowance, a track-change variance term, first-bend features) is not adopted: -0.0000 clogit / +0.0002 LightGBM over the full set + E13 (intervals span zero), no gain in races with a runner new to the track; early_speed_par stays without a day allowance.
- 2026-12-17: Place strength (E17, tools/place: multi-success conditional logits for top 3 and bottom 2, a Thurstonian with a per-dog sigma) is not adopted into src: the top-3 / bottom-2 outcomes add nothing beyond a stacked win index (-0.0001 / -0.0001 on top of it); the LightGBM gain (+0.0028 over the full set + E13) is a stacked linear index, which a fit inside the fold matches (+0.0025), so it belongs in ModelLab as a cross-fitted stacking step; the Thurstonian is feasible but sigma adds little.
- 2026-12-17: Weight against the field (E18 check, tools/weight: own last weight level and the trap neighbours' and field's weights, from earlier days only) is not adopted and nothing is built: it predicts the comments' early trouble only slightly beyond pace, line and crowding (+0.00035 per run), and adds nothing to the finish over the full set + E13 (+0.0000 / +0.0001 own weight, -0.0001 / -0.0002 with neighbours and field); E13's weight changes stay as they are.
- 2026-12-18: Stacked indices round 2 (tools/stack2): segment indices (PLW with per-segment deviations by distance band and field strength, fitted on 2015-2016) and a learned recency index (last 10 runs) pass in clogit over PLW (+0.0009, +0.0004, 3/3) and together add +0.0018 clogit / +0.0034 LightGBM over the full set + E13; PLW's position in the field adds nothing; where they go (src as fixed indices or ModelLab's stacking) is open. Stacked indices per feature set and indices cross-fitted on the scoring panel are not used.
- 2026-12-18: Age (E19, tools/age) passes in clogit (+0.0005, 3/3) but not in LightGBM (+0.0003, interval touches zero); sex adds nothing; a refinement is pending (FEATURE_FRAMEWORK.md section 6 item 7) before any move to src.
- 2026-12-18: Exact second place (E17b, tools/place2: a stage-2 Plackett-Luce index, PLW x temperature + a deviation on PLW's inputs, fitted on 2015-2016) is kept for placings and forecasts, not the win model: +0.0235 per race for 2nd given the winner over Harville (+0.0104 beyond temperature) and +0.0075 beyond Betfair's prices with the same temperature, but nothing for the win (-0.0000 / -0.0001 over PLW); it joins the stacked indices of open question 8.
- 2026-12-18: Neural feature generator (tools/nn: run transformer + EMA long memory + embeddings, attention across the runners, win + lead / top-half / bottom-two heads, walk-forward networks by date) adds +0.0020 LightGBM walk-forward and +0.0022 / +0.0022 on the panel over the best set (Betfair + full set + E13 + PLW + SEG + REC), but cannot replace the hand-built features (Betfair + NN -0.0034 LightGBM against the full set + E13); a second seed changes scores by <= 0.0003; kept in cmp.nn as a ModelLab stacking candidate (open question 8); torch is an optional `nn` dependency for tools/nn only.
- 2026-12-18: The NN features are the 20 head columns only (probability, log, z, rank, gap for win / top half / bottom two / lead): the dog-vector PCs are fitted per fold and their signs flip between folds, which broke the conditional logit (corrects the EMA NN entry above). The GRU long memory (last 64 runs + career counts) replaces the EMAs: over the best set +0.0042 clogit / +0.0038 LightGBM on the panel and +0.0039 / +0.0035 walk-forward, every year, +0.0016 over the EMA version; Betfair + GRU NN about matches the full set + E13. Kept in cmp.nn_gru for ModelLab's stacking step (open question 8).
- 2026-12-19: Optimal report's open points: PLW, SEG and REC stay fitted once on 2015-2016 (refits on later years, expanding or rolling, add nothing in the final model); the network is built from at least two seeds, averaged (one seed moves the final model by up to 0.0017); the top-3 Plackett-Luce loss is dropped (no win gain; E17b covers placings); the trainer embedding adds nothing (the S6 trainer caveat is immaterial); the recommended network drops the dog embedding and averages two seeds (gru_nodog2s): over BEST+NNH +0.0025 clogit / +0.0018 LightGBM on the panel against the current network (3/3), +0.0020 / +0.0017 against its own 2-seed average; the final model (every catalog feature, LightGBM) rises to 0.1703 on the panel (+0.0019, 3/3) and 0.1696 walk-forward (+0.0020).
