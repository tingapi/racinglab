# VariableFilter comment method: spec for the rebuild

Read 2026-12-14 from `E:\Claude\VariableFilter` code and docs only (`comments/README.md`, `cfg.py`, `extract.py`,
`lexicon.py`, `parse.py`, `speed.py`, `impact.py`, `features.py`, `evaluate_cm.py`, `leak_audit.py`;
`evaluate.GBM_PARAMS`, `gbm_check.softmax_obj`). No VF data, models or outputs were opened. Exception: root and VarLab
`docs/DECISIONS.md`, 2026-12-14. VF is called "VF" below; its default variant is `B_proj`.

## 1. Data VF used, and the DBLab equivalent

| VF (old database `ukghdb_master`, UK, 2014-2025) | DBLab via VarLab `canon.event` | Note |
|---|---|---|
| `ru_rn_comment` | `comment_raw` | Same GBGB shorthand (e.g. `SAw,Crd1`); VF upper-cases it |
| `ru_secondstofinish` | `finish_time_s` | |
| `ra_distance`, `tr_csr_trackid` | `distance_m`, `venue_id` | |
| `ra_racegrade` | `grade_raw` | |
| `ra_going` (numeric) | `going_value` (numeric, 15% null) | VF fits its own slope on going, so the scale need not match |
| `me_csr_meetingid` | `meeting_id` | |
| `ru_startingtrap`, `ru_finishingposition` | `start_pos`, `finish_pos` | |
| `ra_is_barrier_trial`, invalid flags | `race_kind = 'race'`, `entry_status` | VarLab uses races only |

All the fields are present. The data differs only in the source (DBLab's cleaning against the old database's), so
VF's method is rebuilt on DBLab and both sets are measured on the same rows.

## 2. Comment parsing (VF C1)

- A hand-built lexicon of stems by family: **break** (qaw, saw, modaway, msdbrk, ep, lckep, upwithtrap, swv, pkd,
  turnedintrap), **line** (rails, mid, wide), **interference** (crd, bmp, blk, baulk, ck, fcdw, struck, awk, hit,
  stb, fell, ko, hitrls, imp, mvdoff, clipped, slipped), **clear** (clr, snclr, msdtbl, drewclr), **shape** (ald, snld,
  led, second, handy, disp, chl, ranon, finwell, wonwell, hldon, evch, styd, cmag, outpaced, caught, nvshw, gngwell,
  dint, faded, green, disq), **health** (eased, stopped, lame).
- **Severity prefixes** as multipliers: very badly x3, badly x2, very x2, slightly x0.5 (also as a trailing word).
- **Locations** mapped to phases: 1 start / run-up, 2 first bends (bend 1, 2, 1/4, early), 3 later bends, 4 run-in /
  line / late, 0 unknown. A location attaches to the events still waiting for one; never across a comma.
- **Flags** in brackets: hand-timed, track record, handslip, requalify, other.
- Per run: break sums, interference by type and by phase (severity split over phases), line start and end (0 rails,
  1 mid, 2 wide, 3 very wide), shape outcomes, led early / late, health, flags, unparsed character count.
- A single regex scanner over the whole comment, longest alternatives first.

## 3. Speed figure, "Beyer-style" (VF C2, variant proj)

Per year Y, using earlier years only:
- `r = ln(time) - ln(par)`; par = recency-weighted yearly median clean time per track x distance (weights halve every
  2 years); a track-distance first seen in Y uses Y's own median.
- Clean run: timed, not hand-timed or handslip, not eased, lame, stopped or fell, finish position known, |r| < ln 1.12.
- Grade effect `g` = median r by grade over earlier years.
- Pass-1 variant per meeting: `(sum(r - g) + K * beta * going) / (n + K)`, K = 12, beta = slope of the meeting's mean
  (r - g) on going over earlier years.
- Projection variant: each dog's rating R = decayed mean pass-1 figure over earlier dates (half-life 30 days, at least
  1.5 effective runs); the variant = leave-one-out `(sum over other rated clean runs of (r + R/100) + K * v1) /
  (n_others + K)`.
- `fig = -(r - variant) * 100`: % faster than par on a standard night; `fig_len` in lengths (0.08 s a length).

Against VarLab's `speed_par` (= 100 x day-adjusted par / time): both are "% of par". VF adds a grade effect, a
going prior and a projection-based nightly variant, with a log scale and a 12% clean cutoff.

## 4. What comment events cost (VF C3)

Least squares on clean runs 2014-2017: `fig = a[dog x quarter] + trap x track + sum_k b_k x_k`, with the dog x quarter
effect removed exactly by demeaning. Main model terms: interference by type (14), break (8), running line (6).
Race-shape outcomes are left out (they are consequences of the run).

## 5. Variables (VF C4, prefix `cm_`)

Per run: `fig` (clean, fully parsed), `lost = -sum b_k x_k` over the interference terms, `fig_net = fig + lost`, and
the events `if_any`, `if_ph1`, `if_ph2`, `clr`, `brk_qaw`, `brk_slow`, `led_early`, `line_rails`, `line_mid`,
`line_wide` (end line).
- `cm_<x>_hl<h>`: decayed mean over earlier dates, half-lives 7, 30 and 120 days; the event rates are shrunk to the
  population rate with 3 pseudo-runs; `cm_n_hl<h>` = decayed count.
- `cm_last_<x>` (fig, fig_net, lost, if_any, line_end, brk_slow, clr), `cm_days_last`, `cm_best5_fig`,
  `cm_best5_fignet` (best of the last 5 dog-days).
- `cm_netgap_hl30` = fig_net - fig: ability hidden by trouble.
- `cm_trapfit`: a wide runner drawn in 1-2, or a railer drawn in 5-6, is negative.
- `*_rc`: race-centred copies of the figure, best-5, last-figure and lost variables.
About 60 variables. Same-day runs never count (as VarLab's rule).

## 6. How VF measured them (C5)

- A base model: its live candidate (LightGBM, a softmax-within-race objective, the market as an `init_score`) on its
  own variables, which already held 28 old comment variables.
- Screen: each `cm_` variable race-centred and standardised, a conditional logit on top of the base's out-of-fold
  score, fitted on earlier years and scored on the next (2021-2024).
- GBM: out-of-fold refits, train 2018..Y-1, test Y = 2020-2024: A base, B base + cm_, C base without the old comment
  variables + cm_. Pseudo-R2 gain with a race bootstrap.
- Settings: learning rate 0.03, 15 leaves, min 2000 rows a leaf, bagging 0.8, L2 10, 63 bins, feature fraction 0.5,
  objective = softmax within race (gradient p - y, Hessian p(1 - p)).

## 7. Gaps and choices for the rebuild (for the human's approval)

1. **The base model cannot be rebuilt** (VF's candidate uses the old database's variable frames, forbidden). Both
   comment sets are therefore measured on the same VarLab bases: none, a speed base, and Betfair + speed base.
2. **Years.** VarLab keeps 2020 on untouched for ModelLab (DECISIONS). The comparison uses the selection years
   2017-2019 only: **leave one year out** (fit two years, score the third), all three folds, the same for clogit and
   LightGBM. History before that (2014-2016) feeds the figures and impact fit as usual.
3. **Impact fit years.** VF fitted 2014-2017. To keep it out of any scored year, it is refitted on **2014-2016**.
4. **Shrinkage target.** VF took the population rates from all years (its own audit flagged this); the rebuild uses
   2014-2016.
5. **The REQUL variant** (`projrq`) is not rebuilt: VF chose `proj` as its default.
6. **Speed figure.** VF's `fig` is rebuilt exactly as in section 3 (the variant `proj`), from DBLab times. It also
   enters the comparison of speed bases: VF's figure in VF's decayed form (`cm_fig_hl*`, `cm_best5_fig`,
   `cm_last_fig`) against VarLab's speed_par base.
7. **VarLab's comment set** = every catalog feature whose capabilities include `comments`: cmt_rnr 60, cmt_ctx 24,
   speed_par_q 48, shp 9, seq_rnr 10 (151). `trf` (transforms of the core) is left out.
8. **What VF's `cm_` set holds beyond comments.** `cm_fig_*`, `cm_best5_fig`, `cm_last_fig` are speed, not comment,
   variables. So each comparison is run twice: VF **all** `cm_` against VarLab comments + speed_par base, and VF
   **comment-only** (`cm_` without the pure-figure variables) against VarLab comment-only, both on the same base.
