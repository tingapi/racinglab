"""Do the shrunk event rates (BR) and trainer form (TF) add value? Scores cmp.bayes_form on the 112,002 benchmark races
of 2017-2019, leave one year out, conditional logit and LightGBM, as tools/bayes_refine/compare.py (the before/after
panel: same races, row order and fits).

Sets: BR the rates (56), TF trainer form (7), BS E9 (feat.bayes_speed), BEP E10 (feat.bayes_early); RAW the decayed
shares (365 days) the rates stand for (12, A: state); T_conn_trn the trainer table (as before_after).
Usage: python tools/bayes_form/compare.py [--workers 9 --threads 4]
BAYES_FORM_SRC=1: read the src tables (feat.bayes_rates, feat.bayes_trainer) instead, scores to scores_src/."""
import argparse
import importlib.util
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "compare_vf"))
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import before_after as BA  # noqa: E402
import form as F  # noqa: E402
from varlab import report  # noqa: E402

_s = importlib.util.spec_from_file_location("vf_compare", ROOT / "tools" / "compare_vf" / "compare.py")
C = importlib.util.module_from_spec(_s)
_s.loader.exec_module(C)

SRC = os.environ.get("BAYES_FORM_SRC") == "1"
OUTD = ROOT / "outputs" / "reports" / "bayes_form" / ("scores_src" if SRC else "scores")
FORM = ("(SELECT * FROM feat.bayes_rates LEFT JOIN feat.bayes_trainer USING (source, race_id, runner_id))" if SRC
        else "cmp.bayes_form")
YEARS = C.YEARS
SPEED = ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs", "p_win", "log_p_win", "p_top2", "p_top3", "p_beat_mean",
         "p_beat_min", "mu_rank", "mu_gap")
EARLY = ("mu", "sd_post", "sd_noise", "sd_pred", "n_runs", "p_lead", "log_p_lead", "p_top2", "p_beat_mean",
         "p_beat_min", "mu_rank", "mu_gap", "p_beat_in", "p_beat_out", "p_clear", "gap_in", "gap_out")
BR = [f"br__{k}__{s}" for k in F.EVENTS for s in ("ae", "sd", "p", "exp")] + \
     [f"br__{k}__{s}" for k in F.FIELD_REL for s in ("share", "rank")]
TF = ["btf__form", "btf__form_sd", "btf__runs", "btf__form_rel", "btf__ae_win", "btf__ae_win_sd", "btf__exp_win"]
BSETS = {"BS": [f"bys__{c}" for c in SPEED], "BEP": [f"bep__{c}" for c in EARLY], "BR": BR, "TF": TF}
RAW = [f"A:rnr__{k}__mean__hl365d" for k in F.EVENTS]


def build_panel():
    m = np.load(BA.OUTD / "meta.npz")
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    cols = sorted({c for v in BSETS.values() for c in v})
    al = lambda c: "w" if c.startswith("bys__") else "x" if c.startswith("bep__") else "b"  # noqa: E731
    keys = con.execute("""
        WITH r AS (SELECT race_id FROM canon.event e
                   WHERE race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31' AND race_kind = 'race'
                     AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND (sp_decimal IS NULL
                          OR race_id || '-' || runner_id NOT IN (SELECT race_id || '-' || runner_id FROM canon.market_m060
                          WHERE bf_win_back0 IS NOT NULL AND bf_win_lay0 IS NOT NULL))) = 0)
        SELECT e.race_id, e.runner_id, """ + ", ".join(f"{al(c)}.{c}" for c in cols) + """
        FROM canon.event e JOIN r USING (race_id) LEFT JOIN """ + FORM + """ b USING (race_id, runner_id)
        LEFT JOIN feat.bayes_early x USING (race_id, runner_id) LEFT JOIN feat.bayes_speed w USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    assert (np.asarray(keys["race_id"]) == m["race"]).all(), "row order differs from the before/after panel"
    B = np.column_stack([np.asarray(keys[c].filled(np.nan) if np.ma.isMaskedArray(keys[c]) else keys[c], np.float32)
                         for c in cols])
    miss = np.isnan(B).mean(0)
    print("missing share: " + ", ".join(f"{c} {x:.3%}" for c, x in zip(cols, miss) if x > 0), flush=True)
    # trainer form missing (no trainer id): the prior (form 0, ae 1) and a zero count
    fill = {"btf__form": 0.0, "btf__form_rel": 0.0, "btf__ae_win": 1.0, "btf__runs": 0.0, "btf__exp_win": 0.0}
    for j, c in enumerate(cols):
        if c in fill:
            B[np.isnan(B[:, j]), j] = fill[c]
        elif c in ("btf__form_sd", "btf__ae_win_sd"):
            B[np.isnan(B[:, j]), j] = np.nanmax(B[:, j])
    assert not np.isnan(B).any(), "a benchmark runner has no state"
    OUTD.mkdir(parents=True, exist_ok=True)
    np.save(OUTD / "B.npy", B)
    (OUTD / "cols.json").write_text(json.dumps(cols))
    print(f"panel {B.shape}", flush=True)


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
        elif part == "RAW":
            a += RAW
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
    base = "BF+BS+BEP"
    light = ["RAW", "BR", "TF", base, f"{base}+RAW", f"{base}+BR", f"{base}+RAW+BR", f"{base}+TF",
             f"{base}+T_conn_trn", f"{base}+T_conn_trn+TF"]
    heavy = ["BF+CORE+CMT+BS+BEP", "BF+CORE+CMT+BS+BEP+BR", "BF+CORE+CMT+BS+BEP+TF", "BF+CORE+CMT+BS+BEP+BR+TF"]
    out = [(c, m) for m in ("clogit", "lgbm") for c in light + heavy]
    return out + [("BF+ALL+BS+BEP", "lgbm"), ("BF+ALL+BS+BEP+BR+TF", "lgbm")]


def jobs(res, threads, only=None):
    cs = [c for c in cells() if only is None or c[0] in only]
    out = [(c, m, y, threads) for c, m in cs for y in YEARS if f"{c}|{m}|{y}" not in res]
    out.sort(key=lambda j: (j[1] == "clogit", -sum(len(x) for x in split(j[0]))))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    if a.rebuild or not (OUTD / "B.npy").exists():
        build_panel()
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
