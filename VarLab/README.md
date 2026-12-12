# VarLab

Constructs as-at race/runner variables for probability models. The source is DBLab's GBGB results and exchange price database, attached read only. See `CLAUDE.md` for the rules, `docs/VARIABLE_NOTES.md` for conventions, and `docs/DECISIONS.md` / `docs/STATUS.md` for decisions and state.

VarLab is the `VarLab/` folder of the monorepo; run everything below from this folder. Outputs go to `VarLab/outputs/`.

## Setup
```
python -m venv .venv
.venv\Scripts\python -m pip install -e .[test]
```

## Commands
```
.venv\Scripts\python -m varlab.cli check        # attach DBLab read only; check model.* contract + DATA_NOTES rules
.venv\Scripts\python -m varlab.cli build-canon  # check, then build canon.event (canonical schema) in outputs\varlab.duckdb
.venv\Scripts\python -m varlab.cli build-measures  # meas.run: bounded per-run measures (after build-canon)
.venv\Scripts\python -m varlab.cli build-features   # feat.* + feat.catalog (after build-measures)
.venv\Scripts\python -m varlab.cli build-market --lead 60   # canon.market_m060: exchange prices at 60 s to go (after build-canon)
.venv\Scripts\python -m pytest -q               # tests (live-data tests skip if DBLab is locked or canon.event not built)
```
Don't run these while DBLab's 06:00 update is running.

## Layout
- `src/varlab/`
  - `config.py`: paths, the supported contract version, exchange snapshot points;
  - `source.py`: read-only attach;
  - `contract.py`: interface and rule checks;
  - `canonical.py`: canonical schema v0.1, adapter interface, build + validation (`docs/CANONICAL.md`);
  - `sources/dblab_gbgb/`: the GBGB adapter (`adapter.sql`) -> `canon.event`;
  - `measures.py`: `meas.run`, the bounded per-run measures;
  - `engine/kernels.py`: numba kernels (decayed aggregates, last k, count since);
  - `features/`: feature families (`e1.py`) and the build (`build.py`); `store.py`: feature tables + catalog;
  - `report.py`: the signal screen;
  - `market.py`: the only reader of the exchange views (past days + current race up to the decision point);
  - `asat.py`: leakage harness (day rule + decision-point market rule);
  - `cli.py`.
- `tests/`: synthetic-source tests (a GBGB-like source and a trots-like second source) plus live integration tests.
- `outputs/varlab.duckdb`: derived and rebuildable, not in git.
