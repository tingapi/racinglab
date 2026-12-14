"""Placeholders for ledger rows still TODO: they claim names for the *not yet ported* report (B1.md §3).

Coarse name patterns from ARCHITECTURE §1.2. A reporting aid only: never decides a value. Each port replaces its
placeholder by a real family; when the ledger has no TODO row left, this module is empty.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PatternPending:
    name: str
    ledger_rows: str
    pattern: str

    def claims(self, name: str) -> bool:
        return re.search(self.pattern, name) is not None


PENDING: tuple[PatternPending, ...] = (
    PatternPending("historic", "C01 (V008-V011, V020, V021)", r"^h[a-z]*_(rw\d+|logadj|inv)_"),
    PatternPending("run_level", "V020, V021, V029, V033",
                   r"^(ru|ra|me|tr|rn|po|rp|eo)_"),
)
