# Decisions

One dated line per decision, newest last.

- 2026-12-07: Project created, independent of all earlier work on this machine. Source of truth: local files only
  (location to be decided). No database, no `newcalc`, no legacy frames.
- 2026-12-09: Source of truth is DBLab's DuckDB (`E:\Claude\DBLab\data\gbgb.duckdb`), attached read-only; no
  copies of the data. This replaces "local files only / no database" for that one database. Read `model.*` only and
  check `model.contract` (version 1.x supported).
- 2026-12-09: Every variable is as-at the off: only races that went off before the race in question (ordered by
  `off_datetime_utc`, `race_id`; trials first on their day; earlier races at the same meeting count).
- 2026-12-09: Stage 1 = interface + attach + `base.event` + as-at test harness only. Gate: no variable work until the
  human approves the next stage.
- 2026-12-09: Support DBLab `model.contract` major 2 as well as 1. DBLab 2.0 replaced its Betfair views (LiveData
  source: `model.race_bf`, `model.bf_price`, new `model.bf_market` / `model.bf_exacta`); VarLab reads none of them.
