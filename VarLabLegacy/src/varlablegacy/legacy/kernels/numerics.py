"""Numeric primitives whose results differ between legacy's numpy 1.19.5 and the project's numpy 2.x.

Found in G2 (2026-11-28): numpy 2's vectorised float32 ``np.log`` differs from legacy's in about 12 % of inputs (by
1 ulp; 490,799 of 4,004,999 test values). Legacy numpy 1.19 on this host (no AVX512F) computes a float32 log with the C
runtime's scalar ``logf`` (array and scalar paths agree); the Universal CRT's ``logf`` (``ucrtbase.dll``) reproduces it
exactly (0 of 4,004,999 differ). float64 ``np.log`` and uint8 -> float16 ``np.log`` are identical in both versions
(0 of 3,004,999 / all 255 values differ). Checked by ``tests/unit/test_unit_V004.py`` against stored legacy values.
"""

from __future__ import annotations

import ctypes
import sys

import numpy as np


def _crt_logf():
    if sys.platform != "win32":  # pragma: no cover - parity host is Windows
        return None
    try:
        fn = ctypes.CDLL("ucrtbase").logf
    except (OSError, AttributeError):  # pragma: no cover
        return None
    fn.restype = ctypes.c_float
    fn.argtypes = [ctypes.c_float]
    return fn


_LOGF = _crt_logf()


def legacy_log(x: np.ndarray) -> np.ndarray:
    """``np.log(x)`` as legacy computes it (numpy 1.19.5 on Windows): float32 input -> CRT ``logf`` per unique value
    (exact); every other dtype -> ``np.log`` (identical in both versions). Same result dtype as ``np.log``.

    Without the Universal CRT (non-Windows), float32 falls back to ``float32(log(float64(x)))``: correctly rounded,
    differs from legacy by 1 ulp in about 0.05 % of values."""
    x = np.asarray(x)
    if x.dtype != np.float32:
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log(x)
    if _LOGF is None:  # pragma: no cover
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log(x.astype(np.float64)).astype(np.float32)
    uniq, inv = np.unique(x, return_inverse=True)
    logs = np.fromiter((_LOGF(float(v)) for v in uniq.tolist()), dtype=np.float32, count=len(uniq))
    return logs[inv.reshape(x.shape)]


def _crt_expf():
    if sys.platform != "win32":  # pragma: no cover - parity host is Windows
        return None
    try:
        fn = ctypes.CDLL("ucrtbase").expf
    except (OSError, AttributeError):  # pragma: no cover
        return None
    fn.restype = ctypes.c_float
    fn.argtypes = [ctypes.c_float]
    return fn


_EXPF = _crt_expf()


def legacy_exp(x: np.ndarray) -> np.ndarray:
    """``np.exp(x)`` as legacy computes it for float32 input (numpy 1.19.5 on Windows: CRT ``expf``), per unique value.

    Found in V030 (2026-11-29): numpy 2's float32 ``np.exp`` differs from legacy's on 189 of the 450 run-ratings
    recency weights; the CRT ``expf`` and ``float32(exp(float64(x)))`` both reproduce all 450
    (``tests/unit/test_unit_V030.py``). Other dtypes -> ``np.exp``. Without the CRT: correctly rounded fallback."""
    x = np.asarray(x)
    if x.dtype != np.float32:
        return np.exp(x)
    uniq, inv = np.unique(x, return_inverse=True)
    if _EXPF is None:  # pragma: no cover
        vals = np.exp(uniq.astype(np.float64)).astype(np.float32)
    else:
        vals = np.fromiter((_EXPF(float(v)) for v in uniq.tolist()), dtype=np.float32, count=len(uniq))
    return vals[inv.reshape(x.shape)]
