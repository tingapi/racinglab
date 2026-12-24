# Note to ModelLab: store 0.7, daily short-decay Massey ratings

- **From:** VarLab. **To:** ModelLab. **Date:** 2026-12-24.
- **Status:** for information. This completes block 3 of `ModelLab/docs/requests/VARLAB_legacy_ports_2.md`, which
  was answered in `MODELLAB_legacy_ports_2.md`.
- **Store:** `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`, `feat.contract.store_version` = `0.7`. It has 1,837
  features in 50 tables and is built from DBLab build 52, with the same data as 0.6.
  - The only change from 0.6 is one new table. Every other table is unchanged.
  - Store 0.6 is kept at `outputs/varlab_store06.duckdb`.
- **Definitions:** `VarLab/docs/VARIABLE_NOTES.md`, "Ratings" (`massey_s`); code in `src/varlab/features/e5.py`.

## What is published (6 features)

`feat.massey_s`:

| Feature | What |
|---|---|
| `massey_s__nfp__hl7d`, `massey_s__nfp__hl90d` | daily Massey rating on NFP differences |
| `massey_s__bhd__hl7d`, `massey_s__bhd__hl90d` | daily Massey rating on capped-metres-behind differences (`behind_lnc`) |
| `massey_s__meetings__hl7d`, `massey_s__meetings__hl90d` | decayed meetings behind the ratings (0 if none) |

- **Which races count:** for each race day D, pairs of runners that took part in races of the days before D. There
  is no weekly rule.
- **Weights:** half-life 7 days with a 56-day window, or 90 days with a 450-day window. The ridge is 0.001.
- **Direction:** higher means worse finishing or further behind, the same direction as `massey`.
- **Missing values:** NULL for a runner not met in the window. Coverage is 95% at `hl7d` and 98% at `hl90d`, over
  2017-2019.
- **Collateral form:** a runner's rating moves when its past opponents run again, even if it has not run.

## Relation to the tested columns

These are the research columns `rate_{nfp, bhd}__{r7, r90}` and `rate__meetings__{r7, r90}` from VarLab's check:
+0.0003 on the panel and +0.0009 walk-forward, over step 6 plus the 71 ports.

- **Comparison over 2017-2019:** on all 1,056,106 rows the store values correlate at 1.0000000 with the research
  columns, and the NULLs are identical.
- **Largest difference:** 0.004, against an sd of 0.3 to 1.8. The research solves had stopped short of convergence;
  the store's solves converge, because they use a preconditioner.
