"""Live as-at check of the phase C variables (ModelLab's own harness; VarLab's src/varlab/asat.py is outside the
phase C exception). For each race: rebuild its inputs from only EARLIER days' runs plus its race card with the
result blanked, and compare with the full build.

  REC     the 100 lag columns (stack.lags) against outputs/complex/work/lags.npy
  NNH     the network's arrays (nn_data.build: 8-run lags, EMAs / counts, 64-run GRU lags) against
          outputs/complex/nn/data, then each seed's head probabilities from the fold checkpoint of the race's year
          against the fold's saved predictions
PLW, SEG and place2 are fixed maps (fitted on 2015-2016, asserted) of the race's own catalog features (as-at under
VarLab's store contract), its distance band (the card) and the field's E9 means; they need no rebuild.

    python -m modellab.complex.asat [race_id ...]      (default: VarLab's two, 450338 and 597291, and a sample)
"""
import json
import sys

import numpy as np
import pandas as pd

from ..inputs import open_stores
from . import build as B, nn_data as DA, nn_model as M, nn_train as TR, stack as S2

RACES = (450338, 597291)
TOL = 1e-5


def _load_fold(fy, seed):
    import torch
    ck = torch.load(TR.OUTD / f"fold_{fy}_seed{seed}_nodog_gru.pt", weights_only=False)
    P = TR.Prep.__new__(TR.Prep)
    P.__dict__.update(ck["prep"])
    net = M.Net(len(P.maps["runner_id"]), len(P.maps["trainer_id"]), len(P.maps["venue_id"]),
                n_run=2 * len(DA.RUNF), n_ema=2 * len(DA.ema_names()), long="gru", n_glong=2 * len(DA.GRUF))
    net.load_state_dict(ck["state"])
    net.eval()
    return net, P, ck["K"]


def _same(a, b):
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    if a.shape != b.shape:
        return np.inf
    na, nb = np.isnan(a), np.isnan(b)
    if (na != nb).any():
        return np.inf
    return float(np.abs(np.where(na, 0, a - b)).max()) if a.size else 0.0


def check(races, seeds=B.NN_SEEDS, nn=True):
    import torch
    torch.set_num_threads(4)
    K = B.keys()
    y5 = B._y5(K)
    LAG = np.load(B.WORK / "lags.npy", mmap_mode="r")
    d = B.NND / "data"
    T = pd.read_parquet(d / "targets.parquet")
    full = {n: np.load(d / f"{n}.npy", mmap_mode="r") for n in ("lags", "emas", "glags")}
    folds, res = {}, []
    with open_stores("varlab") as inp:
        con = inp.con
        ev, mf = inp.table("varlab", "canon.event"), inp.table("varlab", "meas.feat")
        for rid in races:
            day = con.execute(f"SELECT any_value(race_date) FROM {ev} WHERE race_id = {int(rid)}").fetchone()[0]
            # the card: who takes part, trap, distance, track, trainer; the result blanked
            con.execute(f"""CREATE OR REPLACE TEMP TABLE ev_b AS
                SELECT * REPLACE (NULL::INTEGER AS finish_pos, 'ran' AS entry_status, NULL::VARCHAR AS race_status)
                FROM {ev} WHERE race_id = {int(rid)}""")
            con.execute(f"CREATE OR REPLACE TEMP TABLE mf_b AS SELECT * FROM {mf} WHERE race_date < DATE '{day}'")
            r = {"race_id": int(rid), "date": str(day)}
            rows = np.flatnonzero(K["race"][y5] == rid)
            if len(rows):
                runners = K["runner"][y5][rows]
                A, _ = S2.lags(con, np.full(len(rows), rid), runners, "ev_b", "mf_b")
                r["rec_lags"] = _same(A, LAG[rows])
            if nn:
                Tb, Ab, Vb, Eb, Yb, Gb = DA.build(con, "ev_b", "mf_b", where=f"race_id = {int(rid)}",
                                                  log=lambda s: None)
                ix = np.flatnonzero(T["race_id"].to_numpy() == rid)
                if len(ix):
                    assert (T["runner_id"].to_numpy()[ix] == Tb["runner_id"].to_numpy()).all()
                    r["nn_lags"] = _same(Ab, full["lags"][ix])
                    r["nn_emas"] = _same(Eb, full["emas"][ix])
                    r["nn_glags"] = _same(Gb, full["glags"][ix])
                    r["nn_outcomes_blank"] = bool(np.isnan(Yb).all())
                    fy = int(T["year"].to_numpy()[ix[0]])
                    if fy in TR.FOLDS:
                        for s in seeds:
                            if (fy, s) not in folds:
                                folds[(fy, s)] = _load_fold(fy, s)
                            net, P, Kp = folds[(fy, s)]
                            X = P.rows(Tb, Ab, Vb, Eb, Gb)
                            probs, _, idx = TR.predict(net, X, [np.arange(len(Tb))], np.arange(1),
                                                       max(Kp, len(Tb)), return_idx=True)
                            z = np.load(TR.OUTD / f"fold_{fy}_seed{s}_nodog_gru.npz")
                            pos = {int(q): j for j, q in enumerate(z["rows"])}
                            saved = z["probs"][[pos[int(ix[i])] for i in idx]]
                            r[f"nn_probs_seed{s}"] = _same(probs, saved)
            res.append(r)
            print(json.dumps(r), flush=True)
    bad = [r for r in res if any(isinstance(v, float) and v > TOL for v in r.values())
           or r.get("nn_outcomes_blank") is False]
    return res, bad


def sample(n=8, seed=0):
    """VarLab's two races and n more drawn from the network's years (2017-2019)."""
    K = B.keys()
    rng = np.random.default_rng(seed)
    pool = np.unique(K["race"][(K["year"] >= 2017) & (K["year"] <= 2019)])
    return list(RACES) + [int(x) for x in rng.choice(pool, n, replace=False)]


if __name__ == "__main__":
    races = [int(x) for x in sys.argv[1:]] or sample()
    res, bad = check(races)
    (B.OUT / "asat.json").write_text(json.dumps({"races": res, "bad": bad}, indent=1), encoding="utf-8", newline="")
    print("CLEAN" if not bad else f"{len(bad)} races MISMATCH")
