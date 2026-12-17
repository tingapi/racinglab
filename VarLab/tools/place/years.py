"""Where does the stacked win index's gain come from (E17 check)? The same win logit (k = 1, tools/place) fitted on
different years, each scored over the full set + E13 as PLW was (compare.py):
  IN   inside the fold only: the test year's index from a fit on the two training years of 2017-2019; each training
       year's index from a fit on the other training year (cross-fitted, so no in-sample index reaches the model)
  EXT  as IN with 2015-2016 added to every fit
  W16  fitted on 2016 only (PLW is 2015-2016)
If the gain is the extra years, IN loses it (at least in clogit), W16 falls short of PLW and EXT matches or beats it.
Writes outputs/reports/place/scores/E.npy + ecols.json (rows in the before/after panel order); compare.py appends
them, and its sets WIN, WEXT, W16 pick the test year's columns.
  python tools/place/years.py [--workers 4]"""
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
sys.path.insert(0, str(ROOT / "tools" / "speed_v2"))
import build as BD  # noqa: E402
import place as PL  # noqa: E402

OUTD = ROOT / "outputs" / "reports" / "place"
SCORES = OUTD / "scores"
WORK = OUTD / "years"
FOLD = (2017, 2018, 2019)
FITS = {"y2016": (2016,)}
for y in FOLD:
    tr = tuple(t for t in FOLD if t != y)
    FITS[f"in_{y}"] = (y,)                       # single fold year: predicts the other training year's rows
    FITS[f"in_{'_'.join(map(str, tr))}"] = tr    # pair: predicts the test year
    FITS[f"ext_{y}"] = (2015, 2016, y)
    FITS[f"ext_{'_'.join(map(str, tr))}"] = (2015, 2016) + tr

ALL_WHERE = "year(e.race_date) BETWEEN 2015 AND 2019"
RESULTED = """e.race_id IN (SELECT race_id FROM canon.event WHERE race_status = 'resulted' AND race_kind = 'race'
                    GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                       AND count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) >= 1)"""


def prepare():
    """Every declared race entry of 2015-2019 with the stacked inputs (coef.npz columns) and the fit flag."""
    WORK.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(BD.DB), read_only=True)
    names = [str(c) for c in np.load(OUTD / "coef.npz")["cols"]]
    cols = [c for c in BD.inputs(con) if c[0] in names]
    assert [c for c, _ in cols] == names
    k = BD._keys(con, ALL_WHERE)
    fitrow = con.execute(f"SELECT took AND {RESULTED} FROM k e ORDER BY i").fetchnumpy()
    X = BD.design(con, cols)
    np.save(WORK / "X.npy", X)
    np.savez(WORK / "keys.npz", race=np.asarray(k["race_id"]), runner=np.asarray(k["runner_id"]),
             year=np.asarray(k["year"]), key=np.asarray(k["key"]), took=np.asarray(k["took"], bool),
             fit=np.asarray(list(fitrow.values())[0], bool))
    print(f"prepared {X.shape}", flush=True)


def fit_one(name):
    """Win logit fitted on FITS[name]; returns eta for every 2016-2019 entry (its own standardisation)."""
    yrs = FITS[name]
    K = np.load(WORK / "keys.npz")
    X = np.load(WORK / "X.npy", mmap_mode="r")
    m = K["fit"] & np.isin(K["year"], yrs)
    Xf = np.asarray(X[m], np.float64)
    mu, sd = np.nanmean(Xf, 0), np.nanstd(Xf, 0)
    std = BD.standardiser(mu, np.where(sd > 0, sd, 1.0))
    yw, _, _ = PL.shares(K["race"][m], K["key"][m])
    lines = []
    b, info = PL.fit(std(Xf), yw, K["race"][m], 1, maxiter=BD.MAXITER, log=lines.append)
    del Xf
    eta = np.full(len(K["race"]), np.nan)
    o = K["year"] >= 2016
    eta[o] = std(np.asarray(X[o], np.float64)) @ b
    np.save(WORK / f"eta_{name}.npy", eta)
    return name, info, lines


def assemble():
    """The panel columns: per test year y, IN / EXT (cross-fitted on the training years) and W16."""
    K = np.load(WORK / "keys.npz")
    race, yr = K["race"], K["year"]
    eta = {n: np.load(WORK / f"eta_{n}.npy") for n in FITS}
    out = {}
    for tag in ("in", "ext"):
        for y in FOLD:
            tr = [t for t in FOLD if t != y]
            e = np.full(len(race), np.nan)
            e[yr == y] = eta[f"{tag}_{'_'.join(map(str, tr))}"][yr == y]
            e[yr == tr[0]] = eta[f"{tag}_{tr[1]}"][yr == tr[0]]
            e[yr == tr[1]] = eta[f"{tag}_{tr[0]}"][yr == tr[1]]
            out[f"w{tag}__eta_{y}"] = e
    out["w16__eta"] = eta["y2016"]
    o = np.isin(yr, FOLD)
    cols = {}
    for c, e in out.items():
        cols[c] = e
        cols[c.replace("__eta", "__p")] = np.where(o, PL.predict(np.where(o, e, 0.0), race, 1), np.nan)
    # to the before/after panel rows (runners who took part in the benchmark races, by race, runner)
    import before_after as BA
    import importlib.util
    sp = importlib.util.spec_from_file_location("place_compare", HERE / "compare.py")
    CP = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(CP)
    con = duckdb.connect(str(BD.DB), read_only=True)
    pk = con.execute(CP.PANEL_RACES + """
        SELECT e.race_id, e.runner_id FROM canon.event e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    con.close()
    assert (np.asarray(pk["race_id"]) == np.load(BA.OUTD / "meta.npz")["race"]).all()
    pos = {(r, u): i for i, (r, u) in enumerate(zip(race.tolist(), K["runner"].tolist()))}
    idx = np.array([pos[(r, u)] for r, u in zip(pk["race_id"].tolist(), pk["runner_id"].tolist())])
    E = np.column_stack([cols[c][idx] for c in cols]).astype(np.float32)
    assert np.isfinite(E).all(), np.isnan(E).sum(0)
    np.save(SCORES / "E.npy", E)
    (SCORES / "ecols.json").write_text(json.dumps(list(cols)))
    print(f"E {E.shape}: {list(cols)}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    t0 = time.time()
    if not (WORK / "keys.npz").exists():
        prepare()
    todo = [n for n in FITS if not (WORK / f"eta_{n}.npy").exists()]
    todo.sort(key=lambda n: -len(FITS[n]))
    res = json.loads((WORK / "fits.json").read_text()) if (WORK / "fits.json").exists() else {}
    with ProcessPoolExecutor(a.workers) as ex:
        for name, info, lines in ex.map(fit_one, todo):
            res[name] = {"years": FITS[name], **info}
            (WORK / "fits.json").write_text(json.dumps(res, indent=1))
            print(f"{time.time() - t0:6.0f} s  {name:16s} {lines[-1].strip()}", flush=True)
    assemble()


if __name__ == "__main__":
    main()
