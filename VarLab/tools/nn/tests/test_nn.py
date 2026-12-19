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


def test_gru_variant_step_lowers_loss():
    torch = pytest.importorskip("torch")
    import model as M
    torch.manual_seed(0)
    R, K = 16, 6
    b = M.toy_batch(R, K, GL=12, GF=26)
    net = M.Net(n_dog=10, n_trn=10, n_trk=10, long="gru", n_glong=26)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-2)
    l0 = M.loss(net(b), b).item()
    for _ in range(20):
        opt.zero_grad()
        M.loss(net(b), b).backward()
        opt.step()
    assert M.loss(net(b), b).item() < l0


def test_glags_earlier_days_only_oldest_first():
    import duckdb
    import pandas as pd
    import data as DA
    con = duckdb.connect()
    # dog 1: runs on days 1, 5, 10 (and one ON the target day 10 must not count for a target on day 10)
    h = pd.DataFrame({"runner_id": [1, 1, 1], "rn": [1, 2, 3],
                      "race_date": pd.to_datetime(["2016-01-01", "2016-01-05", "2016-01-10"]),
                      "distance_m": [480, 480, 500]})
    for c in DA.GRUF:
        if c not in ("ln_days", "ln_gap", "same_dst", "present"):
            h[c] = 0.0
    h["spn"] = [1.0, 2.0, 3.0]
    con.register("h_df", h)
    con.execute("CREATE TEMP TABLE hist AS SELECT * FROM h_df")
    T = pd.DataFrame({"runner_id": [1, 1, 2], "race_date": pd.to_datetime(["2016-01-10", "2016-01-11", "2016-01-11"]),
                      "distance_m": [480, 500, 480]})
    G = DA.glags(con, T, L=4)
    sp, pr = DA.GRUF.index("spn"), DA.GRUF.index("present")
    assert list(G[0, :, pr]) == [0, 0, 1, 1] and list(G[0, 2:, sp]) == [1.0, 2.0]       # day-10 run excluded
    assert list(G[1, :, pr]) == [0, 1, 1, 1] and list(G[1, 1:, sp]) == [1.0, 2.0, 3.0]  # latest last
    assert G[1, 3, DA.GRUF.index("same_dst")] == 1 and np.isnan(G[1, 1, DA.GRUF.index("ln_gap")])
    assert np.isclose(G[1, 3, DA.GRUF.index("ln_gap")], np.log1p(5))
    assert G[2, :, pr].sum() == 0                                                      # a new dog


def test_pl_stages_by_hand_and_dead_heats():
    torch = pytest.importorskip("torch")
    import model as M
    lg = torch.tensor([[2.0, 1.0, 0.0, -1.0, 5.0]])
    mask = torch.tensor([[True, True, True, True, False]])           # the last slot is padding
    key = torch.tensor([[1.0, 2.0, 3.0, 999.0, 0.0]])
    e = np.exp([2.0, 1.0, 0.0, -1.0])
    want = -(np.log(e[1] / e[1:].sum()) + np.log(e[2] / e[2:].sum()))  # 2nd among {2,3,nf}, 3rd among {3,nf}
    assert np.isclose(M.pl_stages(lg, mask, key).item(), want, atol=1e-6)
    # dead heat for 2nd: stage 2 skipped; no unique 3rd (the next place is 4): stage 3 skipped as well
    key2 = torch.tensor([[1.0, 2.0, 2.0, 4.0, 0.0]])
    assert M.pl_stages(lg, mask, key2).item() == 0.0
    # a race without a result (key NaN) contributes nothing
    key3 = torch.full((1, 5), float("nan"))
    assert M.pl_stages(lg, mask, key3).item() == 0.0


def test_pl3_step_lowers_loss():
    torch = pytest.importorskip("torch")
    import model as M
    torch.manual_seed(0)
    b = M.toy_batch(16, 6, GL=12, GF=26)
    net = M.Net(n_dog=10, n_trn=10, n_trk=10, long="gru", n_glong=26)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-2)
    net.eval()
    with torch.no_grad():
        out = net(b)
        assert M.loss(out, b, win="pl3").item() > M.loss(out, b).item()   # the extra stages add to the loss
    net.train()
    l0 = M.loss(net(b), b, win="pl3").item()
    for _ in range(20):
        opt.zero_grad()
        M.loss(net(b), b, win="pl3").backward()
        opt.step()
    assert M.loss(net(b), b, win="pl3").item() < l0


def test_refit_windows_strictly_earlier():
    import importlib.util
    root = HERE.parents[2]
    sp = importlib.util.spec_from_file_location("refit_build", root / "tools" / "refit" / "build.py")
    RB = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(RB)
    for sc in ("E", "R"):
        assert RB.windows_before(sc)
        for y, w in RB.SCHEMES[sc].items():
            assert max(w) == y - 1
    assert RB.SCHEMES["E"][2019] == (2015, 2016, 2017, 2018) and RB.SCHEMES["R"][2019] == (2017, 2018)
    assert RB.SCHEMES["E"][2017] == RB.SCHEMES["R"][2017] == (2015, 2016)
