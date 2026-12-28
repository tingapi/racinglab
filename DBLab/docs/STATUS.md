# DBLab status

Current state of DBLab, newest entry first. Rules are in `DATA_NOTES.md`, decisions in `DECISIONS.md`.

## 2026-12-26

**Live database** (`data/gbgb.duckdb`, read from `model.contract`):

- Contract **2.2** (415 columns pinned in `tests/model_contract_columns.csv`). Contract 2.3 (weights) was withdrawn
  on 2026-12-23: DBLab publishes values as GBGB gives them, and readers screen them (DECISIONS 2026-12-23).
- Build **55**, 26 Dec 10:34 (full rebuild for the Good Izzy merge), results to 24 Dec.
- The daily update ("GBGB daily update", 06:00) ran cleanly on 24, 25 and 26 Dec: fetch errors 0, load errors 0,
  parse issues 0. Logs are in `data/logs/update_<date>_0600.log`.

**Waiting on a person:** nothing. The one name pair from the 26 Dec run, sire/dam "Good Izzy" / "Good Lzzy", was
decided `same` by the human (littermates Ballyhimikin Ava and Mia); merged in build 55. The merged dam displays as
"Good Lzzy", the spelling on more entries (5 against 4).

**Work in progress:** none. Everything is committed and pushed.

**Requests from other components:**

| Request | From | State |
|---|---|---|
| `ModelLab/docs/requests/DBLAB_zero_weights.md` | ModelLab, 2026-12-23 | Answered by decision, not by a change: DBLab keeps weights as published (contract 2.3 withdrawn) and VarLab's screens treat 0.0 kg as missing (DATA_NOTES F3). ModelLab's file still says "open"; ModelLab to close it. |
| `VarLabLegacy/docs/requests/DBLAB_sectional_coverage.md` | VarLabLegacy, 2026-12-23 | Answered in `docs/SECTIONAL_COVERAGE_ANSWER.md`; closed by VarLabLegacy. |
| `VarLab/docs/requests/DBLAB_TRACK_GEOMETRY.md` | VarLab, 2026-12-11 | Part A done (contract 2.1, `model.track_geometry`, `model.track_distance`, `model.track_hare`). Part B (bend events from race comments) not started; it needs its own gate (`docs/plans/TRACK_GEOMETRY.md`). |
| `VarLab/docs/requests/DBLAB_GEOMETRY_FINDINGS.md` | VarLab, 2026-12-12 | Not reviewed yet: the away time covers distance minus one lap, and some published lap lengths disagree with the timing. For a DBLab chat to check against `ref/track_*.csv`. |
| `VarLab/docs/requests/DBLAB_race_distance.md` | VarLab, 2026-12-28 | Answered in `docs/RACE_DISTANCE_ANSWER.md`: the distances are GBGB's, no correction. VarLab to close it. |
| root `docs/requests/DBLAB_status.md` | root chat, 2026-12-24 | Done: this file. The root chat to close it. |

Outgoing: `docs/requests/VARLAB_data_screening.md` (information only, implausible values found in `model.*`).

**Betfair history before 2017 (ROADMAP P4): blocked, needs a human decision.** Exchange prices come only from the
user's tracker logs (LiveData, from 21 Mar 2017). DBLab holds no earlier price source. The Betfair Historic Data
service needs a Betfair account login, and its detailed tiers are paid. The sourcing rule (DECISIONS 2026-12-12)
allows no paid sources and no logins. Going earlier needs either an exception in DECISIONS or files the human
supplies. If it is dropped, P4 backtests start in 2017.

**The `off` point's `loop_secs` range (-35,390 to +80,846 s): known and harmless.** Checked 2026-12-26:

- Every `suspended` race is within -179 to +240 s of the scheduled off.
- 34 races (469 `off` price rows) fall outside ±300 s, all with `bf_off_basis = 'log_end'`, so the `*_off` flags
  already exclude them. There are three causes:
  - 15 races (13 on 15 Sep 2017 at track 4, 2 on 14 Oct 2017 at track 26) were logged only the evening before, at
    about 23:02. Their "off" price is up to 22 hours early.
  - 2 races (1 Jul 2019, track 16) had logs that ended 16 to 19 minutes before the off.
  - 17 races (2017 to 2024) have a seconds-to-off counter that disagrees with the clock time of the loop.
- Recorded in DATA_NOTES B8 (2026-12-26). No code change.

**Later, not requested:**

- The thedogs weight (`raw.td_run.detail_raw`) is unused.
- README gives about 10 minutes for a full rebuild; it now takes 15 to 25.
