"""Core types of the variable grammar (layer 2) and plan (layer 3).

Design: ``docs/migration/ARCHITECTURE.md`` §3.2 (D1, approved 2026-11-27); final signatures fixed in build step B1
(``docs/migration/build/B1.md`` §3).
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

import numpy as np


class Stage(IntEnum):
    """Fixed stage order, from legacy ``PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (ARCHITECTURE §3.4)."""

    RUN_CONTROL = 0
    INPUTS = 1
    BASE = 2
    PRICE_FINAL = 3
    OUTCOME = 4
    DAYS_SINCE = 5
    HISTORIC = 6
    COMPETITOR = 7
    HEAD_TO_HEAD = 8
    DELTA = 9
    RATINGS = 10
    PRICE_LIVE = 11
    ROLL_FORWARD = 12
    OUTPUT = 13


# Column name -> dtype (``None`` where no generator needs the dtype). Generators may test presence only (R4).
Schema = Mapping[str, np.dtype | None]


@dataclass(frozen=True)
class Node:
    """One producible column.

    ``inputs`` are names of other nodes (or stage-1 source columns). Nodes with equal ``(family, call_key)`` run in one
    kernel call. ``params`` are the kernel parameters; they are not part of equality or hashing.
    """

    name: str
    family: str
    stage: Stage
    inputs: tuple[str, ...] = ()
    call_key: Hashable = None
    params: Mapping[str, Any] = field(default_factory=dict, compare=False, hash=False)


@dataclass(frozen=True)
class KernelCall:
    """A batch of nodes of one family that run together."""

    family: str
    stage: Stage
    call_key: Hashable
    nodes: tuple[Node, ...]

    @property
    def outputs(self) -> tuple[str, ...]:
        return tuple(n.name for n in self.nodes)


@dataclass
class ColumnBlock:
    """Columns a kernel call returns, row-aligned with the batch (numpy arrays or pandas Series with legacy dtypes)."""

    columns: dict[str, Any]
