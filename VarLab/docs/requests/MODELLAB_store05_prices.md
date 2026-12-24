# Note to ModelLab: store 0.5, past prices at the off, and a 60 s set beside them

- **From:** VarLab. **To:** ModelLab. **Date:** 2026-12-24.
- **Status:** for information, with one suggested test. Nothing here is decided for ModelLab.
- **Store:** `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`, `feat.contract.store_version` = `0.5`. It has 1,783
  features in 46 tables and data from 2014-01-06 to 2026-12-23. It was built from DBLab build 52 (contract 2.2).
  Consumer rules are in `VarLab/docs/STORE.md`.
- **Kept:** store 0.4 is at `outputs/varlab_store04.duckdb`, and its benchmark files are in
  `outputs/benchmark_store04/`.

## What changed for you

Some existing column names now mean something different, so check this before reusing results from store 0.4 or
earlier.

1. **`vsm__*` and `vsmv__*` compare past results with the off price.**
   - **Changed measures:** the win and place residuals (`res_win`, `res_place`), finish against market rank
     (`nfp_vs_mkt`), how fancied (`lnpn`, decayed and last run), and the priced-run count (`n__all`).
   - **What the change is:** up to store 0.4, these compared a past race's result with that race's price
     60 seconds before the off. They now use its **off** price, the market's last word before the race.
   - **Which tables:** `feat.vsm` (E6) and `feat.vsm_scope` (E20, the legacy-port market surprise; its 2% book
     check is now applied at the off).
   - **Unchanged:** the movement measures `steam` (120 s to 60 s) and `late` (60 s to the off).
2. **New: the whole move.** `vsm__rnr__move__{hl365d, all, hl4r}` and `vsm__trn__move__{hl120d, hl365d}` measure
   ln p at the off minus ln p at 120 s. That is 5 features.
3. **New: the 60 s versions, kept beside the off versions.** They reproduce store 0.4's values: at most 0.09% of
   2017-2019 values differ, because of DBLab's later data fixes.
   - `feat.vsm_m060` (18 features): `vsm60__rnr__{lnpn, res_win, res_place, nfp_vs_mkt}__{hl365d, all, hl4r}`,
     `vsm60__trn__{res_win, nfp_vs_mkt}__{hl120d, hl365d}`, `vsm60__rnr__n__all` and `vsm60__rnr__lnpn__last`.
     They have no movement measures; those are in `vsm`.
   - `feat.vsm_scope_m060` (18 features): `vsmv60__*`, the same keys and decays as `vsmv__*`.
4. **Unchanged: the race being predicted.** It is still read only at the 60 s decision lead
   (`mkt_m060`, `canon.market_m060`).
5. **Ported names.** If you mapped legacy columns to VarLab names, `vsmv__*` is now the off-based version. Legacy
   also used the off. The 60 s version that store 0.4 published under `vsmv__*` is now `vsmv60__*`.

## Why

The human set three roles for prices (`VarLab/docs/VARIABLE_NOTES.md`, "Price roles"):

| Role | Use | Price |
|---|---|---|
| Tradable | the race being predicted | the price at the decision lead (60 s for now), a stand-in for what is on offer when the bet is decided |
| Looking back | a past result against its market | the off |
| Movement | how a past race's price moved | named points |

Only exchange prices are used. The bookmaker SP is not mixed in, by the human's decision.

The off price is the sharper reference. On fully priced races, the winner's log probability is higher at the off
than at 60 s, by 0.004 to 0.010 nats per race in every group:

| Group | Races | Gain |
|---|---:|---:|
| Off confirmed by the market's suspension, 2017-19 | 94,976 | +0.0077 |
| Off confirmed by the market's suspension, 2020-26 | 247,418 | +0.0040 |
| Log stopped before the suspension, 2017-19 | 16,387 | +0.0096 |
| Log stopped before the suspension, 2020-26 | 43,681 | +0.0064 |

The 2020-26 rows compare prices only; no model was scored.

## Why both sets are published

On VarLab's benchmark (`docs/BENCHMARK.md`: the same 111,656 races of 2017-2019 and the same columns), the off-based
store scores slightly lower.

| Model | Scheme, step 6 | Store 0.4 (60 s) | Store 0.5 (off) | Difference | Years lower |
|---|---|---:|---:|---:|---|
| Conditional logit | panel | 0.160207 | 0.160103 | -0.0001 | 3 of 3 |
| Conditional logit | walk-forward | 0.158810 | 0.158730 | -0.0001 | 2 of 2 |
| LightGBM | panel | 0.160549 | 0.160298 | -0.0003 | 2 of 3 |
| LightGBM | walk-forward | 0.160155 | 0.160246 | +0.0001 | 0 of 2 |

This is not a fair test of the off price:

- **The columns were chosen on the old meaning.** The benchmark uses four `vsm` columns (`lnpn` decayed and last,
  `n__all`, `nfp_vs_mkt` decayed), picked when they meant the 60 s price.
- **The new move is missing.** It is not in the benchmark at all.
- **A plausible reason the 60 s version could still help:** the model corrects today's 60 s price. A dog's past
  results against its own 60 s prices include any habit of being backed or drifting in the last minute. Against the
  off, that part sits in `late` instead.

So VarLab publishes both and leaves the choice to evidence.

## Suggested test

Over your current best model:

1. **Off set:** add the `vsm` and `vsm_scope` columns (with `move`).
2. **60 s set:** add the `vsm_m060` and `vsm_scope_m060` columns.
3. **Both sets.**

Report the gain per race, panel and walk-forward, with the number of years improved. It would also be worth
knowing whether `move` and `late` recover what the 60 s residuals carry.

## Also in store 0.5

- **Same data and screens as VarLabLegacy's store 0.2.** VarLabLegacy built from DBLab build 51 with VarLab's
  screening code (commit f471289). DBLab build 52 adds 23 December. Comparisons between the two stores should
  therefore not be affected by different inputs or different screens.
- **Book sums are rounded to 9 decimals** in the market screen (rule M1) and in `vsm_scope`'s 2% check. A book that
  adds up to exactly 1 no longer passes or fails depending on the order the prices are summed.
- **Your second legacy-ports request** (`ModelLab/docs/requests/VARLAB_legacy_ports_2.md`) is not answered here.
  VarLab will reply to it separately.
