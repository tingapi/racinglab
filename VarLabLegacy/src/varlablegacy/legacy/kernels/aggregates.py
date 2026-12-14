"""V023: higher-level (race / track-day) aggregates and starter screening.

Legacy ``AddRaceAggregatesAndScreen``, ``GetHigherLevelAggregates`` and ``ScreenVariablesForStarters``.
Spec card: docs/migration/variables/V023.md.

Legacy ran on pandas 1.1.5, which computes float32 sum / mean / median in float64 and casts the result back to
float32, and sums group values naively in row order. Recent pandas does neither (float32 mean returns float64; sums are
Kahan-compensated), so these rules are applied explicitly here: the reductions are numpy over group codes
(:func:`_reduce`; checkpoint T1, approved 2026-11-28).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from varlablegacy.legacy.constants import (
    RACE_ID,
    RACE_LABEL,
    V023_CODE_REPLACEMENTS,
    V023_NAME_REPLACEMENTS,
    V023_STARTER_COUNT_PREFIX,
)

AggregateTuples = Sequence[tuple[str, Sequence[str]]]

_FLOAT_RESULT_FUNCS = ("sum", "mean", "median")
_NUMPY_FUNCS = ("count", "sum", "mean", "min", "max")


class UnsupportedAggregateDtypeError(TypeError):
    """Integer/bool input to sum/mean/median where legacy's result dtype is unverified or truncating (DISC-002)."""


def _pandas_func(code: str) -> str:
    """Legacy request code -> pandas function name, by the same chained substring replacement (GHLA line 49)."""
    for old, new in V023_CODE_REPLACEMENTS:
        code = code.replace(old, new)
    return code


def _output_name(column: str, func: str, group_by: Sequence[str], label: str) -> str:
    """Legacy ``GetVariableName`` (recency label '') plus the ``<label>_count_`` -> ``<label>_cou_`` renames."""
    if column in group_by:
        return column
    name = label + ("_" + func if func != "" else "") + ("_" + column if column != "" else "")
    for long, short in V023_NAME_REPLACEMENTS:
        name = name.replace(f"{label}_{long}_", f"{label}_{short}_")
    return name


def _unsupported(func: str, dtype: object, name: object) -> UnsupportedAggregateDtypeError:
    return UnsupportedAggregateDtypeError(
        f"V023: '{func}' of {dtype} column '{name}' is not supported (DISC-002: legacy truncates or "
        f"changes dtype unverified)")


def _aggregate_column(grouped: pd.core.groupby.SeriesGroupBy, values: pd.Series, func: str) -> pd.Series:
    """One aggregate with legacy pandas 1.1.5 dtype semantics, pandas route (spec card, *Output* table and quirks).
    Used by :func:`_reduce` for ``median``, codes other than count/sum/mean/min/max, and non-numpy dtypes."""
    dtype = values.dtype
    if func == "count":
        return grouped.count()
    if func in ("min", "max"):
        return getattr(grouped, func)()
    if func not in _FLOAT_RESULT_FUNCS:
        return grouped.agg(func)
    if dtype.kind == "f":
        out = getattr(grouped, func)()          # grouped holds float64 values (see caller)
        return out.astype(dtype)
    if func == "sum" and dtype == np.uint32:    # observed in goldens: legacy keeps uint32
        return grouped.sum().astype(np.uint32)
    raise _unsupported(func, dtype, values.name)


def _reduce(codes: np.ndarray, n_groups: int, values: pd.Series, func: str) -> np.ndarray:
    """One aggregate per group code (``codes``: 0..n_groups-1; -1 = missing key, row dropped as ``groupby`` does).

    numpy route with legacy pandas 1.1.5 semantics: float sum/mean accumulate in float64 **naively in row order**
    (``np.bincount``, as pandas 1.1.5's ``group_add`` / ``group_mean``) and are cast back to the input dtype; NaN is
    skipped; an all-NaN group gives sum 0 and mean/min/max NaN; count is int64; min/max keep the dtype; a uint32 sum
    stays uint32 (wrapping as ``astype``). Other integer/bool sum/mean/median raise (DISC-002)."""
    dtype = values.dtype
    numeric = isinstance(dtype, np.dtype) and dtype.kind in "fiub"
    if numeric and dtype.kind != "f" and func in _FLOAT_RESULT_FUNCS and not (func == "sum" and dtype == np.uint32):
        raise _unsupported(func, dtype, values.name)
    if not numeric or func not in _NUMPY_FUNCS:
        keep = codes >= 0
        raw = pd.Series(values.to_numpy()[keep], name=values.name)
        work = raw.astype(np.float64) if numeric and dtype.kind == "f" else raw
        out = _aggregate_column(work.groupby(codes[keep]), raw, func)
        if func in ("min", "max") and numeric and dtype.kind == "f":
            out = out.astype(dtype)
        return out.reindex(range(n_groups)).to_numpy()
    v = values.to_numpy()
    ok = codes >= 0
    if dtype.kind == "f":
        ok &= ~np.isnan(v)
    c = codes[ok]
    x = v[ok]
    if func == "count":
        return np.bincount(c, minlength=n_groups).astype(np.int64)
    if func in ("min", "max"):
        if dtype.kind == "f":
            out = np.full(n_groups, np.inf if func == "min" else -np.inf)
            (np.fmin if func == "min" else np.fmax).at(out, c, x.astype(np.float64))
            out[np.bincount(c, minlength=n_groups) == 0] = np.nan
            return out.astype(dtype)
        if dtype.kind == "b":
            out = np.full(n_groups, func == "min")
        else:
            info = np.iinfo(dtype)
            out = np.full(n_groups, info.max if func == "min" else info.min, dtype=dtype)
        (np.minimum if func == "min" else np.maximum).at(out, c, x)
        return out.astype(dtype)
    if dtype.kind != "f":                        # uint32 sum (others raised above)
        out = np.zeros(n_groups, dtype=np.uint64)
        np.add.at(out, c, x.astype(np.uint64))
        return out.astype(np.uint32)
    total = np.bincount(c, weights=x.astype(np.float64), minlength=n_groups)
    if func == "sum":
        return total.astype(dtype)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (total / np.bincount(c, minlength=n_groups)).astype(dtype)


def _requested_funcs(columns: pd.Index, aggregates: AggregateTuples, prepare_for_starter_screening: bool,
                     starter_column: str) -> dict[str, list[str]]:
    """Legacy GHLA lines 47-55: absent columns skipped, a repeated column keeps its first position and the last codes;
    with screening preparation every column also gets ``count`` and the starter column is counted."""
    funcs: dict[str, list[str]] = {}
    for column, codes in aggregates:
        if column in columns:
            funcs[column] = [_pandas_func(c) for c in codes]
    if prepare_for_starter_screening:
        if starter_column not in funcs:
            funcs[starter_column] = ["count"]
        for column in funcs:
            funcs[column] = list(dict.fromkeys([*funcs[column], "count"]))
    return funcs


def _aggregate_groups(df: pd.DataFrame, funcs: dict[str, list[str]], codes: np.ndarray, n_groups: int,
                      group_by: Sequence[str], label: str) -> dict[str, np.ndarray]:
    """{output name: values per group code}, in GHLA's column order (a later duplicate name overwrites, as its dict)."""
    result: dict[str, np.ndarray] = {}
    for column, column_funcs in funcs.items():
        values = df[column]
        for func in column_funcs:
            result[_output_name(column, func, group_by, label)] = _reduce(codes, n_groups, values, func)
    return result


def get_higher_level_aggregates(df: pd.DataFrame, aggregates: AggregateTuples, group_by: Sequence[str], label: str,
                                prepare_for_starter_screening: bool, starter_column: str) -> pd.DataFrame:
    """V023: group-level aggregates named ``<label>_<code>_<column>``.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:GetHigherLevelAggregates`` (47-66).
    Units: those of the aggregated column (count: runs). DISC ids: DISC-002 (integer sum/mean/median guard).

    Tuples whose column is absent are skipped; a repeated column keeps its first position and the last codes. With
    screening preparation every column also gets ``count`` and the starter column is counted. The column order of the
    result is deterministic (requested codes, then the added count): legacy's depended on the hash seed (spec card).
    The keys are grouped once (sorted, missing keys dropped, as ``groupby``); every aggregate is a numpy reduction over
    the group codes (:func:`_reduce`).
    """
    funcs = _requested_funcs(df.columns, aggregates, prepare_for_starter_screening, starter_column)
    grouped = df.groupby([df[k] for k in group_by], sort=True)
    index = grouped.size().index
    ngroup = grouped.ngroup().to_numpy(dtype=np.float64, na_value=np.nan)
    codes = np.where(np.isnan(ngroup), -1, ngroup).astype(np.int64)
    result = _aggregate_groups(df, funcs, codes, len(index), group_by, label)
    out_frame = pd.DataFrame(result, index=index) if result else pd.DataFrame(index=index)
    out_frame.index.names = list(group_by)
    return out_frame


def screen_variables_for_starters(aggregated: pd.DataFrame, aggregates: AggregateTuples, label: str,
                                  starter_column: str) -> pd.DataFrame:
    """V023: blank aggregates of groups where the column has values for no more than half the starters.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:ScreenVariablesForStarters`` (68-75).
    Keep where ``<label>_cou_<col> > ra_cou_<starter> / 2`` (strict; spec S1). ``cou`` codes are never blanked, nor is
    the starter column. Units: unchanged. DISC ids: none. Returns a new frame (legacy mutated its input in place).
    """
    out = aggregated.copy()
    starters = out[V023_STARTER_COUNT_PREFIX + starter_column]
    for column, codes in aggregates:
        if column == starter_column:
            continue
        keep = out[f"{label}_cou_{column}"] > (starters / 2)
        names = [f"{label}_{c}_{column}" for c in codes if c != "cou"]
        out[names] = out[names].where(keep, np.nan)
    return out


def add_race_aggregates_and_screen(df: pd.DataFrame, aggregates: AggregateTuples, starter_column: str) -> pd.DataFrame:
    """V023: append screened race aggregates ``ra_<code>_<column>`` to every run.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:AddRaceAggregatesAndScreen`` (38-45).
    Units: those of the aggregated column. DISC ids: DISC-002 (via ``get_higher_level_aggregates``).

    Only the requested names are joined, in request order, after ``df``'s columns (left join on ``ra_csr_raceid``).
    An empty request returns ``df`` itself. A requested column missing from ``df`` raises ``KeyError`` and an output
    name already in ``df`` raises ``ValueError``, as legacy does.

    Array route (checkpoint T1, approved 2026-11-28): race codes factorised once, aggregates and screening on arrays,
    attached by code (no group frame, no join). Rows with a missing race key, or a screened non-float aggregate (pandas
    ``where`` upcasts whole blocks), take the frame route (GHLA + screen + join) for legacy's join/upcast semantics.
    """
    if len(aggregates) == 0:
        return df
    names = [f"{RACE_LABEL}_{code}_{column}" for column, codes in aggregates for code in codes]
    codes, uniques = pd.factorize(df[RACE_ID], sort=True, use_na_sentinel=True)
    if (codes < 0).any():
        return _frame_route(df, aggregates, starter_column, names)
    funcs = _requested_funcs(df.columns, aggregates, True, starter_column)
    groups = _aggregate_groups(df, funcs, codes, len(uniques), [RACE_ID], RACE_LABEL)
    screened = [f"{RACE_LABEL}_{c}_{col}" for col, cs in aggregates if col != starter_column for c in cs if c != "cou"]
    if any(n in groups and groups[n].dtype.kind != "f" for n in screened):
        return _frame_route(df, aggregates, starter_column, names)
    starters = groups[V023_STARTER_COUNT_PREFIX + starter_column] / 2
    for column, column_codes in aggregates:                      # ScreenVariablesForStarters, on arrays
        if column == starter_column:
            continue
        keep = groups[f"{RACE_LABEL}_cou_{column}"] > starters     # KeyError for an absent column, as legacy
        for c in column_codes:
            if c != "cou":
                name = f"{RACE_LABEL}_{c}_{column}"
                groups[name] = np.where(keep, groups[name], np.nan).astype(groups[name].dtype)
    arrays = [groups[n][codes] for n in names]                   # KeyError for a name GHLA did not produce
    overlap = sorted(set(names) & set(df.columns))
    if overlap:
        raise ValueError(f"columns overlap but no suffix specified: {overlap}")
    extra = pd.DataFrame(dict(enumerate(arrays)), index=df.index)
    extra.columns = names
    return pd.concat([df, extra], axis=1)


def _frame_route(df: pd.DataFrame, aggregates: AggregateTuples, starter_column: str, names: list[str]) -> pd.DataFrame:
    """Legacy's own sequence: GHLA, screen, left join on the race key."""
    aggregated = get_higher_level_aggregates(df, aggregates, [RACE_ID], RACE_LABEL, True, starter_column)
    aggregated = screen_variables_for_starters(aggregated, aggregates, RACE_LABEL, starter_column)
    return df.join(aggregated[names], on=list(aggregated.index.names), how="left")
