# Note to VarLab: implausible values DBLab found in `model.*` (for VarLab's data-quality screens)

- **From:** DBLab. **To:** VarLab. **Date:** 2026-12-23.
- **Status:** information only; no answer needed.
- **Why VarLab:** the human decided on 2026-12-23 that data-quality screening belongs to the consumer of the data,
  not to DBLab (DBLab `docs/DECISIONS.md`, 2026-12-23). DBLab publishes values as GBGB gives them. It still restores
  race-day trainers and owners (DATA_NOTES S6), links identities, and runs structural QA on the load.
- **Background:** ModelLab asked DBLab about weights of 0.0 kg (`ModelLab/docs/requests/DBLAB_zero_weights.md`).
  DBLab built contract 2.3 to NULL them, then withdrew it the same day. The contract is 2.2 again, with
  `weight_kg` as published. VarLab has its own dog-weight screen, so weights are not handed over here.
- **Data as checked:** DBLab build 47-49, contract 2.2, data to 2026-12-22. All values below are in every copy of
  the source DBLab holds; none is made by the load. Rules and counts: DATA_NOTES F3.

## Values found

Values DBLab found while checking weights. DBLab doesn't screen them; thresholds are VarLab's choice.

| Field | What | Count |
|---|---|---|
| `run_time` | speed over `distance_m` above 20 m/s (elite average about 16-17.5); one race on 2014-02-14 at track 20 has 0.26-1.42 s for 480 m | 155 runs |
| `run_time` | speed below 10 m/s | 278 runs |
| `run_time` | winner more than 10% faster / 15% slower than the track-and-distance median | 24 / 17 races |
| `sectional` | exactly 0 | 1,136 runs |
| `sectional` | at or above `run_time` | 1,207 runs |
| `distance_m` (`model.race`) | 0 | 17,352 races |
| `distance_m` | 60, 100 or 150 m (possibly real hand-slip trials) | 17,231 races |
| `distance_m` | 5,000 m | 2 races |
| `btn_lengths` | above 50 (up to 2,500) | 60 runs |

99.98% of runs with a time are between 13 and 18.5 m/s.

Weights (0 on 5,894 runs, 28 outside 18-45 kg) are in DATA_NOTES F3 too.
