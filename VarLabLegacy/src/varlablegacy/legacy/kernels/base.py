"""V001 kernels: the batch-row step (``CalcBaseVariables``) and base variables level 1.

Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py:CalcBaseVariables`` (lines 42-49) and
``_CalcBaseVariablesLevelOne`` (lines 51-72). Every function takes its columns, edges and labels as parameters; the
column names and config come from the families (``varlablegacy.legacy.families.base``) and ``varlablegacy.legacy.context``.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.aggregates import add_race_aggregates_and_screen


def inner_join_rows(keys: np.ndarray | pd.Series, table_keys: Sequence, table_values: Sequence
                    ) -> tuple[np.ndarray, np.ndarray]:
    """V001: row order and looked-up values of legacy's ``pd.merge(left, table, on=key, how='inner')`` (pandas 1.1.5).

    Legacy: ``PyVarCalculatorStatic.py:CalcBaseVariables`` line 47. Rows whose key is not in ``table_keys`` are dropped.
    The rest are grouped by key in order of first appearance in ``keys``, keeping their original order within a group
    (pandas 1.1.5 factorises the left keys first and group-sorts the join indexer). NaN keys never match.
    ``table_keys`` must be unique (each PlacesPaid key appears once). Returns ``(row positions, values)``.
    """
    codes, uniques = pd.factorize(np.asarray(keys), use_na_sentinel=True)
    tk = pd.Index(table_keys)
    if not tk.is_unique:
        raise ValueError("inner_join_rows: table keys must be unique")
    pos = tk.get_indexer(uniques)                      # table row per unique left key, -1 if absent
    row_pos = np.where(codes >= 0, pos[np.maximum(codes, 0)], -1)
    keep = np.flatnonzero(row_pos >= 0)
    order = keep[np.argsort(codes[keep], kind="stable")]
    values = np.asarray(table_values)[row_pos[order]]
    return order, values


def batch_rows(frame: pd.DataFrame, race_id: str, starter: str, places_paid: Sequence[tuple[int, int]],
               places_column: str) -> pd.DataFrame:
    """V001 batch-row step = legacy ``CalcBaseVariables`` before level 1 (Static:44-47).

    1. V023 ``AddRaceAggregatesAndScreen(df, [(starter, ['cou'])], starter)`` adds ``ra_cou_<starter>``: computed on
       the two columns it reads, then attached by position (same values as legacy's join, without a full-frame copy).
    2. Inner join with PlacesPaid on ``ra_cou_<starter>`` adds ``places_column``, drops runs of races whose starter
       count is not in the table and reorders rows as legacy (``inner_join_rows``). Index reset to ``0..n-1``.
    Units: count / places. DISC ids: none.
    """
    count_col = k.V023_STARTER_COUNT_PREFIX + starter
    if count_col in frame.columns:
        raise ValueError(f"{count_col!r} already in the batch source")   # legacy V023 raises on an existing name
    narrow = add_race_aggregates_and_screen(frame[[race_id, starter]], [(starter, ["cou"])], starter)
    count = narrow[count_col]
    order, values = inner_join_rows(count.to_numpy(), [a for a, _ in places_paid], [b for _, b in places_paid])
    out = frame.take(order).reset_index(drop=True)
    extra = pd.DataFrame({count_col: count.take(order).reset_index(drop=True),
                          places_column: pd.Series(values.astype(np.int64))})
    return pd.concat([out, extra], axis=1)


def log_nonzero(x: pd.Series) -> np.ndarray:
    """V001 ``ra_logdistance``: ``np.log(x.replace(0, NaN))`` (Static:60). Float input keeps its dtype (float32 stays
    float32); integer input becomes float64, as ``replace(0, nan)`` does. Negative values give NaN."""
    v = x.to_numpy(dtype=x.dtype if x.dtype.kind == "f" else np.float64, copy=True)
    v[v == 0] = np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.log(v)


def distance_group(distance: pd.Series, groupings: Sequence[tuple[float, str]]) -> np.ndarray:
    """V001 ``ra_distancegroup``: ``pd.cut(distance, bins=[-inf] + edges, labels=[NAME.upper()]).astype(object)``.

    Legacy Static:62. Bins are right-closed: ``(-inf, e1]``, ``(e1, e2]``, ... A value equal to an edge goes to the
    lower group; NaN, ``-inf`` and values above the last edge give NaN. Empty ``groupings`` (config-class default,
    used by no combination) gives an all-NaN float64 column, as legacy's ``pd.Series()`` assignment. Returns an object
    array of label strings / NaN.
    """
    n = len(distance)
    if len(groupings) == 0:
        return np.full(n, np.nan)
    edges = np.array([-np.inf] + [float(e) for e, _ in groupings])
    labels = np.array([g.upper() for _, g in groupings], dtype=object)
    v = distance.to_numpy(dtype=np.float64)
    i = np.searchsorted(edges, v, side="left")         # smallest i with edges[i] >= v
    ok = (i >= 1) & (i < len(edges)) & ~np.isnan(v)
    out = np.full(n, np.nan, dtype=object)
    out[ok] = labels[i[ok] - 1]
    return out


def age_years(date_id: pd.Series, dob: pd.Series, days_per_year: int) -> np.ndarray:
    """V001 ``ru_act_runnerage`` = ``(me_race_date_id - ru_dog_born_month_id) / 365`` (Static:65), in years.
    float32 inputs stay float32 (checked bit-identical with legacy on every golden)."""
    return ((date_id - dob) / days_per_year).to_numpy()


def group_split(value: pd.Series, category: pd.Series, groups: Sequence[str]) -> dict[str, np.ndarray]:
    """V001 ``<value>_by_ra_distancegroup_eq_<g>`` = ``value * (category == G)`` for each group (Static:69-70).

    Legacy multiplies row by row (Python float x bool) and builds a float64 frame; the vectorised product is the same
    value: NaN ``value`` gives NaN in every group, a NaN or other category gives 0. Keyed by the group name as given;
    the comparison uses ``group.upper()``. Always float64.
    """
    v = value.to_numpy(dtype=np.float64)
    cat = category.to_numpy(dtype=object)
    return {g: v * (cat == g.upper()) for g in groups}


# --- V002 -------------------------------------------------------------------------------------------------------------
_COMPARE = {"eq": np.equal, "gt": np.greater, "lt": np.less}


def threshold_flags(x: pd.Series, rules: Sequence[tuple[str, str, float]], int_dtype: str) -> dict[str, np.ndarray]:
    """V002 ``np.where(x <op> threshold, 1, 0)`` per rule ``(name, op, threshold)``, op in ``eq``/``gt``/``lt``
    (Static:83-86). NaN compares False -> 0. Cast to ``int_dtype`` (legacy: int32, numpy 1.19 Windows default int)."""
    v = x.to_numpy(dtype=np.float64)
    with np.errstate(invalid="ignore"):
        return {name: _COMPARE[op](v, thr).astype(int_dtype) for name, op, thr in rules}


def equal_flag(x: pd.Series, value: float, int_dtype: str) -> np.ndarray:
    """V002 ``np.where(x == value, 1, 0)`` (Static:90, 97), as ``int_dtype``."""
    return (x.to_numpy() == value).astype(int_dtype)


def flag_product(values: pd.Series, flag: np.ndarray | pd.Series) -> np.ndarray:
    """V002 ``values * flag`` with numpy's dtype rules (float64 x int32 -> float64, int32 x int32 -> int32)."""
    return values.to_numpy() * np.asarray(flag)


# --- V003 -------------------------------------------------------------------------------------------------------------
def key_codes(*columns) -> np.ndarray:
    """Integer code per row for a tuple of key columns, NaN counted as a value, codes in order of first appearance."""
    n = len(columns[0])
    code = np.zeros(n, dtype=np.int64)
    for col in columns:
        f, u = pd.factorize(np.asarray(col), use_na_sentinel=False)
        code, _ = pd.factorize(code * (len(u) + 1) + f)
    return code.astype(np.int64)


def group_rows_by_key(frame: pd.DataFrame, keys: Sequence[str]) -> pd.DataFrame:
    """V003 row order of legacy's inner merge on ``keys`` (Static:112, pandas 1.1.5): rows grouped by key in order of
    first appearance, original order within a group, NaN keys matching each other. Returns ``frame`` itself when the
    order does not change (every golden: no duplicate runner/date keys)."""
    codes = key_codes(*(frame[c].to_numpy() for c in keys))
    order = np.argsort(codes, kind="stable")
    if np.array_equal(order, np.arange(len(frame))):
        return frame
    return frame.take(order).reset_index(drop=True)


def first_run_flags(runner: pd.Series, date: pd.Series, count: pd.Series, state_runner: pd.Series,
                    state_date: pd.Series, state_count: pd.Series, int_dtype: str) -> np.ndarray:
    """V003 ``ru_first_runnerrun`` (Static:110-113): 1 where the per-runner cumulative ``ru_count`` over
    ``concat(state, batch).drop_duplicates().sort_values([runner, date])`` equals 1, else 0.

    The state is first cut to the batch's runners (the cumulative sum is per runner, so values are unchanged).
    Legacy sorts with quicksort: (runner, date) ties with different counts would be ordered arbitrarily and would
    duplicate rows in the merge. They cannot occur while ``ru_count == 1``; if found, this raises. NaN runner -> NaN
    sum -> 0. Units: flag. DISC ids: none.
    """
    batch = pd.DataFrame({"r": runner.to_numpy(), "d": date.to_numpy(), "c": count.to_numpy()})
    keep = state_runner.isin(pd.unique(batch["r"])).to_numpy()
    prior = pd.DataFrame({"r": state_runner.to_numpy()[keep], "d": state_date.to_numpy()[keep],
                          "c": state_count.to_numpy()[keep]})
    runs = pd.concat([prior, batch], ignore_index=True).drop_duplicates()
    if runs.duplicated(["r", "d"]).any():
        raise ValueError("first_run_flags: runner/date with different ru_count; legacy's order would be arbitrary")
    runs = runs.sort_values(["r", "d"], kind="stable")
    cum = runs.groupby("r", sort=False)["c"].cumsum().to_numpy(dtype=np.float64)
    n_runs = len(runs)
    codes = key_codes(np.concatenate([runs["r"].to_numpy(), batch["r"].to_numpy()]),
                      np.concatenate([runs["d"].to_numpy(), batch["d"].to_numpy()]))
    pos = pd.Index(codes[:n_runs]).get_indexer(codes[n_runs:])
    return (cum[pos] == 1).astype(int_dtype)
