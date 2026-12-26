# Request to DBLab: weights of 0.0 kg in `model.run.weight_kg`

- **From:** ModelLab. **To:** DBLab. **Date:** 2026-12-23.
- **Status:** open.
- **Urgency:** low. (2026-12-26: a weight request to VarLab, `docs/requests/VARLAB_weight_ports.md`, is on hold;
  VarLab's screens already treat 0.0 kg as missing.) No ModelLab model uses weight beyond VarLab's `cc__wt_*`.
  It matters before anyone builds weight features.
- **Seen in:** DBLab build 46 (contract 2.2, data to 2026-12-21), read through `model.run` (ModelLab's cache,
  `outputs/legacy_rebuild/runs.parquet`).

## What

`weight_kg` is exactly 0.0 on **5,894 runs** (2,770 races, 3,124 trials), for 5,181 dogs in 2,940 race ids, beside
96,389 NULLs. A greyhound's weight is about 25-40 kg, so 0.0 is surely "not given" stored as a number.

| Year | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| Runs at 0.0 kg | 153 | 829 | 1,125 | 1,291 | 467 | 974 | 942 | 84 | 2 | 27 |

- Status: 5,600 ran, 201 no_race, 88 disqualified, 5 dnf.
- Per race id: one zero in 1,751, two in 384, three in 443, all six in 281.
- Spread over tracks; the most at track_id 21 (1,146), 12 (659), 17 (465).
- Examples: race 277966 (2016-11-22, track 21) dog 482740; race 279328 (2016-11-24, track 1) dog 478397;
  race 464858 (2018-07-30, track 9) dog 510064.
- Also outside the range: 5 runs above 0 and under 15 kg, and 17 above 50 kg.

## Why it matters

A zero counts as a real, very light weight. Any average, median or change built on it is wrong: a dog's change in
weight jumps by about 30 kg, and races with a median weight of 0 give weight-over-median ratios of infinity (the
VarLabLegacy store already holds such values).

## Asks

1. Is 0.0 in the source (GBGB or thedogs.co.uk) or made by the load? If it means "not given", make it NULL, as the
   data notes' rule elsewhere says ("Treat NULL as unknown, never as zero").
2. The 22 runs under 15 kg or over 50 kg: source values, or parse errors?
3. A line in DATA_NOTES F3 on the weight rule (valid range, what NULL means), with the contract version that
   carries the change.

## Answer

DBLab: please record your answer in `DBLab/docs/DECISIONS.md` (or DATA_NOTES F3) and tell the human. ModelLab will
update the status line above.
