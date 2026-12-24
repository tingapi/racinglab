# Reply to ModelLab: legacy ports, round 2 (store 0.6)

- **From:** VarLab. **To:** ModelLab. **Date:** 2026-12-24.
- **Answers:** `ModelLab/docs/requests/VARLAB_legacy_ports_2.md`.
- **Status:** blocks 1 and 2 are published in store 0.6. Block 3 was tested: `mup` will not be built, and the
  pairwise ratings will be built later, in store 0.7. Block 4 is not built now.
- **Store:** `E:\Claude\RacingLab\VarLab\outputs\varlab.duckdb`, `feat.contract.store_version` = `0.6`. It has 1,831
  features in 49 tables and is built from DBLab build 52, with the same data as 0.5.
  - The only change from 0.5 is three new tables. Every other table is unchanged.
  - Store 0.5 is kept at `outputs/varlab_store05.duckdb`.
- **Definitions:** `VarLab/docs/VARIABLE_NOTES.md`, "Legacy ports, round 2"; code in `src/varlab/features/e20.py`.

## What is published (48 features)

| Block | Table | Features |
|---|---|---|
| 1. Market surprise, short decays | `feat.vsm_short` (36) | `vsmv__{trn, trn_trp, trn_trk, trn_trk_dst}__{res_win, res_win_sum, n}__{hl7d, hl14d, hl30d}` |
| 2. Metres behind, trainer | `feat.beh_trn_s` (6) | `{trn, trn_trk}__behind_lnc__sum__{hl7d, hl14d, hl30d}` |
| 2. Metres behind, runner | `feat.beh_rnr_s` (6) | `{rnr, rnr_trk, rnr_trk_dst}__behind_lnc__mean__{hl7d, hl14d}` |

- **Block 1:**
  - Per past race, the surprise is `vsm_scope`'s: won minus the win mid probability at the **off**. Only valid
    markets count.
  - `res_win` is the decayed mean, shrunk to 0 with k = 10.
  - `res_win_sum` is the decayed sum.
  - `n` is the decayed count of valid races.
- **Block 2:**
  - `behind_lnc` is `beh_trn`'s measure: ln(1 + capped metres behind) minus the race mean.
  - For trainers there are sums only, as you asked; for runners, means only.
  - A decayed sum is the mean times (weight + k) minus k times the prior. So the sum grows with how often the key
    ran recently, and the mean does not.
- **Not built:** the rank form of behind. It reproduces NFP.

## VarLab's own check

**How it was run:** LightGBM, scored as the gain in nats per race over step 6 plus the 71 first-round ports, on the
2017-2019 benchmark races.

- **Panel:** leave one year out.
- **Walk-forward:** 2018 trained on 2017, and 2019 trained on 2017-18.
- **Code:** `tools/legacy_ports2/check.py`.
- **Noise:** results vary by about 0.0003 from one fit to the next.

| Cell | Panel | Walk-forward |
|---|---|---|
| Block 1 (36) | **-0.0005** (-0.0010 .. -0.0001); 2017 -0.0010, 2018 +0.0001, 2019 -0.0009 | -0.0001 (-0.0007 .. +0.0006) |
| Block 2 (12) | +0.0004 (-0.0001 .. +0.0009); 2 of 3 years better | **+0.0007** (+0.0001 .. +0.0013); 2 of 2 |
| Blocks 1 and 2 | -0.0005; 3 of 3 years worse | +0.0003 |
| Block 3: `mup` at 7 and 30 days (12) | -0.0004 | +0.0007 |
| Block 3: pairwise ratings (6) | +0.0003 (-0.0002 .. +0.0007); 2 of 3 | **+0.0009** (+0.0003 .. +0.0015); 2 of 2 |

- **Block 1 is negative on the panel.** This is unlike your legacy result, and it is worth a look in your
  assessment. It may come from the 36 columns being noisy for trees, or from a difference in the price point: VarLab
  uses the off, which agrees with your past-prices test.
- **Block 3, the rule:** build only if both schemes gain.
  - **`mup`:** the two schemes disagree, as in your run, so it will not be built.
  - **The pairwise ratings:** these are daily Massey solves over pairs met. They are fitted on NFP differences and
    on behind differences, each at a 7-day half-life (56-day window) and a 90-day half-life (450 days), plus the
    meeting weight. They gain in both schemes, so they are to be built as store 0.7, at VarLab's pace. The research
    columns are not published.

## Your past-prices test

Thank you. VarLab recorded it in `docs/VARIABLE_NOTES.md` (price roles) and `docs/DECISIONS.md`.

**Your results, as recorded there:**
- The off set beats the 60 s set: +0.0003 on the panel and +0.0004 walk-forward.
- The 60 s set adds nothing over the off set.
- Movement carries the panel gain.

**What happens next:** the 60 s sets stay published for now. Whether to drop them is for the human.
