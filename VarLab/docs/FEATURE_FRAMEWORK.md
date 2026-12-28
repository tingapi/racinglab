# Feature framework

The framework VarLab builds its features in. Recorded 2026-12-11 from the human's primer, which drew on several
years of building features for a global win-probability model across horse, harness and greyhound racing (about 18k
features). **[primer]** marks the human's framework; it is guidance, not hard rules. **[VarLab]** marks VarLab's own
additions, which the human asked for: features and families developed independently. **Open** marks questions still to
answer.

The goal: a large feature set, built as-at (`VARIABLE_NOTES.md`), feeding first a win model, then a place model
(conditional logit, gradient boosting, …), in ModelLab.

## 1. Dimensions

A feature is a **measure** over a **key** of one or more dimensions, with **attributes** (section 3).

| Kind | Dimensions | Source |
|---|---|---|
| Who | runner, trainer, owner, breeder, sire, dam, jockey / driver | [primer] |
| Where / what | track, distance (or distance group), grade (or grade group), trap | [primer] |
| Roll-up | Day: groups runs to form a reference (e.g. best speed that day at that track and distance) | [primer] |
| Who / what | run style (railer / middle / wide, early-paced or not), derived as-at from past comments and sectionals | [VarLab] |
| Where / what | race type (flat / hurdle; sprint / middle / stayer), session (morning / afternoon / evening), field size, going band | [VarLab] |
| Runner state | age band, sex, season status | [VarLab] |
| Roll-up | Week, month / season (track-speed drift) | [VarLab] |

**Crossing.** Dimensions are crossed (e.g. runner × track × trap × distance), but only in logical groups, not n × n:
- [primer] never cross A with B where A determines B (runner × dam, runner × sire, runner × breeder);
- [VarLab] "determines" means for all time: runner × trainer is meaningful because dogs change trainer.

**Availability in DBLab's contract now:** runner, trainer, owner (`owner_group_id`), sire, dam, track, distance,
grade (`class_raw`), trap, going. No breeder, no jockey (greyhounds). In the canonical schema, people are role-tagged
connections, so jockey and driver slot in for later sources. Grades and distances are track-specific in GBGB.

**Crosses:** chosen by data, section 2a.

**Open:** whether
grade / distance groups were cross-track; whether Day roll-ups are only for normalising or also features; whether to ask
DBLab about a breeder field.

## 2. Families

| Kind | Family | What | Source |
|---|---|---|---|
| A. Aggregate over a key | historic | counts, max, min, means over past runs, often recency-weighted (e.g. a runner's average speed at this distance) | [primer] |
| | days since | time since an event (ran this distance, set a personal best here …) | [primer] |
| | last run | what happened last time out (fell, led, won …) | [primer] |
| | delta | how a metric is changing (gaps between runs shortening; last-X m/s rising) | [primer] |
| | speed ratings | Beyer-like: performance adjusted for the track and conditions on the day (par times, daily track variant) | [primer] |
| | consistency | spread and skew of a runner's measures, how often it runs to its best | [VarLab] |
| | change events | first run for a new trainer, first at track / distance / hurdles, up or down in grade, back from season or layoff | [VarLab] |
| | trouble / hidden form | comment-coded interference, and performance adjusted for it | [VarLab] |
| | vs the market | past results against the dog's own past pre-race market probability; past drift and steam; same for trainers | [VarLab] |
| B. Field-relative | match-up | quality of the competitors I faced, beat or lost to (e.g. average personal best of dogs I beat at this distance) | [primer] |
| | head to head | my past results against today's opponents | [primer] |
| | race shape | today's first bend from each runner's run style and trap: crowding risk, clear run, neighbours' pace | [VarLab] |
| C. Global solves | run ratings | sparse least squares: runner + trap + sire + dam = target, one row per run; targets: metres behind, pre-race win probability, post-race speed rating | [primer] |
| | match-up ratings | Massey-type: n_i r_i − Σ_j c_ij r_j = Σ NFP_i − Σ NFP_j over shared races; Laplacian, needs a constraint (e.g. sum 0 per connected group) | [primer] |
| | PageRank ratings | Markov / Keener-type ranking from NFP given up between dogs; teleport vector, dangling-node handling (Langville & Meyer) | [primer] |
| | sequential ratings | Elo / Glicko / TrueSkill-type, updated daily; level plus uncertainty σ | [VarLab] |
| D. Market | current market | the race's own exchange market up to the decision lead (e.g. log mid-price normalised win probability; liquidity) | [primer] |
| | exacta-implied | place probability and strength implied by the current exacta market | [VarLab] |
| Transform | within-race | any feature as rank in the field, difference from the field mean, z-score in the race | [VarLab] |

**Inputs to note:** comments carry value directly and as adjusters of other features [primer]. Sectionals show early
and late pace [primer]. Mid-race position against final position gives runners passed / passed by late on [primer].
DBLab has one early `sectional` split and `comment_raw`; bend positions only as far as the comments encode them
("Led3", "Crd1" …).

**Comments: a fresh approach** (human, 2026-12-11): the earlier findings are not available; VarLab designs comment
features independently [VarLab].

**In-running positions** [primer]: use them wherever a source has them. UK greyhounds (GBGB) have only two clocks: the
**away time** (`sectional`, first time the dog crosses the finish line) and the **finish time** (last crossing). The
distance to the first crossing is fixed per track × distance, so away times compare only within track × distance.
Comments may encode some positions at bends (e.g. "Led3"); whether GBGB's raw data has bend positions is a question
for DBLab (VarLab reads `model.*` only).

**Track geometry** [primer: not available to the human before, to consider strongly]: circumference, bend severity
(radius, banking), run to the first bend. Not in DBLab. Two routes:
- sourced: a curated per-track table (track websites, GBGB track pages …), loaded by DBLab behind its contract
  (needs the human's approval for a network source);
- inferred [VarLab]: estimate geometry from the data itself: the standard distances each track runs (their gaps
  suggest the lap length), trap bias by track × distance, and time lost per metre against straighter tracks.
Both feed a dimension (bend severity band) and crosses with trap and run style.

**Open:** whether run ratings' trap is per track × day × trap; whether global solves were re-fitted daily on all prior
history or periodically, and with decay or a window; whether match-up opponents' quality is as it stood at the meeting
or as it stands now; whether GBGB publishes bend positions (a DBLab request); what was learned about comments before
(not available to this chat: please restate).

## 2a. Choosing crosses and depth [VarLab] (agreed 2026-12-11)

Before, crosses were chosen by hand and depth (up to 4 for runners) was set by compute, not by data [primer]. VarLab
chooses them from the data instead.

1. **A lattice, searched level by level.** Each cross is a node; its parents are the crosses one dimension shorter
   (runner × track × trap has parents runner × track, runner × trap, track × trap). Start at depth 1; a child at
   depth k+1 is built and kept only if it passes all three:

   | Check | Question | How |
   |---|---|---|
   | Support | Is there enough history as-at? | Typical decay-weighted count of prior runs behind the value at decision time; share of runners with any |
   | Variation | Do the cells really differ from the parent? | Random-effects variance of the cells' offsets from the parent (method of moments); about 0 means noise |
   | Added value | Does it predict beyond its parents? | Within-race conditional logit, parents plus child, likelihood gain; on the selection years only |

   Depth is decided per branch: runner × track may justify depth 4, sire × distance stop at 2. Ceiling: depth 4 to
   start, raised if a branch at 4 still passes.
2. **Shrink each cross toward its parent.** A cross's value is its own history pulled toward the parent's value, with
   the pull fading as its decay-weighted count grows. Deep crosses then degrade to their parents when sparse instead
   of being empty or noisy. The offset from the parent (e.g. how much better this dog is at this track than overall)
   is a feature in its own right.
3. **Where explicit crosses matter.** Entity-anchored crosses (runner, trainer, sire … × context) cannot be built by a
   model from lower-level inputs, so compute goes there. Pure context crosses (track × distance × trap bias) have few
   cells: build them all; a GBM can also find those interactions.
4. **No selection leakage.** Crosses are chosen on the early years only (the selection period); ModelLab evaluates on
   later years. The chosen set and its selection period go into `features.catalog`.

Split of work: VarLab builds the candidates up to the ceiling, the support and variation screens and the quick
added-value screen; ModelLab does the full assessment on later years.

## 3. Attributes

| Attribute | Meaning | Source |
|---|---|---|
| Half-life decay | recency weighting by half-life, not uniform windows or hard cut-offs; half-lives in **days** | [primer] |
| Decay unit | half-life in **days** (default) or in **runs**; the engine supports both, ModelLab compares them. Runs adapt to how often a dog races; days capture fitness and time away. Never tested before (human, 2026-12-11) | [VarLab] |
| Bounds / floors | per-run limits so a slip, bump or fall doesn't define a dog (a 10 m/s run is a fall, not the dog's speed); for speed, NFP, lengths, ratings | [primer] |
| Trouble treatment | per-run adjustment, down-weighting or exclusion from comment tokens | [primer] / [VarLab] |
| Minimum count / shrinkage | small samples pulled toward a prior | [VarLab] |

[VarLab] Bounds and trouble treatment are applied once per run, in a run-measures layer, before any family aggregates,
so every family uses the same cleaned measures.

**NFP** (normalised finishing position) [primer]: bounded −0.5 … +0.5, runner-count agnostic. VarLab's reading, to
confirm: NFP = 0.5 − (position − 1) / (runners − 1), winner +0.5; dead heats take the average of the tied places;
non-finishers −0.5.

**Finish-time bound** [primer] (agreed 2026-12-11): each runner's time is clipped to the race's median finisher time m:
`cap_time = min(max(time, 0.9 m), 1.015 m)`; a runner with no time (fell, did not finish) gets `1.015 m`; no bound
(NULL) where the race has no median. Speeds and time ratings use `cap_time`. Trouble comments are **not** used to
bound, because their coverage can't be trusted: a run without a trouble comment may still have been impeded. Comments
stay inputs to their own features.

**Half-life sets** (agreed 2026-12-11): days 14, 30, 60, 120, 365 and no decay; runs 2, 4, 8 and no decay.

**Early-time bound** (agreed 2026-12-12): [0.9, 1.025] x the race's median early time, the upper bound matched to the
finish rule's share capped (6.6% of finishers); early times spread about twice as wide (IQR 0.017 vs 0.009).
Beaten lengths are replaced by `behind_s` from capped times. Measures in `VARIABLE_NOTES.md` (meas.run).

**Was open:** whether the same median-relative bound applies to the early split and beaten lengths (VarLab proposal: yes, with
bounds fitted the same way).

## 4. Principles (from the primer)

1. Recency by half-life, not hard windows.
2. Don't over-penalise a dog for one bad run: bound measures, and use comments to tell trouble from form.
3. Judge performance against the conditions of the day (speed ratings, Day roll-ups).
4. Look at who a dog ran against, not only how it finished (match-up, head to head, global ratings).
5. Comments, sectionals and in-running positions are under-used: mine them, and use them to adjust other features.
6. Breadth: many features across families and dimensions; the model selects.
7. [VarLab] Everything as-at (`VARIABLE_NOTES.md`), every feature through the harness; source-agnostic features on
   canonical columns.

## 5. Build order (proposal, to agree)

1. **Run-measures layer:** per run NFP, speed (m/s), floored speed, beaten lengths (bounded), early split and late
   pace, comment tokens with bend numbers, trouble flags, run style.
2. **Aggregate generator (kind A):** measure × key × half-life × aggregate, crossed per the rules in section 1:
   historic, days since, last run, delta.
3. **Speed ratings:** par times per track × distance, daily variant (Day roll-up), going.
4. **Field-relative (kind B):** match-up, head to head, race shape.
5. **Global solves (kind C):** run ratings, Massey, PageRank, sequential ratings.
6. **Market (kind D)** and within-race transforms.

## 6. Questions to revisit (the human, 2026-12-13)

2026-12-27 (the human): items 1, 2, 4 and 5 are to be tested (docs/PLAN_GROUPS.md, tools/groups/), item 1 with
a bespoke grade from the line-up too; item 3 closed: `owner_id` kept as it is.
2026-12-28: items 1, 2, 4 and 5 closed: tested (docs/PLAN_GROUPS.md), nothing beats the current settings.

To take up when the flow reaches a natural point for each (noted during the cross search, 2a):

1. **Grade groups:** do grades need grouping (grade_raw is per track: A1 at one track is not A1 at another) to show
   more meaningful effects and trends? Natural point: before the next cross search or the grade-change features.
2. **Distance groups:** do distances need grouping (sprint / standard / middle / stayer, or the existing dist_band)
   to show more meaningful effects and trends? Same point.
3. **Owners:** is owner_id clean (one owner per dog), or can it hold messy human-name combinations, e.g. syndicates
   or partnerships, that split or merge the same owner? Check before owner features are relied on.
4. **Half-lives in combination:** examine several half-lives of the same variable together (e.g. NFP at 7 days
   with NFP at 365 days, recent against long-term form), beyond the current delta features and the second decay
   the cross search allows. Natural point: the stage-2 half-life search or ModelLab's assessment.
5. **Weight by run count:** give more weight to values backed by more runs: a historic NFP of 0.5 from one run
   looks excellent but probably is not; from 100 runs it is significant. Now: every decayed mean is shrunk toward
   its parent or a warm-up prior with a pseudo-count of 3 runs (one run of 0.5 gives (0.5 + 3 x 0) / 4 = 0.125), and
   counts are published (`*__run__n__*`). Open: whether k = 3 is right per measure (fit it, e.g. empirical Bayes),
   and whether models should also see the reliability explicitly (count, standard error, mean x count
   interactions). Natural point: the next feature-tuning pass or ModelLab's assessment (the human, 2026-12-14).
6. **DBLab's track-geometry change: closed 2026-12-21 (fixed and rebuilt, store 0.2).** Not a DBLab defect: DBLab
   publishes the hare in its own view, `model.track_hare` (`hare_side`, DATA_NOTES G3, contract 2.1; every track has
   a row), and VarLab read a `hare` column from `model.track_geometry`, where earlier builds had it (DBLab moved it).
   `varlab.geometry` now joins `track_hare` (test: tests/test_geometry.py). The hare is now set for the races at the
   10 tracks without a geometry row too (731,603 outside, 8,261 inside at Valley, low confidence), so the two core
   features on the hare key (`rnr_hare__speed_par__mean__hl365d`, `rnr_hare__nfp__mean__hl365d`) measure hare side
   everywhere instead of form at the 19 tracks with geometry. Rebuilt with the whole store from DBLab build 45
   (store 0.2): about 70% of 2017-2019 rows changed in those features; the benchmark moved by at most 0.0001 a step
   (conditional logit) on the common races (docs/BENCHMARK.md section 8).
7. **Age refinement (E19): closed 2026-12-21, clogit only; age is left to ModelLab.** 2026-12-23: age is published after all, in store 0.3 (`feat.age_rnr`, E20), on ModelLab's request (the human's exception, `docs/DECISIONS.md`). The refinement (tools/age
   --refine: months past 36, the curve around the peak, ln days since the last run, age x layoff, age x distance)
   adds nothing to the age set: +0.0000 clogit, +0.0000 LightGBM (-0.0005 to +0.0005); age + layoff alone +0.0001
   LightGBM (-0.0003 to +0.0006). Over the full set + E13 the age set stays +0.0005 clogit (3/3) and +0.0003 to
   +0.0005 LightGBM with the interval touching zero, so age does not go to src (the human's rule, 2026-12-17).
   An older dog does not pay more for a break, so an age- or layoff-dependent drift in E9 is not worth building.
8. **Stacked indices: closed 2026-12-27 in ModelLab's favour (the human).** PLW, SEG, REC, place2 and the GRU
   network are ModelLab's (roadmap phase C); VarLab publishes their inputs (`meas.feat`, `meas.speed_par`, and the
   GRU lag inputs if ModelLab asks), and its `tools/` copies retire once ModelLab reproduces the optimal-model
   ladder. The question as it stood: **src or ModelLab?** E17's win index PLW (a conditional logit on 374 form features, fitted on
   2015-2016, frozen) and its round 2 developments, segment indices and a learned recency index (tools/place,
   tools/stack2), add +0.0018 clogit / +0.0034 LightGBM over the full set + E13. They are not in src. Options:
   - **src** (e.g. feat.stack): fixed indices with frozen 2015-2016 weights, published like any feature; as-at
     by construction, simple to consume. But they are fitted win models, not measurements; frozen weights age
     as the years move on (2020 onward is further from 2015-2016), and refitting them means choosing training
     windows, which is ModelLab's job.
   - **ModelLab**: a stacking step in each training run, fitted on all resulted races of years before the
     training window (rolling, as PLW; not cross-fitted inside the fold: the probe showed that costs -0.0009 in
     clogit), feeding LightGBM and clogit.
   - **Recommendation (Claude):** ModelLab owns the indices; VarLab publishes their inputs. VarLab would add to src
     what ModelLab cannot easily make: the last-10-runs lag table (the recency index's 100 as-at columns) and a
     segment key (distance band x field-strength tier), with tools/place and tools/stack2 as the reference
     recipe and their scores as the target to reproduce. Until ModelLab exists, cmp.place and stack2 stay for
     comparison.
   The same applies to E17b's second-place index (tools/place2: Harville with a temperature and a placer
   deviation; +0.0235 per race for 2nd given the winner, +0.0075 beyond Betfair; no value for the win), whose use
   is pricing places and forecasts: a ModelLab and betting input.
   And to the neural feature generator (tools/nn, cmp.nn_gru, GRU long memory, the 20 head features: +0.0042 clogit
   / +0.0038 LightGBM per race over PLW + SEG + REC on the panel, +0.0039 / +0.0035 walk-forward): a fitted network
   retrained by date, so a ModelLab stacking step, with the run and GRU inputs (tools/nn/data.py) as the recipe.
   Natural point: before ModelLab's first model build, or if fixed indices are wanted in the store sooner (the
   human, 2026-12-18).
