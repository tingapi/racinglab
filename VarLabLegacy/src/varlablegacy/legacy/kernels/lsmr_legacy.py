"""LSMR as legacy runs it (scipy 1.7.3 ``scipy/sparse/linalg/isolve/lsmr.py``), with a deterministic norm (V030).

Vendored from scipy 1.7.3 (BSD-3-Clause; LSMR by David Chin-lung Fong and Michael Saunders, Stanford, 2010), cut to
the path legacy uses: ``damp = 0``, ``x0 = None``, no printing. The iteration (Givens rotations, stopping rules,
``maxiter = min(m, n)``) is unchanged, so the solve stops at the same iterate as legacy's.

The one change (V030 Gate A, option B, human 2026-11-29): ``numpy.linalg.norm`` is replaced by an **exactly-rounded**
norm (doubled-precision sum of squares, ``sum_of_squares``). Legacy's norm is OpenBLAS ``ddot``, whose
multi-threaded partial sums depend on the BLAS build and thread count; the early-stopped LSMR iterate is sensitive to
that at the 1e-3 level (V030 card, Q1). The exact norm makes the result
independent of BLAS and threads; it matches the goldens to legacy's own rerun noise (correlation >= 0.99999).

**float32 right-hand side (V031 Gate A, human 2026-11-29).** scipy 1.7.3 sets ``u = b`` without casting, so for a
float32 ``b`` (V031 statics) ``u`` stays float32 through the whole run under numpy 1.19's value-based casting:
``u = (1 / beta) * u`` and ``u *= (1 / beta)`` multiply by the float64 reciprocal rounded to float32, ``u *= -alpha``
multiplies by ``float32(-alpha)``, ``u += A @ v`` adds in float64 and stores float32, ``beta = norm(u)`` is a float32
norm (``exact_norm_f32``: the exactly-rounded sum of squares rounded to float32, then a float32 square root; legacy:
OpenBLAS ``sdot``), and ``beta * beta`` (both float32) is a float32 product. Everything else (``x``, ``v``, the
scalar recurrences) is float64 as before. For a float64 ``b`` the code path is unchanged (V030).

Sparse products use scipy's sequential ``csr_matvec`` / ``csc_matvec`` (``A @ v``, ``A.T @ u``), as legacy's linear
operator does.
"""

from __future__ import annotations

import math
import threading
from typing import NamedTuple

import numba
import numpy as np
import scipy.sparse as sp


@numba.njit(cache=True, fastmath=False, nogil=True)
def _squares_tree(x: np.ndarray, s: np.ndarray, err: np.ndarray, n: int, n2: int) -> None:  # pragma: no cover
    """``s[:n] = x * x``, ``err[:n2] = 0``, then :func:`_tree_inplace` (one compiled call on reused buffers)."""
    for i in range(n):
        s[i] = x[i] * x[i]
    for i in range(n2):
        err[i] = 0.0
    _tree_inplace(s, err, n, n2)


@numba.njit(cache=True, fastmath=False, nogil=True)
def _tree_inplace(s: np.ndarray, err: np.ndarray, n: int, n2: int) -> None:  # pragma: no cover - compiled
    """The pairwise TwoSum tree of :func:`_sum_of_squares_numpy` as compiled loops (R3(b)). Same pairs in the same
    order, same IEEE double operations (``fastmath=False``: no reassociation, no contraction to FMA; checked in the
    assembly: vectorised ``vaddpd`` / ``vsubpd``, no ``fmadd``), so ``s[0]`` and every ``err`` slot are bit-identical.
    Within a pass, pair ``i`` reads ``s[i]`` and ``s[h + i]`` and writes ``s[i]`` only (``i < k <= h``), so updating in
    place equals the numpy version's write-after-pass. Only ``s[:n]`` and ``err[:n2]`` are used."""
    live = n
    h = n2 // 2
    while h >= 1:
        k = live - h
        if k > 0:
            for i in range(k):
                a = s[i]
                b = s[h + i]
                t = a + b
                z = t - a
                e = b - z
                w = t - z
                w = a - w
                err[h + i] = e + w
                s[i] = t
            live = h
        h //= 2


def sum_of_squares(x: np.ndarray) -> float:
    """:func:`_sum_of_squares_numpy` with the tree compiled by numba (R3(b), final checkpoint, human 2026-12-03:
    numba in the ratings kernels only). Bit-identical to the numpy version
    (``tests/unit/test_unit_R3b.py``); the final ``np.sum`` of the error slots is the same numpy call."""
    x = np.asarray(x, dtype=np.float64).ravel()
    n = len(x)
    if n == 0:
        return 0.0
    n2 = 1 << max(0, (n - 1).bit_length())
    s, err = _buffers(n2)                    # reused: fresh multi-MB arrays cost page faults on every call
    _squares_tree(x, s, err, n, n2)
    return float(s[0]) + float(np.sum(err[1:n2]))


_BUF = threading.local()


def _buffers(n2: int) -> tuple[np.ndarray, np.ndarray]:
    """Per-thread scratch arrays of at least ``n2`` doubles (contents are overwritten by every call)."""
    s = getattr(_BUF, "s", None)
    if s is None or len(s) < n2:
        _BUF.s, _BUF.err = np.empty(n2), np.empty(n2)
    return _BUF.s, _BUF.err


def _sum_of_squares_numpy(x: np.ndarray) -> float:
    """Sum of ``x * x`` in doubled precision: pairwise (padded to a power of two) with every addition's rounding error
    kept by TwoSum (Knuth) and added at the end. All terms are >= 0 (condition number 1), so the error is about
    ``n * eps**2`` relative (~1e-26 for n = 3e5): the result is the exactly-rounded sum except when the exact sum lies
    within that distance of a rounding midpoint. Plain IEEE operations in a fixed order: independent of BLAS, threads
    and CPU. ``tests/unit/test_unit_V030.py`` checks it against ``math.fsum``.

    T3 R3(a) (human, 2026-11-30): the tree over the virtual zero padding ``s[n:n2]`` is not computed. A pair whose upper
    element is padding gives ``a + 0 = a`` with error 0 exactly, so only pairs ``i < L - h`` (``L`` = end of the
    possibly non-zero prefix) are evaluated; the error slots keep their positions (zeros elsewhere), so the final
    ``np.sum`` sees the same array. Same pairs, same IEEE operations: bit-identical to the padded version
    (``tests/unit/test_unit_V030.py::test_sum_of_squares_bit_identical_to_padded_tree``), ~1.4x faster."""
    x = np.asarray(x, dtype=np.float64).ravel()
    n = len(x)
    if n == 0:
        return 0.0
    n2 = 1 << max(0, (n - 1).bit_length())
    s = np.empty(n)
    np.multiply(x, x, out=s)
    err = np.zeros(n2)                       # err[h:2h]: rounding errors of the pass that halves to h
    t = np.empty(max(1, n2 // 2))
    z = np.empty(max(1, n2 // 2))
    live = n                                 # s[live:n2] are (virtual) zeros
    h = n2 // 2
    while h >= 1:
        k = live - h                         # pairs i < k have a real upper element; the rest are a + 0 = a
        if k > 0:
            a, b = s[:k], s[h:live]
            tt, zz, e = t[:k], z[:k], err[h:h + k]
            np.add(a, b, out=tt)             # t = a + b
            np.subtract(tt, a, out=zz)       # z = t - a
            np.subtract(b, zz, out=e)        # b - z
            np.subtract(tt, zz, out=zz)      # t - z
            np.subtract(a, zz, out=zz)       # a - (t - z)
            np.add(e, zz, out=e)             # exact error of a + b
            s[:k] = tt
            live = h
        h //= 2
    return float(s[0]) + float(np.sum(err[1:]))


def exact_norm(x: np.ndarray) -> float:
    """Euclidean norm from the doubled-precision sum of squares (``sum_of_squares``)."""
    return math.sqrt(sum_of_squares(x))


def exact_norm_f32(x: np.ndarray) -> np.float32:
    """Float32 counterpart of ``exact_norm`` (numpy 1.19 ``norm`` of a float32 vector: ``sqrt(dot(x, x))`` in float32),
    with the dot product exactly rounded to float32."""
    return np.sqrt(np.float32(sum_of_squares(x)))


def _sym_ortho(a: float, b: float) -> tuple[float, float, float]:
    """scipy 1.7.3 ``lsqr._sym_ortho``: stable Givens rotation."""
    if b == 0:
        return float(np.sign(a)), 0.0, abs(a)
    if a == 0:
        return 0.0, float(np.sign(b)), abs(b)
    if abs(b) > abs(a):
        tau = a / b
        s = float(np.sign(b)) / math.sqrt(1 + tau * tau)
        c = s * tau
        r = b / s
    else:
        tau = b / a
        c = float(np.sign(a)) / math.sqrt(1 + tau * tau)
        s = c * tau
        r = a / c
    return c, s, r


class LsmrResult(NamedTuple):
    x: np.ndarray
    istop: int
    itn: int


def lsmr_legacy(A: sp.csr_matrix, b: np.ndarray, atol: float = 1e-6, btol: float = 1e-6, conlim: float = 1e8,
                maxiter: int | None = None, norm=exact_norm, norm_f32=exact_norm_f32) -> LsmrResult:
    """Least squares ``min ||Ax - b||`` by LSMR from ``x0 = 0`` (scipy 1.7.3 algorithm, ``damp = 0``). A float32 ``b``
    keeps ``u`` in float32 as scipy 1.7.3 does (module docstring)."""
    m, n = A.shape
    AT = A.T
    if maxiter is None:
        maxiter = min(m, n)
    dtype = np.result_type(A.dtype, b.dtype, float)
    f32 = np.asarray(b).dtype == np.float32
    if f32:
        u = np.array(b, dtype=np.float32)
        normb = float(norm_f32(u))                 # a float32 value
    else:
        u = np.asarray(b, dtype=dtype)
        normb = norm(u)
    x = np.zeros(n, dtype)
    beta = normb
    if beta > 0:
        u = (np.float32(1 / beta) * u) if f32 else ((1 / beta) * u)
        v = AT @ u
        alpha = norm(v)
    else:
        v = np.zeros(n, dtype)
        alpha = 0.0
    if alpha > 0:
        v = (1 / alpha) * v

    itn = 0
    zetabar = alpha * beta
    alphabar = alpha
    rho = 1.0
    rhobar = 1.0
    cbar = 1.0
    sbar = 0.0
    h = v.copy()
    hbar = np.zeros(n, dtype)
    betadd = beta
    betad = 0.0
    rhodold = 1.0
    tautildeold = 0.0
    thetatilde = 0.0
    zeta = 0.0
    d = 0.0
    normA2 = alpha * alpha
    maxrbar = 0.0
    minrbar = 1e100
    normA = math.sqrt(normA2)
    condA = 1.0
    normx = 0.0
    istop = 0
    ctol = 1 / conlim if conlim > 0 else 0.0
    normr = beta
    normar = alpha * beta
    if normar == 0:
        return LsmrResult(x, istop, itn)

    while itn < maxiter:
        itn = itn + 1
        if f32:
            u *= np.float32(-alpha)
            u += A @ v                             # float64 sum stored as float32 (same_kind), as numpy 1.19
            beta = float(norm_f32(u))
            if beta > 0:
                u *= np.float32(1 / beta)
        else:
            u *= -alpha
            u += A @ v
            beta = norm(u)
            if beta > 0:
                u *= (1 / beta)
        if beta > 0:
            v *= -beta
            v += AT @ u
            alpha = norm(v)
            if alpha > 0:
                v *= (1 / alpha)

        chat, shat, alphahat = _sym_ortho(alphabar, 0.0)
        rhoold = rho
        c, s, rho = _sym_ortho(alphahat, beta)
        thetanew = s * alpha
        alphabar = c * alpha
        rhobarold = rhobar
        zetaold = zeta
        thetabar = sbar * rho
        rhotemp = cbar * rho
        cbar, sbar, rhobar = _sym_ortho(cbar * rho, thetanew)
        zeta = cbar * zetabar
        zetabar = - sbar * zetabar
        hbar *= - (thetabar * rho / (rhoold * rhobarold))
        hbar += h
        x += (zeta / (rho * rhobar)) * hbar
        h *= - (thetanew / rho)
        h += v

        betaacute = chat * betadd
        betacheck = -shat * betadd
        betahat = c * betaacute
        betadd = -s * betaacute
        thetatildeold = thetatilde
        ctildeold, stildeold, rhotildeold = _sym_ortho(rhodold, thetabar)
        thetatilde = stildeold * rhobar
        rhodold = ctildeold * rhobar
        betad = - stildeold * betad + ctildeold * betahat
        tautildeold = (zetaold - thetatildeold * tautildeold) / rhotildeold
        taud = (zeta - thetatilde * tautildeold) / rhodold
        d = d + betacheck * betacheck
        normr = math.sqrt(d + (betad - taud) ** 2 + betadd * betadd)

        normA2 = normA2 + (float(np.float32(beta) * np.float32(beta)) if f32 else beta * beta)
        normA = math.sqrt(normA2)
        normA2 = normA2 + alpha * alpha
        maxrbar = max(maxrbar, rhobarold)
        if itn > 1:
            minrbar = min(minrbar, rhobarold)
        condA = max(maxrbar, rhotemp) / min(minrbar, rhotemp)

        normar = abs(zetabar)
        normx = norm(x)
        test1 = normr / normb
        test2 = normar / (normA * normr) if (normA * normr) != 0 else math.inf
        test3 = 1 / condA
        t1 = test1 / (1 + normA * normx / normb)
        rtol = btol + atol * normA * normx / normb

        if itn >= maxiter:
            istop = 7
        if 1 + test3 <= 1:
            istop = 6
        if 1 + test2 <= 1:
            istop = 5
        if 1 + t1 <= 1:
            istop = 4
        if test3 <= ctol:
            istop = 3
        if test2 <= atol:
            istop = 2
        if test1 <= rtol:
            istop = 1
        if istop != 0:
            break
    return LsmrResult(x, istop, itn)
