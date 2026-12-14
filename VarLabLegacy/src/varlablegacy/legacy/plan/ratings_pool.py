"""Process pool and shared arrays for the ratings solves (T3 R1, ARCHITECTURE §4.4; human, 2026-11-30).

- **One pool per process**, created on first use and kept warm across periods, statics and sessions (closed at
  interpreter exit by ``concurrent.futures``). Legacy and T3 before R1 started a new pool per ratings call (~2 s spawn
  each on Windows). One process per session in production, so this is the per-session pool of R1; tests that build many
  sessions share it instead of keeping one idle pool per session.
- **Worker count**: ``NEWCALC_RATINGS_WORKERS`` or, by default, a quarter of the logical CPUs (18 on the 72-logical
  host), the measured throughput peak of concurrent LSMR solves (T3 H9: 8 workers 0.62, 18 workers 0.75, 36 workers
  0.66 V030 solves/s; memory bandwidth bound).
- **Shared arrays**: the per-period rating arrays go to the workers once through ``multiprocessing.shared_memory``
  instead of pickling every per-date system (T3 H12). The owner (``SharedArrays``) closes and unlinks its blocks when
  the call's tasks are done; a worker keeps its attachments for the last few groups (``_KEEP_GROUPS``) and drops older
  ones when a new group arrives.

Values: the workers run the same kernel functions on the same arrays, so results are identical to an in-process run.
"""

from __future__ import annotations

import os
import uuid
from collections import OrderedDict
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import dataclass
from multiprocessing import shared_memory

import numpy as np

_POOL: ProcessPoolExecutor | None = None
_POOL_KEY: tuple = ()
# pandas options a worker takes from the parent (spawned workers start with pandas defaults; e.g. the parity helpers
# switch ``future.infer_string`` off so frames built in a worker must follow the parent)
INHERITED_PANDAS_OPTIONS = ("future.infer_string",)


def _pandas_options() -> tuple:
    import pandas as pd

    return tuple((o, pd.get_option(o)) for o in INHERITED_PANDAS_OPTIONS)


def _init_worker(options: tuple) -> None:
    import pandas as pd

    for name, value in options:
        pd.set_option(name, value)


def ratings_workers(n_tasks: int | None = None) -> int:
    """Ratings pool size: ``NEWCALC_RATINGS_WORKERS`` or a quarter of the logical CPUs; at most ``n_tasks``."""
    cap = os.environ.get("NEWCALC_RATINGS_WORKERS")
    limit = int(cap) if cap else max(1, (os.cpu_count() or 4) // 4)
    return max(1, limit if n_tasks is None else min(limit, n_tasks))


def get_pool() -> ProcessPoolExecutor:
    """The process-wide ratings pool (created on first use; recreated if the worker count or an inherited pandas
    option changed, or if it broke)."""
    global _POOL, _POOL_KEY
    n, options = ratings_workers(), _pandas_options()
    if _POOL is None or _POOL_KEY != (n, options) or getattr(_POOL, "_broken", False):
        if _POOL is not None:
            _POOL.shutdown(wait=False, cancel_futures=True)
        _POOL = ProcessPoolExecutor(max_workers=n, initializer=_init_worker, initargs=(options,))
        _POOL_KEY = (n, options)
    return _POOL


def shutdown_pool() -> None:
    """Close the pool now (tests, long-running hosts between sessions)."""
    global _POOL, _POOL_KEY
    if _POOL is not None:
        _POOL.shutdown(wait=True)
    _POOL, _POOL_KEY = None, ()


@dataclass(frozen=True)
class ArrayRef:
    """A shared array: block name, shape, dtype string, and the group it belongs to."""

    group: str
    name: str
    shape: tuple[int, ...]
    dtype: str


class SharedArrays:
    """Owner side: copies arrays into shared-memory blocks of one group; ``close`` releases them."""

    def __init__(self) -> None:
        self.group = uuid.uuid4().hex
        self._blocks: list[shared_memory.SharedMemory] = []

    @staticmethod
    def shareable(arr: np.ndarray) -> bool:
        return isinstance(arr, np.ndarray) and arr.dtype.kind in "biufcmM"

    def put(self, arr: np.ndarray) -> ArrayRef:
        if not self.shareable(arr):
            raise TypeError(f"array of dtype {getattr(arr, 'dtype', type(arr))} cannot be shared")
        arr = np.ascontiguousarray(arr)
        shm = shared_memory.SharedMemory(create=True, size=max(1, arr.nbytes))
        self._blocks.append(shm)
        np.ndarray(arr.shape, dtype=arr.dtype, buffer=shm.buf)[...] = arr
        return ArrayRef(self.group, shm.name, tuple(arr.shape), arr.dtype.str)

    def put_all(self, arrays: dict[str, np.ndarray]) -> dict[str, ArrayRef]:
        return {k: self.put(v) for k, v in arrays.items()}

    def close(self) -> None:
        for shm in self._blocks:
            shm.close()
            try:
                shm.unlink()
            except FileNotFoundError:
                pass
        self._blocks = []

    def __enter__(self) -> SharedArrays:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# --- worker side ------------------------------------------------------------------------------------------------------
_KEEP_GROUPS = 4
_ATTACHED: OrderedDict[str, dict[str, tuple[shared_memory.SharedMemory, np.ndarray]]] = OrderedDict()
_OBJECTS: dict[tuple, object] = {}


def attach(ref: ArrayRef | np.ndarray) -> np.ndarray:
    """A read-only view of a shared array (an ``ndarray`` passes through: in-process runs)."""
    if isinstance(ref, np.ndarray):
        return ref
    group = _ATTACHED.get(ref.group)
    if group is None:
        while len(_ATTACHED) >= _KEEP_GROUPS:
            _drop_group(next(iter(_ATTACHED)))
        group = _ATTACHED[ref.group] = {}
    else:
        _ATTACHED.move_to_end(ref.group)
    if ref.name not in group:
        shm = shared_memory.SharedMemory(name=ref.name)
        arr = np.ndarray(ref.shape, dtype=np.dtype(ref.dtype), buffer=shm.buf)
        arr.flags.writeable = False
        group[ref.name] = (shm, arr)
    return group[ref.name][1]


def attach_all(refs: dict[str, ArrayRef | np.ndarray]) -> dict[str, np.ndarray]:
    return {k: attach(v) for k, v in refs.items()}


def cached_object(key: tuple, build):
    """A per-worker object built from a group's arrays (e.g. a ``RatingFrame``), dropped with its group."""
    obj = _OBJECTS.get(key)
    if obj is None:
        obj = _OBJECTS[key] = build()
    return obj


def _drop_group(group: str) -> None:
    for key in [k for k in _OBJECTS if k and k[0] == group]:
        del _OBJECTS[key]                        # objects first: they hold views of the blocks
    entries = _ATTACHED.pop(group, {})
    shms = [shm for shm, _arr in entries.values()]
    entries.clear()                              # drop the views, then the blocks
    for shm in shms:
        try:
            shm.close()
        except BufferError:                      # a view is still referenced elsewhere: leave it to the GC
            pass


def map_in_pool(fn, tasks: list, parallel: bool) -> list[Future] | list:
    """Submit ``fn(task)`` for every task to the pool (futures, in task order) or run them in process (results)."""
    if not parallel:
        return [fn(t) for t in tasks]
    pool = get_pool()
    return [pool.submit(fn, t) for t in tasks]

