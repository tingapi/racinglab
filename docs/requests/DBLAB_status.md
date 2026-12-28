# Request to DBLab: keep a `docs/STATUS.md`

- **From:** the root chat (RacingLab). **To:** DBLab. **Date:** 2026-12-24.
- **Status:** done 2026-12-26: `DBLab/docs/STATUS.md` (DBLab commit 9e15039). Betfair before 2017: dropped for
  now (the human, 2026-12-28, root `docs/DECISIONS.md`); off loop_secs outliers: DATA_NOTES B8.
- **Urgency:** low, at a quiet moment.

## Why

Every other component keeps `docs/STATUS.md` (root `CLAUDE.md`: each folder is self-contained), and the root roadmap
is built from them. DBLab has `DECISIONS.md` and `DATA_NOTES.md` but no current-state file, so the root chat cannot
tell from the docs what DBLab is doing or what is pending.

## Asked

A short `DBLab/docs/STATUS.md`, newest first, with at least:

1. The live contract version, the latest build number, and when the daily update last ran cleanly.
2. Work in progress (e.g. the dog-name review) and anything waiting on a person.
3. Open requests from other components and their state.
4. **Betfair history before 2017** (ROADMAP P4, decided 2026-12-09): planned, blocked or dropped? Exchange prices
   now start in 2017 (tracker LiveData).
5. The odd `off` snapshot `loop_secs` range (-35,390 to +80,846 s; noted 2026-12-11): known, or worth a look?
