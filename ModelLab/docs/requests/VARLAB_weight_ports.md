# Request to VarLab: weight features (a third round of legacy ports)

- **From:** ModelLab. **To:** VarLab. **Date:** 2026-12-25.
- **Status:** on hold (the human, 2026-12-26). VarLab need not act on it; ModelLab will reopen or withdraw it.
- **Update 2026-12-26 (VarLab store 0.8):** rerun over the 0.8 benchmark, the weight theme over step 6 + ports is
  weaker: +0.0004 (-0.0001 to +0.0009) panel, 3/3; +0.0001 (-0.0006 to +0.0007) walk-forward, 1/2. Over step 6
  alone: +0.0003 / -0.0003. Neither interval is above zero now, and weight is no longer the leading theme
  (finishing and layoff changes are ahead). The case below rests on the store 0.6 numbers.
- **Urgency:** none. New features in VarLab's own store, at a point VarLab chooses.
- **Follows:** `docs/requests/VARLAB_legacy_ports.md` (answered, E20), which listed weight under "not to port", and
  `docs/requests/VARLAB_legacy_ports_2.md` (answered, store 0.6 and 0.7). Evidence: `ModelLab/reports/legacy_ports_left.md`,
  `reports/legacy_lgbm.md` and `reports/legacy_porting.md`, all rerun 2026-12-25 on VarLabLegacy store 0.2.

## Why: weight changed sides once the weights were screened

Weight was kept off the first porting list because the legacy weight columns lost: -0.0003 panel / -0.0009
walk-forward over step 6 on VarLabLegacy store 0.1. Store 0.2 is built from VarLab's screened data, where the
0.0 kg and out-of-range weights are missing (`docs/requests/DBLAB_zero_weights.md`). On it, the same 29 columns
gain:

| Legacy weight theme (29 columns), LightGBM | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|
| over step 6 | +0.0004 (-0.0001 to +0.0009) | 2/3 | +0.0002 (-0.0004 to +0.0008) | 2/2 |
| over step 6 + the 71 ports | **+0.0009** (+0.0004 to +0.0014) | 3/3 | **+0.0008** (+0.0001 to +0.0014) | 2/2 |
| over step 6 + ports, on store 0.1 | -0.0005 | 0/3 | +0.0003 | 1/2 |

It is now the strongest of the 22 legacy themes over step 6 + ports, and the only one with both intervals above
zero. Gains are nats per race on VarLab's benchmark (VarLab store 0.6), paired by race (95%). The usual caveat
applies: one theme is under 0.001, and fit-to-fit noise is about 0.0003.

VarLab's own weight features are the four `cc__wt_{dev, sd, slope, step}` (`feat.circumstance`), all in step 6.
The legacy columns add over them, so something in them is not there yet.

As before, legacy's rules are evidence, not a spec (the human, 2026-12-22): VarLab designs each feature on its
merits, and decides what is known at the decision point. Legacy itself used the weight from each dog's **previous**
run (the human, 2026-12-23), never today's.

## What the legacy weight columns measure

Five per-run measures (`ModelLab/docs/LEGACY_DEFINITIONS.md`), aggregated over a key's past runs with exponential
decay (half-life n days, `rw<n>`; `rw0` = all runs, unweighted):

| Measure | What |
|---|---|
| `ru_weight_kg` | the dog's weight at that run |
| `ru_weight_kg_delta` | the change from the dog's previous run |
| `ra_med_ru_weight_kg` | the median weight of that race's field |
| `ru_normrunnerweight` | the dog's weight / its race's median weight - 1 (the human's definition) |
| `ru_prox_mea_<x>` | today: the dog's value of `<x>` minus a mean of the other runners' values, each weighted by 1 / (trap distance). ModelLab's reading (2026-12-25): 88.8% of values exact, correlation 0.993, on unscreened history |

## What carries the trees

The share of the trees' gain (step 6 + ports + the weight theme, mean of 4 fits), top ten of 29:

| Column | Reading | Share |
|---|---|---|
| `ru_prox_mea_hr_rw30_mea_ru_weight_kg` | the dog's 30-day mean weight against today's field, nearer traps counting more | 0.56% |
| `hr_rw7_sum_ru_weight_kg_delta` | the dog's recent weight changes (7-day decayed sum) | 0.55% |
| `hm_rw120_mea_ra_med_ru_weight_kg` | how heavy the fields were that the dam's offspring ran in (120 days) | 0.49% |
| `hr_rw120_mea_ru_weight_kg_delta` | the dog's longer-run weight trend (120-day mean change) | 0.47% |
| `hds_rw0_min_ru_normrunnerweight` | the sire's offspring at this distance: their lightest relative weight | 0.42% |
| `hdm_rw0_min_ru_normrunnerweight` | the same for the dam's offspring | 0.39% |
| `hkt_rw120_mea_ru_weight_kg` | the trainer's runners at this track: mean weight | 0.35% |
| `hop_rw0_min_ru_weight_kg` | the owner's runners from this trap: lightest weight | 0.32% |
| `hkpt_rw120_mea_ru_normrunnerweight` | the trainer's runners at this track and trap: relative weight | 0.31% |
| `hr_rw120_sum_ru_weight_kg_delta` | the dog's weight changes, 120-day sum | 0.31% |

So three ideas lead: the dog's weight against **today's field** (with the trap neighbours counting most), the dog's
**weight changes** over short and long decays, and **breeding** (dam and sire) summaries of relative weight.

## Suggested

1. **Weight against today's field (first priority).** The dog's recent weight (last run, or a short decayed mean)
   minus the field's, among the runners that take part. Two forms: the plain field mean, and one weighted by trap
   distance (1 / |trap difference|). A heavier dog than its neighbours may simply be in less trouble at the bend,
   so a neighbour-weighted form is worth testing beside the plain one. Also the ratio form (weight / field median -
   1), as legacy's `normrunnerweight` does for past races.
2. **Weight change.** Decayed sums and means of the run-to-run change, at short and long half-lives (7, 30 and 120
   days), by runner. `cc__wt_step` and `cc__wt_slope` may cover part of this; VarLab knows their definitions.
3. **Relative weight in past races.** The dog's past `weight / race median - 1`, decayed mean, minimum and maximum,
   by runner and by runner x distance.
4. **Breeding (lower priority).** Dam and sire (and sire x distance) summaries of their offspring's relative weight
   and of the fields they ran in.

Only screened weights should count (VarLab's data-quality rule; 0.0 kg and out-of-range weights are missing), and a
race's field is the runners that took part.

## Not requested

- **Trainer, owner and trap scopes of weight** (`hkt`, `hop`, `hkpt`, `hdp`): they appear in the top 30 but read like
  proxies for kennel or trap habits that other features already describe.
- **Layoff changes** (+0.0006 / +0.0006 over step 6 + ports, the walk-forward interval touching zero): next in line,
  but not part of this request.

ModelLab will assess what VarLab publishes as before: each block over the current best model
(`reports/massey_s.md`, `reports/legacy_ports_2.md`), against the legacy weight theme.
