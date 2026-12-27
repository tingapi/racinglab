"""The neural feature generator (NNH): a copy of VarLab tools/nn/model.py at VarLab commit a2e1f56 (root
docs/DECISIONS.md, 2026-12-26), unchanged.

A dog encoder (short memory: a transformer over the last runs with a days-ago encoding and a summary token; long
memory: EMAs; dog / trainer / track embeddings; the race card) and attention across the runners of each race. Variant
long="gru": a GRU over the last 64 runs (oldest first, left-padded) plus the career counts in place of the EMAs.
Heads: win and led at the first bend (softmax within the race), top half and bottom two (per runner). Batches are
races padded to K runners."""
import math

import torch
from torch import nn

D = 64
EMB = 16


def race_softmax(logits, mask):
    """Softmax over each race's runners; padding gets 0."""
    x = logits.masked_fill(~mask, float("-inf"))
    return torch.softmax(x, dim=1).masked_fill(~mask, 0.0)


def day_encoding(ln_days, n=8):
    """Sinusoids of ln(1 + days ago) at n frequencies."""
    f = torch.exp(torch.linspace(0, math.log(8.0), n // 2, device=ln_days.device))
    a = ln_days.unsqueeze(-1) * f
    return torch.cat([torch.sin(a), torch.cos(a)], -1)


class Net(nn.Module):
    def __init__(self, n_dog, n_trn, n_trk, n_run=48, n_ema=80, n_card=3, ln_days_col=19, p_id_drop=0.3,
                 long="ema", n_glong=26, n_cnt=8):
        super().__init__()
        self.long = long
        self.ln_days_col = ln_days_col
        self.p_id_drop = p_id_drop
        self.trk = nn.Embedding(n_trk + 1, EMB)
        self.dog = nn.Embedding(n_dog + 1, EMB)
        self.trn = nn.Embedding(n_trn + 1, EMB)
        self.trap = nn.Embedding(10, 8)
        self.run_in = nn.Sequential(nn.Linear(n_run + EMB + 8, D), nn.GELU(), nn.Linear(D, D))
        self.cls = nn.Parameter(torch.zeros(1, 1, D))
        self.pos = nn.Parameter(torch.zeros(1, 9, D))
        self.runs = nn.TransformerEncoder(nn.TransformerEncoderLayer(D, 4, 128, 0.1, batch_first=True,
                                                                     activation="gelu"), 2)
        if long == "gru":
            self.g_in = nn.Sequential(nn.Linear(n_glong, D), nn.GELU())
            self.gru = nn.GRU(D, D, batch_first=True)
            self.ema = nn.Sequential(nn.Linear(D + n_cnt, D), nn.GELU(), nn.Linear(D, D))
        else:
            self.ema = nn.Sequential(nn.Linear(n_ema, D), nn.GELU(), nn.Linear(D, D))
        self.dogvec = nn.Sequential(nn.Linear(2 * D + 3 * EMB + 8 + n_card, D), nn.GELU(), nn.Linear(D, D))
        self.race = nn.TransformerEncoder(nn.TransformerEncoderLayer(D, 4, 128, 0.1, batch_first=True,
                                                                     activation="gelu"), 2)
        self.heads = nn.Linear(D, 4)          # win, lead, top half, bottom two

    def _ids(self, x):
        if self.training and self.p_id_drop > 0:
            x = torch.where(torch.rand(x.shape, device=x.device) < self.p_id_drop, torch.zeros_like(x), x)
        return x

    def forward(self, b):
        R, K, L, F = b["runs"].shape
        runs = b["runs"].reshape(R * K, L, F)
        rv = self.trk(b["run_trk"].reshape(R * K, L))
        de = day_encoding(b["runs_ln_days"].reshape(R * K, L))
        h = self.run_in(torch.cat([runs, rv, de], -1)) + self.pos[:, 1:L + 1]
        h = torch.cat([self.cls.expand(R * K, 1, D) + self.pos[:, :1], h], 1)
        pad = torch.cat([torch.zeros(R * K, 1, dtype=torch.bool, device=h.device),
                         ~b["run_mask"].reshape(R * K, L)], 1)
        short = self.runs(h, src_key_padding_mask=pad)[:, 0]
        if self.long == "gru":
            g = b["glong"].reshape(R * K, *b["glong"].shape[2:])
            _, hn = self.gru(self.g_in(g))
            long_ = self.ema(torch.cat([hn[-1], b["cnt"].reshape(R * K, -1)], -1))
        else:
            long_ = self.ema(b["ema"].reshape(R * K, -1))
        e = torch.cat([self.dog(self._ids(b["dog"])), self.trn(self._ids(b["trn"])), self.trk(b["trk"])], -1)
        card = torch.cat([self.trap(b["trap"]), b["card"]], -1)
        v = self.dogvec(torch.cat([short, long_, e.reshape(R * K, -1), card.reshape(R * K, -1)], -1)).reshape(R, K, D)
        z = self.race(v, src_key_padding_mask=~b["mask"])
        o = self.heads(z)
        return {"win": o[..., 0], "lead": o[..., 1], "top_half": o[..., 2], "bot2": o[..., 3], "vec": v}


def pl_stages(logits, mask, key, stages=(2, 3)):
    """Mean over races of the Plackett-Luce terms for places 2..: at stage s, -log softmax of the unique runner placed
    s among the runners not placed before s (non-finishers stay in the pool). A stage is skipped in a race where place
    s is not held by exactly one runner (dead heats) or the race has no result (key NaN)."""
    tot = logits.new_zeros(())
    for s in stages:
        hit = mask & (key == s)
        ok = (hit.sum(1) == 1) & torch.isfinite(torch.where(mask, key, torch.zeros_like(key))).all(1)
        if not ok.any():
            continue
        pool = mask & ~(key < s)
        lp = torch.log_softmax(logits.masked_fill(~pool, float("-inf")), 1)
        tot = tot - lp[ok].masked_fill(~hit[ok], 0.0).sum(1).mean()
    return tot


def loss(out, b, w_aux=0.3, win="ce"):
    """win: "ce" = cross-entropy of the race softmax against the win shares; "pl3" = that plus the Plackett-Luce
    terms for 2nd and 3rd (b["y_key"], the finishing key)."""
    m = b["mask"]
    total = 0.0
    if win == "pl3":
        total = total + pl_stages(out["win"], m, b["y_key"])
    for name, w in (("win", 1.0), ("lead", w_aux)):
        y = b[f"y_{name}"]                                   # (R, K), NaN where unknown
        ok = torch.isfinite(y).all(1) & (torch.nan_to_num(y).sum(1) > 0)
        if ok.any():
            lp = torch.log_softmax(out[name].masked_fill(~m, float("-inf")), 1)
            total = total + w * -(torch.nan_to_num(y[ok]) * lp[ok].masked_fill(~m[ok], 0.0)).sum(1).mean()
    for name in ("top_half", "bot2"):
        y = b[f"y_{name}"]
        ok = m & torch.isfinite(y)
        if ok.any():
            total = total + w_aux * nn.functional.binary_cross_entropy_with_logits(out[name][ok], y[ok])
    return total


def toy_batch(R, K, L=8, F=48, E=80, seed=0, GL=0, GF=26):
    """A synthetic batch (tests): the winner is the runner with the highest first run feature."""
    g = torch.Generator().manual_seed(seed)
    runs = torch.randn(R, K, L, F, generator=g)
    s = runs[:, :, 0, 0]
    yw = torch.zeros(R, K)
    yw[torch.arange(R), s.argmax(1)] = 1
    return {"runs": runs, "run_trk": torch.zeros(R, K, L, dtype=torch.long), "runs_ln_days": torch.ones(R, K, L),
            "run_mask": torch.ones(R, K, L, dtype=torch.bool), "ema": torch.randn(R, K, E, generator=g),
            "dog": torch.zeros(R, K, dtype=torch.long), "trn": torch.zeros(R, K, dtype=torch.long),
            "trk": torch.zeros(R, K, dtype=torch.long), "trap": torch.arange(K).repeat(R, 1) + 1,
            "card": torch.zeros(R, K, 3), "mask": torch.ones(R, K, dtype=torch.bool), "y_win": yw,
            "y_lead": yw.clone(), "y_top_half": (s > 0).float(), "y_bot2": (s < -1).float(),
            "y_key": (1 + torch.argsort(torch.argsort(-s, 1), 1)).float(),
            **({"glong": torch.randn(R, K, GL, GF, generator=g), "cnt": torch.randn(R, K, 8, generator=g)} if GL else {})}
