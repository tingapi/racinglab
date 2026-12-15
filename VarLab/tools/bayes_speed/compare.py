"""Does a Bayesian speed rating add value? Scores cmp.bayes_feat on the 112,002 benchmark races of 2017-2019, leave
one year out, conditional logit and LightGBM, exactly as tools/speed_v2/before_after.py (whose panel and after-state
results for VarLab's own sets are reused: same races, same row order, same fits).

Sets: HL4R the 4-run decayed mean of speed_par; MU the filter's expected rating; UNC its uncertainty (posterior s.d.,
run noise, predictive s.d., run count); PROB the race probabilities (win, top 2, top 3, pairwise, rank, gap); BZ =
MU + UNC + PROB; BP the same with one pooled noise (no dog-specific consistency); PW log p_win alone.
Also the race model's own score (p_win used directly, no fitting) and calibration.
Usage: python tools/bayes_speed/compare.py [--workers 9 --threads 4]"""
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
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "compare_vf"))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import before_after as BA  # noqa: E402
import compare as C  # noqa: E402
from varlab import report  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "bayes"
YEARS = C.YEARS
PROB = ["p_win", "log_p_win", "p_top2", "p_top3", "p_beat_mean", "p_beat_min", "mu_rank", "mu_gap"]
BSETS = {"MU": ["bz_mu"], "UNC": ["bz_sd_post", "bz_sd_noise", "bz_sd_pred", "bz_n_runs"],
         "PROB": [f"bz_{c}" for c in PROB], "PW": ["bz_log_p_win"],
         "BP": ["bp_mu", "bp_sd_post", "bp_sd_pred", "bp_n_runs"] + [f"bp_{c}" for c in PROB]}
BSETS["BZ"] = BSETS["MU"] + BSETS["UNC"] + BSETS["PROB"]
BSETS["BW"] = ["bys__mu", "bys__sd_post", "bys__sd_noise", "bys__sd_pred", "bys__n_runs"] + [f"bys__{c}" for c in PROB]
BSETS["PWW"] = ["bys__log_p_win"]                  # BW / PWW: feat.bayes_speed, race probabilities on the widened spread
for _v in ("bn", "bt"):                            # trouble-aware variants (variants.py, cmp.bayes_var)
    BSETS[_v.upper()] = [f"{_v}__{c}" for c in ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs")] + [f"{_v}__{c}" for c in PROB]
HL4R = "A:rnr__speed_par__mean__hl4r"


def build_panel():
    """Bayes columns in the row order of the before/after panel (benchmark races, ordered by race, runner)."""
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
            f"{'w' if c.startswith('bys__') else 'v' if c[:4] in ('bn__', 'bt__') else 'b'}.{c}" for c in cols) + """
        FROM canon.event e JOIN r USING (race_id) LEFT JOIN cmp.bayes_feat b USING (race_id, runner_id)
        LEFT JOIN feat.bayes_speed w USING (race_id, runner_id) LEFT JOIN cmp.bayes_var v USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    assert (np.asarray(keys["race_id"]) == m["race"]).all(), "row order differs from the before/after panel"
    B = np.column_stack([np.asarray(keys[c].filled(np.nan) if np.ma.isMaskedArray(keys[c]) else keys[c], np.float32)
                         for c in cols])
    assert not np.isnan(B).any(), "a benchmark runner has no Bayes state"
    OUTD.mkdir(parents=True, exist_ok=True)
    np.save(OUTD / "B.npy", B)
    (OUTD / "cols.json").write_text(json.dumps(cols))
    print(f"bayes panel {B.shape}", flush=True)


_Q = {}


def _load():
    if not _Q:
        P = BA._load()
        _Q.update(P, B=np.load(OUTD / "B.npy"), bcol={c: i for i, c in enumerate(json.loads(
            (OUTD / "cols.json").read_text()))})
    return _Q


def split(cell):
    """Panel columns and Bayes columns of a cell."""
    Q = _load()
    a, b = [], []
    for part in cell.split("+"):
        if part in BSETS:
            b += BSETS[part]
        elif part == "HL4R":
            a.append(HL4R)
        else:
            a += BA.columns("A", part)
    return list(dict.fromkeys(a)), list(dict.fromkeys(b))


def run(args):
    cell, model, y, threads = args
    Q = _load()
    t0 = time.time()
    a, b = split(cell)
    ia = sorted(Q["col"][n] for n in a)
    X = np.column_stack([np.asarray(Q["X"][:, ia], np.float64)] +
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


LADDER = ["HL4R", "MU", "MU+UNC", "BZ", "BP", "PW", "BF+HL4R", "BF+MU", "BF+MU+UNC", "BF+BZ", "BF+BP"]
ON = ["SPB+BZ", "BF+SPB+BZ", "BF+CORE+BZ", "BF+CORE+CMT+BZ", "BF+CORE+CMT+BP"]
WIDE = ["BW", "PWW", "BF+BW", "BF+CORE+CMT+BW"]
TROUBLE = ["BN", "BT", "BF+BN", "BF+BT", "BF+CORE+CMT+BN", "BF+CORE+CMT+BT"]


def jobs(res, threads):
    cells = [(c, m) for c in LADDER + ON + WIDE + TROUBLE for m in ("clogit", "lgbm")] + [("BF+ALL+BZ", "lgbm"),
                                                                               ("BF+ALL+BW", "lgbm")]
    out = [(c, m, y, threads) for c, m in cells for y in YEARS if f"{c}|{m}|{y}" not in res]
    out.sort(key=lambda j: (j[1] == "clogit", -sum(len(x) for x in split(j[0]))))
    return out


def direct():
    """The race model used as it is: p_win renormalised over the scored runners; log score and calibration."""
    Q = _load()
    race, won = Q["race"], Q["won"]
    st = C._starts(race)
    sizes = np.diff(np.append(st, len(race)))
    out = {}
    for v in ("bz", "bp", "bys", "bn", "bt"):
        p = Q["B"][:, Q["bcol"][f"{v}_p_win" if v in ("bz", "bp") else f"{v}__p_win"]].astype(np.float64)
        p = p / np.repeat(np.add.reduceat(p, st), sizes)
        g = np.add.reduceat(np.log(np.maximum(p, 1e-12)) * won, st) + np.log(sizes)
        yr = Q["year"][st]
        dec = np.minimum((p * 10).astype(int), 9)
        out[v] = {"gain": float(g.mean()), "by_year": [float(g[yr == y].mean()) for y in YEARS],
                  "calibration": [[float(p[dec == k].mean()), float(won[dec == k].mean()), int((dec == k).sum())]
                                  for k in range(10) if (dec == k).any()]}
        np.save(OUTD / f"direct__{v}.npy", g)
    (OUTD / "direct.json").write_text(json.dumps(out, indent=1))
    print("direct: " + ", ".join(f"{k} {v['gain']:.4f}" for k, v in out.items()), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    if not (OUTD / "B.npy").exists() or "bn__mu" not in json.loads((OUTD / "cols.json").read_text()):
        build_panel()
    direct()
    out = OUTD / "results.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = jobs(res, a.threads)
    print(f"{len(J)} fits", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for c, m, y, g, info in ex.map(run, J):
            res[f"{c}|{m}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{c}__{m}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {m:6s} {c:24s} {y} {g.mean():.4f} {info}", flush=True)


if __name__ == "__main__":
    main()
