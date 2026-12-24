"""Block 3 of ModelLab's VARLAB_legacy_ports_2.md (matchup ratings with short decays): research columns for VarLab's
own check (tools/legacy_ports2/check.py), never published unless the check says so.
  MUP_SHORT   VarLab's match-up features (feat.mup, varlab.features.e4) at 7- and 30-day decays (12 columns)
  RATE_SHORT  legacy-style pairwise ratings (ModelLab/docs/LEGACY_DEFINITIONS.md section 5, as VarLabLegacy defines
              them): per day D, a Massey solve over pairs met in races of days [D - window, D), weighted
              0.5^(age / h), on the differences of a measure, centred to sum 0 (a tiny ridge only for the solve):
              h = 7 over 56 days and h = 90 over 450 days, on behind_lnc (E20: ln(1 + capped metres behind), race-
              centred) and on NFP (4 columns). As-at: day D's solve uses earlier days only.
Targets: every race runner of 2017-2019 (the benchmark's years). Reads the live store read-only.
  python tools/legacy_ports2/research.py mup | rate
Writes outputs/reports/legacy_ports2/<name>.parquet (race_id, runner_id, columns)."""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import cg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from varlab import config  # noqa: E402
from varlab.features import e1, e4, e20  # noqa: E402

OUT = ROOT / "outputs" / "reports" / "legacy_ports2"
Y0, Y1 = "2017-01-01", "2019-12-31"
RATES = {"r7": (56, 7.0), "r90": (450, 90.0)}          # name -> (window days, half-life days)
RIDGE = 1e-3


def _con():
    con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    con.execute(f"""CREATE TEMP VIEW tgt AS SELECT * FROM canon.event
                    WHERE race_kind = 'race' AND race_date BETWEEN DATE '{Y0}' AND DATE '{Y1}'""")
    return con


def _write(name, ids, feats):
    OUT.mkdir(parents=True, exist_ok=True)
    cols = {"race_id": np.asarray(ids["race_id"], np.int64), "runner_id": np.asarray(ids["runner_id"], np.int64)}
    cols.update({k: np.asarray(v, np.float32) for k, v in feats.items()})
    pq.write_table(pa.table(cols), OUT / f"{name}.parquet")
    print(f"{name}: {len(cols['race_id']):,} rows, {len(feats)} columns -> {OUT / (name + '.parquet')}", flush=True)


def mup():
    t0 = time.time()
    con = _con()
    e4.MUP_DECAYS = ("hl7d", "hl30d")
    ids, feats, _ = e4.compute_pairs(con, "mup", "tgt", "meas.feat")
    feats = {k: v for k, v in feats.items() if k.endswith(("__hl7d", "__hl30d"))}
    _write("mup_short", ids, feats)
    print(f"({time.time() - t0:,.0f}s)")


def rate():
    t0 = time.time()
    con = _con()
    lo = int(con.execute(f"SELECT (DATE '{Y0}' - {e1.DAY0})::INTEGER").fetchone()[0]) - max(w for w, _ in RATES.values())
    p = con.execute(f"""
        WITH r AS (SELECT race_id, runner_id, race_date, nfp, behind_lnc FROM {e20.runs_sql('meas.feat')}
                   WHERE race_kind = 'race' AND nfp IS NOT NULL AND (race_date - {e1.DAY0}) >= {lo})
        SELECT a.runner_id AS i, b.runner_id AS j, (a.race_date - {e1.DAY0})::INTEGER AS day,
               a.nfp - b.nfp AS d_nfp, a.behind_lnc - b.behind_lnc AS d_bhd
        FROM r a JOIN r b ON a.race_id = b.race_id AND a.runner_id < b.runner_id ORDER BY day""").fetchnumpy()
    t = con.execute(f"""SELECT race_id, runner_id, (race_date - {e1.DAY0})::INTEGER AS day FROM tgt
                        ORDER BY day, race_id, runner_id""").fetchnumpy()
    print(f"{len(p['i']):,} pairs, {len(t['race_id']):,} targets ({time.time() - t0:,.0f}s)", flush=True)
    players, inv = np.unique(np.concatenate([p["i"], p["j"], t["runner_id"]]), return_inverse=True)
    n, n_p = len(players), len(p["i"])
    pi, pj, tj = inv[:n_p], inv[n_p:2 * n_p], inv[2 * n_p:]
    pday, tday = np.asarray(p["day"], np.int64), np.asarray(t["day"], np.int64)
    dv = {"nfp": np.asarray(p["d_nfp"], np.float64), "bhd": np.asarray(p["d_bhd"], np.float64)}
    dv = {k: (v.filled(np.nan) if np.ma.isMaskedArray(v) else v) for k, v in dv.items()}
    out = {f"rate_{m}__{r}": np.full(len(tj), np.nan) for r in RATES for m in dv}
    out.update({f"rate__meetings__{r}": np.full(len(tj), np.nan) for r in RATES})
    x0 = {(r, m): np.zeros(n) for r in RATES for m in dv}
    days = np.unique(tday)
    for k, d in enumerate(days):
        td = tday == d
        for r, (win, hl) in RATES.items():
            a, b = np.searchsorted(pday, d - win), np.searchsorted(pday, d)
            if b <= a:
                continue
            sel = slice(a, b)
            w = 0.5 ** ((d - pday[sel]) / hl)
            ii, jj = pi[sel], pj[sel]
            deg = np.bincount(ii, w, n) + np.bincount(jj, w, n)
            M = coo_matrix((np.concatenate([-w, -w]), (np.concatenate([ii, jj]), np.concatenate([jj, ii]))),
                           shape=(n, n)).tocsr() + diags(deg + RIDGE)
            met = deg > 0
            for m, v in dv.items():
                ok = ~np.isnan(v[sel])
                wd = np.where(ok, w * np.nan_to_num(v[sel]), 0.0)
                rhs = np.bincount(ii, wd, n) - np.bincount(jj, wd, n)
                x, _ = cg(M, rhs, x0=x0[(r, m)], rtol=1e-6, maxiter=300)
                x0[(r, m)] = x
                xc = x - x[met].mean() if met.any() else x
                out[f"rate_{m}__{r}"][td] = np.where(met[tj[td]], xc[tj[td]], np.nan)
            out[f"rate__meetings__{r}"][td] = deg[tj[td]]
        if k % 50 == 0:
            print(f"  day {k + 1} / {len(days)} ({time.time() - t0:,.0f}s)", flush=True)
    _write("rate_short", {"race_id": t["race_id"], "runner_id": t["runner_id"]}, out)
    print(f"({time.time() - t0:,.0f}s)")


if __name__ == "__main__":
    {"mup": mup, "rate": rate}[sys.argv[1]]()
