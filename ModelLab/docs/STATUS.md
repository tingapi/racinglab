# Status

**2026-12-21: part B, the clogit replication of VarLab's pre-complex benchmark: MATCH (awaiting the human's review).**
- Written from `VarLab/docs/BENCHMARK.md` and the published store only (VarLab's script not read):
  `src/modellab/clogit.py` (Newton, ridge, step halving, no-variation drop), `scoring.py`, `folds.py`
  (walk-forward check; leave-one-year-out only with `benchmark_only`), `bench/varlab.py` (`modellab bench-varlab
  load|run|compare`). Tests: 29 pass.
- Load (store open about 2 min, VarLab idle): 664,363 rows, 112,002 races, as the spec; no feature rows missing; no
  contract drift since VarLab made its reference. Cache in `outputs/varlab_benchmark/data`.
- Steps 0 and 2-6, panel and walk-forward, every fold: every race's log P(winner) within 8.6e-11 of VarLab's
  (target 1e-6); scores equal to 5e-14; same races, field sizes, winners, kept/dropped columns, iterations;
  coefficients within 2.3e-8; standardisation and E9-E13 fills identical. Panel 0.146242 / 0.155102 / 0.156586 /
  0.158003 / 0.159313 / 0.160061; walk-forward 0.148257 / 0.154673 / 0.156032 / 0.157082 / 0.157804 / 0.158523.
- Report: `reports/varlab_benchmark.md`. Fits: about 13 min in all (24 distinct fits, up to 64 s each).

**2026-12-19: part A, the connection layer (approved by the human ahead of P2).**
- Python project: `pyproject.toml` (duckdb, numpy, pandas; pytest), `.venv` on Python 3.12 (duckdb 2.0.1).
- Input layer `src/modellab/inputs.py`, stores in `src/modellab/config.py`: `open_stores(...)` attaches DBLab
  (`model.contract`, major 2), VarLab (`feat.contract`, major 0) and VarLabLegacy (`legacy.contract`, major 0)
  read-only in an in-memory connection, checks each contract first (one row, supported major), refuses unpublished
  schemas (`Inputs.table`), returns the contract rows for provenance, and closes on exit. A store held by a writer
  raises StoreBusy. `modellab check` prints each contract; it opens the real files, so run it only when no build or
  update is running.
- Tests: 21 pass, on dummy stores only (including a writer in another process: StoreBusy, the writer unaffected).
- Real check 2026-12-19 (DBLab and VarLabLegacy idle): dblab OK, contract 2.2, build 43, data to 2026-12-18;
  varlablegacy OK, store 0.1, data 2014-01-06..2026-11-30, built from DBLab contract 2.1, builds 36-37 (a snapshot,
  not refreshed daily). The first run found DBLab's model.contract is a view: the check now accepts a view.
  2026-12-21, all three OK: dblab 2.2 build 45 (data to 2026-12-20); varlab store 0.1 (data 2014-01-06..2026-12-11,
  1,671 variables in 38 tables, built from DBLab contract 2.1 build 33); varlablegacy 0.1 as before.
- Request to VarLab: `docs/requests/VARLAB_benchmark.md`, answered 2026-12-21 (VarLab commit `fdba52d`):
  `feat.contract` store 0.1, `VarLab/docs/STORE.md`, `VarLab/docs/BENCHMARK.md`, reference files in
  `VarLab/outputs/benchmark/`. Reference scores, steps 0 and 2-6: panel 0.1462 / 0.1551 / 0.1566 / 0.1580 / 0.1593 /
  0.1601; walk-forward 0.1483 / 0.1547 / 0.1560 / 0.1571 / 0.1578 / 0.1585.

**Next:** part B (awaiting the human's approval):
the clogit replication of the ladder's steps 0 and 2-6, panel and walk-forward (`docs/DECISIONS.md`, 2026-12-19).

**2026-12-09:** folder created in P0 (rules, docs, settings only).
