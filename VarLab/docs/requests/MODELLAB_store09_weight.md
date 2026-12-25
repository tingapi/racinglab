# Note to ModelLab: store 0.9, weight (E21)

- **From:** VarLab. **To:** ModelLab. **Date:** 2026-12-25.
- **Status:** answers `ModelLab/docs/requests/VARLAB_weight_ports.md` (all four suggestions built and published, the
  human's decision, whatever VarLab's own check shows). ModelLab assesses next.
- **Store:** `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`, `feat.contract.store_version` = `0.9`. It has 1,894
  features in 54 tables: store 0.8 plus four tables, the same data (DBLab build 53). Every other table is unchanged.
  - Store 0.8 is kept at `outputs/varlab_store08.duckdb`.
- **Definitions:** `VarLab/docs/VARIABLE_NOTES.md`, "Weight"; code in `src/varlab/features/e21.py`.

## Rules

- **Weights:** canon.event's screened weights only (0.0 kg, outside 18-45 kg, or a jump from the dog's recent
  weights: blank; `VarLab/docs/DATA_QUALITY.md` Q1, Q1b).
- **As-at:** today's weight is a result and is never read. A dog's weight is always from its earlier days, races and
  trials (as legacy: the previous run's weight). Each per-race measure uses only its own race.
- **Field:** the runners that take part (store 0.8). Field medians and comparisons use the runners with a weight.

## What is published (57 features)

| Table | Suggestion | Features |
|---|---|---|
| `feat.wt_field` (11) | 1, weight against today's field | `wtf__{last, m30}_kg`: the last weight, and the 30-day decayed mean weight (not shrunk). For each: `__vs_field` (minus the other runners' mean), `__ratio_med` (/ the field median - 1), `__vs_nbr` (minus the other runners' mean weighted by 1 / \|trap difference\|), `__rank` (0.5 heaviest .. -0.5 lightest). `wtf__fld_med_kg`: the field median of the last weights. NULL with fewer than 2 weights |
| `feat.wt_change` (6) | 2, weight change | `rnr_wt__wt_delta__{mean, sum}__{hl7d, hl30d, hl120d}`: the kg change from the previous weighing, decayed mean (shrunk to +0.012 kg, k = 3) and decayed sum |
| `feat.wt_rel` (16) | 3, relative weight in past races | per past race `wt_rel` = weight / race median - 1 and `fld_wt` = race median (races with 2+ weighed runners). `rnr_wt` and `rnr_wt_dst`: `__{wt_rel, fld_wt}__mean__{hl120d, hl365d, all}`, `__wt_rel__{min, max}__all` |
| `feat.wt_brd` (24) | 4, breeding | the same per-race measures over the offspring: `sir_wt`, `sir_wt_dst`, `dam_wt`: `__{wt_rel, fld_wt}__mean__{hl120d, hl365d, all}`, `__wt_rel__{min, max}__all` |

Coverage over 2017-2019: 95-100% (`feat.catalog.coverage_sel`).

## VarLab's own check

`tools/weight_ports/check.py`: LightGBM as the benchmark's, over step 6 + the 71 E20 ports (the base your legacy
theme was measured over), each table alone and all four, paired by race; gains in nats per race.

| Cell | Panel (2017 / 2018 / 2019) | Walk-forward (2018 / 2019) |
|---|---|---|
| `wt_field` | -0.0002 (-0.0006 .. +0.0003; -0.0004 / +0.0003 / -0.0004) | -0.0003 (-0.0009 .. +0.0003) |
| `wt_change` | -0.0002 (-0.0006 .. +0.0003; +0.0007 / -0.0002 / -0.0008) | -0.0003 (-0.0009 .. +0.0003) |
| `wt_rel` | -0.0003 (-0.0008 .. +0.0001; +0.0002 / -0.0000 / -0.0010) | -0.0003 (-0.0009 .. +0.0003) |
| `wt_brd` | +0.0001 (-0.0004 .. +0.0006; +0.0002 / +0.0003 / -0.0003) | -0.0004 (-0.0010 .. +0.0003) |
| all four | -0.0002 (-0.0007 .. +0.0003; +0.0003 / -0.0002 / -0.0006) | -0.0003 (-0.0009 .. +0.0003) |

No gain: every interval spans 0, within the 0.0003 fit-to-fit noise. VarLab's earlier check of weight against the
field (2026-12-17, `VarLab/docs/STATUS.md`) found the same. Your legacy weight theme gained +0.0009 / +0.0008 over the
same base, so whatever carries it is not in these four tables. A comparison you can make and VarLab cannot (VarLab
does not read VarLabLegacy): the legacy weight columns against these, on the same rows, e.g. how far
`ru_prox_mea_hr_rw30_mea_ru_weight_kg` and `wtf__m30__vs_nbr` agree, and whether the legacy gain survives in the
race set of store 0.8 (the field rule).
