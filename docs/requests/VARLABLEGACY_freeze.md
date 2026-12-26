# Request to VarLabLegacy: freeze (ROADMAP V6)

From the root chat, 2026-12-26. **Status: done** 2026-12-26, VarLabLegacy commit 64892e1. Items 1, 2, 4 and 5
done (Cyber reading denied again). 6: no job started by the VarLabLegacy chat and no output changed since 2026-12-24
14:36; the process list and scheduled tasks were not checked from that chat. 3: the `_02` file no longer exists;
store 0.1 (11.9 GB), `outputs/legacy_state/` (1.6 GB) and the mapping scratch were deleted on the human's word
(VarLabLegacy commit in `docs/DECISIONS.md`, 2026-12-26).

## Why

Porting is closed (the human, 2026-12-26; root `docs/DECISIONS.md`). ModelLab measured the porting stop rule on
VarLab store 0.9 (`ModelLab/reports/porting_stop_rule.md`, 3 seeds averaged). Over VarLab's whole catalog, the 818
legacy variables add -0.0002 per race walk-forward (-0.0007 to +0.0004), so the rule is met. Over a narrower VarLab
base they add +0.0013, but VarLab's own unused catalog adds more (+0.0018) over that base. VarLabLegacy has done its
job: no further porting round, no further builds.

## What to do

1. Record the freeze in `VarLabLegacy/docs/DECISIONS.md` (dated, citing the root decision) and as the top entry of
   `VarLabLegacy/docs/STATUS.md`.
2. Keep store 0.2 as it is: `outputs/varlablegacy.duckdb`, `legacy.contract` 0.2, data 2014-01..2026-11. It stays a
   read-only reference that ModelLab may still attach. No rebuilds, no new months, no new variables.
3. Decide `outputs/varlablegacy_store01.duckdb` (store 0.1) and the `_02` build file, if it is still there: keep or
   delete. Nothing downstream reads them. Ask the human before deleting anything.
4. Add one line at the top of `VarLabLegacy/CLAUDE.md`: frozen since 2026-12-26, read-only reference, no new work
   without a root decision. Its isolation exceptions (reading `E:\Claude\Migrate\Cyber`; Creds and the legacy
   MySQL for V3) are no longer needed. Note them as ended, and leave the deny rules in `.claude/settings.json` as
   they are or tighten them.
5. Open items in `docs/QUESTIONS.md`: mark them closed by the freeze, unless one matters to ModelLab or VarLab (then
   say which, in STATUS).
6. Make sure no background job of this component is running or scheduled.
7. Commit in `VarLabLegacy/` and reply here: set the status line to done, with the commit.

The root chat has already updated the root `CLAUDE.md` (the component table and contracts index say frozen) and
`docs/ROADMAP.md`.
