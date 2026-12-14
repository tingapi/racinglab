import numpy as np

from varlab.features import lattice as L
from varlab.features.lattice import Node


def N(a, *ctx):
    return Node(a, frozenset(ctx))


def test_names_depth_parents():
    n = N("rnr", "trp", "trk")
    assert n.name == "rnr_trk_trp" and n.depth == 3
    assert set(p.name for p in n.parents()) == {"rnr_trp", "rnr_trk", "trk_trp"}
    assert n.shrink_parent().name == "rnr_trk"                 # trap is dropped first
    assert N("rnr", "grd", "dst").shrink_parent().name == "rnr_dst"
    assert N("rnr").shrink_parent() is None and N("rnr").parents() == []
    assert N(None, "trk").shrink_parent() is None and N(None, "trk").parents() == []
    assert [p.name for p in N("trn", "trk").parents()] == ["trn", "trk"]
    assert n.cols == ("runner_id", "venue_id", "start_pos")
    assert N("sir", "trp").caps() == {"conn.sire", "start"}


def test_lattice_sizes():
    nodes = L.lattice(("rnr",), max_depth=4)
    rnr = [n for n in nodes if n.anchor == "rnr"]
    assert len(rnr) == 1 + 4 + 6 + 4                            # up to three contexts
    assert len([n for n in nodes if n.anchor is None]) == 4 + 6 + 4 + 1
    assert [n.depth for n in nodes] == sorted(n.depth for n in nodes)   # parents before children
    assert len([n for n in L.lattice(("rnr",), 5) if n.anchor == "rnr"]) == 16


def test_raw_mean_undoes_shrinkage():
    raw, w, prior = np.array([2.0, 5.0, 1.0]), np.array([1.0, 4.0, 0.0]), np.array([0.0, 1.0, 3.0])
    mean = (raw * w + L.SHRINK_K * prior) / (w + L.SHRINK_K)
    out = L.raw_mean(mean, w, prior)
    assert np.allclose(out[:2], raw[:2]) and np.isnan(out[2])


def test_variation_recovers_tau2():
    rng = np.random.default_rng(1)
    cells, tau, sigma, n = 20000, 0.3, 1.0, 5
    off = rng.normal(0, tau, cells)
    runs = off[:, None] + rng.normal(0, sigma, (cells, n))
    raw, sd = runs.mean(1), runs.std(1)                         # population sd, as the kernel's
    w = np.full(cells, float(n))
    tau2, ratio, used = L.variation(raw, np.zeros(cells), sd * np.sqrt(n / (n - 1)), w)
    assert used == cells and abs(tau2 - tau ** 2) < 0.01 and abs(ratio - tau ** 2) < 0.015
    tau2, ratio, _ = L.variation(rng.normal(0, sigma, (cells, n)).mean(1), np.zeros(cells),
                                 np.full(cells, sigma), w)
    assert abs(tau2) < 0.01                                     # pure noise: about 0


def test_support():
    share, med = L.support(np.array([0.0, 0.0, 1.0, 3.0]))
    assert share == 0.5 and med == 2.0


def test_added_value_net_of_optimism():
    rng = np.random.default_rng(2)
    races, size = 3000, 6
    starts = np.arange(races) * size
    x = rng.normal(size=races * size)
    noise = rng.normal(size=races * size)
    p = np.exp(x).reshape(races, size)
    p /= p.sum(1, keepdims=True)
    won = np.zeros(races * size)
    won[starts + np.array([rng.choice(size, p=r) for r in p])] = 1
    g, net = L.added_value(np.zeros((races * size, 0)), x[:, None], won, starts)
    assert g > 0.05 and np.isclose(net, g - 1 / (2 * races))
    g, net = L.added_value(x[:, None], noise[:, None], won, starts)
    assert g < 0.002 and net < L.MIN_ADDED


def test_others_leaves_out_the_dog():
    # trainer 7: dog 1 ran (value 1, day 1), dog 2 ran twice (3 and 5, days 2 and 3); target: dog 1 on day 5
    h = {"day": np.array([1, 2, 3]), "event_seq": np.array([1, 2, 3]),
         "k": np.array([7, 7, 7]), "s": np.array([71, 72, 72])}
    t = {"day": np.array([5]), "k": np.array([7]), "s": np.array([71])}
    hv = np.array([[1.0], [3.0], [5.0]])
    args = (hv, np.array([np.inf]), np.array([0.0]), 1)
    mean, w, sd = L.others(L._raw_sums(h, t, "k", "k", *args), L._raw_sums(h, t, "s", "s", *args),
                           np.array([[[0.0]]]))
    assert w[0, 0, 0] == 2 and np.isclose(mean[0, 0, 0], 8 / (2 + L.SHRINK_K)) and np.isclose(sd[0, 0, 0], 1.0)
    # a dog with no runs of its own keeps the whole cell
    t2 = {"day": np.array([5]), "k": np.array([7]), "s": np.array([79])}
    _, w2, _ = L.others(L._raw_sums(h, t2, "k", "k", *args), L._raw_sums(h, t2, "s", "s", *args),
                        np.array([[[0.0]]]))
    assert w2[0, 0, 0] == 3
