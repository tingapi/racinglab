"""Walk-forward training of the neural feature generator (NNH): a copy of VarLab tools/nn/train.py at VarLab commit
a2e1f56 (root docs/DECISIONS.md, 2026-12-26). Changes: paths (outputs/complex/nn); the card's field size is n_field
(the runners who took part) in place of n_decl; races with no distance are left out of the fit and validation
races, and every input is asserted finite; the dog-vector PCs are not computed (never used); main() runs only
the variant phase C builds, the GRU long memory without the dog embedding (VarLab's --gru --no-dog), and writes
train_seed<k>.json per seed (the two seeds run in parallel).

Folds by date: every row of a predicted year comes from a model that saw only earlier dates (asserted). Validation =
the training window from 1 October of its last year (early stopping). Per fold: the head probabilities of the
predicted year, saved to outputs/complex/nn/fold_<year>_seed<k>_nodog_gru.npz.
  python -m modellab.complex.nn_train [--folds 2017 2018 2019] [--seed 0] [--threads 17] [--epochs 30]
"""
import argparse
import json
import time


import numpy as np
import pandas as pd
import torch

from ..config import OUTPUTS
from . import nn_data as DA, nn_model as M

OUTD = OUTPUTS / "complex" / "nn"
# VarLab's folds 2017-2019, continued by ModelLab for P2 (docs/PLAN_FINAL_MODEL.md): each year trained on 2015 to the
# year before. Folds 2017-2019 use the data in nn/data (2015-2019); later folds the data in nn/data_all (2015-2026).
FOLDS = {fy: {"train": tuple(range(2015, fy)), "predict": fy} for fy in range(2017, 2027)}
DATA_OF = {fy: "data" if fy <= 2019 else "data_all" for fy in FOLDS}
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
        if G is not None:      # ModelLab: in chunks into one array (the same values; a whole-array pass needs ~5 copies)
            X["glong"] = np.empty(G.shape[:2] + (2 * G.shape[2],), np.float32)
            for lo in range(0, len(G), 100_000):
                g = np.asarray(G[lo:lo + 100_000])
                zg = (g - self.mu_g) / self.sd_g
                X["glong"][lo:lo + 100_000] = np.clip(np.concatenate([np.nan_to_num(zg), np.isnan(g)], -1)
                                                      .astype(np.float32), -8, 8)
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
                "card": np.column_stack([T["n_field"].to_numpy() / 8, T["distance_m"].to_numpy() / 1000,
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
    # ModelLab: races with no distance (no card; 3 races of 2015-2016, 1 of 2021, 2 of 2024 in store 0.9) are left out
    # of the fit, validation and predicted races: their NaN card would turn the loss NaN. They get no network heads.
    known = T["distance_m"].notna().groupby(T["race_id"]).transform("all").to_numpy()
    pr_rows = (year == f["predict"]) & known
    assert date[tr_rows].max() < date[pr_rows].min(), "walk-forward: training dates must precede predicted dates"
    va_rows = tr_rows & known & (date >= pd.Timestamp(f"{max(f['train'])}-10-01"))
    fit_rows = tr_rows & known & ~va_rows
    P = Prep(T, A, V, E, fit_rows, G)
    if no_trainer:
        P.maps["trainer_id"] = {}
    if no_dog:
        P.maps["runner_id"] = {}
    if pl3:      # the finishing key as a 5th outcome, only where the race's win shares are known
        Y = np.column_stack([Y, np.where(np.isfinite(Y[:, 0]), T["key"].to_numpy(np.float32), np.nan)])
    X = P.rows(T, A, V, E, G)
    seen = fit_rows | va_rows | pr_rows
    for n, v in X.items():          # ModelLab: every model input finite on the rows the network sees
        if v.dtype.kind == "f":
            for lo in range(0, len(v), 100_000):
                assert np.isfinite(v[lo:lo + 100_000][seen[lo:lo + 100_000]]).all(), n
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
    # (VarLab also saved the dog vectors' PCs here; they are never used, their signs flip by fold: not built)
    probs, _, idx = predict(net, X, rows_of_race, race_pr, K, return_idx=True)
    np.savez(OUTD / f"fold_{fy}_seed{seed}{sfx}.npz", rows=idx, probs=probs,
             race_id=T["race_id"].to_numpy()[idx], runner_id=T["runner_id"].to_numpy()[idx])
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
    """Phase C builds one variant: the GRU long memory without the dog embedding (VarLab's --gru --no-dog)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", nargs="*", type=int, default=[2017, 2018, 2019])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threads", type=int, default=17)
    ap.add_argument("--epochs", type=int, default=30)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    dirs = {DATA_OF[fy] for fy in a.folds}
    assert len(dirs) == 1, "folds from one data folder per run"
    d = OUTD / dirs.pop()
    T_all = pd.read_parquet(d / "targets.parquet")
    arrs = {n: np.load(d / f"{n}.npy", mmap_mode="r") for n in ("lags", "lag_venue", "emas", "outcomes", "glags")}
    res_p = OUTD / f"train_seed{a.seed}.json"
    for fy in a.folds:
        # ModelLab: only the rows of 2015 to the fold's year (training + predicted); `rows` in the fold's npz index
        # these rows, so the npz also carries race_id and runner_id
        A = V = E = Y = G = T = None    # free the last fold's rows first
        keep = np.flatnonzero(T_all["year"].to_numpy() <= fy)
        T = T_all.iloc[keep].reset_index(drop=True)
        A, V, E, Y, G = (np.asarray(arrs[n][keep]) for n in ("lags", "lag_venue", "emas", "outcomes", "glags"))
        log = lambda s: print(s, flush=True)  # noqa: E731
        key = f"{fy}_seed{a.seed}{suffix(gru=True, no_dog=True)}"
        r = run_fold(fy, T, A, V, E, Y, a.seed, a.epochs, log, False, G, True, False)
        res = json.loads(res_p.read_text()) if res_p.exists() else {}
        res[key] = r
        res_p.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8", newline="")


if __name__ == "__main__":
    main()
