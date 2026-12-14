"""Per-run configuration: the country/sport config branches the families read, built once per session.

Legacy holds these on the config class built by ``PyUtils/Utils.py:GetConfigClass``. Only fields needed by ported
families are here; each later port adds what it needs (ARCHITECTURE §3.3, *Config, not code*).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.config_files import load_master_variable_list
from varlablegacy.legacy.context import RunContext, all_time_metrics, info_columns, update_cell_column_mapping


@dataclass(frozen=True)
class UpdateCellColumnGroups:
    """Legacy ``UpdateCellPriceColumnDictionary`` / ``StringColumnDictionary`` / ``TimingColumnDictionary`` targets.

    Legacy ``Utils.py:896-898``: filters of ``UpdateCellColumnDictionary`` items by target name, in mapping order.
    """

    price: tuple[str, ...]
    string: tuple[str, ...]
    timing: tuple[str, ...]


def update_cell_column_groups(mapping: dict[str, str]) -> UpdateCellColumnGroups:
    targets = list(mapping.values())
    return UpdateCellColumnGroups(
        price=tuple(t for t in targets if t.startswith(k.UPDATE_CELL_PRICE_PREFIXES)),
        string=tuple(t for t in targets if t in k.UPDATE_CELL_STRING_COLUMNS),
        timing=tuple(t for t in targets if t in k.UPDATE_CELL_TIMING_COLUMNS),
    )


@dataclass(frozen=True)
class Config:
    """Config for one run context. Hashable by context, so plans can be cached per session."""

    ctx: RunContext

    @cached_property
    def update_cell_mapping(self) -> dict[str, str]:
        return update_cell_column_mapping(self.ctx.country, self.ctx.sport, self.ctx.is_post_race)

    @cached_property
    def update_cell_groups(self) -> UpdateCellColumnGroups:
        return update_cell_column_groups(self.update_cell_mapping)

    @cached_property
    def all_time_metrics(self) -> tuple[str, ...]:
        return all_time_metrics(self.ctx.country, self.ctx.sport)

    @cached_property
    def info_columns(self) -> tuple[str, ...]:
        """Config ``InfoColumns`` (``Utils.py:861``), added to every static's info columns (``PyModelService.py:137``)."""
        return info_columns(self.ctx.country, self.ctx.sport, self.ctx.is_post_race)

    @cached_property
    def variable_list(self) -> tuple[str, ...]:
        """Legacy ``VariableList`` (``Utils.py:901``), the model columns a static requests."""
        return load_master_variable_list(self.ctx.country, self.ctx.sport, self.ctx.is_post_race)

    @property
    def retain_empty_columns(self) -> bool:
        """V173 ``retainEmptyColumns``: legacy passes ``CountryName == OZ`` (V036 card)."""
        return self.ctx.country.name == "OZ" or k.RETAIN_EMPTY_COLUMNS   # VarLabLegacy: constants
