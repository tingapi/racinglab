"""Walk-forward training of the neural feature generator (tools/nn). Folds by date: every row of a predicted year
comes from a model that saw only earlier dates (asserted). Validation = the last 3 months of the training window
(early stopping). Per fold: the head probabilities and the dog vectors' top PCs (PCA fitted on training rows) of the
predicted year, saved to outputs/reports/nn/fold_<year>.npz; then the direct check (log P(winner) per race against
PLW, E9 and Betfair).
  python tools/nn/train.py [--folds 2017 2018 2019] [--seed 0] [--threads 32] [--epochs 30] [--no-trainer]
  --no-trainer  every trainer id -> the shared unknown slot (the trainer-embedding ablation); files get _notrn
  --gru         the GRU long memory (data/glags.npy, the last 64 runs) + career counts in place of the EMAs; _gru
  --no-dog      every dog id -> the shared unknown slot (the dog-embedding ablation); _nodog
  --pl3         win loss = the top-3 Plackett-Luce likelihood (the win cross-entropy + 2nd and 3rd, dead-heat stages
                skipped) in place of the win cross-entropy alone; _pl3"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

import data as DA
import model as M

HERE = Path(__file__).resolve().parent
OUTD = HERE.parents[1] / "outputs" / "reports" / "nn"
FOLDS = {2017: {"train": (2015, 2016), "predict": 2017}, 2018: {"train": (2015, 2016, 2017), "predict": 2018},
         2019: {"train": (2015, 2016, 2017, 2018), "predict": 2019}}
LN_DAYS = DA.RUNF.index("ln_days")
NPC = 8
MIN_ID = 3
BATCH = 256
WIN = "ce"         # the win loss (M.loss win=), set per run by main


class Prep:
    """Everything fitted on a fold's training rows: moments, id maps, race padding."""

    def __init__(self, T, A, V, E, train_rows, G=None):
        self.mu_a = np.nanmean(A[train_rows].reshape(-1, A.shape[2]), 0)
        self.sd_a = np.nanstd(A[train_rows].reshape(-1, A.shape[2]), 0) + 1e-6
        self.mu_e, self.sd_e = np.nanmean(E[train_rows], 0), np.nanstd(E[train_rows], 0) + 1e-6
        if G is not None:
            g = G[np.flatnonzero(train_rows)[::4]].reshape(-1, G.shape[2])      # every 4th fit row: moments only
            self.mu_g, self.sd_g = np.nanmean(g, 0), np.nanstd(g, 0) + 1e-6
        self.maps = {}
        for col in ("runner_id", "trainer_id", "venue_id"):
            c = T.loc[train_rows, col].dropna()
            vc = c.value_counts()
            keep = vc.index[vc >= (1 if col == "venue_id" else MIN_ID)]
            self.maps[col] = {int(k): i + 1 for i, k in enumerate(sorted(keep.astype(np.int64)))}

    def ids(self, s, col):
        m = self.maps[col]
        return np.array([m.get(int(x), 0) if pd.notna(x) else 0 for x in s], np.int64)

    def rows(self, T, A, V, E, G=None):
        """Per-row model inputs (numpy)."""
        X = self._rows(T, A, V, E)
        if G is not None:
            zg = (G - self.mu_g) / self.sd_g
            X["glong"] = np.clip(np.concatenate([np.nan_to_num(zg), np.isnan(G)], -1).astype(np.float32), -8, 8)
            c = (E[:, -4:] - self.mu_e[-4:]) / self.sd_e[-4:]
            X["cnt"] = np.clip(np.concatenate([np.nan_to_num(c), np.isnan(E[:, -4:])], -1), -8, 8).astype(np.float32)
            del X["ema"]
        return X

    def _rows(self, T, A, V, E):
        za = (A - self.mu_a) / self.sd_a
        runs = np.concatenate([np.nan_to_num(za), np.isnan(A).astype(np.float32)], -1).astype(np.float32)
        ze = (E - self.mu_e) / self.sd_e
        ema = np.concatenate([np.nan_to_num(ze), np.isnan(E).astype(np.float32)], -1).astype(np.float32)
        vm = self.maps["venue_id"]
        run_trk = np.vectorize(lambda x: vm.get(int(x), 0))(V) if V.size else V
        return {"runs": np.clip(runs, -8, 8), "runs_ln_days": np.nan_to_num(A[:, :, LN_DAYS]).astype(np.float32),
                "run_mask": A[:, :, DA.RUNF.index("present")] > 0, "run_trk": run_trk.astype(np.int64),
                "ema": np.clip(ema, -8, 8), "dog": self.ids(T["runner_id"], "runner_id"),
                "trn": self.ids(T["trainer_id"], "trainer_id"), "trk": self.ids(T["venue_id"], "venue_id"),
                "trap": np.clip(np.nan_to_num(T["trap"].to_numpy(), nan=0), 0, 9).astype(np.int64),
                "card": np.column_stack([T["n_decl"].to_numpy() / 8, T["distance_m"].to_numpy() / 1000,
                                         (A[:, 0, DA.RUNF.index("present")] > 0)]).astype(np.float32)}


def pad_races(race):
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    sz = np.diff(np.append(st, len(race)))
    r = np.repeat(np.arange(len(st)), sz)
    k = np.arange(len(race)) - st[r]
    return st, sz, r, k


def batch(X, Y, rows_of_race, races, K):
    """Tensors for the given races (indices into rows_of_race), padded to K runners."""
    R = len(races)
    idx = np.full((R, K), -1, np.int64)
    for j, q in enumerate(races):
        rr = rows_of_race[q]
        idx[j, :len(rr)] = rr
    m = idx >= 0
    sel = np.where(m, idx, 0)
    b = {}
    for n, v in X.items():
        a = v[sel]
        if v.dtype == np.bool_:
            a = a & m.reshape(m.shape + (1,) * (a.ndim - 2))
        b[n] = torch.from_numpy(np.ascontiguousarray(a))
    b["mask"] = torch.from_numpy(m)
    if Y is not None:
        for j, n in enumerate(("win", "top_half", "bot2", "lead", "key")[:Y.shape[1]]):
            b[f"y_{n}"] = torch.from_numpy(np.where(m, Y[sel, j], 0.0 if n in ("win", "lead") else np.nan)
                                           .astype(np.float32))
    return b, idx


def suffix(no_trainer=False, gru=False, no_dog=False, pl3=False):
    return ("_notrn" if no_trainer else "") + ("_nodog" if no_dog else "") + ("_pl3" if pl3 else "") + \
        ("_gru" if gru else "")


def run_fold(fy, T, A, V, E, Y, seed, epochs, log, no_trainer=False, G=None, no_dog=False, pl3=False):
    f = FOLDS[fy]
    year, date = T["year"].to_numpy(), pd.to_datetime(T["race_date"])
    tr_rows = np.isin(year, f["train"])
    pr_rows = year == f["predict"]
    assert date[tr_rows].max() < date[pr_rows].min(), "walk-forward: training dates must precede predicted dates"
    va_rows = tr_rows & (date >= pd.Timestamp(f"{max(f['train'])}-10-01"))
    fit_rows = tr_rows & ~va_rows
    P = Prep(T, A, V, E, fit_rows, G)
    if no_trainer:
        P.maps["trainer_id"] = {}
    if no_dog:
        P.maps["runner_id"] = {}
    if pl3:      # the finishing key as a 5th outcome, only where the race's win shares are known
        Y = np.column_stack([Y, np.where(np.isfinite(Y[:, 0]), T["key"].to_numpy(np.float32), np.nan)])
    X = P.rows(T, A, V, E, G)
    sfx = suffix(no_trainer, G is not None, no_dog, pl3)
    race = T["race_id"].to_numpy()
    st, sz, r, k = pad_races(race)
    K = int(sz.max())
    rows_of_race = [np.arange(s, s + n) for s, n in zip(st, sz)]
    race_fit = np.flatnonzero(fit_rows[st])
    race_va, race_pr = np.flatnonzero(va_rows[st]), np.flatnonzero(pr_rows[st])
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = M.Net(len(P.maps["runner_id"]), len(P.maps["trainer_id"]), len(P.maps["venue_id"]),
                n_run=X["runs"].shape[2], n_ema=E.shape[1] * 2, long="gru" if G is not None else "ema",
                n_glong=2 * (G.shape[2] if G is not None else 13))
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.5, patience=1)
    best, best_state, bad, curve = np.inf, None, 0, []
    log(f"fold {fy}: fit races {len(race_fit):,}, validation {len(race_va):,}, predict {len(race_pr):,}; "
        f"dogs {len(P.maps['runner_id']):,}, trainers {len(P.maps['trainer_id']):,}, tracks "
        f"{len(P.maps['venue_id'])}")
    t0 = time.time()
    for ep in range(epochs):
        net.train()
        perm = rng.permutation(race_fit)
        tl = 0.0
        for i in range(0, len(perm), BATCH):
            b, _ = batch(X, Y, rows_of_race, perm[i:i + BATCH], K)
            opt.zero_grad()
            ls = M.loss(net(b), b, win=WIN)
            ls.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            tl += ls.item() * len(perm[i:i + BATCH])
        vl, vw = evaluate(net, X, Y, rows_of_race, race_va, K)
        sched.step(vw)
        curve.append({"epoch": ep, "train_loss": tl / len(perm), "val_loss": vl, "val_win_ll": vw})
        log(f"  epoch {ep:2d}: train {tl / len(perm):.5f}, validation loss {vl:.5f}, win log-loss per race "
            f"{vw:.5f}, lr {opt.param_groups[0]['lr']:.1e} ({time.time() - t0:.0f} s)")
        if vw < best - 1e-5:
            best, bad = vw, 0
            best_state = {n: p.detach().clone() for n, p in net.state_dict().items()}
        else:
            bad += 1
            if bad >= 3:
                break
    net.load_state_dict(best_state)
    torch.save({"state": best_state, "prep": P.__dict__, "K": K}, OUTD / f"fold_{fy}_seed{seed}{sfx}.pt")
    # PCA of the dog vectors on (a sample of) the fit rows
    sample = rng.choice(race_fit, min(len(race_fit), 30_000), replace=False)
    vec_fit = predict(net, X, rows_of_race, sample, K)[1]
    mu = vec_fit.mean(0)
    _, _, Vt = np.linalg.svd(vec_fit - mu, full_matrices=False)
    probs, vec, idx = predict(net, X, rows_of_race, race_pr, K, return_idx=True)
    pcs = (vec - mu) @ Vt[:NPC].T
    np.savez(OUTD / f"fold_{fy}_seed{seed}{sfx}.npz", rows=idx, probs=probs, pcs=pcs.astype(np.float32))
    return {"fold": fy, "best_val_win_ll": best, "curve": curve, "seconds": round(time.time() - t0)}


@torch.no_grad()
def evaluate(net, X, Y, rows_of_race, races, K):
    net.eval()
    tot, win, n = 0.0, 0.0, 0
    for i in range(0, len(races), 1024):
        b, _ = batch(X, Y, rows_of_race, races[i:i + 1024], K)
        out = net(b)
        tot += M.loss(out, b, win=WIN).item() * len(races[i:i + 1024])
        lp = torch.log_softmax(out["win"].masked_fill(~b["mask"], float("-inf")), 1)
        y = b["y_win"]
        ok = y.sum(1) > 0
        win += -(y[ok] * lp[ok].masked_fill(~b["mask"][ok], 0.0)).sum().item()
        n += int(ok.sum())
    return tot / len(races), win / max(n, 1)


@torch.no_grad()
def predict(net, X, rows_of_race, races, K, return_idx=False):
    """Per row of the given races: [P(win), P(top half), P(bottom two), P(lead)] and the 64-d dog vector."""
    net.eval()
    P, Vv, I = [], [], []
    for i in range(0, len(races), 1024):
        b, idx = batch(X, None, rows_of_race, races[i:i + 1024], K)
        out = net(b)
        m = b["mask"]
        p = torch.stack([M.race_softmax(out["win"], m), torch.sigmoid(out["top_half"]), torch.sigmoid(out["bot2"]),
                         M.race_softmax(out["lead"], m)], -1)
        P.append(p[m].numpy())
        Vv.append(out["vec"][m].numpy())
        I.append(idx[idx >= 0])
    if return_idx:
        return np.concatenate(P), np.concatenate(Vv), np.concatenate(I)
    return np.concatenate(P), np.concatenate(Vv)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", nargs="*", type=int, default=list(FOLDS))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threads", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--no-trainer", action="store_true")
    ap.add_argument("--gru", action="store_true")
    ap.add_argument("--no-dog", action="store_true")
    ap.add_argument("--pl3", action="store_true")
    a = ap.parse_args()
    global WIN
    WIN = "pl3" if a.pl3 else "ce"
    torch.set_num_threads(a.threads)
    d = OUTD / "data"
    T = pd.read_parquet(d / "targets.parquet")
    A, V, E, Y = (np.load(d / f"{n}.npy") for n in ("lags", "lag_venue", "emas", "outcomes"))
    G = np.load(d / "glags.npy") if a.gru else None
    res_p = OUTD / "train.json"
    res = json.loads(res_p.read_text()) if res_p.exists() else {}
    for fy in a.folds:
        log = lambda s: print(s, flush=True)  # noqa: E731
        key = f"{fy}_seed{a.seed}{suffix(a.no_trainer, a.gru, a.no_dog, a.pl3)}"
        r = run_fold(fy, T, A, V, E, Y, a.seed, a.epochs, log, a.no_trainer, G, a.no_dog, a.pl3)
        res = json.loads(res_p.read_text()) if res_p.exists() else {}      # re-read: parallel runs share the file
        res[key] = r
        res_p.write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
