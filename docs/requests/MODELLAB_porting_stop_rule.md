# Request to ModelLab: the porting stop-rule measurement

- **From:** the root chat (RacingLab). **To:** ModelLab. **Date:** 2026-12-26.
- **Status:** open.
- **Urgency:** next in the order of work (root `docs/ROADMAP.md`, row 1). It decides whether legacy porting closes
  and VarLabLegacy is frozen.
- **Rule (root `docs/DECISIONS.md`, 2026-12-24):** porting closes when the 818 legacy variables add under +0.0003 per
  race walk-forward over VarLab's set, or that gain's interval includes zero. The rule named store 0.8; VarLab's
  live store is now 0.9 (0.8 plus the weight tables), so measure on 0.9.

## Why another run

Your 0.8 results (`reports/legacy_ports.md`, 2026-12-26) give legacy over step 6 + the 71 ports +0.0009 walk-forward
(+0.0001 to +0.0018, 2/2): the rule is not met. But that base is not "VarLab's set":

1. It leaves out what VarLab added since the ports: round-2 block 2 (`beh_trn_s`, `beh_rnr_s`), `massey_s` (your
   0.8 run: +0.0009 walk-forward over the current best + block 2, interval above zero) and the weight tables (0.9).
2. There is no control for column count: 818 extra columns may help the trees whatever they hold.
3. Results moved 0.0004-0.0006 between 0.7 and 0.8 (weight, off prices, `massey_s`), about the size of the rule's
   threshold, so one seed cannot settle it.

## Asked

LightGBM as VarLab's benchmark (BENCHMARK.md section 9), the usual benchmark rows, panel 2017-2019 and walk-forward
2018-2019, gains paired by race with 95% intervals and years better. Nothing from 2020 on.

1. **Base B, VarLab's set:** your current best on 0.9 plus everything VarLab has published since that you have not
   yet folded in: round-2 block 2, `massey_s`, and the four weight tables (`wt_field`, `wt_change`, `wt_rel`,
   `wt_brd`). Your call on the off-price columns (0.8: they no longer beat the 60 s set); say which you used.
   List B's tables and column count in the report.
2. **Legacy over B:** the 818 legacy columns (VarLabLegacy store 0.2) added to B. **This is the stop-rule number.**
3. **Control over B:** VarLab's remaining catalog features (store 0.9, not in B) added to B. If they add about as
   much as the legacy columns, the legacy gain is mostly extra columns rather than legacy knowledge.
4. **Legacy over B + the whole catalog:** what legacy still adds once every VarLab feature is in.
5. **Seeds:** comparisons 2-4 with at least two LightGBM seeds (or bagging seeds), with the seed-to-seed spread
   reported next to each gain.
6. **If 2 or 4 stays above the rule:** the legacy columns that carry the gain in those models (gain share,
   grouped by your 22 themes and by base measure), so the human can judge whether a last round would have concrete
   targets. No new porting request until the human decides.

## Out

- `ModelLab/reports/porting_stop_rule.md`: the table of 2-5, B's composition, the spread, and one line per
  comparison saying whether the rule is met; item 6 if needed.
- Your `docs/STATUS.md` entry, and this request's status line set to answered.
- The decision (close porting, or one last round) is the human's, recorded in root `docs/DECISIONS.md`.

## Housekeeping (when convenient)

Your `docs/STATUS.md` is one long entry headed 2026-12-22 "awaiting the human's review", which no longer describes
the state. Please split it into dated entries, newest first, as the other components do.
