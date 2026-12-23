"""Parquet state store (design gate D2, option B; build step S1, ``docs/migration/build/S1.md``).

One Parquet file per state content per month (+ intra-month), each with a JSON sidecar (the manifest per file). A
load returns exactly the legacy frame: values, dtypes, column order, index and row order. Keys are stored as nullable
Int64 when integral and cast back to the recorded legacy dtype. Legacy: the three state frames written by
``PyVarCalculatorService.py:_CalcSinglePeriodVariables`` (lines 237-261) and read by
``_PopulateEndOfPriorPeriodDataFrames`` (lines 307-335); selection rule as ``LegacyBinaryStore``.

Also here: the pure chain check (``chain_check_aggregates``, ``chain_check_all_time``) the importer runs on
consecutive months (STATE_STORE.md §3.4, §3.8: report only under B; option C's precondition).

No I/O outside ``root``; production paths, ``Binaries\\`` and ``VariablesLegacy\\`` are refused. Writing needs a store
opened with ``writable=True`` (S2-A decision 3); a committed monthly period is only rewritten with ``overwrite=True``.
``save`` (stage 12, build step S2) applies V173 to the written copy as legacy does (``build/S2.md`` §1).

Intra-month layout: each write goes to a new folder ``intramonth/<stamp>/``, then the pointer file
``intramonth/CURRENT`` is replaced atomically, so a reader sees the old set or the new set, never a mix or nothing.
Without ``CURRENT`` (the importer's S1 layout) the files directly in ``intramonth/`` are the set.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from varlablegacy.legacy import __version__
from varlablegacy.legacy import constants as k
from varlablegacy.legacy.adapters.state_store import PriorState, ReadOnlyStore, StateNotAvailable, is_production_path
from varlablegacy.legacy.context import Country, RunContext
from varlablegacy.legacy.kernels.date_limits import date_id
from varlablegacy.legacy.kernels.dtypes import optimise_dataframe, optimise_dataframes

SIDECAR_VERSION = 1
CONTENTS: tuple[str, ...] = (k.STATE_ALLTIME, k.STATE_AGGREGATES, k.STATE_COMPETITOR_AGGREGATES)
_IX = "__ix{}"                      # stored name of index level i
_RW = re.compile(r"^rw(\d+)_(sum|cou|max|min)_")
INTRAMONTH_POINTER = "CURRENT"


class StateStoreError(RuntimeError):
    """A stored file is missing, incomplete or does not match its sidecar."""


def _code_version() -> str:
    with open(__file__, "rb") as fh:
        return f"{__version__}+{hashlib.sha256(fh.read()).hexdigest()[:10]}"


CODE_VERSION = _code_version()


def sha256_file(path: str, chunk: int = 1 << 24) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while b := fh.read(chunk):
            h.update(b)
    return h.hexdigest()


def check_store_path(path: str) -> None:
    """Refuse production locations and any path through ``Binaries\\`` or ``VariablesLegacy\\``."""
    if is_production_path(path):
        raise ReadOnlyStore(f"refusing production location {path!r} (PRODUCTION_BINARIES_ACCESS = READ-ONLY)")
    parts = {p.lower() for p in re.split(r"[\\/]+", os.path.abspath(path)) if p}
    bad = parts.intersection(k.STATE_STORE_FORBIDDEN_COMPONENTS)
    if bad:
        raise ReadOnlyStore(f"refusing state-store path {path!r}: contains {sorted(bad)} (CLAUDE.md, Locations)")


# --- frame <-> Parquet --------------------------------------------------------------------------------------------
def _is_plain_range(ix: pd.Index, n: int) -> bool:
    return isinstance(ix, pd.RangeIndex) and ix.start == 0 and ix.step == 1 and len(ix) == n and ix.name is None


def _as_int64_key(s: pd.Series) -> pd.Series | None:
    """Nullable Int64 copy of an integral float key column, or None if it is not exactly representable."""
    if s.dtype.kind != "f":
        return None
    v = s.to_numpy()
    ok = np.isnan(v) | ((v == np.round(v)) & (np.abs(v) < 2.0 ** 53))
    if not ok.all() or np.signbit(v[v == 0]).any():
        return None
    return s.astype("Int64")


def frame_to_table(df: pd.DataFrame) -> tuple[pa.Table, dict]:
    """Arrow table + the schema part of the sidecar. Index levels become ``__ix<i>`` columns (RangeIndex 0..n-1
    is not stored); integral float key columns and index levels become Int64."""
    if df.columns.duplicated().any():
        raise StateStoreError("duplicate column names cannot be stored")
    if not all(isinstance(c, str) for c in df.columns):
        raise StateStoreError("non-string column names cannot be stored")
    n = len(df)
    data: dict[str, Any] = {}
    levels: list[dict] = []
    warnings: list[str] = []
    if _is_plain_range(df.index, n):
        index_meta: dict = {"kind": "range"}
    else:
        mi = isinstance(df.index, pd.MultiIndex)
        for i in range(df.index.nlevels):
            vals = df.index.get_level_values(i)
            name = df.index.names[i]
            stored = _IX.format(i)
            s = pd.Series(vals, name=stored)
            as_int = _as_int64_key(s)
            mixed = as_int is None and _is_mixed_object(s)
            if as_int is not None:
                s = as_int
            elif mixed:
                s = _to_json(s)
            elif vals.dtype.kind == "f":
                warnings.append(f"index level {name!r} not integral: stored as {vals.dtype}")
            data[stored] = s.reset_index(drop=True)
            levels.append({"name": name, "dtype": str(vals.dtype), "stored": stored,
                           "int64": as_int is not None, **({"json": True} if mixed else {})})
        index_meta = {"kind": "multi" if mi else "single", "levels": levels}
    cols: list[dict] = []
    keys = set(k.STATE_KEY_COLUMNS)
    for c in df.columns:
        s = df[c]
        as_int = _as_int64_key(s) if c in keys else None
        if c in keys and as_int is None and s.dtype.kind == "f":
            warnings.append(f"key column {c!r} not integral: stored as {s.dtype}")
        mixed = as_int is None and _is_mixed_object(s)
        data[c] = (as_int if as_int is not None else _to_json(s) if mixed else s).reset_index(drop=True)
        cols.append({"name": c, "dtype": str(s.dtype), "int64": as_int is not None, **({"json": True} if mixed else {})})
    table = pa.Table.from_pandas(pd.DataFrame(data, index=pd.RangeIndex(n)) if data else pd.DataFrame(index=range(n)),
                                 preserve_index=False)
    return table, {"rows": n, "index": index_meta, "columns": cols, "warnings": warnings}


def _is_mixed_object(s: pd.Series) -> bool:
    """VarLabLegacy (store 0.2): an object column holding strings and non-strings, e.g. ``ra_distancegroup`` labels
    plus the 0 that legacy's end-of-period roll-up gives a missing key (``agg_engine._fill_missing_keys``, legacy
    lines 1178-1180) once the screens blank a distance. Arrow cannot store it as one type."""
    if s.dtype != object:
        return False
    kinds = {type(x) for x in s.to_numpy() if not (isinstance(x, float) and np.isnan(x))}
    return str in kinds and len(kinds) > 1


def _to_json(s: pd.Series) -> pd.Series:
    """Each value as JSON text (NaN as null), restored exactly by ``_from_json``."""
    out = [None if isinstance(x, float) and np.isnan(x) else json.dumps(x.item() if isinstance(x, np.generic) else x)
           for x in s.to_numpy()]
    return pd.Series(out, dtype=object, name=s.name)


def _from_json(s: pd.Series):
    vals = [json.loads(v) if isinstance(v, str) else np.nan for v in s.astype(object).to_numpy()]
    return pd.array(vals, dtype=object)   # no index: aligns positionally with any frame index


def _restore(s: pd.Series, dtype: str, int64: bool, as_json: bool = False) -> np.ndarray | pd.Series:
    if as_json:
        return _from_json(s)
    if int64:
        return s.to_numpy(dtype=dtype, na_value=np.nan)
    if dtype == "object":       # a Series, not an ndarray: pandas 3 would infer ``str`` from an object array
        return pd.Series(s.astype(object).to_numpy(), dtype=object, index=pd.RangeIndex(len(s)))
    if str(s.dtype) != dtype:
        return s.astype(dtype).to_numpy()
    return s.to_numpy()


def table_to_frame(table: pa.Table | None, meta: dict, columns: list[str] | None = None) -> pd.DataFrame:
    """Inverse of :func:`frame_to_table`: the legacy frame (dtypes, index, column order). ``columns`` limits the
    data columns read (index always restored)."""
    n = meta["rows"]
    raw = table.to_pandas() if table is not None and table.num_columns else pd.DataFrame(index=range(n))
    want = [c for c in meta["columns"] if columns is None or c["name"] in set(columns)]
    data = {c["name"]: _restore(raw[c["name"]], c["dtype"], c["int64"], c.get("json", False)) if c["name"] in raw
            else np.empty(0, dtype=c["dtype"]) for c in want}
    ix_meta = meta["index"]
    if ix_meta["kind"] == "range":
        index: pd.Index = pd.RangeIndex(n)
    else:
        arrays = [pd.Index(_restore(raw[lv["stored"]], lv["dtype"], lv["int64"], lv.get("json", False)) if lv["stored"] in raw
                           else np.empty(0, dtype=lv["dtype"]), dtype=lv["dtype"]) for lv in ix_meta["levels"]]
        names = [lv["name"] for lv in ix_meta["levels"]]
        index = (pd.MultiIndex.from_arrays(arrays, names=names) if ix_meta["kind"] == "multi"
                 else arrays[0].rename(names[0]))
    out = pd.DataFrame(data, index=index)
    out.columns = pd.Index([c["name"] for c in want], dtype=object)
    return out


def _atomic_write_bytes(path: str, payload: bytes) -> None:
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def write_frame(path: str, df: pd.DataFrame, meta: dict) -> dict:
    """Write ``df`` to ``path`` (Parquet) and ``path.json`` (sidecar, written last = commit marker). ``meta`` adds
    content / kind / period / writer / source. Returns the sidecar."""
    check_store_path(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path + ".json"):
        os.remove(path + ".json")          # uncommit first: a crash below leaves no valid pair
    table, schema = frame_to_table(df)
    tmp = path + ".tmp"
    if table.num_columns:
        pq.write_table(table, tmp, compression="zstd")
        os.replace(tmp, path)
        sha, size = sha256_file(path), os.path.getsize(path)
    else:
        if os.path.exists(path):
            os.remove(path)
        sha, size = None, 0
    side = {"sidecar_version": SIDECAR_VERSION, **meta, **schema, "as_of": state_as_of(df),
            "sha256": sha, "bytes": size, "code_version": CODE_VERSION,
            "written_utc": datetime.now(UTC).isoformat(timespec="seconds")}
    _atomic_write_bytes(path + ".json", json.dumps(side, indent=1, default=str).encode())
    return side


def read_sidecar(path: str) -> dict | None:
    try:
        with open(path + ".json", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def read_frame(path: str, verify: bool = False, columns: list[str] | None = None) -> pd.DataFrame:
    side = read_sidecar(path)
    if side is None:
        raise StateStoreError(f"no committed state file at {path!r} (sidecar missing)")
    table = None
    if side["sha256"] is not None:
        if not os.path.isfile(path) or os.path.getsize(path) != side["bytes"]:
            raise StateStoreError(f"{path!r} does not match its sidecar (missing or size differs)")
        if verify and sha256_file(path) != side["sha256"]:
            raise StateStoreError(f"{path!r}: sha256 differs from its sidecar")
        cols = None
        if columns is not None:
            keep = set(columns)
            cols = [c["name"] for c in side["columns"] if c["name"] in keep]
            if side["index"]["kind"] != "range":
                cols += [lv["stored"] for lv in side["index"]["levels"]]
        table = pq.read_table(path, columns=cols)
    return table_to_frame(table, side, columns)


def state_as_of(df: pd.DataFrame) -> float | None:
    """As-of date id of a state frame: the date index level (aggregates, competitor: one value) or the newest
    meeting date (all-time). None for an empty frame."""
    if len(df) == 0:
        return None
    if k.MEETING_DATE_ID in (df.index.names or []):
        v = df.index.get_level_values(k.MEETING_DATE_ID)
    elif k.MEETING_DATE_ID in df.columns:
        v = df[k.MEETING_DATE_ID]
    else:
        return None
    m = np.nanmax(np.asarray(v, dtype="float64"))
    return None if np.isnan(m) else float(m)


# --- frame comparison (importer read-back, tests) ----------------------------------------------------------------
def _values_identical(a: np.ndarray, b: np.ndarray) -> bool:
    if a.dtype != b.dtype or a.shape != b.shape:
        return False
    if a.dtype.kind == "f":
        same = a.view(f"u{a.dtype.itemsize}") == b.view(f"u{b.dtype.itemsize}")
        return bool(same.all() or (same | (np.isnan(a) & np.isnan(b))).all())
    if a.dtype.kind == "O":
        return bool(pd.Series(a).equals(pd.Series(b)))
    return bool((a == b).all())


def frame_diff(a: pd.DataFrame, b: pd.DataFrame) -> list[str]:
    """Differences between two frames (empty = identical: columns, dtypes, index incl. names / level dtypes, row
    order, values bit-exact with NaN = NaN)."""
    out: list[str] = []
    if list(a.columns) != list(b.columns):
        return [f"columns differ ({len(a.columns)} vs {len(b.columns)})"]
    if a.shape != b.shape:
        return [f"shape {a.shape} vs {b.shape}"]
    if type(a.index) is not type(b.index) or list(a.index.names) != list(b.index.names):
        out.append(f"index type/names {type(a.index).__name__}{list(a.index.names)} vs "
                   f"{type(b.index).__name__}{list(b.index.names)}")
    else:
        for i in range(a.index.nlevels):
            x, y = a.index.get_level_values(i), b.index.get_level_values(i)
            if x.dtype != y.dtype or not _values_identical(np.asarray(x), np.asarray(y)):
                out.append(f"index level {a.index.names[i]!r} differs ({x.dtype} vs {y.dtype})")
    for c in a.columns:
        if a[c].dtype != b[c].dtype:
            out.append(f"{c}: dtype {a[c].dtype} vs {b[c].dtype}")
        elif not _values_identical(a[c].to_numpy(), b[c].to_numpy()):
            out.append(f"{c}: values differ")
    return out


def frames_diff(a: Any, b: Any) -> list[str]:
    """:func:`frame_diff` for a frame or a list of frames (competitor aggregates)."""
    if isinstance(a, list) or isinstance(b, list):
        if not (isinstance(a, list) and isinstance(b, list)) or len(a) != len(b):
            return ["list shape differs"]
        return [f"[{i}] {d}" for i, (x, y) in enumerate(zip(a, b, strict=True)) for d in frame_diff(x, y)]
    return frame_diff(a, b)


# --- the store ---------------------------------------------------------------------------------------------------
def _period_name(start: date, end: date) -> str:
    return f"{start:%Y%m%d}.{end:%Y%m%d}"


@dataclass
class ParquetStateStore:
    """``StateStore`` over ``<root>/{C}.{S}/{monthly/<start>.<end>, intramonth}/``. ``visible_monthly`` and
    ``done_through`` work as in ``LegacyBinaryStore``; ``verify`` checks each file's sha256 on load."""

    root: str | None = None
    visible_monthly: tuple[str, ...] | None = None
    done_through: date | None = None
    verify: bool = False
    writable: bool = False
    reads: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.root is None:
            self.root = os.environ.get(k.STATE_STORE_ROOT_ENV, k.STATE_STORE_ROOT_DEFAULT)
        check_store_path(self.root)

    # paths
    def combo_dir(self, ctx: RunContext) -> str:
        return os.path.join(self.root, f"{ctx.country.name}.{ctx.sport.name}")

    def period_dir(self, ctx: RunContext, kind: Literal["monthly", "intramonth"],
                   period: tuple[date, date] | None = None) -> str:
        if kind == "intramonth":
            base = os.path.join(self.combo_dir(ctx), "intramonth")
            ptr = os.path.join(base, INTRAMONTH_POINTER)
            if os.path.isfile(ptr):
                with open(ptr, encoding="utf-8") as fh:
                    return os.path.join(base, fh.read().strip())
            return base
        assert period is not None
        return os.path.join(self.combo_dir(ctx), "monthly", _period_name(*period))

    @staticmethod
    def _list_path(d: str) -> str:
        return os.path.join(d, f"{k.STATE_COMPETITOR_AGGREGATES}.list.json")

    @staticmethod
    def _frame_path(d: str, content: str, i: int | None = None) -> str:
        return os.path.join(d, f"{content}.parquet" if i is None else f"{content}.{i}.parquet")

    def _committed(self, d: str) -> bool:
        return (all(read_sidecar(self._frame_path(d, c)) is not None for c in (k.STATE_ALLTIME, k.STATE_AGGREGATES))
                and os.path.isfile(self._list_path(d)))

    def monthly_periods(self, ctx: RunContext) -> list[tuple[date, date]]:
        d = os.path.join(self.combo_dir(ctx), "monthly")
        out = []
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            try:
                s, e = (datetime.strptime(x, "%Y%m%d").date() for x in name.split("."))
            except ValueError:
                continue
            if self._committed(os.path.join(d, name)):
                out.append((s, e))
        return out

    def _select(self, ctx: RunContext, run_start: date, intramonth: bool) -> str | None:
        """Directory to load: intra-month, or the newest monthly period with end < run_start (legacy sort: end desc,
        then start asc)."""
        if intramonth:
            d = self.period_dir(ctx, "intramonth")
            return d if self._committed(d) else None
        cands = [(s, e) for s, e in self.monthly_periods(ctx)
                 if e < run_start and (self.visible_monthly is None or _period_name(s, e) in self.visible_monthly)]
        if not cands:
            return None
        s, e = sorted(sorted(cands, key=lambda p: p[0]), key=lambda p: p[1], reverse=True)[0]
        return self.period_dir(ctx, "monthly", (s, e))

    # write (importer now; stage 12 in S2)
    def write_state(self, ctx: RunContext, kind: Literal["monthly", "intramonth"], period: tuple[date, date] | None,
                    frames: dict[str, Any], writer: str, sources: dict[str, dict] | None = None) -> dict[str, Any]:
        """Write the three contents (all-time frame, aggregates frame, competitor list). The competitor list manifest
        is written last. Returns the sidecars. Intra-month: written to a new folder, then ``CURRENT`` switched."""
        if not self.writable:
            raise ReadOnlyStore(f"state store {self.root!r} was not opened writable (S2-A decision 3)")
        if kind == "intramonth":
            im_base = os.path.join(self.combo_dir(ctx), "intramonth")
            name = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            d = os.path.join(im_base, name)
        else:
            d = self.period_dir(ctx, kind, period)
        check_store_path(d)
        os.makedirs(d, exist_ok=True)
        lp = self._list_path(d)
        if os.path.exists(lp):
            os.remove(lp)                                   # uncommit the period while rewriting
        base = {"kind": kind, "period": [str(p) for p in period] if period else None, "writer": writer,
                "country": ctx.country.name, "sport": ctx.sport.name}
        src = sources or {}
        out: dict[str, Any] = {}
        for c in (k.STATE_ALLTIME, k.STATE_AGGREGATES):
            out[c] = write_frame(self._frame_path(d, c), frames[c], {**base, "content": c, "source": src.get(c)})
        comp = frames[k.STATE_COMPETITOR_AGGREGATES]
        if not isinstance(comp, list):
            raise StateStoreError("competitor aggregates must be a list of frames")
        old = [f for f in os.listdir(d) if f.startswith(f"{k.STATE_COMPETITOR_AGGREGATES}.")]
        for f in old:
            os.remove(os.path.join(d, f))
        sides = [write_frame(self._frame_path(d, k.STATE_COMPETITOR_AGGREGATES, i), f,
                             {**base, "content": k.STATE_COMPETITOR_AGGREGATES, "frame": i,
                              "source": src.get(k.STATE_COMPETITOR_AGGREGATES)})
                 for i, f in enumerate(comp)]
        listing = {"sidecar_version": SIDECAR_VERSION, **base, "content": k.STATE_COMPETITOR_AGGREGATES,
                   "frames": len(sides), "sha256": [s["sha256"] for s in sides],
                   "as_of": max((s["as_of"] for s in sides if s["as_of"] is not None), default=None),
                   "source": src.get(k.STATE_COMPETITOR_AGGREGATES), "code_version": CODE_VERSION}
        _atomic_write_bytes(lp, json.dumps(listing, indent=1, default=str).encode())
        out[k.STATE_COMPETITOR_AGGREGATES] = listing
        if kind == "intramonth":
            _atomic_write_bytes(os.path.join(im_base, INTRAMONTH_POINTER), name.encode())
            self._drop_intramonth_sets(im_base, name)
        return out

    @staticmethod
    def _drop_intramonth_sets(base: str, current: str) -> None:
        """After the pointer switch: remove every other intra-month set, i.e. the replaced one and any left by a write
        that failed before its switch (versioned folders), and the S1 flat files in ``intramonth/``."""
        import shutil

        for f in os.listdir(base):
            p = os.path.join(base, f)
            if os.path.isdir(p) and f != current:
                shutil.rmtree(p, ignore_errors=True)
            elif os.path.isfile(p) and f.startswith(CONTENTS):
                os.remove(p)

    def read_dir(self, d: str, content: str, verify: bool | None = None, columns: list[str] | None = None):
        v = self.verify if verify is None else verify
        if content == k.STATE_COMPETITOR_AGGREGATES:
            with open(self._list_path(d), encoding="utf-8") as fh:
                n = json.load(fh)["frames"]
            return [read_frame(self._frame_path(d, content, i), v) for i in range(n)]
        return read_frame(self._frame_path(d, content), v, columns)

    def sidecars(self, d: str) -> dict[str, Any]:
        out: dict[str, Any] = {c: read_sidecar(self._frame_path(d, c)) for c in (k.STATE_ALLTIME, k.STATE_AGGREGATES)}
        with open(self._list_path(d), encoding="utf-8") as fh:
            out[k.STATE_COMPETITOR_AGGREGATES] = json.load(fh)
        return out

    # StateStore protocol
    def load(self, ctx: RunContext, run_start: date, intramonth: bool) -> PriorState:
        """Lazy :class:`PriorState`; legacy's empty defaults when no state exists (as ``LegacyBinaryStore``). Each
        frame's as-of date must lie before ``run_start`` (C02 S3: an overlapping window would double count)."""
        from varlablegacy.legacy.context import all_time_columns

        d = self._select(ctx, run_start, intramonth)
        defaults = {
            k.STATE_ALLTIME: lambda: pd.DataFrame(columns=list(all_time_columns(ctx.country, ctx.sport)),
                                                  dtype="float64"),
            k.STATE_AGGREGATES: pd.DataFrame,
            k.STATE_COMPETITOR_AGGREGATES: list,
        }
        limit = date_id(run_start)

        def loader(content: str):
            if d is None:
                return defaults[content]()
            side = self.sidecars(d)[content]
            if side.get("as_of") is not None and side["as_of"] >= limit:
                raise StateNotAvailable(f"{content} state in {d!r} is as of date id {side['as_of']}, not before the "
                                        f"run start {run_start} ({limit}): the window would be counted twice")
            self.reads.append(os.path.join(d, content))
            return self.read_dir(d, content)

        return PriorState({c: (lambda c=c: loader(c)) for c in CONTENTS}, source=repr(d))

    def version(self, ctx: RunContext, run_start: date, intramonth: bool) -> str:
        d = self._select(ctx, run_start, intramonth)
        if d is None:
            return "empty"
        s = self.sidecars(d)
        return ";".join(f"{c}={s[c]['sha256']}" for c in CONTENTS)

    def period_identity(self, ctx: RunContext, period: tuple[date, date]) -> str | None:
        """Identity of a committed monthly state (the format of :meth:`version`), regardless of ``visible_monthly``;
        None if the month is not committed. S3: the output archive's state key."""
        d = self.period_dir(ctx, "monthly", period)
        if not self._committed(d):
            return None
        s = self.sidecars(d)
        return ";".join(f"{c}={s[c]['sha256']}" for c in CONTENTS)

    def period_done(self, ctx: RunContext, month_start: date, month_end: date) -> bool:
        """A month is done when its three state contents are committed (the per-period outputs are S3's archive)."""
        if self.done_through is not None:
            return month_end <= self.done_through
        return self._committed(self.period_dir(ctx, "monthly", (month_start, month_end)))

    def metrics(self, ctx: RunContext, run_start: date, intramonth: bool) -> frozenset[str]:
        """Aggregate metric columns the selected state holds (from the sidecar; ARCHITECTURE §3.7 coverage check)."""
        d = self._select(ctx, run_start, intramonth)
        if d is None:
            return frozenset()
        return frozenset(c["name"] for c in self.sidecars(d)[k.STATE_AGGREGATES]["columns"])

    def save(self, ctx: RunContext, frames: dict[str, Any], kind: Literal["monthly", "intramonth"],
             period: tuple[date, date] | None = None, overwrite: bool = False) -> dict[str, Any]:
        """Stage 12 write (``PyVarCalculatorService.py:237-241``, ``257-261``): V173 on the written copy.

        ``OptimiseDataFrame`` copies, so the caller's all-time and aggregates frames keep their dtypes (legacy's
        in-memory state). ``OptimiseDataFrames`` replaces the competitor list's elements **in place**, so the caller's
        competitor list becomes the optimised frames, as legacy's does. ``retainEmptyColumns`` = country OZ."""
        if kind == "monthly":
            if period is None:
                raise StateStoreError("a monthly save needs its period")
            if not overwrite and self._committed(self.period_dir(ctx, "monthly", period)):
                raise StateStoreError(f"monthly state {_period_name(*period)} exists; "
                                      "pass overwrite=True to rewrite it")
        retain = ctx.country == Country.OZ
        out = {k.STATE_ALLTIME: optimise_dataframe(frames[k.STATE_ALLTIME], retain_empty_columns=retain),
               k.STATE_AGGREGATES: optimise_dataframe(frames[k.STATE_AGGREGATES], retain_empty_columns=retain),
               k.STATE_COMPETITOR_AGGREGATES: optimise_dataframes(frames[k.STATE_COMPETITOR_AGGREGATES],
                                                                 retain_empty_columns=retain)}
        return self.write_state(ctx, kind, period if kind == "monthly" else None, out, writer="newcalc")


# --- chain check (pure) ------------------------------------------------------------------------------------------
def _half_life(col: str) -> int | None:
    m = _RW.match(col)
    return int(m.group(1)) if m else None


def _examples(mask: np.ndarray, *arrays: np.ndarray, n: int = 3) -> list:
    idx = np.flatnonzero(mask)[:n]
    return [[a[i].item() if hasattr(a[i], "item") else a[i] for a in arrays] for i in idx]


def chain_check_aggregates(prev: pd.DataFrame, cur: pd.DataFrame, month_start: date, month_end: date,
                           max_days: float = k.MAX_DAYS_IN_AGGREGATE_HISTORY,
                           cull_column: str = k.END_OF_PERIOD_FORCED_MAX_METRIC) -> dict:
    """Is ``cur`` = ``prev`` decayed by Δ days + month M's new rows − the V034 cull (STATE_STORE §3.1 F1)?

    Rows are matched on the element keys (the as-of date level dropped). For common rows and columns with half-life
    h: ``cur == float32(prev * float32(exp(-Δ ln2 / h)))``, h = 0 (or no ``rw<h>_`` prefix) unchanged; NaN = NaN.
    New rows must be dated in M (``cull_column``); culled rows must be exactly those below the cut-off
    ``date_id(month_start) - max_days`` (legacy ``ApplyDateLimitsToDataFrame(runStartDate, …)``)."""
    res: dict = {"ok": True, "failures": []}

    def fail(msg: str, **kw) -> None:
        res["ok"] = False
        res["failures"].append({"what": msg, **kw})

    if len(prev) == 0 or len(cur) == 0:
        res.update(prev_rows=len(prev), cur_rows=len(cur), note="empty side: nothing to chain")
        return res
    dlevel = k.MEETING_DATE_ID
    p_asof, c_asof = state_as_of(prev), state_as_of(cur)
    delta = c_asof - p_asof
    pk = prev.index.droplevel(dlevel)
    ck = cur.index.droplevel(dlevel)
    pos = ck.get_indexer(pk)                       # cur row of each prev row, -1 = culled
    common = pos >= 0
    new_mask = np.ones(len(cur), dtype=bool)
    new_mask[pos[common]] = False
    cols = [c for c in cur.columns if c in prev.columns]
    res.update(prev_rows=len(prev), cur_rows=len(cur), common_rows=int(common.sum()),
               new_rows=int(new_mask.sum()), culled_rows=int((~common).sum()), delta_days=delta,
               columns=len(cols), added_columns=sorted(set(cur.columns) - set(prev.columns)),
               removed_columns=sorted(set(prev.columns) - set(cur.columns)))
    by_kind: dict[str, int] = {}
    for c in cols:
        h = _half_life(c)
        a = prev[c].to_numpy()[common]
        b = cur[c].to_numpy()[pos[common]]
        exp = a if not h else (a * np.float32(np.exp(-delta * np.log(2) / h))).astype(a.dtype, copy=False)
        bad = ~((exp == b) | (np.isnan(exp) & np.isnan(b)))
        key = f"h{h if h is not None else '-'}"
        if bad.any():
            fail("decay mismatch", column=c, rows=int(bad.sum()), examples=_examples(bad, a, b, exp))
        else:
            by_kind[key] = by_kind.get(key, 0) + 1
    res["exact_columns_by_half_life"] = by_kind
    if cull_column in cur.columns and cull_column in prev.columns:
        lo, hi = date_id(month_start), date_id(month_end)
        cutoff = date_id(month_start) - max_days
        nd = cur[cull_column].to_numpy()[new_mask]
        out_of_month = ~((nd >= lo) & (nd <= hi))
        if out_of_month.any():
            fail("new rows not dated in the month", rows=int(out_of_month.sum()), examples=_examples(out_of_month, nd))
        pd_ = prev[cull_column].to_numpy()
        wrongly_culled = (~common) & ~(pd_ < cutoff)
        wrongly_kept = common & (pd_ < cutoff)
        if wrongly_culled.any():
            fail("rows culled above the cut-off", rows=int(wrongly_culled.sum()), cutoff=cutoff)
        if wrongly_kept.any():
            fail("rows kept below the cut-off", rows=int(wrongly_kept.sum()), cutoff=cutoff)
    else:
        res["note"] = f"no {cull_column}: cull and new-row dates not checked"
    return res


def _same_numeric(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Element-wise equality of two columns of different dtype, as float64 numbers; NaN = NaN. A value that is not
    NaN but does not convert to a number counts as different."""
    def num(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        s = pd.Series(x)
        v = pd.to_numeric(s, errors="coerce").to_numpy(dtype="float64", na_value=np.nan)
        return v, np.isnan(v) & ~s.isna().to_numpy()
    va, bad_a = num(a)
    vb, bad_b = num(b)
    return ((va == vb) | (np.isnan(va) & np.isnan(vb))) & ~bad_a & ~bad_b


def chain_check_all_time(prev: pd.DataFrame, cur: pd.DataFrame, month_start: date, month_end: date,
                         max_days: float = k.MAX_DAYS_IN_ALL_TIME_DATA, run_id: str = k.RUN_ID,
                         date_col: str = k.MEETING_DATE_ID) -> dict:
    """Is ``cur`` = ``prev`` + month M's runs − the V034 4-year cut, with no common run changed (F2)?"""
    res: dict = {"ok": True, "failures": []}

    def fail(msg: str, **kw) -> None:
        res["ok"] = False
        res["failures"].append({"what": msg, **kw})

    if len(prev) == 0 or len(cur) == 0:
        res.update(prev_rows=len(prev), cur_rows=len(cur), note="empty side: nothing to chain")
        return res
    p_ids = pd.Index(prev[run_id].to_numpy())
    c_ids = pd.Index(cur[run_id].to_numpy())
    if not (p_ids.is_unique and c_ids.is_unique):
        fail("run id not unique")
        return res
    pos = c_ids.get_indexer(p_ids)
    common = pos >= 0
    new_mask = np.ones(len(cur), dtype=bool)
    new_mask[pos[common]] = False
    cols = [c for c in cur.columns if c in prev.columns]
    res.update(prev_rows=len(prev), cur_rows=len(cur), common_rows=int(common.sum()), new_rows=int(new_mask.sum()),
               culled_rows=int((~common).sum()), added_columns=sorted(set(cur.columns) - set(prev.columns)),
               removed_columns=sorted(set(prev.columns) - set(cur.columns)))
    changed: dict = {}
    dtype_changes: dict = {}
    for c in cols:
        a = prev[c].to_numpy()[common]
        b = cur[c].to_numpy()[pos[common]]
        if prev[c].dtype != cur[c].dtype:
            # S2-A decision 5: a dtype change (V173 on a different window) is reported as such; the values are still
            # compared, as float64 numbers (both sides numeric after pd.to_numeric; ids are exact in float32 < 2^24)
            dtype_changes[c] = f"{prev[c].dtype} -> {cur[c].dtype}"
            same = _same_numeric(a, b)
        elif a.dtype.kind == "O":
            same = (pd.Series(a) == pd.Series(b)).to_numpy() | (pd.isna(a) & pd.isna(b))
        else:
            same = (a == b) | (pd.isna(a) & pd.isna(b))
        if not same.all():
            changed[c] = int((~same).sum())
    if dtype_changes:
        res["dtype_changes"] = dtype_changes
    if changed:
        fail("common runs changed", columns=changed)
    lo, hi = date_id(month_start), date_id(month_end)
    cutoff = date_id(month_start) - max_days
    nd = cur[date_col].to_numpy()[new_mask]
    out_of_month = ~((nd >= lo) & (nd <= hi))
    if out_of_month.any():
        fail("new runs not dated in the month", rows=int(out_of_month.sum()), examples=_examples(out_of_month, nd))
    pdate = prev[date_col].to_numpy()
    if ((~common) & ~(pdate < cutoff)).any():
        fail("runs culled above the cut-off", rows=int(((~common) & ~(pdate < cutoff)).sum()), cutoff=cutoff)
    if (common & (pdate < cutoff)).any():
        fail("runs kept below the cut-off", rows=int((common & (pdate < cutoff)).sum()), cutoff=cutoff)
    return res
