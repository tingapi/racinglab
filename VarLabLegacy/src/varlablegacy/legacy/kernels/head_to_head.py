"""V018: head-to-head pair rows and the roll-up to the race.

Legacy ``PyVarCalculator/PyVarCalculatorStatic.py:GetHeadToHeadData`` (lines 942-971) builds, per competitor element,
the past and present meetings of the pairs that meet this period, with ``_comp`` and ``_diff`` metrics;
``_CalcFirstOrderHeadToHeadVariableDerivatives`` (lines 1007-1045) rolls the pair-level prior totals up to
(date, race, element). The aggregation in between is the C02 engine (calc type ``HeadToHead``). Pure functions, no
I/O; column names come from the caller.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from varlablegacy.legacy.constants import COMPETITOR_KEY_SUFFIX
from varlablegacy.legacy.kernels.agg_engine import SUBNORMAL_COUNT, _sum_min_count

DIFF_SUFFIX = "_diff"


def _codes(left: Sequence[np.ndarray], right: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray, int]:
    """Joint key codes of the left and right rows, numbered in order of first appearance (left rows first, then right),
    as pandas 1.1.5 ``_factorize_keys(sort=False)``; equal NaN keys share a code."""
    nl = len(left[0])
    comb = None
    for lv, rv in zip(left, right, strict=True):
        c, u = pd.factorize(np.concatenate([np.asarray(lv), np.asarray(rv)]), use_na_sentinel=False)
        if comb is None:
            comb = c.astype(np.int64)
        else:
            comb = pd.factorize(comb * max(len(u), 1) + c, use_na_sentinel=False)[0].astype(np.int64)
    codes, uniq = pd.factorize(comb, use_na_sentinel=False)
    return codes[:nl], codes[nl:], len(uniq)


def inner_join_positions(left: Sequence[np.ndarray], right: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Row positions ``(left, right)`` of ``pd.merge(L, R, on=keys, how='inner')`` in legacy's (pandas 1.1.5,
    ``sort=False``) row order: left rows grouped by key in order of first appearance (stable), each followed by every
    right row of its key in frame order. ``left`` / ``right``: one array per key column. Units: row positions."""
    if len(left[0]) == 0 or len(right[0]) == 0:
        empty = np.zeros(0, dtype=np.intp)
        return empty, empty
    lc, rc, n = _codes(left, right)
    rcount = np.bincount(rc, minlength=n)
    rorder = np.argsort(rc, kind="stable")
    rstart = np.cumsum(rcount) - rcount
    lorder = np.argsort(lc, kind="stable")
    rep = rcount[lc[lorder]]
    li = np.repeat(lorder, rep)
    offset = np.arange(len(li)) - np.repeat(np.cumsum(rep) - rep, rep)
    ri = rorder[rstart[lc[li]] + offset]
    return li, ri


def first_occurrences(keys: Sequence[np.ndarray]) -> np.ndarray:
    """Positions of the first row of every distinct key tuple, in row order (``drop_duplicates()``)."""
    if len(keys[0]) == 0:
        return np.zeros(0, dtype=np.intp)
    codes, _, _ = _codes(keys, [np.asarray(k)[:0] for k in keys])
    _, first = np.unique(codes, return_index=True)
    return np.sort(first)


def head_to_head_pairs(all_time: pd.DataFrame, period: pd.DataFrame, date_col: str, race_col: str, key: str,
                       metrics: Sequence[str]) -> pd.DataFrame:
    """Legacy ``GetHeadToHeadData`` lines 950-966 for one element ``key``: past and present meetings of the pairs
    (``key``, ``key_comp``) that meet in ``period``, from ``all_time`` (V035 output).

    Columns: ``date, race, key, metrics, key_comp, <m>_comp, <m>_diff`` (``_diff = m - m_comp`` in the source dtype),
    rows in legacy order, index reset. ``period`` needs ``date, race, key``. Units: as the metrics."""
    comp = key + COMPETITOR_KEY_SUFFIX
    cols = [date_col, race_col, key, *metrics]
    # races of interest: every all-time race with a competitor that runs this period
    competitors = pd.unique(period[key].to_numpy())
    at_key = all_time[key].to_numpy()
    races = pd.unique(all_time[race_col].to_numpy()[pd.Index(competitors).get_indexer(at_key) >= 0])
    sub = all_time.loc[all_time[race_col].isin(races), cols]
    sv = {c: sub[c].to_numpy() for c in cols}
    li, ri = inner_join_positions([sv[date_col], sv[race_col]], [sv[date_col], sv[race_col]])
    # this period's pairs: distinct (key, key_comp) met in the same race, key != key_comp (NaN != NaN is kept)
    pv = {c: period[c].to_numpy() for c in (date_col, race_col, key)}
    pl, pr = inner_join_positions([pv[date_col], pv[race_col]], [pv[date_col], pv[race_col]])
    tk, tc = pv[key][pl], pv[key][pr]
    first = first_occurrences([tk, tc])
    tk, tc = tk[first], tc[first]
    with np.errstate(invalid="ignore"):
        keep = tk != tc
    tk, tc = tk[keep], tc[keep]
    # meetings of today's pairs: inner join on (key, key_comp); the right side is unique, so it only filters / orders
    ak, ac = sv[key][li], sv[key][ri]
    jl, _jr = inner_join_positions([ak, ac], [tk, tc])
    li, ri = li[jl], ri[jl]
    out: dict[str, np.ndarray] = {c: sv[c][li] for c in cols}
    out[comp] = sv[key][ri]
    for m in metrics:
        out[m + COMPETITOR_KEY_SUFFIX] = sv[m][ri]
    # legacy: frame[metrics] - frame[comps].values -- the _comp block becomes one array of the block's common dtype
    common = np.result_type(*[out[m + COMPETITOR_KEY_SUFFIX].dtype for m in metrics]) if metrics else None
    for m in metrics:
        out[m + DIFF_SUFFIX] = out[m] - out[m + COMPETITOR_KEY_SUFFIX].astype(common, copy=False)
    return pd.DataFrame(out)


def roll_up_to_race(pairs: pd.DataFrame, result: pd.DataFrame, group: Sequence[str], sum_cols: Sequence[str],
                    count_cols: Sequence[str], max_cols: Sequence[str], min_cols: Sequence[str]) -> pd.DataFrame:
    """Legacy ``_CalcFirstOrderHeadToHeadVariableDerivatives`` lines 1018-1041 for one result frame: the pair rows
    left-joined with ``result`` (on its index names), grouped by ``group`` (date, race, element; sorted, NaN keys
    dropped): sums and counts ``sum(min_count=1)`` (float64 accumulation in row order, as pandas 1.1.5), max, min,
    and ``mean = sum / count`` (±inf -> NaN) for every sum whose ``_cou_`` partner is present. Columns in legacy order
    (sums, counts, max, min, means). Units: as the result columns."""
    on = list(result.index.names)
    if len(on) > 1:
        target = pd.MultiIndex.from_arrays([pairs[c].to_numpy() for c in on], names=on)
    else:
        target = pd.Index(pairs[on[0]].to_numpy(), name=on[0])
    idx = result.index.get_indexer(target)
    gkeys = [pairs[c].to_numpy() for c in group]
    valid = np.ones(len(pairs), dtype=bool)
    for g in gkeys:
        valid &= ~pd.isna(g)
    gi = pd.MultiIndex.from_arrays([g[valid] for g in gkeys], names=list(group))
    codes_v, uniq = pd.factorize(gi, sort=True)
    codes = np.full(len(pairs), -1, dtype=np.int64)
    codes[valid] = codes_v
    n = len(uniq)
    index = pd.MultiIndex.from_arrays([uniq.get_level_values(i) for i in range(len(group))], names=list(group))

    def column(c: str) -> np.ndarray:
        v = result[c].to_numpy()
        out = np.full(len(pairs), np.nan, dtype=v.dtype)
        hit = idx >= 0
        out[hit] = v[idx[hit]]
        return out

    cols: dict[str, np.ndarray] = {}
    for c in list(sum_cols) + list(count_cols):
        cols[c] = _sum_min_count(codes, n, column(c))
    if max_cols or min_cols:
        frame = pd.DataFrame({c: column(c) for c in dict.fromkeys(list(max_cols) + list(min_cols))})
        frame = frame.loc[codes >= 0]
        grp = frame.groupby(codes[codes >= 0], sort=True)
        mx, mn = (grp[list(max_cols)].max() if max_cols else None), (grp[list(min_cols)].min() if min_cols else None)
        for c in max_cols:
            cols[c] = _align(mx[c], n)
        for c in min_cols:
            cols[c] = _align(mn[c], n)
    for s in sum_cols:
        cnt = s.replace("_sum_", "_cou_", 1)
        if cnt in count_cols:
            with np.errstate(divide="ignore", invalid="ignore"):
                m = cols[s] / cols[cnt]
            m[np.isinf(m)] = np.nan
            m[cols[cnt] < SUBNORMAL_COUNT] = np.nan   # VarLabLegacy Q4 (store 0.2): not legacy; see agg_engine
            cols[s.replace("_sum_", "_mea_", 1)] = m
    return pd.DataFrame(cols, index=index)


def _align(s: pd.Series, n: int) -> np.ndarray:
    """Group results (indexed by group code) as an array over all ``n`` groups (every group has a row)."""
    out = np.full(n, np.nan, dtype=s.dtype)
    out[s.index.to_numpy()] = s.to_numpy()
    return out
