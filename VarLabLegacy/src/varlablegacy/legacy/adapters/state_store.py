"""State-store interface (fixed at D1, ARCHITECTURE §3.7) and the first implementation, ``LegacyBinaryStore``.

``LegacyBinaryStore`` **imports** legacy ``.df`` binaries (pickled pandas frames) read-only. It never writes: ``save``
raises until design gate D2 chooses the new store. It refuses production locations outright (CLAUDE.md,
``PRODUCTION_BINARIES_ACCESS = READ-ONLY``): parity runs use ``snapshots/`` or the harness work dirs.

Legacy: ``PyVarCalculatorService.py:_PopulateEndOfPriorPeriodDataFrames`` (lines 307-335) and the resulter month-walk
check in ``CalcVariablesStatic`` (lines 112-118). Legacy applies no down-cast on load (the files are written after
V173).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal, Protocol

import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.context import Country, RunContext, Sport


class StateNotAvailable(RuntimeError):
    """A state frame was needed but is not valid (e.g. a month walk ran without the roll-forward stage)."""


class ReadOnlyStore(PermissionError):
    """Writing state, or opening a production location, was attempted."""


def _prefix(country: Country, sport: Sport) -> str:
    """``PyVarCalculatorService.py:28``: ``Data.{Country.name}.{Sport.name}.AllVars``."""
    return k.STATE_FILE_PREFIX.format(country=country.name, sport=sport.name)


def is_production_path(path: str) -> bool:
    p = os.path.normcase(os.path.abspath(path)) + os.sep
    unc = p.startswith("\\\\") or str(path).startswith(("\\\\", "//"))
    return unc or any(m in p for m in k.PRODUCTION_PATH_MARKERS)


class PriorState:
    """End-of-prior-period state, loaded lazily per frame: legacy ``endOfPriorPeriodAllTimeData``,
    ``endOfPriorPeriodAggregates``, ``endOfPriorPeriodCompetitorAggregates``.

    Each frame is loaded on first access, so a plan that needs no state reads nothing (CLAUDE.md: compute only what is
    requested). ``invalidate`` marks the state stale (a period ran without rolling it forward); later access raises.
    """

    def __init__(self, loaders: dict[str, Any], source: str) -> None:
        self._loaders = loaders
        self._frames: dict[str, Any] = {}
        self.source = source
        self._stale: str | None = None
        self._key_caches: dict[str, dict] = {}

    def key_cache(self, what: str) -> dict:
        """Scratch cache of derived key arrays for the loaded frame ``what`` (T2 F2, ARCHITECTURE §3.6: state key codes
        built once per loaded state, not per perm and call). Lives as long as the frame; cleared by :meth:`invalidate`."""
        return self._key_caches.setdefault(what, {})

    def _get(self, what: str):
        if self._stale is not None:
            raise StateNotAvailable(f"prior state is stale: {self._stale}")
        if what not in self._frames:
            self._frames[what] = self._loaders[what]()
        return self._frames[what]

    @property
    def all_time(self) -> pd.DataFrame:
        return self._get(k.STATE_ALLTIME)

    @property
    def aggregates(self) -> pd.DataFrame:
        return self._get(k.STATE_AGGREGATES)

    @property
    def competitor_aggregates(self) -> list[pd.DataFrame]:
        return self._get(k.STATE_COMPETITOR_AGGREGATES)

    @property
    def stale(self) -> bool:
        """True after :meth:`invalidate` (a period ran without rolling the state forward)."""
        return self._stale is not None

    @property
    def loaded(self) -> tuple[str, ...]:
        return tuple(self._frames)

    def invalidate(self, reason: str) -> None:
        self._stale = reason
        self._frames.clear()
        self._key_caches.clear()


class StateStore(Protocol):
    def load(self, ctx: RunContext, run_start: date, intramonth: bool) -> PriorState: ...

    def version(self, ctx: RunContext, run_start: date, intramonth: bool) -> str: ...

    def period_done(self, ctx: RunContext, month_start: date, month_end: date) -> bool: ...

    def save(self, ctx: RunContext, frames: dict[str, Any], kind: Literal["monthly", "intramonth"],
             period: tuple[date, date] | None = None, overwrite: bool = False) -> dict[str, Any]: ...


class MemoCache(Protocol):
    """Ratings / DB-result memoisation with explicit keys (no mtime rules, HD3). Implemented at D2."""

    def get(self, key: Any) -> object | None: ...

    def put(self, key: Any, value: object) -> None: ...
