"""The protected years (docs/PLAN_FINAL_MODEL.md section 2): 2025 and 2026 are kept for the human's simulations.

Nothing in P2 scores a race of a protected year or uses one to choose anything. A protected year's results may only
be training data for later days. Every scoring, selection and row-building function calls `refuse` first.
"""
import numpy as np

PROTECTED_FROM = 2025


class ProtectedYear(RuntimeError):
    pass


def refuse(years, what):
    """Raise if any of `years` is protected. `what` names the action, for the message."""
    y = np.asarray(years).ravel()
    if y.size and int(y.max()) >= PROTECTED_FROM:
        bad = sorted({int(v) for v in y if v >= PROTECTED_FROM})
        raise ProtectedYear(f"{what}: {bad} protected for the simulations (from {PROTECTED_FROM})")
