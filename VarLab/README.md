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
.venv\Scripts\python -m varlab.cli build-base   # check, then build base.event in outputs\varlab.duckdb
.venv\Scripts\python -m varlab.cli build-market --lead 60   # base.market_m060: exchange prices at 60 s to go (after build-base)
.venv\Scripts\python -m pytest -q               # tests (live-data tests skip if DBLab is locked or base not built)
```
Don't run these while DBLab's 06:00 update is running.

## Layout
- `src/varlab/`
  - `config.py`: paths, the supported contract version, exchange snapshot points;
  - `source.py`: read-only attach;
  - `contract.py`: interface and rule checks;
  - `base.py` + `sql/base.sql`: `base.event`;
  - `market.py`: the only reader of the exchange views (past days + current race up to the decision point);
  - `asat.py`: leakage harness (day rule + decision-point market rule);
  - `cli.py`.
- `tests/`: synthetic-source tests plus live integration tests.
- `outputs/varlab.duckdb`: derived and rebuildable, not in git.
