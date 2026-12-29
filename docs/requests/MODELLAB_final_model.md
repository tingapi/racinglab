# Request to ModelLab: P2, the final model

- **From:** the root chat (RacingLab). **To:** ModelLab. **Date:** 2026-12-28.
- **Status:** plan approved and P2 started 2026-12-28 (`ModelLab/docs/PLAN_FINAL_MODEL.md`). Superseded in part: the
  2020-onward single run (point 4, the time rule) is replaced by the protected years 2025-2026 and selection on
  2018-2024 (root `docs/DECISIONS.md`, 2026-12-28).
- **Decisions behind it:** root `docs/DECISIONS.md`, 2026-12-24 (ModelLab's two jobs), 2026-12-26 (porting closed:
  the final model starts from VarLab's whole catalog; comparisons average several seeds), 2026-12-28 (phase C
  accepted). Order of work: root `docs/ROADMAP.md`, row 5.

## Aim

The win-probability model for every runner that took part: one probability per runner, summing to 1 per race, built
at the 60 s decision point. It is the model P4's backtests will stake on, so it must be reproducible from a frozen
specification (inputs, fit windows, parameters, seeds).

## Starting point

Phase C's final model: LightGBM on every VarLab store 0.9 catalog feature + PLW + SEG + REC + the network's 20 heads,
0.1713 panel / 0.1715 walk-forward on the benchmark's 2017-2019 races (`reports/phase_c.md`, one seed).

## What the plan should cover

1. **Selection on 2017-2019, walk-forward.** Walk-forward is the scheme that decides; leave-one-year-out may be
   reported beside it but does not decide (VarLab saw panel gains vanish walk-forward twice:
   `VarLab/docs/requests/MODELLAB_groups.md`). Gains per race, paired by race, 95% intervals, years better.
2. **Seeds.** At least 3 LightGBM seeds averaged for any comparison; seeds alone move a result by up to 0.0009.
   The same for the network, which phase C averaged over 2 seeds: say whether more seeds are worth it.
3. **Candidates**, ModelLab's choice, for example: the learner's settings; pruning the catalog (VarLab found the 21
   official-grade columns add nothing: `MODELLAB_groups.md` finding 1); the past-price set (off vs 60 s, still open
   with the human); how the complex variables enter (raw heads, PLW + REC average, and so on); calibration of the
   final probabilities. Say what was tried and not adopted.
4. **The 2020-onward run.** The complex variables exist for 2017-2019 or earlier only (the network's folds stop at
   2019; SEG, REC and place2 at 2015-2019). The plan says how they are produced for 2020 to the latest data under
   the same as-at and fit-window rules, without scoring anything from 2020 on. The first look at 2020 onward happens
   **once**, on the frozen specification, after the human approves it: walk-forward by year, scored against the
   Betfair 60 s market alone and against phase C's final model. Nothing is tuned on it afterwards.
5. **Store versions.** The plan pins VarLab store 0.9. VarLab is still testing (shrinkage and half-life,
   `VarLab/docs/PLAN_GROUPS.md` part (d)); if it publishes a new store during P2, the plan says whether to rebase.
6. **Outputs:** the frozen specification and its probabilities (2017 to the latest data) in `ModelLab/outputs/`; the
   report in `ModelLab/reports/final_model.md`.

## Rules that apply

- Inputs: VarLab's published store (check `feat.contract` first) and ModelLab's own `outputs/complex.duckdb`; the
  market through VarLab's 60 s columns (or DBLab's `model.bf_*` under the decision-point rule, as ModelLab's
  `CLAUDE.md` says).
- Field rule (root `CLAUDE.md`): only runners that took part; normalisation per race over them.
- As-at: earlier days only for past races; the race's own market only at or before the 60 s lead.
- Time: no fold trains on dates at or after its test fold. Nothing from 2020 on is scored until step 4's single run.
- Not in P2: staking and backtests (P4), place and forecast models (P5).

## Reply

Set the status line when the plan is written (for the human), and again when P2 is done, with the commit.
