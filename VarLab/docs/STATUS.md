# Status

**2026-12-11 (later): feature framework recorded** in `docs/FEATURE_FRAMEWORK.md` from the human's primer
(dimensions, families, attributes, principles; open questions listed there). Agreed since: half-lives, finish-time bound, cross selection
(2a). Sent to DBLab: `docs/requests/DBLAB_TRACK_GEOMETRY.md`. Next: agree the build order (section 5), approve P1. Still no variable code.

**2026-12-11: exchange prices + new as-at rules** (docs/DECISIONS.md, VARIABLE_NOTES "As-at rules", "Exchange
market"). Past races count from the next day only; the current race's market only up to the decision lead.

- `varlab.market` (the only reader of the exchange views), `asat` rewritten (`Inputs`, day rule, `lead_s`),
  contract major 2 only with B6/B7 checks, `cli build-market --lead L` -> `base.market_<point>`.
- **Waiting for DBLab's next build:** the contract check fails B6: 1,357 runners in `model.bf_price` (58 dogs
  re-issued a dogId, D1) carried the source dogId instead of the main dogId. Fixed in DBLab's `model_views.sql`
  (commit 226e793, checked read-only on the live data); it applies when DBLab next builds (the 06:00 update).
  Until then `check`, `build-base` and `build-market` stop, and the live contract test fails.
- Verified on the real DB by building directly (bypassing the check): `base.event` 4,970,374 rows;
  `base.market_m060` 4,067,289 race runners, BF win price at m060 for 49.8% (2017) … 91.1% (2026), in line with
  DATA_NOTES B7; equal to `model.bf_price` at m060 (0 mismatches); at lead 60 a race's views hold only m120…m060.
- Tests: 40 total; 39 pass, `test_live_dblab_contract` fails until the DBLab fix.

**Next:** after DBLab's next build, re-run `check`, `build-base`, `build-market --lead 60` and the full tests. Still at the gate: no variables until P1 is approved.

**2026-12-09 (P0):** moved from the repo root into `VarLab/` (history kept); `.venv` recreated here; outputs now in
`VarLab/outputs/`. Fixed a test bug: `test_live_base_matches_model_run` leaked a read-only connection when it
skipped, which made the next live test fail while DBLab was locked. With DBLab locked by a Betfair load at the time:
15 passed, 2 live tests skipped; the full 17 need a re-run when DBLab is free.

**2026-12-09:** stage 1 done (interface + attach), at the gate.

- **Source:** DBLab attached read only. The contract check passes: contract 1.0, 68 columns, 6 DATA_NOTES rules.
- **`base.event`:** built in `outputs/varlab.duckdb`, about 4.97M runner rows (one per `model.run` row), about 30 s.
- **As-at harness:** `varlab.asat` passes an as-at variable and catches two kinds of leak, on synthetic and live data.
- **Tests:** 17 pass.

**Next:** at the gate, no variable work yet. Agree the first variable families and how to build them (specs, windows and decay, calibrations, ratings, incremental runs).
