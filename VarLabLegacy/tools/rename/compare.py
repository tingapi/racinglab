"""Compare before / after outputs of run_month.py: same rows, same values, names mapped by mapping/rename.json."""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ym = sys.argv[1].replace("-", "")
ren = json.loads((ROOT / "mapping" / "rename.json").read_text(encoding="utf-8"))
pat = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, sorted(ren, key=len, reverse=True))) + r")(?![A-Za-z0-9])")
b = pd.read_parquet(ROOT / f"outputs/rename_check/before_{ym}.parquet")
a = pd.read_parquet(ROOT / f"outputs/rename_check/after_{ym}.parquet")
a = a[[c for c in a.columns if not c.startswith("key_")]]
b.columns = [pat.sub(lambda m: ren[m.group(1)], c) for c in b.columns]
print(f"columns before {b.shape[1]}, after {a.shape[1]}; renamed names differ from legacy: "
      f"{sum(c not in set(pd.read_parquet(ROOT / f'outputs/rename_check/before_{ym}.parquet').columns) for c in b.columns)}")
assert list(b.columns) == list(a.columns), set(b.columns) ^ set(a.columns)
assert len(a) == len(b)
bad = []
for c in a.columns:
    x, y = b[c].to_numpy(), a[c].to_numpy()
    if x.dtype != y.dtype:
        bad.append((c, "dtype", x.dtype, y.dtype))
    elif not (np.array_equal(x, y, equal_nan=True) if x.dtype.kind in "fc" else (pd.Series(x).equals(pd.Series(y)))):
        bad.append((c, "values"))
print("columns differing:", len(bad), bad[:10])
