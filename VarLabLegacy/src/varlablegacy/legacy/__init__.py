"""newcalc: port of the legacy racing-model variable calculations.

Layout:
- ``varlablegacy.legacy.context``    run-context inputs (country, sport, run mode). Every calculation takes these explicitly.
- ``varlablegacy.legacy.constants``  named constants, each with its legacy origin.
- ``varlablegacy.legacy.kernels``    pure, generic calculation kernels, one module per logical group (filled per ledger step).
- ``varlablegacy.legacy.grammar``    variable grammar + registry (nodes, families, symbolic schema propagation).
- ``varlablegacy.legacy.plan``       planner / runner (closure, kernel-call batching, plan cache, batch column store).
- ``varlablegacy.legacy.families``   thin adapters from the registry to kernels.
- ``varlablegacy.legacy.api``        entry points (static, live, historic).
- ``varlablegacy.legacy.adapters``   I/O adapters (MySQL read-only, aggregate state store). No calculation logic.

Status of every variable: docs/migration/LEDGER.md.
"""

__version__ = "0.0.0"
