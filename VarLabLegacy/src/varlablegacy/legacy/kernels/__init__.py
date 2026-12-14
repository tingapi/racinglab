"""Kernels (layer 1): generic, pure, vectorised calculation functions, one module per logical group.

Parameterised by column names, tuples and config; no I/O; never see the registry (families adapt them). Each ported
function's docstring states the VAR_ID, the legacy source location, units and any DISC-### ids. Moved from
``varlablegacy.legacy.variables`` in build step B2 (2026-11-27).
"""
