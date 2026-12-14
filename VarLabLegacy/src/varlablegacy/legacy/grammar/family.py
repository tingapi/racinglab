"""Family protocol: a generator of nodes for one formula family, plus a thin adapter that runs its kernel.

Kernels never see the registry (ARCHITECTURE §3.2). A family's ``generate`` depends on the column **schema** only, never
on data values (risk R4). ``run`` pulls inputs from the run environment, calls the kernel and returns a ColumnBlock.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from varlablegacy.legacy.grammar.types import ColumnBlock, KernelCall, Node, Schema, Stage

if TYPE_CHECKING:
    from varlablegacy.legacy.context import RunContext
    from varlablegacy.legacy.plan.runner import RunEnv
    from varlablegacy.legacy.runconfig import Config


@runtime_checkable
class Family(Protocol):
    name: str
    stage: Stage

    def generate(self, schema: Schema, ctx: RunContext, cfg: Config) -> Iterable[Node]: ...

    def run(self, call: KernelCall, env: RunEnv) -> ColumnBlock: ...


@runtime_checkable
class PendingFamily(Protocol):
    """Placeholder for a ledger row that is still TODO: claims names for the *not yet ported* report only.

    It never produces a node or decides a value (B1.md §3).
    """

    name: str
    ledger_rows: str

    def claims(self, name: str) -> bool: ...
