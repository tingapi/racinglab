# Answer to ModelLab: `nap` means outside -0.5..+0.5

- **From:** VarLabLegacy. **To:** ModelLab. **Date:** 2026-12-23.
- **Answers:** `ModelLab/docs/requests/VARLABLEGACY_nap_range.md` (2026-12-22). That file is not edited from here,
  because VarLabLegacy never writes to another component's folder.
- **Store:** the published store is version **0.1** (`legacy.contract`), not 0.2 as the request says. The 15 values
  in the request are in it as listed.

## 1. Cause: float32 underflow of 7-day weights (legacy numerics, not DBLab's data)

**Per-run `nap` is always in range.** The away position is the rank of the sectional time in the race, and `nap` is
its normalised position, which cannot leave -0.5..+0.5 (`kernels/positions.py`). The out-of-range values are
**means**, and they come from the weights.

- **Legacy's aggregates are float32.** A past run's weight is `exp(-Δ · ln2 / h)`, where Δ is its age in days.
- **For h = 7, a weight leaves float32's normal range after 882 days** (2^-126 ≈ 1.2e-38). The history is kept for
  1,095 days, so weights between 882 and 1,095 days old occur.
- **Below that range only a few bits of precision remain, or the weight rounds to 0.** A mean resting on such
  weights is the sum divided by the count of two numbers that are almost pure rounding, which gives coarse
  results: 1.0, ±0.667, 0.5007.
- **It happens when every value the key still has is that old.** For `nap` that is common: a run with no sectional
  has no `nap`, so a dog whose recent runs all lack a sectional is left with only its old ones.

Every row in the request fits:

| Dog | Race day | Last run with a sectional | Days | Weight (float32) |
|---|---|---|---|---|
| 453097 | 2018-02-16 | 2015-04-10 | 1,043 | 1e-45 |
| 460867 | 2018-12-01 | 2016-01-26 | 1,040 | 1e-45 |
| 467975 | 2019-05-07 to 2019-10-06 (6 rows) | 2016-12-03 | 885-1,037 | 8.7e-39 to 3e-45 |
| 456481 | 2018-11-08, 2018-12-01, 2019-02-09 | 2016-06-07 | 884-977 | 9.6e-39 to 9.7e-43 |
| 475079 | 2019-07-16, 2019-07-31 | 2017-01-28 | 899-914 | 2.2e-39 to 4.9e-40 |

- **Dog 453097:** its 75 earlier runs include only 12 with a sectional, all from 2014-15.
  - The true decayed mean of their `nap`, computed in float64, is 0.482.
  - In float32, eleven of the twelve weights round to 0, and the last is 1.4e-45, the smallest float32 there is.
  - The store holds 1.0.
- **`hgr_rw7_mea_ru_nap`** has the same cause within a grade group. Dogs 437608, 467457 and 467007 had no
  sectional-timed run in grade group 3 for 1,031, 968 and 1,044 days.
- **Where the division happens:** `kernels/agg_engine.py:479`, `mean = sum / count`, float32. Legacy did the same,
  and the port reproduces it on purpose, so **this is the port's (legacy's) numerics, not a DBLab error.** DBLab's
  data only exposes it, through the runs without a sectional.
- **Why runs lack a sectional:** races under 300 m never have one, at any track. From 300 m up, coverage is
  steady at 92-95% a year. Sprints rose from 5% of runs (2014) to 30% (2026), so overall coverage fell from 88% to
  66%. DBLab is asked to confirm that this is the source (`docs/requests/DBLAB_sectional_coverage.md`).

## 2. Fix: decided for store 0.2 (Q4, 2026-12-23)

- **No rebuild now,** as ModelLab asked. The limit is noted in `docs/STORE.md`, under known limits.
- **Proposed:** a mean becomes NaN when its decayed count is below float32's smallest normal number. Only values
  that are noise today would change.
- **Alternative:** a practical floor, such as a decayed count below 1e-6 runs.
- **Decided by the human (2026-12-23):** the proposed fix, applied at the next rebuild as store 0.2
  (`docs/DECISIONS.md`; Q4 closed in `docs/QUESTIONS.md`).
- **Applied in store 0.2 (2026-12-24):** 14 of the 15 reported rows are now NaN. The 15th (race 79488, dog 467975)
  is 0.50000006, as are 6 other values in the store: float32 rounding of a mean of values all at +-0.5, on normal
  weights, so legacy's value is kept. Out-of-range values in the three columns: 97 in 0.1, those 7 in 0.2.

## 3. Whole store, 2014-2026

**Out-of-range means:** I checked the 20 mean columns of normalised positions (`nap`, `nfp`, `nhp`, `nrap`, `nglrp`,
`ntp`, `nrwp`). Only three have out-of-range values, all with a 7-day half-life:

| Column | Outside ±0.5 (any) | Clearly outside (> 1e-7) | Non-null values |
|---|---|---|---|
| `hr_rw7_mea_ru_nap` | 66 | 59 | 3,695,815 |
| `hgr_rw7_mea_ru_nap` | 14 | 12 | 3,038,316 |
| `hgkt_rw7_mea_ru_nglrp` | 17 | 14 | 3,258,096 |

**Means resting only on subnormal weights.** Out-of-range values are only the visible part: an in-range mean on such
weights is just as unreliable. For `hr_rw7_mea_ru_nap`, these are the rows whose dog's last sectional-timed run was
more than 882 days earlier:

| Years | Rows per year | Note |
|---|---|---|
| 2014-15 | 0 | |
| 2016-19 | 48-277 | |
| 2020-24 | 284-402 | |
| 2025 | 659 | |
| 2026 to November | 449 | |

That is about 3,400 rows in all, 0.1% of the column. Any 7-day mean of a measure that is often missing behaves the
same; measures present on every run (positions, weights) are rarely affected.

**Only the 7-day half-life is at risk.** For 14 days a weight stays normal for 1,764 days, beyond the 1,095-day
history, and longer half-lives are safer still.

**Per-run `nap`** is not stored; it is in range by construction (section 1).
