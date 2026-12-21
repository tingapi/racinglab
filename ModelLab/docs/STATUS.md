# Status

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
