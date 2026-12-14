"""V017: competitor ("match-up") pair rows and the beat-minus-lost derivative.

Legacy ``PyVarCalculator/PyVarCalculatorStatic.py:GetCompetitorData`` (lines 856-883) builds the pair frame with an
inner self-merge of the period frame on the race id; ``_CalcFirstOrderCompetitorVariableDerivatives`` (lines 926-940)
adds ``X_beat_minus_X_lost`` to the result frames. The aggregation in between is the C02 engine (calc type
``Competitor``). Pure functions, no I/O; column names come from the caller (family / config).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from varlablegacy.legacy.constants import COMPETITOR_KEY_SUFFIX

BEAT_SUFFIX = "_beat"
LOST_SUFFIX = "_lost"
MINUS_INFIX = "_minus_"


def pair_indices(keys: np.ndarray | pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Row positions ``(left, right)`` of the inner self-merge on ``keys``, in legacy's row order.

    Legacy ``pd.merge(df, df, on=key, how='inner')`` (pandas 1.1.5, ``sort=False``): keys are factorised in order of
    first appearance, rows are grouped by key (stable), and each left row is followed by every right row of its key
    in frame order. Equal NaN keys match (pandas merge semantics). Units: row positions."""
    codes, _ = pd.factorize(np.asarray(keys), use_na_sentinel=False)
    if len(codes) == 0:
        empty = np.zeros(0, dtype=np.intp)
        return empty, empty
    counts = np.bincount(codes)
    order = np.argsort(codes, kind="stable")
    starts = np.concatenate(([0], np.cumsum(counts)[:-1]))
    rep = counts[codes[order]]
    left = np.repeat(order, rep)
    offset = np.arange(len(left)) - np.repeat(np.cumsum(rep) - rep, rep)
    right = order[starts[codes[left]] + offset]
    return left, right


def _where(values: np.ndarray, cond: np.ndarray) -> np.ndarray:
    """``Series.where(cond, NaN)``: float columns keep their dtype; other dtypes become float64 (pandas upcast)."""
    out = values.astype(values.dtype if values.dtype.kind == "f" else np.float64, copy=True)
    out[~cond] = np.nan
    return out


def beat_lost_masks(nfp: np.ndarray, left: np.ndarray, right: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``(beat, lost)`` pair masks: the competitor finished ahead of me (``nfp > nfp_comp``: it beat me) / behind me.
    NaN finishing positions compare False (neither). Units: booleans per pair row."""
    a, b = nfp[left], nfp[right]
    with np.errstate(invalid="ignore"):
        return a > b, a < b


def competitor_columns(values: np.ndarray, right: np.ndarray, beat: np.ndarray, lost: np.ndarray
                       ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(m_comp, m_beat, m_lost)`` for one metric: the competitor's value, and that value where it beat me / lost to
    me (else NaN). Legacy ``GetCompetitorData`` lines 873-879. Units: as the metric."""
    comp = values[right]
    return comp, _where(comp, beat), _where(comp, lost)


def pair_frame(frame: pd.DataFrame, join_key: str, index_columns: Sequence[str], metrics: Sequence[str],
               nfp_column: str) -> pd.DataFrame:
    """The whole legacy pair frame (``GetCompetitorData`` output) for ``metrics`` (already in ``frame``, dummies
    included): left columns ``index_columns + metrics + [nfp]``, then the same columns of the competitor with suffix
    ``_comp`` (the join key once), then ``<m>_beat``, then ``<m>_lost``. Used by the parity test; the family builds
    only the columns its calls need from :func:`pair_indices` and :func:`competitor_columns`."""
    cols = list(index_columns) + list(metrics) + [nfp_column]
    left, right = pair_indices(frame[join_key].to_numpy())
    out: dict[str, np.ndarray] = {c: frame[c].to_numpy()[left] for c in cols}
    for c in cols:
        if c != join_key:
            out[c + COMPETITOR_KEY_SUFFIX] = frame[c].to_numpy()[right]
    beat, lost = beat_lost_masks(frame[nfp_column].to_numpy(), left, right)
    for m in metrics:
        out[m + BEAT_SUFFIX] = _where(out[m + COMPETITOR_KEY_SUFFIX], beat)
    for m in metrics:
        out[m + LOST_SUFFIX] = _where(out[m + COMPETITOR_KEY_SUFFIX], lost)
    return pd.DataFrame(out)


def beat_minus_lost_names(columns: Sequence[str], prefix: str) -> list[tuple[str, str, str]]:
    """``(name, beat, lost)`` for every ``prefix…_beat`` column (sorted) whose ``_lost`` partner is in ``columns``.

    Legacy ``_CalcFirstOrderCompetitorVariableDerivatives`` (prefix ``hr_rw30_mea_``): the partner is
    ``beat.replace('_beat', '_lost')`` (every occurrence, as ``str.replace``); the name is ``beat + '_minus_' + lost``.
    """
    present = set(columns)
    out = []
    for beat in sorted(c for c in columns if c.startswith(prefix) and c.endswith(BEAT_SUFFIX)):
        lost = beat.replace(BEAT_SUFFIX, LOST_SUFFIX)
        if lost in present:
            out.append((beat + MINUS_INFIX + lost, beat, lost))
    return out


def beat_minus_lost(frame: pd.DataFrame, prefix: str) -> pd.DataFrame:
    """V017 derivative on one result frame: ``X_beat - X_lost`` (frame dtype, float32 in legacy) for the pairs of
    :func:`beat_minus_lost_names`, as new columns with the frame's index. Units: as the metric."""
    names = beat_minus_lost_names(list(frame.columns), prefix)
    return pd.DataFrame({n: frame[b].to_numpy() - frame[lo].to_numpy() for n, b, lo in names}, index=frame.index)
