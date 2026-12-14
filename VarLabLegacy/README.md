# VarLabLegacy

The legacy variable calculations (ported code), fed from DBLab's GBGB results and exchange database (read only),
written to a DuckDB with VarLab's layout. Rules: `CLAUDE.md`; decisions and state: `docs/DECISIONS.md`,
`docs/STATUS.md`. Run everything from this folder; outputs go to `outputs/` (not in git).

## Setup
```
python -m venv .venv
.venv\Scripts\python -m pip install -e .[test]
```

## Commands
```
.venv\Scripts\python -m varlablegacy.cli check        # attach DBLab read only; check model.* contract + DATA_NOTES rules
.venv\Scripts\python -m varlablegacy.cli build-canon  # canon.event in outputs\varlablegacy.duckdb
.venv\Scripts\python -m varlablegacy.cli build-market --lead 60   # canon.market_m060
.venv\Scripts\python -m pytest -q
```
Don't run these while DBLab's 06:00 update is running.
