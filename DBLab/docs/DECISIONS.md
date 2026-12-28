# DBLab decisions

Component decisions, newest first. Cross-cutting decisions are in the repo root `docs/DECISIONS.md`.

## 2026-12-28: exchange prices from 2017 only, for now

- **Decision (the human):** proceed with Betfair prices from 21 Mar 2017 onwards only (the tracker's LiveData logs,
  DATA_NOTES B5). No price history before 2017 is sought for now.
- **Why it was open:** DBLab holds no earlier price source. The Betfair Historic Data service needs an account
  login, and its detailed tiers are paid. The sourcing rule (2026-12-12) allows neither.
- **Effect:** nothing to build. ROADMAP P4 backtests start in 2017. To revisit, the human supplies files or records
  an exception to the sourcing rule.

## 2026-12-23: DBLab stores and restores; readers screen for plausibility

- **Decided by the human:** data-quality screening (is a weight, time, distance plausible?) belongs to the consumer
  of the data (VarLab), not to DBLab, which acquires and stores it. DBLab publishes values as the source gives
  them. Contract 2.3 (weights of 0 or outside 18-45 kg as NULL, `weight_raw`, a QA check; ModelLab request
  `ModelLab/docs/requests/DBLAB_zero_weights.md`) was built, live from 08:56 to about 10:00 on 23 Dec, then
  withdrawn before it was pushed; the contract is back to 2.2 with `weight_kg` as published. VarLab has its own
  dog-weight screen in its data-quality suite, so DBLab hands nothing over for weights; the other implausible
  values found are passed on as information in `docs/requests/VARLAB_data_screening.md`. The known source values
  are listed in DATA_NOTES F3.
- **Rules DBLab must keep** (the human, same day), both now guarded by `tests/test_connection_rules.py`:
  - Trainers before Jun 2019 come from the thedogs.co.uk race-day pages where GBGB's copy is late (S6): GBGB's
    copies of that period hold trainers as at 30 May 2019.
  - A run's trainer and owner are the first value published; every other field comes from the latest scrape
    (`core.meeting_source.chosen`). The dog name and the season are also first published, confirmed by the
    human the same day: GBGB overwrites them with current values in the same way (S6).
- **Still DBLab's:** parsing (text that is not a number or date goes to `core.parse_issue`), identity (dog aliases,
  name merges), and structural QA (duplicate IDs, entries, winners, forecasts, schema drift), which checks the load,
  not the values.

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
