"""V019: the delta frame (per-runner change of each all-time metric since the previous run).

Legacy ``PyVarCalculator/PyVarCalculatorStatic.py:GetDeltaData`` (lines 1047-1064). The prior totals of the deltas are
the C02 engine (calc type ``Delta``); the derivatives step (``_CalcFirstOrderDeltaVariableDerivatives``) is a no-op.
Pure functions, no I/O; column names come from the caller.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

DELTA_SUFFIX = "_delta"


def _sort_codes(values: pd.Series) -> np.ndarray:
    """Ascending sort codes with NaN last (pandas ``sort_values`` ``na_position='last'``)."""
    codes, uniques = pd.factorize(values, sort=True, use_na_sentinel=True)
    return np.where(codes < 0, len(uniques), codes)


def delta_frame(all_time: pd.DataFrame, period_runners: pd.Series, runner_column: str, date_column: str,
                index_columns: Sequence[str], metrics: Sequence[str]) -> pd.DataFrame:
    """V019 delta frame: legacy ``GetDeltaData`` lines 1058-1059 (after ``ExtendAllTimeData``, V035).

    1. Rows of ``all_time`` whose runner appears in ``period_runners`` (inner merge; a NaN runner id matches NaN, as
       pandas 1.1.5); columns: the runner, the other ``index_columns`` in their order, then ``metrics``.
    2. Stable sort by (runner, date), NaN last (pandas 1.1.5 multi-key ``sort_values``: ties keep all-time order).
    3. Metrics cast to float32; index reset.
    4. ``<m>_delta`` = this row minus the previous row of the same runner (``groupby(runner).diff()``): NaN for a
       runner's first row, for NaN on either side and for rows whose runner id is NaN (groupby drops NaN keys).
       One float32 subtraction (checked against legacy pandas 1.1.5: float32 result).

    Units: as the metrics (changes between consecutive runs). An empty period gives legacy's empty float32 frame.
    """
    others = [c for c in index_columns if c != runner_column]
    out_cols = [runner_column, *others, *metrics]
    deltas = [m + DELTA_SUFFIX for m in metrics]
    if len(period_runners) == 0:
        return pd.DataFrame(columns=[*index_columns, *metrics, *deltas], dtype="float32")

    rn = all_time[runner_column]
    keep = rn.isin(pd.unique(period_runners.to_numpy())).to_numpy()
    sub = all_time.loc[keep, out_cols]
    order = np.lexsort((_sort_codes(sub[date_column]), _sort_codes(sub[runner_column])))
    sub = sub.iloc[order].reset_index(drop=True)
    sub = sub.astype(dict.fromkeys(metrics, "float32"))

    r = sub[runner_column].to_numpy()
    same = np.zeros(len(sub), dtype=bool)
    if len(sub) > 1:
        rr = pd.isna(r)
        same[1:] = (r[1:] == r[:-1]) & ~rr[1:] & ~rr[:-1]
    new = {}
    for m, dm in zip(metrics, deltas, strict=True):
        x = sub[m].to_numpy()
        d = np.full(len(x), np.nan, dtype=np.float32)
        if len(x) > 1:
            d[1:] = x[1:] - x[:-1]
        d[~same] = np.nan
        new[dm] = d
    return pd.concat([sub, pd.DataFrame(new, index=sub.index)], axis=1)
