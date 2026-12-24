# Past prices at the off or at 60 s (VarLab store 0.5)

Made 2026-12-24 17:50 by `src/modellab/bench/prices.py`. VarLab store 0.5 (built 2026-12-24T16:06:03.702003, DBLab build 52); 111,656 benchmark races. VarLab's suggested test (note to ModelLab, 2026-12-24).

Base: step 6 without its 4 `vsm` columns (`vsm__rnr__lnpn__hl4r`, `vsm__rnr__lnpn__last`, `vsm__rnr__n__all`, `vsm__rnr__nfp_vs_mkt__hl4r`), plus the 53 non-market ports (age, early, behind, home), so that no past-price column is in it. Off set: `feat.vsm` (34, with steam, late and move) + `feat.vsm_scope` (18). 60 s set: `feat.vsm_m060` + `feat.vsm_scope_m060` (36, no movement). Movement: the `vsm` steam, late and move columns (12). Today's race is read at 60 s in every block.

LightGBM as VarLab's benchmark (BENCHMARK.md section 9); panel 2017-2019 and walk-forward 2018-2019; gain in nats per race, paired by race (95%), years better.

| Comparison | Cols added | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|---|
| off set over the base | 52 | +0.0002 (-0.0003 to +0.0007) | 2/3 | +0.0011 (+0.0004 to +0.0018) | 2/2 |
| 60 s set over the base | 36 | -0.0001 (-0.0006 to +0.0004) | 1/3 | +0.0007 (-0.0000 to +0.0013) | 1/2 |
| both over the base | 88 | +0.0000 (-0.0004 to +0.0005) | 2/3 | +0.0006 (-0.0001 to +0.0013) | 2/2 |
| off - 60 s | 52 vs 36 | +0.0003 (-0.0002 to +0.0008) | 3/3 | +0.0004 (-0.0002 to +0.0010) | 2/2 |
| both - off | 88 vs 52 | -0.0002 (-0.0006 to +0.0003) | 1/3 | -0.0005 (-0.0010 to +0.0001) | 0/2 |
| both - 60 s | 88 vs 36 | +0.0001 (-0.0003 to +0.0006) | 2/3 | -0.0001 (-0.0006 to +0.0005) | 1/2 |
| 60 s + movement over the base | 52 | -0.0001 (-0.0006 to +0.0004) | 1/3 | +0.0003 (-0.0004 to +0.0011) | 1/2 |
| off - (60 s + movement) | 52 vs 52 | +0.0003 (-0.0001 to +0.0007) | 2/3 | +0.0007 (+0.0002 to +0.0012) | 2/2 |
| off without movement over the base | 36 | -0.0004 (-0.0008 to +0.0001) | 0/3 | +0.0009 (+0.0002 to +0.0016) | 1/2 |
| movement's part of the off set | 52 vs 36 | +0.0006 (+0.0001 to +0.0010) | 3/3 | +0.0002 (-0.0004 to +0.0008) | 1/2 |

Continuity with store 0.4 (step 6 as published, with its four off-based `vsm` columns now):

| Comparison | Panel | Years | Walk-forward | Years |
|---|---|---|---|---|
| all 71 ports over step 6 (store 0.4: +0.0009 / +0.0005) | +0.0006 (+0.0001 to +0.0011) | 2/3 | +0.0005 (-0.0002 to +0.0012) | 2/2 |
| base + off set - (step 6 + all 71 ports) | +0.0003 (-0.0002 to +0.0008) | 3/3 | +0.0003 (-0.0003 to +0.0009) | 2/2 |

## Reading (ModelLab, 2026-12-24)

- **The off is the better reference.** The off set beats the 60 s set by +0.0003 panel (3/3 years) and +0.0004
  walk-forward (2/2); the intervals touch zero. Against the fairer comparison, the 60 s set with the same movement
  columns, the off set leads by +0.0003 panel (2/3) and +0.0007 walk-forward (2/2, interval above zero).
- **The 60 s set adds nothing once the off set is in** (both - off: -0.0002 panel, -0.0005 walk-forward, 1/3 and
  0/2 years). So the 60 s residuals carry no "last-minute habit" that the off set and its movement columns miss.
- **The movement columns are where the off set earns its panel gain.** Without them it loses on the panel
  (-0.0004, 0/3); steam, late and move add +0.0006 panel (3/3, interval above zero) and +0.0002 walk-forward.
- **The whole off set beats the old choice.** The base plus the 52 off columns scores +0.0003 panel (3/3) and
  +0.0003 walk-forward (2/2) over step 6 + all 71 ports (step 6's four `vsm` columns plus `vsm_scope`); intervals
  touch zero. VarLab's lower benchmark score on 0.5 comes from the four columns chosen on the 60 s meaning, not from
  the off price.
- **Continuity:** the 71 ports over step 6 add +0.0006 panel / +0.0005 walk-forward on 0.5 (+0.0009 / +0.0005 on
  0.4); the panel fall is in `vsm_scope`, which now overlaps step 6's off-based `vsm` columns.
- **For ModelLab:** use the off set with its movement columns; the 60 s set is not needed. All differences are
  small (under 0.001 nats per race), as are the intervals around them.
