"""Q4 (the human, 2026-12-23; store 0.2): a decayed mean whose decayed count is below float32's smallest normal number
is NaN (a deliberate deviation from legacy); every other mean is unchanged."""
import numpy as np
import pandas as pd

from varlablegacy.legacy.kernels import agg_engine as eng
from varlablegacy.legacy.kernels.head_to_head import roll_up_to_race

S, C = "rw7_sum_ru_nap", "rw7_cou_ru_nap"


def _means(days, vals):
    codes = np.arange(len(days))
    v = {S: np.asarray(vals, dtype=np.float32), C: np.ones(len(days), dtype=np.float32)}
    out = eng._prior_metrics_core(codes, len(days), np.asarray(days, dtype=np.float64), lambda c: v[c], 1,
                                  [S], [C], [], [], 0, False)
    return out["rw7_mea_ru_nap"], out[C]


def test_subnormal_count_gives_nan_and_others_stay():
    mean, cnt = _means([10.0, 600.0, 900.0, 1000.0], [0.3, -0.2, 0.48, 0.1])
    assert mean[0] == np.float32(0.3) and mean[1] == np.float32(-0.2)          # normal counts: legacy's value
    assert 0 < cnt[2] < eng.SUBNORMAL_COUNT and np.isnan(mean[2]) and np.isnan(mean[3])
    assert eng.SUBNORMAL_COUNT == np.finfo(np.float32).tiny


def test_head_to_head_roll_up_applies_the_same_rule():
    tiny = np.float32(1e-40)                         # subnormal
    result = pd.DataFrame({"x_rw7_sum_ru_nap": np.float32([0.2, tiny * 0.5]),
                           "x_rw7_cou_ru_nap": np.float32([0.5, tiny])},
                          index=pd.Index([1, 2], name="rival"))
    pairs = pd.DataFrame({"race": [10, 11], "dog": [1, 1], "rival": [1, 2]})
    out = roll_up_to_race(pairs, result, ["race", "dog"], ["x_rw7_sum_ru_nap"], ["x_rw7_cou_ru_nap"], [], [])
    m = out["x_rw7_mea_ru_nap"].to_numpy()
    assert m[0] == np.float32(0.4) and np.isnan(m[1])
