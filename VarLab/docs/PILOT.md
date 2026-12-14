# Pilot feature set (proposal, 2026-12-12)

About 900 features covering every family in `FEATURE_FRAMEWORK.md`, built to prove the engines, store and catalog
and to give ModelLab a first broad set. The data-driven cross search (FEATURE_FRAMEWORK 2a) widens it afterwards.
Counts are approximate. Targets are race entries (about 4.07M rows); trials are inputs only.

## Timeframe (agreed 2026-12-12)

- **History:** all of DBLab, 6 Jan 2014 to the latest day; every feature as-at its own race day.
- **Features computed** for every race entry 2014 - 2026.
- **Warm-up 2014 - 2016:** history only, never used to judge or fit. Share of race runs whose dog was already running
  when the data starts: 2014 79%, 2015 37%, 2016 12%, 2017 2%, 2018 on about 0%. The exchange data also starts in
  2017 (50% of runners priced at m060, 91% by 2026).
- **Selection years 2017 - 2019:** pilot signal checks and the cross search look at these only. 2020 on is left
  untouched for ModelLab's walk-forward evaluation (2020 is short: the lockdown gap).
- **Long careers:** trainer, sire and dam features without decay count from 2014 and never fully warm up; the
  catalog marks them "since 2014". Prefer their decayed versions.
- **Priors** for shrinkage are fixed from the warm-up years (2014 - 2016), so they hold no information from the
  selection or evaluation years.

## Trials (guidance agreed with the human 2026-12-12)

Trials are a **separate run type**: 36% are solo, 18% have two runners, 44% three; a dog runs a median of 8, three
before its first race.
- **Never mixed into race placing features** (NFP, win, place rates).
- **Speed:** trial speed vs par as their own features, with a trial-to-race offset estimated from the data (a dog's
  trial speed_par against its next race speed_par).
- **Trial placing:** only trials with 3+ runners, as separate trial features.
- **Timing:** days since last trial, trials since last race, trials before the first race, first race after trials.
- Debutants have trial features only; that is where they matter most.

## Engines

| Engine | What | Families |
|---|---|---|
| E1 aggregates | numba kernel: one pass per key in date order, decayed sums by half-life in days or runs; as-at by construction (a day's runs enter only after the day) | historic, days since, last run, delta, consistency, connections, context |
| E2 speed vs par | as-at par time per track × distance (rolling, trimmed), daily track variant (the Day roll-up), going; a speed_par per run | speed ratings; then fed back through E1 |
| E3 comments | tokenise `comment_raw` (split, normalise spelling variants, attach bend numbers: `Crd1` -> crowded@1); a per-run token table; run style (rails / middle / wide, early pace) as-at | trouble, run style; feeds race shape |
| E4 field | joins on today's field and past opponents | head to head, match-up, race shape |
| E5 ratings | sequential Elo / Glicko (daily update, level + sigma); Massey and run-rating least squares re-solved periodically on all prior days | ratings |
| E6 market | current race up to the lead (via `varlab.market`); past races' market against results | market, vs the market |
| T transforms | within-race rank, difference from the field mean, z-score, on a core subset | transforms |

## Families and counts

**Keys used in E1** (all "past runs matching today's race"): runner; runner × track; runner × track × distance;
runner × trap; runner × grade; trainer; trainer × track; sire; dam; track × distance × trap (context).
**Decays:** days 30, 120, 365, none; runs 4 (a subset; the full agreed sets come with the cross search).

| Family | Features | Examples | ~n |
|---|---|---|---|
| historic (runner, races) | NFP, win, top 3, time_rel, early_rel, late_rel, pos_gain, behind_s × 5 keys × 5 decays, weighted mean; plus effective count per key × decay | runner × track NFP, half-life 120 d | 225 |
| historic (speed vs par) | race speed_par mean, max, last-3 mean × 4 keys × 3 decays | best speed_par at track × distance, 365 d | 40 |
| trials | trial speed_par mean / best (60, 365 d), trial NFP (3+ runners), counts, days since, trials since last race, first race flag | | 20 |
| days since | last run, race, trial, win, run at track, at distance, at trap, best speed_par at distance | | 10 |
| last run | last 1 / 2 / 3: NFP, place, time_rel, early_rel, pos_gain, behind_s, capped (no-time / slow), trap, grade, distance; same track / distance / grade as today | | 40 |
| delta | short minus long decay (30 d vs 365 d; 4 runs vs all) for NFP, speed_par, early_rel, late_rel; mean gap between runs, last 3 vs earlier | | 25 |
| consistency | weighted sd of NFP, speed_par, early_rel (120, 365 d); share of runs capped slow; share of top-3 | | 15 |
| change events | new trainer since last run, first time at track / distance / grade / hurdles, grade up / down (grade order learnt per track from speed_par), back from season, layoff band | | 15 |
| connections | trainer, trainer × track, sire, dam: win, NFP, speed_par (30, 120, 365 d), counts; trainer's recent strike rate (14 d) | | 60 |
| context | track × distance × trap win rate and NFP (365 d, none); trap × run style | | 10 |
| speed ratings | speed_par per run, par, track variant; runner speed_par features above use it | | (in historic) |
| comments / trouble | share of runs with trouble at bend 1 / later / any (crowded, baulked, checked, fell), clear-run share, trouble-adjusted NFP, last-run trouble | | 30 |
| run style [VarLab] | rails / middle / wide shares, early-pace class, as-at | | 10 |
| race shape [VarLab] | today's field: my expected early rank from early_rel; neighbours' early pace and style; predicted crowding (wide runner inside a railer, …); field pace pressure | | 25 |
| head to head | past meetings with today's opponents: count, wins, mean NFP difference, decayed | | 10 |
| match-up | mean speed_par / rating of opponents faced, beaten, beaten by (as now) | | 15 |
| ratings | Elo level and sigma (races; races + trials), Massey (NFP), run rating (behind_s target) | | 10 |
| market | current race at lead 60: normalised win probability (mid, back, lay), log, spread, place-market probability, matched share, drift m120 -> lead, exacta-implied win and place | | 25 |
| vs the market [VarLab] | past races: mean (result - market probability) per runner and trainer, past drift / steam | | 10 |
| transforms | rank, difference from field mean, z-score of about 80 core features | | 240 |
| **total** | | | **~ 900** |

## Store and catalog

- One table per family in `outputs/varlab.duckdb` (schema `feat`), keyed `(source, race_id, runner_id)`, FLOAT /
  REAL values; a `features.catalog` table: name, family, spec, capabilities, coverage, created.
- Names from the spec, e.g. `rnr.trk.nfp.mean.hl120d`, `trn.win.mean.hl30d`, `mkt.win_prob.mid.m060`.
- Market features are built per decision lead (L = 60 first).
- Every family passes the as-at harness on the synthetic sources and live dates before it is stored.

## Order

1. E1 + store + catalog with historic, days since, last run, delta, consistency, connections, context.
2. E2 speed vs par, then the speed_par-based and trial features.
3. E3 comments, run style, trouble.
4. E4 head to head, match-up, race shape.
5. E5 ratings. 6. E6 market. 7. Transforms.

Each step ends with a short report (coverage, a quick within-race check of signal) before the next.
