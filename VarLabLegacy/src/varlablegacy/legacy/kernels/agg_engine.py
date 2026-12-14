"""C02 (V012, V013, V014): the historic aggregation engine.

Exponentially recency-weighted aggregates per element permutation, read from the end-of-prior-period state and rolled
forward. Spec card: docs/migration/variables/C02.md. Legacy: ``PyVarCalculator/PyVarCalculatorStatic.py``.

Generic: elements, half-lives, derivative level, calc type, metric tuples (``MetricList.csv``) and the request list are
parameters. Elements are passed by legacy enum value (``"Runner"``, ``"Distance"``...), half-lives as their legacy
string values (``"7"``, ``"120"``).

Legacy numeric semantics reproduced (pandas 1.1.5 / numpy 1.19, checked in the legacy venv 2026-11-26):
- metric columns are float32; group sums accumulate in float64, **sequentially in row order** (``np.bincount``), and
  are cast back to float32; ``min_count=1`` (all-NaN group -> NaN); max/min ignore NaN.
- weights: ``float32(exp((offset - (d - d')) * ln2 / h))``. Day differences are float64 because pandas 1.1.5 group-by
  index levels are 64-bit, so the left/right dates are never float32.
- weighted value = float32 value x float32 weight (float32); mean = float32 sum / float32 count, +-inf -> NaN.
- result index levels are int64 / uint64 / float64 or object, as pandas 1.1.5 MultiIndex levels.
Order-only differences from legacy (``set()`` iteration in legacy): index level order of result frames follows the
perm's element order, and metric-list unions keep first-seen order.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from varlablegacy.legacy.constants import (
    AGG_COUNT,
    AGG_MAX,
    AGG_MEAN,
    AGG_MIN,
    AGG_SUM,
    ALL_AGGREGATIONS,
    ALL_ELEMENT_NAMES,
    CALC_COMPETITOR,
    CALC_DELTA,
    CALC_HEAD_TO_HEAD,
    COMPETITOR_KEY_SUFFIX,
    COMPETITOR_METRIC_SUFFIXES,
    DATE_ID_COLUMN,
    DELTA_METRIC_SUFFIX,
    ELEMENT_KEY_BY_NAME,
    ELEMENT_TAG_BY_NAME,
    END_OF_PERIOD_DATE_OFFSET,
    END_OF_PERIOD_FORCED_MAX_METRIC,
    EXCEL_DATE_EPOCH,
    FIND_LABEL_MAX_PERM_DEPTH,
    HISTORIC_LABEL_PLACEHOLDER,
    HISTORIC_LABEL_PREFIX,
    NO_DECAY_HALF_LIFE,
    PRIOR_TOTALS_DATE_OFFSET,
    RUN_COUNT_METRIC,
    SAME_DAY_EXCLUDED_SOURCE_PREFIXES,
    UNKNOWN_ELEMENT_STRING,
)

MetricTuple = tuple[str, str, str, str, bool]   # StartsWith, Contains, EndsWith, Aggregation, KnownPreRace
Metrics = tuple[list[str], list[str], list[str], list[str]]   # sum, count, max, min


class UnsupportedAggregateInputError(TypeError):
    """An input outside the dtype paths verified against legacy (float32 metrics, 64-bit/int32 dates)."""


@dataclass
class PriorTotalsResult:
    """Legacy ``priorTotalsReturnObject``: one result frame and its metric lists per computed perm."""

    result_list: list[pd.DataFrame] = field(default_factory=list)
    sum_metrics: list[list[str]] = field(default_factory=list)
    count_metrics: list[list[str]] = field(default_factory=list)
    max_metrics: list[list[str]] = field(default_factory=list)
    min_metrics: list[list[str]] = field(default_factory=list)
    calc_type: str = ""


# ============================================================================ names (Utils.py helpers)
def element_key(element: str) -> str:
    """Legacy ``Utils.py:GetElementKey``."""
    return ELEMENT_KEY_BY_NAME.get(element, UNKNOWN_ELEMENT_STRING)


def element_keys(elements: Sequence[str]) -> list[str]:
    """Legacy ``Utils.py:GetElementKeys``."""
    return [element_key(e) for e in elements]


def variable_label(elements: Sequence[str], historic: bool = True) -> str:
    """Legacy ``Utils.py:GetVariableLabel``: ``'h'`` + sorted element tags, e.g. ``['Runner', 'Track'] -> 'hkr'``."""
    tags = sorted(ELEMENT_TAG_BY_NAME.get(e, UNKNOWN_ELEMENT_STRING) for e in elements)
    return (HISTORIC_LABEL_PREFIX if historic else "") + "".join(tags)


def all_permutations(primary: str | None, secondaries: Sequence[str], max_depth: int,
                     calc_type: str) -> list[list[str]]:
    """Legacy ``Utils.py:GetAllPermutations``: combinations (depth 1..max) that contain the primary element."""
    combined = [primary, *secondaries]
    if calc_type in (CALC_COMPETITOR, CALC_HEAD_TO_HEAD):
        return [combined]
    combos = [list(c) for i in range(1, max_depth + 1) for c in itertools.combinations(combined, i)]
    if primary is None:
        return combos
    return [c for c in combos if primary in c]


def all_elements(exclude: Sequence[str] = ()) -> list[str]:
    """Legacy ``Utils.py:GetAllElements``: every element, sorted by enum value."""
    return [e for e in ALL_ELEMENT_NAMES if e not in exclude]


def date_to_id(day: date) -> float:
    """Legacy ``Utils.py:ChangeSingleDateToId``."""
    return (day - EXCEL_DATE_EPOCH) / timedelta(days=1)


# ============================================================================ V014: metric tuples and columns
def metric_tuples(metric_list: pd.DataFrame, columns: Sequence[str], derivative_level: int, primary: str,
                  calc_type: str, jurisdiction: str) -> list[MetricTuple]:
    """V014: the metric tuples for one aggregation call.

    Legacy ``PyVarCalculatorStatic.py:_GetMetricTupleList`` (lines 1491-1503). ``metric_list`` as returned by
    ``varlablegacy.legacy.adapters.config_files.load_metric_list``; ``jurisdiction`` from ``context.metric_jurisdiction``.
    Delta: one tuple per ``*_delta`` column of the frame (``KnownPreRace`` = name starts with ``'h'``).
    """
    if calc_type == CALC_DELTA:
        return [(c, c, c, ALL_AGGREGATIONS, c.startswith(HISTORIC_LABEL_PREFIX)) for c in columns
                if c.endswith(DELTA_METRIC_SUFFIX)]
    m = metric_list
    m = m.loc[m["CalcType"] == calc_type.upper()]
    m = m.loc[m["DerivativeLevel"] == derivative_level]
    m = m.loc[[primary.upper() in x.split("/") for x in m["PrimaryOneOf"]]]
    m = m.loc[[jurisdiction in x.split("/") for x in m["Jurisdictions"]]]
    cols = ["StartsWith", "Contains", "EndsWith", "Aggregation", "KnownPreRace"]
    return [(str(a), str(b), str(c), str(d), bool(e)) for a, b, c, d, e in m[cols].itertuples(index=False, name=None)]


def _historic_labels(primary: str, secondaries: Sequence[str]) -> list[str]:
    """Legacy ``_FindVariableLabel`` (lines 1512-1518): ``_<label>_`` for every perm containing the primary."""
    perms = all_permutations(primary, list(secondaries), FIND_LABEL_MAX_PERM_DEPTH, "Straight")
    return ["_" + variable_label(p, True) + "_" for p in perms]


def field_list_from_tuples(columns: Sequence[str], tuples: Sequence[MetricTuple], primary: str,
                           secondaries: Sequence[str], competitor_suffixes: bool, aggregation: str = "") -> list[str]:
    """V014: source columns matching the metric tuples, in column order.

    Legacy ``PyVarCalculatorStatic.py:_GetFieldListFromTuples`` (lines 1505-1510) and ``_FindVariableLabel``.
    ``aggregation`` ``''`` = any, else one of SUM/COUNT/MAX/MIN.
    """
    sel = [y for y in tuples if aggregation == "" or aggregation in y[3].split("/")]
    # T2 F1: tuples bucketed by prefix; a column is tested only against the tuples whose prefix it starts with (the
    # same predicate as legacy's any(...) over every tuple, so the same columns in the same order)
    buckets: dict[str, list[MetricTuple]] = {}
    for y in sel:
        buckets.setdefault(y[0], []).append(y)
    lengths = sorted({len(p) for p in buckets})

    def candidates(x: str) -> list[MetricTuple]:
        out: list[MetricTuple] = []
        for n in lengths:
            if n > len(x):
                break
            b = buckets.get(x[:n])
            if b:
                out.extend(b)
        return out

    if competitor_suffixes:
        return [x for x in columns if any(
            (y[1] in x) and x.endswith(tuple(y[2] + s for s in COMPETITOR_METRIC_SUFFIXES))
            for y in candidates(x))]
    labels: list[str] | None = None

    def label_found(col: str) -> bool:
        nonlocal labels
        if "_" + HISTORIC_LABEL_PREFIX not in col:
            return False
        if labels is None:
            labels = _historic_labels(primary, secondaries)
        return any(lab in col for lab in labels)

    return [x for x in columns if any(
        (label_found(x) if y[1] == HISTORIC_LABEL_PLACEHOLDER else y[1] in x) and x.endswith(y[2])
        for y in candidates(x))]


def aggregate_metric_names(columns: Sequence[str], tuples: Sequence[MetricTuple], primary: str,
                           secondaries: Sequence[str], half_lives: Sequence[str],
                           calc_type: str) -> tuple[list[str], list[str], list[str], list[str]]:
    """Names only (no data): the ``(sum, count, max, min)`` metric names :func:`add_aggregate_metric_columns` returns
    for a frame with ``columns`` and no earlier results (build step B2, symbolic propagation).

    Same rules: missing post-race-only tuple sources count as present (added as NaN), field lists per aggregation in
    column order, ``rw0_*_ru_count`` appended once when ``ru_count`` matches.
    """
    comp = calc_type in (CALC_COMPETITOR, CALC_HEAD_TO_HEAD)
    cols = list(columns) + [t[0] for t in tuples if (not t[4]) and (t[0] not in columns)]
    cols = list(dict.fromkeys(cols))
    sum_f, count_f, max_f, min_f = (field_list_from_tuples(cols, tuples, primary, secondaries, comp, a)
                                    for a in ("SUM", "COUNT", "MAX", "MIN"))
    hl = list(half_lives)
    run_sum = [f"rw{NO_DECAY_HALF_LIFE}_{AGG_SUM}_{RUN_COUNT_METRIC}"] if RUN_COUNT_METRIC in sum_f else []
    sum_m = [f"rw{h}_{AGG_SUM}_{y}" for h in hl for y in sum_f] + run_sum
    run_count = [f"rw{NO_DECAY_HALF_LIFE}_{AGG_COUNT}_{RUN_COUNT_METRIC}"] if RUN_COUNT_METRIC in count_f else []
    count_m = [f"rw{h}_{AGG_COUNT}_{y}" for h in hl for y in count_f] + run_count
    max_m = [f"rw{NO_DECAY_HALF_LIFE}_{AGG_MAX}_{y}" for y in max_f]
    min_m = [f"rw{NO_DECAY_HALF_LIFE}_{AGG_MIN}_{y}" for y in min_f]
    return sum_m, count_m, max_m, min_m


def mean_metric(sum_metric: str) -> str:
    """``rw{h}_sum_m`` -> ``rw{h}_mea_m`` (legacy ``_ReturnNullResult`` / ``_CalcPriorMetrics`` naming)."""
    return sum_metric.replace(f"_{AGG_SUM}_", f"_{AGG_MEAN}_", 1)


def count_of_sum(sum_metric: str) -> str:
    return sum_metric.replace(f"_{AGG_SUM}_", f"_{AGG_COUNT}_", 1)


def _join_result_columns(data: pd.DataFrame, results: Sequence[PriorTotalsResult],
                         select: Callable[[pd.DataFrame], list[str]]) -> pd.DataFrame:
    """Left-join columns of earlier result frames not yet in ``data`` (on each frame's index names), in legacy order."""
    for res in results:
        for frame in res.result_list:
            add = [x for x in select(frame) if x not in data.columns]
            if add:
                data = data.join(frame[add], on=list(frame.index.names), how="left")
    return data


def _float32_block(data: pd.DataFrame, sources: list[str], names: list[str], present: set[str],
                   count_flags: bool) -> dict[str, np.ndarray]:
    """New metric columns ``names`` (skipping those already in ``present``) as float32 copies / not-NaN flags."""
    out: dict[str, np.ndarray] = {}
    for src, name in zip(sources, names, strict=True):
        if name in present or name in out:
            continue
        v = data[src].to_numpy()
        out[name] = (~np.isnan(v)).astype(np.float32) if count_flags else v.astype(np.float32)
    return out


def add_aggregate_metric_columns(data: pd.DataFrame, results: Sequence[PriorTotalsResult],
                                 tuples: Sequence[MetricTuple], primary: str, secondaries: Sequence[str],
                                 half_lives: Sequence[str], calc_type: str) -> tuple[pd.DataFrame, list[str],
                                                                                     list[str], list[str], list[str]]:
    """V014: add the float32 metric columns ``rw{h}_{sum,cou}_<m>``, ``rw0_{max,min}_<m>``.

    Legacy ``PyVarCalculatorStatic.py:_AddAggregateMetricColumns`` (lines 1431-1489). ``tuples`` from
    :func:`metric_tuples`. Missing post-race-only sources are added as NaN; matching columns of earlier result frames
    are joined in; existing metric columns are kept. Returns ``(data, sum, count, max, min)`` metric names (full lists,
    including names that already existed). Units: as the source columns; counts are 0/1 flags.
    """
    comp = calc_type in (CALC_COMPETITOR, CALC_HEAD_TO_HEAD)
    dummy = [t[0] for t in tuples if (not t[4]) and (t[0] not in data.columns)]
    if dummy:
        # legacy reindex(fill_value=NaN) adds float64 columns (pandas 1.1.5); pandas 3 would reuse the float32 block
        data = pd.concat([data, pd.DataFrame(np.nan, index=data.index, columns=dummy, dtype=np.float64)], axis=1)
    data = _join_result_columns(data, results, lambda f: field_list_from_tuples(
        list(f.columns), tuples, primary, secondaries, comp))
    cols = list(data.columns)
    sum_f, count_f, max_f, min_f = (field_list_from_tuples(cols, tuples, primary, secondaries, comp, a)
                                    for a in ("SUM", "COUNT", "MAX", "MIN"))
    hl = list(half_lives)
    extra_sum = [RUN_COUNT_METRIC] if RUN_COUNT_METRIC in sum_f else []
    extra_count = [RUN_COUNT_METRIC] if RUN_COUNT_METRIC in count_f else []
    sum_m = [f"rw{h}_{AGG_SUM}_{y}" for h in hl for y in sum_f] + \
        [f"rw{NO_DECAY_HALF_LIFE}_{AGG_SUM}_{RUN_COUNT_METRIC}" for _ in extra_sum]
    count_m = [f"rw{h}_{AGG_COUNT}_{y}" for h in hl for y in count_f] + \
        [f"rw{NO_DECAY_HALF_LIFE}_{AGG_COUNT}_{RUN_COUNT_METRIC}" for _ in extra_count]
    max_m = [f"rw{NO_DECAY_HALF_LIFE}_{AGG_MAX}_{y}" for y in max_f]
    min_m = [f"rw{NO_DECAY_HALF_LIFE}_{AGG_MIN}_{y}" for y in min_f]
    present = set(cols)
    new: dict[str, np.ndarray] = {}
    for sources, names, flags in ((sum_f * len(hl) + extra_sum, sum_m, False),
                                  (count_f * len(hl) + extra_count, count_m, True),
                                  (max_f, max_m, False), (min_f, min_m, False)):
        block = _float32_block(data, sources, names, present, flags)
        new.update(block)
        present.update(block)
    if new:
        data = pd.concat([data, pd.DataFrame(new, index=data.index)], axis=1)
    return data, sum_m, count_m, max_m, min_m


# ============================================================================ group-by machinery
def _level_dtype(values: np.ndarray | pd.Index | pd.Series) -> np.dtype:
    """pandas 1.1.5 index-level dtype for a key column: Int64Index / UInt64Index / Float64Index, else object."""
    dt = np.asarray(values).dtype if not hasattr(values, "dtype") else values.dtype
    if dt.kind == "i":
        return np.dtype(np.int64)
    if dt.kind == "u":
        return np.dtype(np.uint64)
    if dt.kind == "f":
        return np.dtype(np.float64)
    return np.dtype(object)


def _lex_codes(arrays: Sequence[np.ndarray | pd.Index]) -> tuple[np.ndarray, int]:
    """Group codes in lexicographic (sorted) key order, -1 where any key is NaN (pandas ``groupby`` dropna/sort)."""
    n = len(arrays[0])
    ids = np.zeros(n, dtype=np.int64)
    bad = np.zeros(n, dtype=bool)
    size = 1
    for arr in arrays:
        codes, uniques = pd.factorize(arr, sort=True, use_na_sentinel=True)
        bad |= codes < 0
        ids = ids * len(uniques) + np.maximum(codes, 0)
        size *= max(len(uniques), 1)
        if size > 2**40:            # re-densify to keep the combined id bounded (order preserving)
            ids = pd.factorize(ids, sort=True)[0].astype(np.int64)
            size = int(ids.max()) + 1 if n else 1
    ids = np.where(bad, -1, ids)
    good = ids >= 0
    out = np.full(n, -1, dtype=np.int64)
    dense, uniq = pd.factorize(ids[good], sort=True)
    out[good] = dense
    return out, len(uniq)


def _first_rows(codes: np.ndarray, n_groups: int) -> np.ndarray:
    """Row position of the first member of each group 0..n_groups-1."""
    first = np.full(n_groups, -1, dtype=np.int64)
    pos = np.nonzero(codes >= 0)[0]
    uniq, at = np.unique(codes[pos], return_index=True)
    first[uniq] = pos[at]
    return first


def _check_float32(frame_dtypes: pd.Series | dict, cols: Sequence[str], where: str) -> None:
    bad = [c for c in cols if frame_dtypes[c] != np.float32]
    if bad:
        raise UnsupportedAggregateInputError(
            f"{where}: metric columns must be float32 (legacy path verified only for float32), got e.g. "
            f"{[(c, str(frame_dtypes[c])) for c in bad[:5]]}")


def _sum_min_count(codes: np.ndarray, n_groups: int, values: np.ndarray) -> np.ndarray:
    """float32 group sum, accumulated in float64 sequentially in row order, NaN skipped, all-NaN -> NaN."""
    return _sum_min_count_shifted(codes + 1, n_groups, values)


def _sum_min_count_shifted(shifted: np.ndarray, n_groups: int, values: np.ndarray) -> np.ndarray:
    """:func:`_sum_min_count` on ``codes + 1`` (slot 0 collects the rows without a group and is dropped).

    T2 F3: no boolean copies. NaN rows add +0.0 instead of being skipped: ``bincount`` accumulates each slot in float64
    sequentially in row order from +0.0, and adding +0.0 to a running sum that starts at +0.0 never changes it (it can
    never be -0.0), so the sums are bit-identical; the count of non-NaN rows marks the all-NaN groups."""
    nan = np.isnan(values)
    w = np.where(nan, values.dtype.type(0), values)       # bincount casts weights to float64 (exact for float32)
    s = np.bincount(shifted, weights=w, minlength=n_groups + 1)[1:]
    c = np.bincount(shifted, weights=~nan, minlength=n_groups + 1)[1:]
    out = s.astype(np.float32)
    out[c == 0] = np.nan
    return out


class _Segments:
    """Sorted segment layout for NaN-ignoring max/min by group code."""

    def __init__(self, codes: np.ndarray, n_groups: int):
        keep = np.nonzero(codes >= 0)[0]
        self.order = keep[np.argsort(codes[keep], kind="stable")]
        sorted_codes = codes[self.order]
        self.starts = np.searchsorted(sorted_codes, np.arange(n_groups), side="left")
        self.present = np.searchsorted(sorted_codes, np.arange(n_groups), side="right") > self.starts

    def reduce(self, values: np.ndarray, op: np.ufunc) -> np.ndarray:
        n = len(self.starts)
        out = np.full(n, np.nan, dtype=values.dtype)
        if len(self.order):
            v = values[self.order]
            red = op.reduceat(v, self.starts[self.present])
            out[self.present] = red
        return out


def _reduce_singletons(codes: np.ndarray, n_groups: int, get: Callable[[str], np.ndarray], sum_cols: Sequence[str],
                       max_cols: Sequence[str], min_cols: Sequence[str]) -> dict[str, np.ndarray]:
    """:func:`_reduce` when every group holds exactly one row (``n_groups == len(codes)``, no ``-1``): the codes are a
    permutation, so each result is a scatter of the row's own value, with no summing pass (R6, final checkpoint,
    human 2026-12-03). Bit-identical to the general path:

    - sum: ``bincount`` adds the float32 value (as float64) to +0.0 and casts back, i.e. ``v + 0.0`` (exact; -0.0
      becomes +0.0); a NaN row is an all-NaN group, which the general path sets to the canonical ``np.nan``;
    - max / min: ``fmax`` / ``fmin.reduceat`` over a one-element segment returns the element unchanged.

    The end-of-period roll-up groups the already unique state rows by their full key, which is this case (C01 / O1:
    every large roll-up reduce; checked bit for bit on 1,604 C01 and 5,452 O1 columns, ARCHITECTURE §4.5)."""
    out: dict[str, np.ndarray] = {}
    for c in sum_cols:
        v = get(c)
        x = (v + v.dtype.type(0)).astype(np.float32, copy=False)   # the general path returns float32 sums
        x[np.isnan(v)] = np.nan
        r = np.empty(n_groups, dtype=x.dtype)
        r[codes] = x
        out[c] = r
    for c in list(max_cols) + list(min_cols):
        v = get(c)
        r = np.empty(n_groups, dtype=v.dtype)
        r[codes] = v
        out[c] = r
    return out


def _reduce(codes: np.ndarray, n_groups: int, get: Callable[[str], np.ndarray], sum_cols: Sequence[str],
            max_cols: Sequence[str], min_cols: Sequence[str]) -> dict[str, np.ndarray]:
    """sum (min_count=1) / max / min of float32 columns by group code (legacy pandas 1.1.5 group-by)."""
    out: dict[str, np.ndarray] = {}
    if n_groups == len(codes) and (n_groups == 0 or int(codes.min()) >= 0):
        return _reduce_singletons(codes, n_groups, get, sum_cols, max_cols, min_cols)
    shifted = codes + 1
    for c in sum_cols:
        out[c] = _sum_min_count_shifted(shifted, n_groups, get(c))
    if max_cols or min_cols:
        seg = _Segments(codes, n_groups)
        for c in max_cols:
            out[c] = seg.reduce(get(c), np.fmax)
        for c in min_cols:
            out[c] = seg.reduce(get(c), np.fmin)
    return out


def _make_index(key_values: dict[str, np.ndarray], names: Sequence[str]) -> pd.MultiIndex:
    arrays = [pd.Index(np.asarray(key_values[n]).astype(_level_dtype(key_values[n])), name=n) for n in names]
    return pd.MultiIndex.from_arrays(arrays, names=list(names))


# ============================================================================ V013: prior metrics (decay + aggregate)
def _half_life_values(metrics: Sequence[str]) -> list[int]:
    """Legacy ``_CalcPriorTotals`` line 1311: half-lives present in the metric names (set; order irrelevant)."""
    return sorted({int(x.split("_")[0].replace("rw", "")) for x in metrics})


def _prior_metrics_core(codes: np.ndarray, n_groups: int, days_diff: np.ndarray, get: Callable[[str], np.ndarray],
                        derivative_level: int, sum_m: Sequence[str], count_m: Sequence[str], max_m: Sequence[str],
                        min_m: Sequence[str], date_offset: int, rollup: bool) -> dict[str, np.ndarray]:
    """Legacy ``_CalcPriorMetrics`` (lines 1329-1378) on joined rows given as group codes + day differences.

    ``get(col)`` returns the float32 values of a metric column for the joined rows (row order = legacy row order).
    """
    all_m = list(sum_m) + list(count_m) + list(max_m) + list(min_m)
    hls = _half_life_values(all_m)
    same_day_nan: set[str] = set()
    if derivative_level != 1:
        flags = tuple(f"rw{x}_{y}_{z}" for x in hls for y in (AGG_SUM, AGG_COUNT, AGG_MAX, AGG_MIN)
                      for z in SAME_DAY_EXCLUDED_SOURCE_PREFIXES)
        same_day_nan = {x for x in all_m if x.startswith(flags)}
    same_day = days_diff == 0
    weights: dict[str, np.ndarray] = {}
    for h in hls:
        if h > 0:
            w = np.exp((date_offset - days_diff) * (np.log(2) / h)).astype(np.float32)
            for x in list(sum_m) + list(count_m):
                if x.startswith(f"rw{h}_"):
                    weights[x] = w

    def value(col: str) -> np.ndarray:
        v = get(col)
        if col in same_day_nan:
            v = np.where(same_day, np.float32(np.nan), v)
        w = weights.get(col)
        if w is not None:
            v = v * w                      # float32 x float32 (legacy multiply + astype(float32) + update)
        return v

    out = _reduce(codes, n_groups, value, list(sum_m) + list(count_m), max_m, min_m)
    if not rollup:
        count_set = set(count_m)
        with np.errstate(divide="ignore", invalid="ignore"):
            for s in sum_m:
                c = s.replace(f"_{AGG_SUM}_", f"_{AGG_COUNT}_", 1)
                if c in count_set:
                    mean = out[s] / out[c]
                    mean[np.isinf(mean)] = np.nan
                    out[s.replace(f"_{AGG_SUM}_", f"_{AGG_MEAN}_", 1)] = mean
    return out


def _finish(cols: dict[str, np.ndarray], index: pd.MultiIndex, keep_groups: np.ndarray, rollup: bool,
            label: str) -> pd.DataFrame:
    """Assemble the result frame: present groups only, sorted index, ru_count NaN -> 0, perm-label prefix."""
    data = {c: v[keep_groups] for c, v in cols.items()}
    for c in data:
        if c.endswith(RUN_COUNT_METRIC):
            v = data[c]
            data[c] = np.where(np.isnan(v), v.dtype.type(0), v)
    df = pd.DataFrame(data, index=index[keep_groups])
    if not rollup:
        df = df.add_prefix(label + "_")
    return df


def calc_prior_metrics(joined: pd.DataFrame, derivative_level: int, grouped_fields: Sequence[str],
                       sum_m: Sequence[str], count_m: Sequence[str], max_m: Sequence[str], min_m: Sequence[str],
                       date_offset: int, rollup: bool) -> pd.DataFrame:
    """V013: decayed aggregates of an already joined frame (legacy ``_CalcPriorMetrics``, lines 1329-1378).

    ``joined`` has the group fields, ``me_local_meetingdateid_right`` and float32 metric columns. Returns the
    sum/count/max/min (+ mean unless ``rollup``) per group, index = group fields (sorted), no prefix.
    """
    metrics = list(sum_m) + list(count_m) + list(max_m) + list(min_m)
    _check_float32(joined.dtypes, metrics, "calc_prior_metrics")
    right = DATE_ID_COLUMN + "_right"
    for c in (DATE_ID_COLUMN, right):
        if joined[c].dtype == np.float32:
            raise UnsupportedAggregateInputError("float32 date ids: legacy weight dtype path not verified")
    codes, n = _lex_codes([joined[f].to_numpy() for f in grouped_fields])
    diff = joined[DATE_ID_COLUMN].to_numpy(np.float64) - joined[right].to_numpy(np.float64)
    out = _prior_metrics_core(codes, n, diff, lambda c: joined[c].to_numpy(), derivative_level, sum_m, count_m,
                              max_m, min_m, date_offset, rollup)
    first = _first_rows(codes, n)
    index = _make_index({f: joined[f].to_numpy()[first] for f in grouped_fields}, grouped_fields)
    df = pd.DataFrame(out, index=index)
    return df


# ============================================================================ V013: prior totals
@dataclass
class _Totals:
    """Group-level totals (keys + float32 metric columns) on one side of the self-join."""

    keys: dict[str, np.ndarray]
    values: dict[str, np.ndarray]
    n: int


def _group_totals(key_arrays: dict[str, np.ndarray | pd.Index], get: Callable[[str], np.ndarray],
                  grouped: Sequence[str], sum_cols: Sequence[str], max_cols: Sequence[str],
                  min_cols: Sequence[str]) -> _Totals:
    codes, n = _lex_codes([key_arrays[f] for f in grouped])
    first = _first_rows(codes, n)
    keys = {f: np.asarray(key_arrays[f])[first] for f in grouped}
    return _Totals(keys, _reduce(codes, n, get, sum_cols, max_cols, min_cols), n)


def _group_totals_on_rows(row_keys: dict[str, np.ndarray], rows: np.ndarray, n_all: int,
                          get_all: Callable[[str], np.ndarray], grouped: Sequence[str], sum_cols: Sequence[str],
                          max_cols: Sequence[str], min_cols: Sequence[str]) -> _Totals:
    """:func:`_group_totals` over the subset ``rows`` (sorted positions) of full columns ``get_all``.

    T2 F3: when the subset is most of the frame, the full columns are reduced with the dropped rows coded -1 (no
    per-column fancy-index copy); otherwise the columns are cut to ``rows``. Same rows in the same order either way,
    so the same values."""
    codes, n = _lex_codes([row_keys[f] for f in grouped])
    first = _first_rows(codes, n)
    keys = {f: np.asarray(row_keys[f])[first] for f in grouped}
    if 2 * len(rows) >= n_all:
        full = np.full(n_all, -1, dtype=np.int64)
        full[rows] = codes
        return _Totals(keys, _reduce(full, n, get_all, sum_cols, max_cols, min_cols), n)
    return _Totals(keys, _reduce(codes, n, lambda c: get_all(c)[rows], sum_cols, max_cols, min_cols), n)


def _joint_key_codes(left: dict[str, np.ndarray], right: dict[str, np.ndarray], fields: Sequence[str],
                     n_left: int) -> tuple[np.ndarray, np.ndarray]:
    """Equality codes for the join fields, shared by left and right (pandas join value equality)."""
    nl = n_left
    arrays = []
    for f in fields:
        both = pd.concat([pd.Series(left[f]), pd.Series(right[f])], ignore_index=True)
        arrays.append(both.to_numpy())
    if not arrays:
        return np.zeros(nl, np.int64), np.zeros(len(next(iter(right.values()))), np.int64)
    ids = np.zeros(len(arrays[0]), dtype=np.int64)
    bad = np.zeros(len(arrays[0]), dtype=bool)
    for arr in arrays:
        codes, uniq = pd.factorize(arr, use_na_sentinel=True)
        bad |= codes < 0
        ids = pd.factorize(ids * (len(uniq) + 1) + np.maximum(codes, 0))[0].astype(np.int64)
    ids[bad] = -1
    return ids[:nl], ids[nl:]


class _SortedKeys(NamedTuple):
    """One state key field as float64, sorted (NaN last), with the row positions of the sorted order."""
    values: np.ndarray
    order: np.ndarray
    n_valid: int


def _sorted_keys(values: np.ndarray) -> _SortedKeys:
    v = np.asarray(values).astype(np.float64, copy=False)
    order = np.argsort(v, kind="stable")
    return _SortedKeys(v[order], order, int(len(v) - np.isnan(v).sum()))


def _isin_sorted(sk: _SortedKeys, wanted: np.ndarray) -> np.ndarray:
    """``pd.Index(state).isin(wanted)`` on float64 via the sorted state (T2 F2): binary search of the few wanted values
    instead of a hash scan of every state row. Same semantics: value equality (0.0 == -0.0), NaN matches NaN."""
    n = len(sk.order)
    mask = np.zeros(n, dtype=bool)
    w = np.unique(wanted)                                  # sorted; NaN (if any) last
    has_nan = len(w) > 0 and np.isnan(w[-1])
    w = w[~np.isnan(w)]
    head = sk.values[:sk.n_valid]
    lo, hi = np.searchsorted(head, w, side="left"), np.searchsorted(head, w, side="right")
    hit = hi > lo
    if hit.any():
        lo, hi = lo[hit], hi[hit]
        cnt = hi - lo
        pos = np.repeat(lo, cnt) + (np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt))
        mask[sk.order[pos]] = True
    if has_nan:
        mask[sk.order[sk.n_valid:]] = True
    return mask


def state_key_arrays(prior: pd.DataFrame, fields: Sequence[str], cache: dict | None):
    """Key level arrays of the state's MultiIndex for ``fields`` and a sorted-keys getter (T2 F2).

    With ``cache`` (a per-loaded-state dict, ``PriorState.key_cache``) both are built once per state and field instead
    of per perm and call; the cache is bound to the index object and rebuilt if the frame changed."""
    idx = prior.index
    if cache is None:
        return {f: idx.get_level_values(f) for f in fields}, None
    if cache.get("index") is not idx:
        cache.clear()
        cache.update(index=idx, levels={}, sorted={})
    levels, sorted_ = cache["levels"], cache["sorted"]
    for f in fields:
        if f not in levels:
            levels[f] = idx.get_level_values(f).to_numpy()

    def sorted_keys(f: str) -> _SortedKeys:
        if f not in sorted_:
            sorted_[f] = _sorted_keys(levels[f])
        return sorted_[f]
    return {f: levels[f] for f in fields}, sorted_keys


def _prior_rows_matching_left(prior_keys: dict[str, np.ndarray | pd.Index], left_keys: dict[str, np.ndarray],
                              join_fields: Sequence[str],
                              sorted_keys: Callable[[str], _SortedKeys] | None = None) -> np.ndarray | None:
    """Positions of state rows whose numeric join-field values all occur on the left side (PERF-018).

    A superset of the rows the join can match, so dropping the others before grouping changes no value: group sums
    run over each group's own rows in row order, and the lexicographic order of the surviving groups is unchanged.
    Non-numeric fields are not filtered. Returns ``None`` (use every row) when nothing would be filtered, or when the
    filter would leave no rows (legacy's empty-right-side test must still see the unfiltered state).
    """
    mask: np.ndarray | None = None
    for f in join_fields:
        pv, lv = np.asarray(prior_keys[f]), np.asarray(left_keys[f])
        if pv.dtype.kind not in "iuf" or lv.dtype.kind not in "iuf":
            continue
        if sorted_keys is not None:
            m = _isin_sorted(sorted_keys(f), lv.astype(np.float64, copy=False))
        else:
            m = pd.Index(pv.astype(np.float64, copy=False)).isin(lv.astype(np.float64, copy=False))
        mask = m if mask is None else mask & m
    if mask is None or mask.all() or not mask.any():
        return None
    return np.nonzero(mask)[0]


def calc_prior_totals(derivative_level: int, elements: Sequence[str], prior: pd.DataFrame, data: pd.DataFrame,
                      left_skeleton: pd.DataFrame | None, run_from: date, run_to: date, grouped: Sequence[str],
                      sum_m: Sequence[str], count_m: Sequence[str], max_m: Sequence[str], min_m: Sequence[str],
                      rollup: bool, date_offset: int, calc_type: str, key_cache: dict | None = None):
    """V013 (and V012 roll-up): prior totals for one perm.

    Legacy ``PyVarCalculatorStatic.py:_CalcPriorTotals`` (lines 1269-1327) with ``useCalculatorBinaries=False``
    (hard-coded, ``Static:26``). ``prior``: end-of-prior-period state (MultiIndex incl. the group fields) or empty;
    ``left_skeleton``: the roll-up key frame (else the period's own groups in ``[run_from, run_to]`` are the left
    side). Returns ``(frame, sum_m, count_m, max_m, min_m)``, or an empty ``pd.DataFrame()`` when either side is
    empty (as legacy). Frame: float32 columns ``<label>_rw{h}_{agg}_<m>`` (no label for the roll-up), index = group
    fields, sorted. Units: decayed sums/counts of the source metric. ``key_cache``: per-loaded-state scratch dict for
    the state's key arrays (T2 F2, :func:`state_key_arrays`); ``None`` = rebuild per call. Values are the same either way.
    """
    sum_m, count_m, max_m, min_m = list(sum_m), list(count_m), list(max_m), list(min_m)
    metrics = sum_m + count_m + max_m + min_m
    total_cols = sum_m + count_m
    grouped = list(grouped)
    join_fields = [f for f in grouped if f != DATE_ID_COLUMN]
    # right side 2: this period
    _check_float32(data.dtypes, metrics, "calc_prior_totals(data)")
    this = _group_totals({f: data[f].to_numpy() for f in grouped}, lambda c: data[c].to_numpy(), grouped,
                         total_cols, max_m, min_m)
    # left side
    if left_skeleton is not None and not left_skeleton.empty:
        left_keys = {f: left_skeleton[f].to_numpy() for f in grouped}
        n_left = len(left_skeleton)
    else:
        d = this.keys[DATE_ID_COLUMN].astype(np.float64) if this.n else np.zeros(0)
        sel = np.nonzero((d >= date_to_id(run_from)) & (d <= date_to_id(run_to)))[0]
        left_keys = {f: this.keys[f][sel] for f in grouped}
        n_left = len(sel)
    # right side 1: prior state regrouped to this perm
    sides: list[_Totals] = []
    prior_has_groups = False
    if not prior.empty:
        missing = [m for m in metrics if m not in prior.columns]
        if missing:
            raise KeyError(f"prior state lacks metrics {missing[:5]}")
        _check_float32(prior.dtypes, metrics, "calc_prior_totals(prior)")
        keys, sorted_keys = state_key_arrays(prior, grouped, key_cache)
        rows = _prior_rows_matching_left(keys, left_keys, join_fields, sorted_keys)
        if rows is None:
            sides.append(_group_totals(keys, lambda c: prior[c].to_numpy(), grouped, total_cols, max_m, min_m))
            prior_has_groups = sides[0].n > 0
        else:
            all_keys = keys
            keys = {f: np.asarray(v)[rows] for f, v in keys.items()}
            sides.append(_group_totals_on_rows(keys, rows, len(prior), lambda c: prior[c].to_numpy(), grouped,
                                               total_cols, max_m, min_m))
            # legacy tests the unfiltered state for emptiness: any row with every group key non-NaN forms a group
            prior_has_groups = sides[0].n > 0 or bool(np.logical_and.reduce(
                [~pd.isna(np.asarray(all_keys[f])) for f in grouped]).any())
    sides.append(this)
    n_right = sum(s.n for s in sides)
    if n_left == 0 or (n_right == 0 and not prior_has_groups):
        return pd.DataFrame()
    right_keys = {f: np.concatenate([np.asarray(s.keys[f], dtype=object) if any(
        np.asarray(t.keys[f]).dtype.kind not in "iufb" for t in sides) else np.asarray(s.keys[f], dtype=np.float64)
        for s in sides]) for f in grouped}
    lk, rk = _joint_key_codes(left_keys, right_keys, join_fields, n_left)
    # expand: every left row x every right row with the same key, right rows in their original order
    order = np.argsort(np.where(rk < 0, np.iinfo(np.int64).max, rk), kind="stable")
    rk_sorted = rk[order]
    starts = np.searchsorted(rk_sorted, lk, side="left")
    ends = np.searchsorted(rk_sorted, lk, side="right")
    cnt = np.where(lk < 0, 0, ends - starts)
    left_rep = np.repeat(np.arange(n_left), cnt)
    offs = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    right_rep = order[np.repeat(starts, cnt) + offs]
    d_left = np.asarray(left_keys[DATE_ID_COLUMN], dtype=np.float64)[left_rep]
    d_right = right_keys[DATE_ID_COLUMN].astype(np.float64)[right_rep]
    keep = d_left > d_right if derivative_level == 1 else d_left >= d_right
    left_rep, right_rep, diff = left_rep[keep], right_rep[keep], (d_left - d_right)[keep]
    right_vals = {c: np.concatenate([s.values[c] for s in sides]) for c in metrics}
    out = _prior_metrics_core(left_rep, n_left, diff, lambda c: right_vals[c][right_rep], derivative_level,
                              sum_m, count_m, max_m, min_m, date_offset, rollup)
    present = np.bincount(left_rep, minlength=n_left) > 0
    index = _make_index(left_keys, grouped)
    df = _finish(out, index, present, rollup, variable_label(elements, True))
    df = df.sort_index()
    return df, sum_m, count_m, max_m, min_m


def null_result(grouped: Sequence[str], label: str, sum_m: Sequence[str], count_m: Sequence[str],
                max_m: Sequence[str], min_m: Sequence[str]):
    """Legacy ``_ReturnNullResult`` (lines 1261-1267): empty float32 frame with the expected columns."""
    cols = list(grouped) + [f"{label}_{x}" for x in list(sum_m) + list(count_m) + list(max_m) + list(min_m)] + \
        [f"{label}_" + x.replace(f"_{AGG_SUM}_", f"_{AGG_MEAN}_", 1) for x in sum_m
         if x.replace(f"_{AGG_SUM}_", f"_{AGG_COUNT}_", 1) in count_m]
    return (pd.DataFrame(columns=cols, dtype="float32").set_index(list(grouped)), list(sum_m), list(count_m),
            list(max_m), list(min_m))


def _requested(metrics: Sequence[str], label: str, requested: str, agg: str) -> list[str]:
    """Legacy request filter (``_AddPriorTotals`` lines 1220-1223): substring match on the dot-joined request list."""
    if agg in (AGG_SUM, AGG_COUNT):
        return [x for x in metrics if (f"{label}_{x}" in requested)
                or (f"{label}_" + x.replace(f"_{agg}_", f"_{AGG_MEAN}_", 1) in requested)]
    return [x for x in metrics if f"{label}_{x}." in requested]


def drop_self_pairs(data: pd.DataFrame, primary_key: str) -> pd.DataFrame:
    """Competitor / head-to-head: drop rows where the competitor is the runner itself (``key != key_comp``)."""
    return data.loc[data[primary_key] != data[primary_key + COMPETITOR_KEY_SUFFIX], :].reset_index(drop=True)


def prior_totals_for_perms(derivative_level: int, primary: str, valid_secondaries: Sequence[str], max_depth: int,
                           prior: pd.DataFrame, data: pd.DataFrame, metrics: Metrics, run_from: date, run_to: date,
                           calc_type: str, variables: Sequence[str],
                           selected: Mapping[str, Metrics] | None = None,
                           key_cache: dict | None = None) -> PriorTotalsResult:
    """V013: the perm loop of legacy ``_AddPriorTotals`` (lines 1207-1259), on a frame that already has the metric
    columns (output of :func:`add_aggregate_metric_columns`).

    ``selected`` (build step B2, D1 decision 3): per perm label, the exact ``(sum, count, max, min)`` metric lists the
    plan needs; replaces the legacy substring request filter (``variables`` is then ignored). Perms without an entry
    are skipped. ``None`` = legacy behaviour.
    """
    sum_all, count_all, max_all, min_all = metrics
    pk = element_key(primary)
    perms = sorted(all_permutations(primary, list(valid_secondaries), max_depth, calc_type), key=len, reverse=True)
    requested = ".".join(variables) + "."
    res = PriorTotalsResult(calc_type=calc_type)
    for perm in perms:
        grouped = [DATE_ID_COLUMN] + element_keys(list(dict.fromkeys(perm))) + \
            ([pk + COMPETITOR_KEY_SUFFIX] if calc_type == CALC_HEAD_TO_HEAD else [])
        label = variable_label(perm, True)
        if selected is not None:
            s, c, mx, mn = (list(x) for x in selected.get(label, ((), (), (), ())))
        elif variables:
            s, c = _requested(sum_all, label, requested, AGG_SUM), _requested(count_all, label, requested, AGG_COUNT)
            mx, mn = _requested(max_all, label, requested, AGG_MAX), _requested(min_all, label, requested, AGG_MIN)
        else:
            s, c, mx, mn = list(sum_all), list(count_all), list(max_all), list(min_all)
        if not (all(x in data.columns for x in grouped) and any([s, c, mx, mn])):
            continue
        g = data[grouped]
        if g.isnull().all(axis=0).any() or not g.notnull().all(axis=1).any():
            out = null_result(grouped, label, s, c, mx, mn)
        else:
            out = calc_prior_totals(derivative_level, perm, prior, data, None, run_from, run_to, grouped, s, c, mx,
                                    mn, False, PRIOR_TOTALS_DATE_OFFSET, calc_type, key_cache)
        res.result_list.append(out[0])
        res.sum_metrics.append(out[1])
        res.count_metrics.append(out[2])
        res.max_metrics.append(out[3])
        res.min_metrics.append(out[4])
    return res


def add_prior_totals(derivative_level: int, primary: str, secondaries: Sequence[str], max_depth: int,
                     prior: pd.DataFrame, results: Sequence[PriorTotalsResult], data: pd.DataFrame,
                     run_from: date, run_to: date, half_lives: Sequence[str], calc_type: str,
                     variables: Sequence[str], metric_list: pd.DataFrame, jurisdiction: str,
                     selected: Mapping[str, Metrics] | None = None,
                     key_cache: dict | None = None) -> PriorTotalsResult:
    """V013 + V014: legacy ``PyVarCalculatorStatic.py:_AddPriorTotals`` (lines 1193-1259).

    Prior totals for every perm of ``primary`` + present ``secondaries`` (depth <= ``max_depth``), restricted to the
    metrics the requested ``variables`` need (``[]`` = all). Returns an empty result when the primary key is missing
    (legacy returns a result whose ``resultList`` is an empty frame: same iteration behaviour).
    """
    pk = element_key(primary)
    if pk not in data.columns:
        return PriorTotalsResult(calc_type=calc_type)
    valid = [x for x in secondaries if element_key(x) in data.columns]
    if calc_type in (CALC_COMPETITOR, CALC_HEAD_TO_HEAD):
        data = drop_self_pairs(data, pk)
    tuples = metric_tuples(metric_list, list(data.columns), derivative_level, primary, calc_type, jurisdiction)
    data, *metrics = add_aggregate_metric_columns(data, results, tuples, primary, secondaries, half_lives, calc_type)
    return prior_totals_for_perms(derivative_level, primary, valid, max_depth, prior, data, tuple(metrics), run_from,
                                  run_to, calc_type, variables, selected, key_cache)


# ============================================================================ V012: end-of-period roll-up
def end_of_period_metric_lists(results: Sequence[PriorTotalsResult]) -> Metrics:
    """Union of the period's metric lists + the forced ``rw0_max_me_local_meetingdateid`` (legacy lines 1152-1155)."""
    def union(attr: str) -> list[str]:
        return list(dict.fromkeys(x for r in results for lst in getattr(r, attr) for x in lst))
    return (union("sum_metrics"), union("count_metrics"), union("max_metrics") + [END_OF_PERIOD_FORCED_MAX_METRIC],
            union("min_metrics"))


def add_end_of_period_metric_columns(data: pd.DataFrame, results: Sequence[PriorTotalsResult],
                                     metrics: Metrics | None = None):
    """V012: legacy ``_AddEndOfPeriodAggregateMetricColumns`` (lines 1146-1172).

    Joins the source columns of the metrics from the result frames, then adds float32 metric copies (counts as 0/1
    not-NaN flags). ``metrics`` defaults to :func:`end_of_period_metric_lists`.
    Returns ``(data, sum, count, max, min)``.
    """
    sum_m, count_m, max_m, min_m = metrics if metrics is not None else end_of_period_metric_lists(results)
    all_m = sum_m + count_m + max_m + min_m
    names = ["_".join(x.split("_")[2:]) for x in all_m]
    wanted = set(names)
    data = _join_result_columns(data, results, lambda f: [x for x in f.columns if x in wanted])
    counts = set(count_m)
    new = {m: ((~np.isnan(data[src].to_numpy().astype(np.float32))).astype(np.float32) if m in counts
               else data[src].to_numpy().astype(np.float32)) for m, src in zip(all_m, names, strict=True)}
    data = data.join(pd.DataFrame(new, index=data.index))
    return data, sum_m, count_m, max_m, min_m


def _fill_missing_keys(data: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Element keys NaN -> 0 (legacy ``_CalcEndOfPeriodAggregates`` lines 1178-1180), on a copy."""
    idx = [element_key(x) for x in all_elements() if element_key(x) in data.columns]
    data = data.copy()
    data[idx] = data[idx].replace(np.nan, 0)
    return data, idx


def end_of_period_skeleton(prior: pd.DataFrame, data: pd.DataFrame, elements: Sequence[str], run_to: date,
                           idx_in_data: Sequence[str]) -> pd.DataFrame:
    """Every key combination of (prior state + period), dated ``run_to + 1`` (legacy lines 1182-1187), keys only."""
    fields = [element_key(x) for x in elements if element_key(x) in idx_in_data]
    if prior.empty:
        sk = data[fields].drop_duplicates()
    else:
        sk = pd.concat([prior.reset_index()[fields], data[fields]], axis=0).drop_duplicates()
    sk = sk.copy()
    sk[DATE_ID_COLUMN] = date_to_id(run_to + timedelta(days=1))
    sk[DATE_ID_COLUMN] = sk[DATE_ID_COLUMN].astype(np.int32)
    return sk


def calc_end_of_period_aggregates(prior: pd.DataFrame, data: pd.DataFrame, metrics: Metrics, elements: Sequence[str],
                                  run_from: date, run_to: date) -> pd.DataFrame:
    """V012: legacy ``_CalcEndOfPeriodAggregates`` (lines 1174-1191), faithful return value (keys + all-NaN metric
    columns). The roll-up itself only needs :func:`end_of_period_skeleton`."""
    data, idx = _fill_missing_keys(data)
    sk = end_of_period_skeleton(prior, data, elements, run_to, idx)
    sum_m, count_m, max_m, min_m = metrics
    return sk.reindex(columns=list(sk.columns) + sum_m + count_m + max_m + min_m)


def roll_up_end_of_period(prior: pd.DataFrame, data: pd.DataFrame, metrics: Metrics, elements: Sequence[str],
                          run_from: date, run_to: date, calc_type: str) -> pd.DataFrame:
    """V012: the roll-up after the metric columns exist (legacy lines 1113-1142): new state dated ``run_to``."""
    data, idx = _fill_missing_keys(data)
    sk = end_of_period_skeleton(prior, data, elements, run_to, idx)
    grouped = [DATE_ID_COLUMN] + element_keys(elements)
    sum_m, count_m, max_m, min_m = metrics
    out = calc_prior_totals(0, elements, prior, data, sk, run_from, run_to, grouped, sum_m, count_m, max_m, min_m,
                            True, END_OF_PERIOD_DATE_OFFSET, calc_type)
    if not isinstance(out, tuple):
        return out
    df = out[0]
    lvl = df.index.names.index(DATE_ID_COLUMN)
    df.index = df.index.set_levels(df.index.levels[lvl] - 1, level=DATE_ID_COLUMN)
    return df


def calc_end_of_period_historic_variables(prior: pd.DataFrame, data: pd.DataFrame,
                                          results: Sequence[PriorTotalsResult], elements: Sequence[str],
                                          run_from: date, run_to: date, calc_type: str) -> pd.DataFrame:
    """V012: legacy ``PyVarCalculatorStatic.py:_CalcEndOfPeriodHistoricVariables`` (lines 1105-1144).

    The new end-of-period aggregate state (``_endperiodaggs`` / ``_endperiodcompetitoraggs`` before V034): every key's
    sums/counts decayed to ``run_to`` plus the period's rows, max/min over all history. Units: as the metrics.
    """
    if calc_type == CALC_COMPETITOR:
        data = drop_self_pairs(data, element_key(elements[0]))
    data, *metrics = add_end_of_period_metric_columns(data, results)
    return roll_up_end_of_period(prior, data, tuple(metrics), elements, run_from, run_to, calc_type)
