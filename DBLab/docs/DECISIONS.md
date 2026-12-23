# DBLab decisions

Component decisions, newest first. Cross-cutting decisions are in the repo root `docs/DECISIONS.md`.

## 2026-12-23: weights of 0 and implausible weights become NULL (ModelLab request, contract 2.3)

- **Request:** `ModelLab/docs/requests/DBLAB_zero_weights.md` (2026-12-23): `model.run.weight_kg` was 0.0 on 5,894
  runs, and 22 runs were under 15 or over 50 kg.
- **Found:** the zeros are in the source: GBGB's `resultDogWeight` is `0` (5,842 runs) or `00.0` (52) in every copy
  of those races, meaning not given. The out-of-range values are as published, not parse errors: keying errors
  (`2666.0` for 26.66, `249.0` for 24.9, `358332`) and unrecoverable values (`00.5`, `7.4`).
- **Decided by the human:** valid range 18 to 45 kg (narrower than the 15-50 proposed; it moves 6 more runs, 45.1 to
  50.0 kg, and none fall between 15 and 18). Outside it, and for 0, `weight_kg` is NULL. No repair of keying errors:
  most are a safe guess but some aren't, and a guessed weight looks real. `core.run.weight_raw` and
  `model.run.weight_raw` keep the published text. A WARN QA check (new items) lists published weights outside the
  range. Rules in DATA_NOTES F3.
- **Contract:** 2.3 (a column added and values changed from 0 to NULL; `weight_kg` keeps its meaning). Weight
  features computed before build 2.3 should be recomputed.

## 2026-12-12: track geometry may be sourced online (VarLab request)

- **Approved by the human:** first in the VarLab chat on 2026-12-11, and confirmed for DBLab chats on 2026-12-12.
- **Scope:** track geometry and race-distance figures for `ref/track_geometry.csv` and `ref/track_distance.csv`
  (plan: `docs/plans/TRACK_GEOMETRY.md`). Public track websites, GBGB track pages and published track guides only,
  read only. No paid sources, no logins and no automated crawling: pages are read one by one while curating.
- **Provenance:** each row keeps its source URL and the date it was retrieved. No local copies of pages and no quotes
  are stored.
- **Order:** part A (geometry, contract 2.1) first. Part B (bend events from race comments) comes after A, with its
  own gate.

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
