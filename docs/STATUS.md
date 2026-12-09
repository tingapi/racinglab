# Status

**2026-12-09:** stage 1 done (interface + attach), at the gate.

- **Source:** DBLab attached read only. The contract check passes: contract 1.0, 68 columns, 6 DATA_NOTES rules.
- **`base.event`:** built in `outputs/varlab.duckdb`, about 4.97M runner rows (one per `model.run` row), about 30 s.
- **As-at harness:** `varlab.asat` passes an as-at variable and catches two kinds of leak, on synthetic and live data.
- **Tests:** 17 pass.

**Next:** at the gate, no variable work yet. Agree the first variable families and how to build them (specs, windows and decay, calibrations, ratings, incremental runs).
