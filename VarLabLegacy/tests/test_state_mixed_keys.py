"""Store 0.2: the saved build state round-trips an object key level mixing labels and legacy's 0 for a missing key
(a screened distance gives ra_distancegroup NaN, which the end-of-period roll-up turns into 0)."""
import numpy as np
import pandas as pd

from varlablegacy.legacy.adapters.parquet_store import read_frame, write_frame


def test_mixed_object_level_round_trips(tmp_path):
    idx = pd.MultiIndex.from_arrays([np.array([1, 2, 3, 4], dtype=np.int64),
                                     pd.Index(["SHORT", 0, "MIDDLE", np.nan], dtype=object)],
                                    names=["rn_dog_id", "ra_distancegroup"])
    df = pd.DataFrame({"x": np.float32([0.5, 1.5, np.nan, 2.0]),
                       "lab": pd.Series(["a", 0, np.nan, "b"], dtype=object).to_numpy()}, index=idx)
    df.columns = pd.Index(["x", "lab"], dtype=object)      # legacy frames: object column labels
    p = str(tmp_path / "state" / "aggregates.parquet")
    write_frame(p, df, {"content": "aggregates"})
    back = read_frame(p)
    pd.testing.assert_frame_equal(back, df)
    lv = back.index.get_level_values(1)
    assert type(lv[0]) is str and type(lv[1]) is int and isinstance(lv[3], float) and np.isnan(lv[3])
