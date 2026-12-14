"""Config-file adapters: static configuration shipped with the package (no DB, no state).

``MetricList.csv`` is a copy of legacy ``PyVarCalculator/MetricList.csv`` (sha256 in ``constants.METRIC_LIST_SHA256``).
``MasterVariableLists/<COUNTRY><SPORT>.csv`` are copies of legacy ``PyUtils/MasterVariableLists/`` (sha256 in
``constants.MASTER_VARIABLE_LIST_SHA256``).
"""

from __future__ import annotations

import hashlib
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from varlablegacy.legacy.context import Country, Sport

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.constants import METRIC_LIST_SHA256

METRIC_LIST_COLUMNS = ("CalcType", "StartsWith", "Contains", "EndsWith", "DerivativeLevel", "Aggregation",
                       "PrimaryOneOf", "KnownPreRace", "Jurisdictions")


def load_metric_list(path: str | Path | None = None) -> pd.DataFrame:
    """C02 (V014) metric parameters, read as legacy does.

    Legacy: ``PyVarCalculatorStatic.py:VarCalculatorStatic.__init__`` (line 38):
    ``pd.read_csv(<MetricList.csv>).replace(np.nan, '')``. Empty cells become ``''``, ``KnownPreRace`` is bool,
    ``DerivativeLevel`` int. Without ``path`` the shipped copy is read and its checksum verified.
    """
    if path is None:
        raw = resources.files("varlablegacy.legacy.config").joinpath("MetricList.csv").read_bytes()
        if hashlib.sha256(raw).hexdigest() != METRIC_LIST_SHA256:
            raise ValueError("shipped MetricList.csv does not match the legacy checksum")
        src = resources.files("varlablegacy.legacy.config").joinpath("MetricList.csv")
        with resources.as_file(src) as p:
            df = pd.read_csv(p, dtype=object)
    else:
        df = pd.read_csv(path, dtype=object)
    if tuple(df.columns) != METRIC_LIST_COLUMNS:
        raise ValueError(f"unexpected MetricList columns {list(df.columns)}")
    df = df.replace(np.nan, "")
    df["DerivativeLevel"] = df["DerivativeLevel"].astype(int)
    known = df["KnownPreRace"].str.upper()
    if not known.isin(["TRUE", "FALSE"]).all():
        raise ValueError("KnownPreRace must be TRUE/FALSE")
    df["KnownPreRace"] = known.eq("TRUE")
    return df


def load_master_variable_list(country: Country, sport: Sport, is_post_race: bool,
                              path: str | Path | None = None) -> tuple[str, ...]:
    """Legacy config ``VariableList``: the model columns a static requests.

    Legacy ``PyUtils/Utils.py:GetConfigClass`` (line 901):
    ``pd.read_csv(MasterVariableLists/<Country.name><Sport.name>.csv)
    ["VariableName"].str.replace("_xxx_", "_fin_" if isPostRace else "_liv_").tolist()``. Order and duplicates kept.
    Without ``path`` the shipped copy is read and its checksum verified; a combination with no list raises
    ``FileNotFoundError`` (legacy fails the same way).
    """
    label = country.name + sport.name
    if path is None:
        res = resources.files("varlablegacy.legacy.config").joinpath("MasterVariableLists", label + ".csv")
        if not res.is_file():
            raise FileNotFoundError(f"no master variable list for {label}")
        raw = res.read_bytes()
        if hashlib.sha256(raw).hexdigest() != k.MASTER_VARIABLE_LIST_SHA256.get(label):
            raise ValueError(f"shipped master variable list {label}.csv does not match the legacy checksum")
        with resources.as_file(res) as p:
            df = pd.read_csv(p, dtype=object)
    else:
        df = pd.read_csv(path, dtype=object)
    phase = k.MASTER_LIST_POST_RACE if is_post_race else k.MASTER_LIST_PRE_RACE
    return tuple(df[k.MASTER_VARIABLE_LIST_COLUMN].str.replace(k.MASTER_LIST_PLACEHOLDER, phase, regex=False))
