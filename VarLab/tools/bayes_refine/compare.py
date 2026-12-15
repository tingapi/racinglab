"""Do the refinements (tools/bayes_refine/refine.py) improve the Bayesian ratings? Scores cmp.bayes_refine on the
112,002 benchmark races of 2017-2019, leave one year out, conditional logit and LightGBM, as tools/bayes_early/compare.py.

Sets: BS = feat.bayes_speed (E9, 13), BEP = feat.bayes_early (E10, 17); SP replaces BS, ET / EP / ETP replace BEP.
Direct: E9's / SP's p_win on the winners; E10's / the early variants' P(lead) on the early leaders.
Usage: python tools/bayes_refine/compare.py [--workers 9 --threads 4]"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "bayes_early"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "compare_vf"))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import before_after as BA  # noqa: E402
import compare as C  # noqa: E402
import early as E  # noqa: E402
import refine as RF  # noqa: E402
from varlab import report  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes_refine" / "scores"
YEARS = C.YEARS
SPEED = ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs", "p_win", "log_p_win", "p_top2", "p_top3", "p_beat_mean",
         "p_beat_min", "mu_rank", "mu_gap")
EARLY = E.STATE + E.PROB
BSETS = {"BS": [f"bys__{c}" for c in SPEED], "BEP": [f"bep__{c}" for c in EARLY],
         "SP": [f"sp__{c}" for c in SPEED], "ST": [f"st__{c}" for c in SPEED]}
for _v in ("et", "ep", "etp"):
    BSETS[_v.upper()] = [f"{_v}__{c}" for c in EARLY]
EPH = "A:rnr__early_speed_par__mean__hl365d"


def build_panel():
    m = np.load(BA.OUTD / "meta.npz")
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    cols = sorted({c for v in BSETS.values() for c in v})
    keys = con.execute("""
        WITH r AS (SELECT race_id FROM canon.event e
                   WHERE race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31' AND race_kind = 'race'
                     AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND (sp_decimal IS NULL
                          OR race_id || '-' || runner_id NOT IN (SELECT race_id || '-' || runner_id FROM canon.market_m060
                          WHERE bf_win_back0 IS NOT NULL AND bf_win_lay0 IS NOT NULL))) = 0)
        SELECT e.race_id, e.runner_id, """ + ", ".join(
            f"{'w' if c.startswith('bys__') else 'x' if c.startswith('bep__') else 'b'}.{c}" for c in cols) + f""",
               coalesce({E.VALID.replace('early_', 'f.early_').replace('hand', 'f.hand')}, FALSE) AS ev,
               coalesce(f.early_rank = 1, FALSE) AS el
        FROM canon.event e JOIN r USING (race_id) LEFT JOIN cmp.bayes_refine b USING (race_id, runner_id)
        LEFT JOIN feat.bayes_early x USING (race_id, runner_id)
        LEFT JOIN feat.bayes_speed w USING (race_id, runner_id) LEFT JOIN meas.feat f USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    assert (np.asarray(keys["race_id"]) == m["race"]).all(), "row order differs from the before/after panel"
    B = np.column_stack([np.asarray(keys[c].filled(np.nan) if np.ma.isMaskedArray(keys[c]) else keys[c], np.float32)
                         for c in cols])
    assert not np.isnan(B).any(), "a benchmark runner has no Bayes state"
    OUTD.mkdir(parents=True, exist_ok=True)
    np.save(OUTD / "B.npy", B)
    np.savez(OUTD / "early.npz", valid=np.asarray(keys["ev"], bool), lead=np.asarray(keys["el"], bool) &
             np.asarray(keys["ev"], bool))
    (OUTD / "cols.json").write_text(json.dumps(cols))
    print(f"early panel {B.shape}", flush=True)


_Q = {}


def _load():
    if not _Q:
        P = BA._load()
        _Q.update(P, B=np.load(OUTD / "B.npy"), bcol={c: i for i, c in enumerate(json.loads(
            (OUTD / "cols.json").read_text()))})
    return _Q


def split(cell):
    a, b = [], []
    for part in cell.split("+"):
        if part in BSETS:
            b += BSETS[part]
        elif part == "EPH":
            a.append(EPH)
        else:
            a += BA.columns("A", part)
    return list(dict.fromkeys(a)), list(dict.fromkeys(b))


def run(args):
    cell, model, y, threads = args
    Q = _load()
    t0 = time.time()
    a, b = split(cell)
    ia = sorted(Q["col"][n] for n in a)
    X = np.column_stack(([np.asarray(Q["X"][:, ia], np.float64)] if ia else []) +
                        ([Q["B"][:, [Q["bcol"][c] for c in b]].astype(np.float64)] if b else []))
    race, won, year = Q["race"], Q["won"], Q["year"]
    tr, te = year != y, year == y
    Xtr, Xte = X[tr], X[te]
    st_tr, st_te = C._starts(race[tr]), C._starts(race[te])
    info = {"cols": X.shape[1]}
    if model == "clogit":
        eta, _ = C.fit_clogit(Xtr, won[tr], st_tr, Xte)
    else:
        init_tr, init_te = np.zeros(tr.sum()), np.zeros(te.sum())
        if "BF" in cell.split("+"):
            j = ia.index(Q["col"]["bf"])
            bb, _ = report.clogit(Xtr[:, [j]], won[tr], st_tr)
            init_tr, init_te = bb[0] * Xtr[:, j], bb[0] * Xte[:, j]
        eta, info["rounds"] = C.fit_lgbm(Xtr, won[tr], race[tr], Xte, init_tr, init_te, threads)
    g = C.race_ll(eta, won[te], st_te) + np.log(np.diff(np.append(st_te, te.sum())))
    info["s"] = round(time.time() - t0)
    return cell, model, y, g, info


def cells():
    light = ["BS", "SP", "BEP", "ET", "EP", "ETP", "BF+BS+BEP", "BF+SP+BEP", "BF+BS+ET", "BF+BS+EP", "BF+BS+ETP",
             "ST", "BF+BS", "BF+ST", "BF+ST+ET"]
    heavy = ["BF+CORE+CMT+BS+BEP", "BF+CORE+CMT+SP+BEP", "BF+CORE+CMT+BS+ET", "BF+CORE+CMT+BS+EP", "BF+CORE+CMT+BS+ETP",
             "BF+CORE+CMT+ST+ET"]
    return [(c, m) for m in ("clogit", "lgbm") for c in light + heavy]


def jobs(res, threads, only=None):
    cs = [c for c in cells() if only is None or c[0] in only]
    out = [(c, m, y, threads) for c, m in cs for y in YEARS if f"{c}|{m}|{y}" not in res]
    out.sort(key=lambda j: (j[1] == "clogit", -sum(len(x) for x in split(j[0]))))
    return out


def direct():
    """E9 / SP p_win on the winners; E10 / early variants P(lead) on the early leaders (as tools/bayes_early)."""
    Q = _load()
    e = np.load(OUTD / "early.npz")
    race, won, valid, lead = Q["race"], Q["won"], e["valid"], e["lead"].astype(float)
    st = C._starts(race)
    sz = np.diff(np.append(st, len(race)))
    yr = Q["year"][st]
    out = {}
    for v in ("bys", "sp", "st"):
        p = Q["B"][:, Q["bcol"][f"{v}__p_win"]].astype(np.float64)
        g = np.add.reduceat(np.log(np.maximum(p / np.repeat(np.add.reduceat(p, st), sz), 1e-12)) * won, st) + np.log(sz)
        out[v] = {"gain": float(g.mean()), "by_year": [float(g[yr == y].mean()) for y in YEARS]}
        np.save(OUTD / f"direct__{v}.npy", g)
    ok_r = (np.add.reduceat(lead, st) == 1) & (np.add.reduceat(valid.astype(float), st) >= 2)
    for v in ("bep", "et", "ep", "etp"):
        p = Q["B"][:, Q["bcol"][f"{v}__p_lead"]].astype(np.float64) * valid
        g = (np.log(np.maximum(np.add.reduceat(p * lead, st), 1e-300) / np.add.reduceat(p, st))
             + np.log(np.add.reduceat(valid.astype(float), st)))[ok_r]
        out[v] = {"gain": float(g.mean()), "by_year": [float(g[yr[ok_r] == y].mean()) for y in YEARS]}
        np.save(OUTD / f"direct__{v}.npy", g)
    (OUTD / "direct.json").write_text(json.dumps(out, indent=1))
    print("direct: " + ", ".join(f"{k} {v['gain']:.4f}" for k, v in out.items()), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    if a.rebuild or not (OUTD / "B.npy").exists():
        build_panel()
    direct()
    out = OUTD / "results.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = jobs(res, a.threads, a.only)
    print(f"{len(J)} fits", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for c, m, y, g, info in ex.map(run, J):
            res[f"{c}|{m}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{c}__{m}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {m:6s} {c:28s} {y} {g.mean():.4f} {info}", flush=True)


if __name__ == "__main__":
    main()
