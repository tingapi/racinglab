"""Before and after speed_par version 2: the same VarLab feature sets built on the old figure (snapshot
outputs/varlab_before_speedv2.duckdb) and on the new one (outputs/varlab.duckdb), scored the same way as
tools/compare_vf/compare.py: the 112,002 benchmark races of 2017-2019, leave one year out, held-out nats per race,
conditional logit and LightGBM (same settings).

Sets per state (B = before, A = after): SPB speed_par base (3), SPEED every feature built on speed_par, CMT every
comment-dependent feature, CORE the 80 core features, ALL every catalog feature, T_<table> one feature table, NET the
new trouble-corrected table (after only). BF = Betfair at 60 s.
Usage: python tools/speed_v2/before_after.py [--workers 9 --threads 4]
"""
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
import compare as C  # noqa: E402
from varlab import report  # noqa: E402
from varlab.features.core_set import CORE  # noqa: E402

REP = ROOT / "outputs" / "reports"
OUTD = REP / "before_after"
BEFORE = ROOT / "outputs" / "varlab_before_speedv2.duckdb"
AFTER = ROOT / "outputs" / "varlab.duckdb"
YEARS = C.YEARS
SPEED_TABLES = {"hist_speed_par", "any_speed_par", "trial_speed_par", "speed_par_q", "geo_rnr", "net_speed_par"}


def build_panel():
    con = duckdb.connect()
    con.execute(f"ATTACH '{AFTER.as_posix()}' AS a (READ_ONLY)")
    con.execute(f"ATTACH '{BEFORE.as_posix()}' AS b (READ_ONLY)")
    keys = con.execute("""
        CREATE TEMP TABLE k AS
        WITH r AS (SELECT race_id FROM a.canon.event e
                   WHERE race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31' AND race_kind = 'race'
                     AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND (sp_decimal IS NULL
                          OR race_id || '-' || runner_id NOT IN (SELECT race_id || '-' || runner_id FROM a.canon.market_m060
                          WHERE bf_win_back0 IS NOT NULL AND bf_win_lay0 IS NOT NULL))) = 0)
        SELECT row_number() OVER (ORDER BY e.race_id, e.runner_id) - 1 AS i, e.race_id, e.runner_id,
               year(e.race_date) AS year, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won,
               ln(2 / (mk.bf_win_back0 + mk.bf_win_lay0)) AS bf
        FROM a.canon.event e JOIN r USING (race_id) LEFT JOIN a.canon.market_m060 mk USING (race_id, runner_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified');
        SELECT race_id, year, won, bf FROM k ORDER BY i""").fetchnumpy()
    n = len(keys["race_id"])
    names, sets, cols = ["bf"], {}, [np.asarray(keys["bf"], np.float32)]
    core = [c for c, _ in CORE]
    for st, db in (("B", "b"), ("A", "a")):
        cat = con.execute(f"SELECT name, tbl, capabilities FROM {db}.feat.catalog ORDER BY tbl, name").fetchall()
        by_tbl = {}
        for nm, tbl, caps in cat:
            by_tbl.setdefault(tbl, []).append((nm, caps))
        S = {"ALL": [], "SPEED": [], "CMT": [], "SPB": [f"{st}:{c}" for c in report.SPEED_PAR_BASE],
             "CORE": [f"{st}:{c}" for c in core]}
        for tbl, items in by_tbl.items():
            q = ", ".join(f'f."{nm}"' for nm, _ in items)
            d = con.execute(f"SELECT {q} FROM k LEFT JOIN {db}.feat.{tbl} f USING (race_id, runner_id) ORDER BY k.i"
                            ).fetchnumpy()
            for nm, caps in items:
                v = d[nm]
                cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
                full = f"{st}:{nm}"
                names.append(full)
                S["ALL"].append(full)
                S.setdefault(f"T_{tbl}", []).append(full)
                if "speed_par" in nm or tbl in SPEED_TABLES:
                    S["SPEED"].append(full)
                if "comments" in (caps or ""):
                    S["CMT"].append(full)
            print(f"  {st} {tbl}: {len(items)}", flush=True)
        if st == "A" and "T_net_speed_par" in S:
            S["NET"] = S["T_net_speed_par"]
        sets[st] = S
    X = np.column_stack(cols)
    OUTD.mkdir(parents=True, exist_ok=True)
    np.save(OUTD / "X.npy", X)
    np.savez(OUTD / "meta.npz", names=np.array(names), race=np.asarray(keys["race_id"]), year=np.asarray(keys["year"]),
             won=np.asarray(keys["won"], np.float64), sets=json.dumps(sets))
    print(f"panel {n:,} rows x {X.shape[1]} columns; " +
          "; ".join(f"{st}: " + ", ".join(f"{k} {len(v)}" for k, v in S.items() if not k.startswith("T_"))
                    for st, S in sets.items()), flush=True)


_P = {}


def _load():
    if not _P:
        m = np.load(OUTD / "meta.npz")
        _P.update(X=np.load(OUTD / "X.npy", mmap_mode="r"), names=list(m["names"]), race=m["race"], year=m["year"],
                  won=m["won"], sets=json.loads(str(m["sets"])))
        _P["col"] = {n: i for i, n in enumerate(_P["names"])}
    return _P


def columns(state, cell):
    P = _load()
    out = []
    for part in cell.split("+"):
        out += ["bf"] if part == "BF" else P["sets"][state][part]
    return list(dict.fromkeys(out))


def run(args):
    state, cell, model, y, threads = args
    P = _load()
    t0 = time.time()
    idx = sorted(P["col"][n] for n in columns(state, cell))
    race, won, year = P["race"], P["won"], P["year"]
    tr, te = year != y, year == y
    X = np.asarray(P["X"][:, idx], np.float64)
    Xtr, Xte = X[tr], X[te]
    st_tr, st_te = C._starts(race[tr]), C._starts(race[te])
    info = {"cols": len(idx)}
    if model == "clogit":
        eta, _ = C.fit_clogit(Xtr, won[tr], st_tr, Xte)
    else:
        init_tr, init_te = np.zeros(tr.sum()), np.zeros(te.sum())
        if "BF" in cell.split("+"):
            j = idx.index(P["col"]["bf"])
            b, _ = report.clogit(Xtr[:, [j]], won[tr], st_tr)
            init_tr, init_te = b[0] * Xtr[:, j], b[0] * Xte[:, j]
        eta, info["rounds"] = C.fit_lgbm(Xtr, won[tr], race[tr], Xte, init_tr, init_te, threads)
    g = C.race_ll(eta, won[te], st_te) + np.log(np.diff(np.append(st_te, te.sum())))
    info["s"] = round(time.time() - t0)
    return state, cell, model, y, g, info


MAIN = ["SPB", "BF+SPB", "SPEED", "BF+SPEED", "BF+CMT", "BF+SPB+CMT", "BF+CORE", "BF+CORE+CMT"]
LGB_ONLY = ["BF+ALL"]


def jobs(res, threads):
    P = _load()
    out = []
    for st in ("B", "A"):
        cells = [(c, m) for c in MAIN for m in ("clogit", "lgbm")] + [(c, "lgbm") for c in LGB_ONLY]
        cells += [(f"BF+SPB+{t}", "clogit") for t in P["sets"][st] if t.startswith("T_")]
        if st == "A":
            cells += [(c, m) for c in ("BF+CORE+NET", "BF+SPB+CMT+NET") for m in ("clogit", "lgbm")]
        for c, m in cells:
            for y in YEARS:
                if f"{st}|{c}|{m}|{y}" not in res:
                    out.append((st, c, m, y, threads))
    out.sort(key=lambda j: (j[2] == "clogit", -len(columns(j[0], j[1]))))      # big LightGBM fits first
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    if not (OUTD / "X.npy").exists():
        build_panel()
    out = OUTD / "results.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    J = jobs(res, a.threads)
    print(f"{len(J)} fits", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for st, c, m, y, g, info in ex.map(run, J):
            res[f"{st}|{c}|{m}|{y}"] = {"gain": float(g.mean()), **info}
            np.save(OUTD / f"{st}__{c}__{m}__{y}.npy", g)
            out.write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {st} {m:6s} {c:24s} {y} {g.mean():.4f} {info}", flush=True)


if __name__ == "__main__":
    main()
