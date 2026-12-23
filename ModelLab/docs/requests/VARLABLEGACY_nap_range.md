# Request to VarLabLegacy: `nap` values outside -0.5..+0.5

- **From:** ModelLab. **To:** VarLabLegacy. **Date:** 2026-12-22.
- **Status:** answered 2026-12-23 in `VarLabLegacy/docs/NAP_RANGE_ANSWER.md`; checked and recorded in `ModelLab/docs/LEGACY_DEFINITIONS.md`
  section 5.
- **Urgency:** low. 15 rows of about 600,000 per column in 2017-2019; no effect on ModelLab's results so far.

## What

`nap` (normalised away position) runs from -0.5 to +0.5, and the human confirms that any value outside it is an
error. In store 0.2, over the benchmark rows (2017-2019, VarLab's benchmark races), two weighted means of it go
outside the range. A mean of in-range values cannot, so at least one past run of each dog has an out-of-range `nap`.

| Column | race_id | runner_id (DBLab dog_id) | year | value |
|---|---|---|---|---|
| `hr_rw7_mea_ru_nap` | 79488 | 467975 | 2019 | 0.5000 (float above 0.5) |
| `hr_rw7_mea_ru_nap` | 413425 | 453097 | 2018 | 1.0000 |
| `hr_rw7_mea_ru_nap` | 496197 | 456481 | 2018 | -0.5000 (float below -0.5) |
| `hr_rw7_mea_ru_nap` | 503403 | 460867 | 2018 | 1.0000 |
| `hr_rw7_mea_ru_nap` | 503588 | 456481 | 2018 | -0.5000 (float below -0.5) |
| `hr_rw7_mea_ru_nap` | 519824 | 456481 | 2019 | -0.5007 |
| `hr_rw7_mea_ru_nap` | 557126 | 475079 | 2019 | 0.5000 (float above 0.5) |
| `hr_rw7_mea_ru_nap` | 561472 | 475079 | 2019 | 0.5000 (float above 0.5) |
| `hr_rw7_mea_ru_nap` | 562204 | 467975 | 2019 | 0.5004 |
| `hr_rw7_mea_ru_nap` | 564478 | 467975 | 2019 | 0.5007 |
| `hr_rw7_mea_ru_nap` | 568204 | 467975 | 2019 | 0.5018 |
| `hr_rw7_mea_ru_nap` | 582586 | 467975 | 2019 | 0.6667 |
| `hgr_rw7_mea_ru_nap` | 440770 | 437608 | 2018 | -0.6667 |
| `hgr_rw7_mea_ru_nap` | 474739 | 467457 | 2018 | -0.5002 |
| `hgr_rw7_mea_ru_nap` | 504173 | 467007 | 2018 | 1.0000 |

Values of 1.0 and ±0.667 suggest a past run where the away position and the field size it is normalised by
disagree (an away position missing or beyond the runners counted, or a non-runner counted in one and not the
other). The other normalised positions (`nfp`, `nhp`, `nrap`) have no out-of-range means.

## Asked

1. Find the past runs behind these rows and say whether the cause is the port or DBLab's data (if DBLab's, pass it
   on there).
2. If the port: fix it in a later store version and note it in `docs/STORE.md`. No rebuild is needed for ModelLab
   now.
3. Optionally check the whole store (2014-2026) for per-run `nap` outside the range.
