"""tools/nn: the EMA kernel counts only earlier days (a same-day run never reaches a target), its half-lives behave,
the within-race transforms, the race softmax ignores padding, the walk-forward split, and one training step lowers
the loss."""
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import data as D  # noqa: E402


def _run_kernel(dog, day, tgt, vals):
    order = np.lexsort((tgt < 0, day, dog))
    nt = int((tgt >= 0).sum())
    out = np.full((nt, vals.shape[1] * 4 + 4), np.nan)
    D._ema_kernel(dog[order], day[order], tgt[order], vals[order], np.array([3.0, 10.0]), np.array([60.0, 365.0]),
                  out)
    return out


def test_ema_earlier_days_only():
    # one dog: runs on day 0 (value 1) and day 10 (value 3); a target on day 10 must see only day 0's run
    dog = np.array([1, 1, 1, 1])
    day = np.array([0.0, 10.0, 10.0, 20.0])
    tgt = np.array([-1, -1, 0, 1])               # the day-10 target listed after the day-10 run on purpose
    vals = np.array([[1.0], [3.0], [np.nan], [np.nan]])
    out = _run_kernel(dog, day, tgt, vals)
    assert np.allclose(out[0, :4], 1.0)           # only the day-0 run, at every half-life
    assert out[0, 4] == 1                          # n_runs
    a = 0.5 ** (1 / 3)
    assert np.isclose(out[1, 0], (1 * a + 3) / (a + 1))              # 3-run EMA on day 20
    ad = 0.5 ** (10 / 60)
    assert np.isclose(out[1, 2], (1 * ad + 3) / (ad + 1))            # 60-day EMA
    assert out[1, 4] == 2


def test_ema_new_dog_and_missing():
    dog = np.array([1, 2, 2])
    day = np.array([5.0, 1.0, 3.0])
    tgt = np.array([0, -1, 1])
    vals = np.array([[np.nan], [np.nan], [np.nan]])
    out = _run_kernel(dog, day, tgt, vals)
    assert np.isnan(out[0, :4]).all() and out[0, 4] == 0           # no history
    assert np.isnan(out[1, :4]).all() and out[1, 4] == 1           # a run with the value missing still counts


def test_within_race_transforms():
    import features as F
    race = np.array([1, 1, 1, 2, 2])
    p = np.array([0.5, 0.3, 0.2, 0.6, 0.4])
    z, rank, gap = F.within(p, race)
    assert list(rank) == [1, 2, 3, 1, 2]
    assert np.allclose(gap, [0.0, -0.2, -0.3, 0.0, -0.2])
    assert np.isclose(z[:3].mean(), 0) and np.isclose(z[:3].std(), 1)


def test_race_softmax_ignores_padding():
    torch = pytest.importorskip("torch")
    import model as M
    logits = torch.tensor([[1.0, 2.0, 0.0, 5.0], [0.5, 0.5, 0.0, 0.0]])
    mask = torch.tensor([[True, True, True, False], [True, True, False, False]])
    p = M.race_softmax(logits, mask)
    assert torch.allclose(p.sum(1), torch.ones(2)) and p[0, 3] == 0 and p[1, 2:].sum() == 0


def test_walk_forward_split():
    import train as TR
    for f in TR.FOLDS.values():
        assert max(f["train"]) < f["predict"]


def test_one_step_lowers_loss():
    torch = pytest.importorskip("torch")
    import model as M
    torch.manual_seed(0)
    R, K = 16, 6
    b = M.toy_batch(R, K)
    net = M.Net(n_dog=10, n_trn=10, n_trk=10)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-2)
    l0 = M.loss(net(b), b).item()
    for _ in range(20):
        opt.zero_grad()
        M.loss(net(b), b).backward()
        opt.step()
    assert M.loss(net(b), b).item() < l0
