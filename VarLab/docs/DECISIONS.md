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
- 2026-12-11: **As-at rule replaced (the human):** a past race's data (results, times, weights, prices, everything)
  is known only **from the day after** it ran. A variable for race R on day D uses races with `race_date < D`: no
  intra-day results, not earlier races at the same meeting, not that morning's trials. Supersedes the 2026-12-09
  "went off before R" rule; `event_seq` stays for ordering only.
- 2026-12-11: **Current-race market (the human):** VarLab may read DBLab's exchange views. For the race itself only
  its market (prices, volumes, matched amounts), and only from snapshots at or before the **decision point**, a lead
  L of 120 … 15 or 0 s before the advertised off: a feature set built for L = 60 never sees a snapshot with less than
  60 s to go. Never the `off` point and never `model.race_bf` for the current race. `varlab.market` is the only
  reader of the exchange views; the as-at harness checks both rules.
- 2026-12-11: Contract major 2 only (1.x has no exchange views). The contract check now also verifies on the data that
  no snapshot uses a loop after its point (DATA_NOTES B7), the guarantee the decision-point filter relies on.
- 2026-12-11: Scope of this step: interface + `base.market_<point>` (one row per runner at one lead). No features
  until P1 is approved.
