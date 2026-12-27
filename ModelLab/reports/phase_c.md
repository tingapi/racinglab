# Phase C: VarLab's complex variables rebuilt in ModelLab

Made 2026-12-27 01:47 by `modellab.bench.ladder` (plan `docs/PLAN_PHASE_C.md`). Inputs: VarLab store 0.9 (built 2026-12-25T21:56:36.107769, DBLab builds 53); VarLab code copied at commit `a2e1f56`. The field is the runners who took part. Network seeds averaged: 0,1; LightGBM seed 0 (as VarLab).

## 1. The ladder

Paired gain per race over the step before (95% interval, years better), and the step's score. Panel: 2017-2019, each year fitted on the other two; walk-forward: 2018 from 2017, 2019 from 2017-2018. VarLab's figures are from OPTIMAL_MODEL (its own panel of 112,002 races; ours has 111,656).

### Conditional logit, panel

| Step | ModelLab gain over the step before | ModelLab score | VarLab |
|---|---|---|---|
| 6. step 6 | | 0.1601 | 0.1601 |
| 7. + PLW | +0.0005 (+0.0003 to +0.0007), 3/3 years | 0.1606 | +0.0005 (+0.0004 to +0.0007) |
| 8. + SEG + REC | +0.0013 (+0.0010 to +0.0016), 3/3 years | 0.1619 | +0.0013 (+0.0010 to +0.0016) |
| 9. + NNH | +0.0068 (+0.0060 to +0.0075), 3/3 years | 0.1686 | +0.0067 (+0.0059 to +0.0074) |

### Conditional logit, walkforward

| Step | ModelLab gain over the step before | ModelLab score | VarLab |
|---|---|---|---|
| 6. step 6 | | 0.1587 | 0.1585 |
| 7. + PLW | +0.0005 (+0.0002 to +0.0007), 2/2 years | 0.1592 |  |
| 8. + SEG + REC | +0.0013 (+0.0010 to +0.0017), 2/2 years; over step 6: +0.0018 (+0.0014 to +0.0022), 2/2 years | 0.1606 | over step 6: +0.0018 (+0.0014 to +0.0023) |
| 9. + NNH | +0.0072 (+0.0062 to +0.0082), 2/2 years | 0.1678 | +0.0068 (+0.0059 to +0.0077) |

### LightGBM, panel

| Step | ModelLab gain over the step before | ModelLab score | VarLab |
|---|---|---|---|
| 6. step 6 | | 0.1603 | 0.1605 |
| 7. + PLW | +0.0031 (+0.0025 to +0.0037), 3/3 years | 0.1634 | +0.0028 (+0.0021 to +0.0034) |
| 8. + SEG + REC | +0.0003 (-0.0002 to +0.0007), 2/3 years | 0.1637 | +0.0003 (-0.0002 to +0.0007) |
| 9. + NNH | +0.0058 (+0.0050 to +0.0065), 3/3 years | 0.1695 | +0.0057 (+0.0049 to +0.0065) |
| 10. every catalog feature (+ PLW + SEG + REC + NNH) | +0.0018 (+0.0012 to +0.0024), 3/3 years | 0.1713 | +0.0010 (+0.0005 to +0.0016) |
| final model score | | 0.1713 | 0.1703 |

### LightGBM, walkforward

| Step | ModelLab gain over the step before | ModelLab score | VarLab |
|---|---|---|---|
| 6. step 6 | | 0.1606 | 0.1601 |
| 7. + PLW | +0.0030 (+0.0022 to +0.0038), 2/2 years | 0.1636 |  |
| 8. + SEG + REC | -0.0001 (-0.0006 to +0.0005), 1/2 years; over step 6: +0.0029 (+0.0021 to +0.0038), 2/2 years | 0.1636 | over step 6: +0.0032 (+0.0024 to +0.0040) |
| 9. + NNH | +0.0063 (+0.0053 to +0.0072), 2/2 years | 0.1699 | +0.0059 (+0.0050 to +0.0068) |
| 10. every catalog feature (+ PLW + SEG + REC + NNH) | +0.0016 (+0.0009 to +0.0023), 2/2 years | 0.1715 | +0.0004 (-0.0003 to +0.0010) |
| final model score | | 0.1715 | 0.1696 |

## 2. Direct checks

Mean log P(winner) per race, 2017-2019 resulted races, out of sample for the 2015-2016 fits.

| Index | ModelLab | VarLab |
|---|---|---|
| PLW | -1.64846 | -1.6501 |
| SEG | -1.64627 | -1.6464 |
| REC | -1.69435 | |
| PLW + REC / 2 | -1.66383 | |

PLW: 374 inputs (VarLab 374); dropped for cover under 0.5: lst1__line_pos; 1242 iterations, converged True.

SEG segments: middle ridge 1; sprint ridge 1; stayer ridge 3; std_mid ridge 3; std_strong ridge 3; std_weak ridge 3.

place2, log P(2nd | winner) 2017-2019 (175,292 races): H0 Harville -1.54035, H1 temperature -1.52719, H2 offset -1.51681, H3 free -1.51758; gains: H1 temperature +0.01316 (+0.01240 to +0.01392), H2 offset +0.02353 (+0.02252 to +0.02455), H3 free +0.02277 (+0.02165 to +0.02388), H2 offset vs H1 +0.01037 (+0.00972 to +0.01103), H3 free vs H2 -0.00076 (-0.00110 to -0.00043). VarLab: Harville -1.5403, H2 +0.0235 over it.

The network (NNH, seeds 0, 1 averaged), races where NN, PLW, E9 and Betfair m060 are all set (112,057):

| Year | NN | PLW | E9 | Betfair m060 |
|---|---|---|---|---|
| 2017 | -1.64671 | -1.65410 | -1.72210 | -1.63965 |
| 2018 | -1.63676 | -1.64680 | -1.71710 | -1.63500 |
| 2019 | -1.63806 | -1.65147 | -1.71782 | -1.62782 |

VarLab's two-seed no-dog network: -1.6457 / -1.6393 / -1.6394 for 2017 / 2018 / 2019.

## 3. Verdict

Steps 7-9 lie in VarLab's intervals in both models, panel and walk-forward; the direct checks agree to within 0.002 (PLW, SEG, place2, the network by year). Step 10 and the final model sit above VarLab's (LightGBM panel +0.0018 against +0.0010; walk-forward +0.0016 against +0.0004; final 0.1713 / 0.1715 against 0.1703 / 0.1696): the catalog step uses store 0.9's 1,894 features, where VarLab had 1,551, so this is the store change the plan expected (PLAN_PHASE_C section 5), not a shortfall. The live as-at check is clean for REC and the network (`outputs/complex/asat.json`).

