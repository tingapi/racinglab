"""BatchFrame: the row-aligned column store of one period (ARCHITECTURE §3.6, decision 2: column store + group codes).

Columns are kept as pandas Series sharing one RangeIndex (legacy dtypes preserved, object columns included). Group
codes for any key tuple are factorised once per run and cached (PERF-004). Group-result blocks (arrays over a perm's
groups) arrive with the C02 family in B2.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
import pandas as pd


class BatchFrame:
    def __init__(self, frame: pd.DataFrame) -> None:
        if not frame.columns.is_unique:
            dup = frame.columns[frame.columns.duplicated()].tolist()
            raise ValueError(f"batch source has duplicate column names {dup}")
        frame = frame.reset_index(drop=True)
        self._order: list[str] = list(frame.columns)
        self._cols: dict[str, pd.Series] = {c: frame[c] for c in self._order}
        self.n_rows = len(frame)
        self._codes: dict[tuple[str, ...], tuple[np.ndarray, int]] = {}

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(self._order)

    def __contains__(self, name: str) -> bool:
        return name in self._cols

    def column(self, name: str) -> pd.Series:
        return self._cols[name]

    def add(self, columns: dict) -> None:
        """Add (or replace) columns; values must be row-aligned with the batch."""
        for name, values in columns.items():
            s = values if isinstance(values, pd.Series) else pd.Series(values)
            if len(s) != self.n_rows:
                raise ValueError(f"column {name!r} has {len(s)} rows, batch has {self.n_rows}")
            s = s.reset_index(drop=True)
            s.name = name
            if name not in self._cols:
                self._order.append(name)
            self._cols[name] = s
            self._codes = {k: v for k, v in self._codes.items() if name not in k}

    def codes(self, keys: Sequence[str]) -> tuple[np.ndarray, int]:
        """Integer group codes for ``keys`` (NaN keys get -1, as ``groupby(dropna=True)`` drops them); cached."""
        key = tuple(keys)
        if key not in self._codes:
            parts = [pd.factorize(self._cols[k], use_na_sentinel=True) for k in key]
            if len(parts) == 1:
                c, u = parts[0]
                self._codes[key] = (c.astype(np.int64), len(u))
            else:
                # combine per-key codes (first-appearance order); a row with any NaN key is dropped (-1)
                na = np.zeros(self.n_rows, dtype=bool)
                combined = np.zeros(self.n_rows, dtype=np.int64)
                for c, u in parts:          # refactorise each step: codes stay < n_rows, no int64 overflow
                    na |= c < 0
                    combined = pd.factorize(combined * (len(u) + 1) + (c + 1), use_na_sentinel=False)[0]
                    combined = combined.astype(np.int64)
                c, u = pd.factorize(np.where(na, -1, combined), use_na_sentinel=False)
                c = c.astype(np.int64)
                if na.any():
                    na_code = c[na][0]
                    c = np.where(na, -1, np.where(c > na_code, c - 1, c))
                self._codes[key] = (c, len(u) - int(na.any()))
        return self._codes[key]

    def to_frame(self, columns: Iterable[str] | None = None) -> pd.DataFrame:
        names = list(self._order if columns is None else columns)
        if not names:
            return pd.DataFrame(index=pd.RangeIndex(self.n_rows))
        return pd.concat([self._cols[c] for c in names], axis=1)

    def take_rows(self, mask: np.ndarray) -> pd.DataFrame:
        return self.to_frame().loc[mask].reset_index(drop=True)
