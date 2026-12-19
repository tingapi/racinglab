"""Live as-at check of the neural features (tools/nn, varlab.asat.check): each race's head probabilities and dog
vector from all data and from only earlier days plus the blanked race card must agree, with the fold checkpoint of
the race's year fixed; and the probabilities must equal cmp.nn.
Usage: python tools/nn/asat_live.py [--gru] [--suffix S --seed N --table T] [race_id ...]
  --gru: the GRU variant's checkpoints and cmp.nn_gru; --suffix / --seed / --table: another variant's checkpoints
  (fold_{year}_seed{N}{S}.pt) and its cmp table, e.g. --suffix _nodog_gru --seed 1 --table nn_gru_nodog_s1"""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import data as DA  # noqa: E402
import model as M  # noqa: E402
import train as TR  # noqa: E402
from varlab import asat, config  # noqa: E402


def _opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


SUFFIX = _opt("--suffix", None)
GRU = "--gru" in sys.argv or (SUFFIX or "").endswith("_gru")
SUFFIX = SUFFIX if SUFFIX is not None else ("_gru" if GRU else "")
SEED = int(_opt("--seed", 0))
TABLE = _opt("--table", "nn_gru" if GRU else "nn")
_VALUED = {"--suffix", "--seed", "--table"}


def load_fold(fy, seed=0):
    ck = torch.load(TR.OUTD / f"fold_{fy}_seed{seed}{SUFFIX}.pt", weights_only=False)
    P = TR.Prep.__new__(TR.Prep)
    P.__dict__.update(ck["prep"])
    net = M.Net(len(P.maps["runner_id"]), len(P.maps["trainer_id"]), len(P.maps["venue_id"]),
                n_run=2 * len(DA.RUNF), n_ema=2 * len(DA.ema_names()), long="gru" if GRU else "ema",
                n_glong=2 * len(DA.GRUF))
    net.load_state_dict(ck["state"])
    net.eval()
    return net, P, ck["K"]


def main():
    torch.set_num_threads(8)
    con = duckdb.connect(str(DA.DB), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    args = [x for i, x in enumerate(sys.argv[1:], 1) if x != "--gru" and x not in _VALUED and sys.argv[i - 1] not in _VALUED]
    races = [int(x) for x in args] or [450338, 597291]
    folds = {}

    def fn(con, inp, race_ids):
        ids = ", ".join(str(int(r)) for r in race_ids)
        r = DA.build(con, inp.events, inp.runs, f"race_id IN ({ids})", log=lambda s: None, gru=GRU)
        T, A, V, E = r[:4]
        G = r[5] if GRU else None
        out = []
        for fy in sorted(set(T["year"])):
            if fy not in folds:
                folds[fy] = load_fold(fy, SEED)
            net, P, K = folds[fy]
            m = (T["year"] == fy).to_numpy()
            Tm = T[m].reset_index(drop=True)
            X = P.rows(Tm, A[m], V[m], E[m], G[m] if GRU else None)
            st, sz, _, _ = TR.pad_races(Tm["race_id"].to_numpy())
            rows_of_race = [np.arange(s, s + n) for s, n in zip(st, sz)]
            probs, vec, idx = TR.predict(net, X, rows_of_race, np.arange(len(st)), max(K, int(sz.max())),
                                         return_idx=True)
            for j, i in enumerate(idx):
                out.append((int(Tm["race_id"][i]), int(Tm["runner_id"][i]),
                            *[round(float(x), 5) for x in probs[j]], *[round(float(x), 4) for x in vec[j][:8]]))
        return out
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", races, runs="meas.feat")
    print(f"NN races {races}: {'CLEAN' if not bad else f'{len(bad)} MISMATCH'} ({time.time() - t0:.0f} s)")
    rows = fn(con, asat.full_inputs(con, "canon.event", "meas.feat"), races)
    tab = {(r[0], r[1]): r[2:] for r in con.execute(
        "SELECT race_id, runner_id, nn__win_p, nn__top_half_p, nn__bot2_p, nn__lead_p FROM cmp." + TABLE +
        " WHERE race_id IN "
        f"({', '.join(map(str, races))})").fetchall()}
    dif = max(abs(a - b) for r in rows for a, b in zip(r[2:6], tab[(r[0], r[1])]))
    print(f"  {len(rows)} entries, max abs diff of the 4 probabilities to cmp.nn {dif:.2e}")


if __name__ == "__main__":
    main()
