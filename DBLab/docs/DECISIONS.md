# DBLab decisions

Component decisions, newest first. Cross-cutting decisions are in the repo root `docs/DECISIONS.md`.

## 2026-12-10: two update modes, scoped exchange relinking, automatic new-name decisions

- **Why:** the 06:00 `update` took 52 min on 10 Dec, against about 3 min before exchange prices (contract 2.0).
  It reads only new or changed files, but it relinked exchange prices for all history (410k LiveData races) on
  every run. Name review also needed a person for every new-name pair, although the suggestion was almost always
  right: likely same was decided same 99 of 99 times, and likely different was decided different 182 of 183.
- **Decided:**
  - `update --mode lite` (default, daily): incremental build. Exchange prices are relinked only for the dates that
    changed: LiveData days loaded since the last build, plus the dates of rebuilt meetings. A link only joins races
    on the same date, so this gives the same tables as a full relink (tested). A change to `ref/ld_track_map.csv`
    falls back to a full relink.
  - In lite, LiveData looks back 7 days (the GBGB fetch window) and lists only days not yet loaded. The tracker
    only writes today's folder, so loaded days don't change until archived. `--mode all` re-checks 60 days.
  - In lite, new-name pairs suggested likely same / likely different are decided automatically
    (`decided_by = auto` in `ref/alias_decisions.csv`). Unclear pairs wait for a person. An automatic merge is
    made only when it leaves every existing name where it is; otherwise the pair waits, because older meetings
    would change. After an automatic merge, the run's meetings are rebuilt so it applies the same morning.
  - `update --mode all` (by hand, occasionally): full build and all candidate lists, no automatic decisions.
    Automatic decisions are verified in the review UI (filter "Automatic, unverified", Confirm button).
    A person's decision is never replaced by an automatic one.
  - Each step prints `[time] <step>: N.Ns` in the update log.
- **Contract:** the `model.*` columns don't change, so `MODEL_CONTRACT_VERSION` stays the same. Automatic merges
  can change which entity ID a new spelling gets (DATA_NOTES D4).
