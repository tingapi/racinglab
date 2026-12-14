"""V170: normalise fields to sum 1 within groups (legacy ``PyUtils/Utils.py:NormaliseFields``).

Spec card: docs/migration/variables/V170.md.

Only reached for non-UK combinations (V180 ``eo_prob``, V181 ``rp_prob``). UK x GreyhoundRacing never calls it, so
parity is tested against synthetic references produced by the legacy function in the legacy venv
(tests/fixtures/golden/synthetic/V170/, approved at V170 Gate A, 2026-11-26).

Performance (spec card, *New implementation*): the group keys are hashed once; group sums are one ``np.bincount``
pass per field; no merge, no ``_sum`` columns, no rename. Legacy hashes the keys twice (groupby + merge) and copies the
whole frame 3-4 times (merge, drop, rename).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

NORM_SUFFIX = "_norm"     # legacy Utils.py:452


class UnsupportedNormaliseDtypeError(TypeError):
    """Field dtype whose legacy (pandas 1.1.5) group-sum semantics were not verified against the legacy venv."""


def _check_dtype(name: str, dtype: np.dtype) -> None:
    if dtype.kind != "f" and dtype != np.int64:
        raise UnsupportedNormaliseDtypeError(
            f"V170: field '{name}' has dtype {dtype}; only float and int64 are verified against legacy")


def _group_sums(values: np.ndarray, codes: np.ndarray, n_groups: int) -> np.ndarray:
    """Legacy ``groupby(...).sum()``: NaN skipped (all-NaN group -> 0); float32 summed in float64 and cast back."""
    if values.dtype.kind == "f":
        w = values.astype(np.float64)
        w[np.isnan(w)] = 0.0
        return np.bincount(codes, weights=w, minlength=n_groups).astype(values.dtype)
    sums = np.zeros(n_groups, dtype=np.int64)
    np.add.at(sums, codes, values)
    return sums


def normalise_fields(df: pd.DataFrame, group_by: Sequence[str], fields: Sequence[str],
                     retain_original_names: bool = False) -> pd.DataFrame:
    """V170: divide each field by its sum over the ``group_by`` group.

    Legacy: ``legacy/Python Projects/PyUtils/Utils.py:NormaliseFields`` (450-469). Units: share of the group total
    (dimensionless; e.g. ``rp_prob`` from ``1/rp_price``). DISC ids: none.

    Faithful legacy semantics (spec card, *Numeric quirks*):
    - ``±inf`` in a field becomes NaN, **also in the caller's frame** (legacy assigns into its argument).
    - Sums skip NaN (all-NaN group sums to 0, so ``x/0`` gives ``±inf`` / NaN); float32 summed in float64, cast back.
    - Rows whose group key has any NaN/None are dropped (legacy ``groupby`` drops them, the inner merge loses them).
    - Row order of legacy's inner merge: groups in order of first appearance, input order within a group;
      the index is renumbered ``0..n-1``. Bool group-key columns come back as object (other key dtypes unchanged).
    - New columns ``<field>_norm`` are appended; with ``retain_original_names`` the original fields are dropped and
      the normalised columns take their names (still at the end).
    - Empty frame: without ``retain_original_names`` the ``_norm`` columns are added (float64, legacy's empty
      ``pd.Series()``) **in place** and the same object is returned; otherwise the input is returned untouched.
    """
    fields = list(fields)
    group_by = list(group_by)
    norm_names = [f + NORM_SUFFIX for f in fields]

    if df.empty:
        if not retain_original_names:
            for name in norm_names:
                df[name] = pd.Series(dtype=np.float64, index=df.index)
        return df

    for f in fields:
        _check_dtype(f, df[f].dtype)
    with_inf = [f for f in fields if df[f].dtype.kind == "f" and np.isinf(df[f].to_numpy()).any()]
    if with_inf:                                    # writes into the caller's frame, as legacy (no-op otherwise)
        df[with_inf] = df[with_inf].replace([np.inf, -np.inf], np.nan)

    # One hash pass over the keys: first-appearance group number, NaN for rows with any NaN key.
    group_no = df.groupby([df[k] for k in group_by], sort=False, dropna=True).ngroup().to_numpy()
    keep = ~np.isnan(group_no) if group_no.dtype.kind == "f" else np.ones(len(df), dtype=bool)
    codes = group_no[keep].astype(np.intp)
    if codes.size and np.any(codes[1:] < codes[:-1]):
        order = np.argsort(codes, kind="stable")
        rows, codes = np.flatnonzero(keep)[order], codes[order]
    else:
        rows = None if keep.all() else np.flatnonzero(keep)
    n_groups = int(codes.max()) + 1 if codes.size else 0

    out = df.reset_index(drop=True) if rows is None else df.take(rows).reset_index(drop=True)
    bool_keys = [k for k in group_by if out[k].dtype == np.bool_]
    if bool_keys:                                   # legacy merge on a bool key returns it as object (pandas 1.1.5)
        out[bool_keys] = out[bool_keys].astype(object)

    normalised = {}
    for field in fields:
        values = out[field].to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):     # x/0 -> ±inf/NaN silently, as pandas did
            normalised[field] = values / _group_sums(values, codes, n_groups)[codes]

    if retain_original_names:
        out = out.drop(columns=fields)
        for field in fields:
            out[field] = normalised[field]
    else:
        for field, name in zip(fields, norm_names, strict=True):
            out[name] = normalised[field]
    return out
