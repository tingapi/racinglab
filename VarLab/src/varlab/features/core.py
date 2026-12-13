"""Choosing the core subset for within-race transforms (docs/PILOT.md step 7), data-driven.

1. Screen every stored feature (report.screen: one-feature conditional logit, selection years).
2. Candidates: features of runner-level tables (not already field-relative or race-level: EXCLUDE_TABLES), with a
   gain of at least MIN_GAIN.
3. Greedy by gain: keep a feature unless its correlation with one already kept exceeds MAX_CORR. Correlation is
   measured within races (each feature minus its race mean, missing = 0 after standardising) on a sample of races
   from the selection years, because a within-race model only sees within-race differences.
The result is written to features/core_set.py (in git), so a build never depends on a re-run of the selection.
"""
import datetime as dt
from pathlib import Path

import numpy as np

from .. import report, store

EXCLUDE_TABLES = ("shp", "h2h", "mkt_m060")    # already field-relative (shape, today's opponents, normalised market)
N_CORE, MAX_CORR, MIN_GAIN, SAMPLE_RACES = 80, 0.85, 0.002, 40000
OUT = Path(__file__).with_name("core_set.py")


def screen_all(con, log=print):
    tbls = [r[0] for r in con.execute(f"SELECT DISTINCT tbl FROM {store.SCHEMA}.catalog ORDER BY 1").fetchall()]
    rows = []
    for t in tbls:
        for n, cov, b, g in report.screen(con, t):
            rows.append((t, n, cov, b, g))
        log(f"screened {t}")
    return rows


def _sample(con, names, tbl_of, seed=7):
    sel = f"e.race_date BETWEEN DATE '{store.SELECTION[0]}' AND DATE '{store.SELECTION[1]}'"
    tbls = sorted(set(tbl_of[n] for n in names))
    joins = " ".join(f"JOIN {store.SCHEMA}.{t} USING (race_id, runner_id)" for t in tbls)
    cols = ", ".join(f'"{n}"' for n in names)
    d = con.execute(f"""
        WITH r AS (SELECT DISTINCT race_id FROM canon.event e WHERE {sel} AND race_kind = 'race'
                   ORDER BY hash(race_id + {seed}) LIMIT {SAMPLE_RACES})
        SELECT race_id, {cols} FROM canon.event e JOIN r USING (race_id) {joins}
        WHERE e.race_kind = 'race' ORDER BY race_id, runner_id""").fetchnumpy()
    rid = np.asarray(d["race_id"])
    starts = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    sizes = np.diff(np.append(starts, len(rid)))
    X = np.empty((len(rid), len(names)))
    for j, n in enumerate(names):
        v = d[n].astype(np.float64).filled(np.nan) if np.ma.isMaskedArray(d[n]) else np.asarray(d[n], np.float64)
        sd = np.nanstd(v)
        x = np.where(np.isnan(v), 0.0, (v - np.nanmean(v)) / (sd if sd > 0 else 1.0))
        X[:, j] = x - np.repeat(np.add.reduceat(x, starts) / sizes, sizes)
    X /= np.maximum(np.sqrt((X ** 2).sum(0)), 1e-12)
    return X


def select(con, screened, n=N_CORE, max_corr=MAX_CORR, min_gain=MIN_GAIN):
    """screened: rows (tbl, name, cov, b, gain). Returns [(name, tbl, gain, max corr with an earlier pick)]."""
    cand = sorted([r for r in screened if r[0] not in EXCLUDE_TABLES and r[4] >= min_gain], key=lambda r: -r[4])
    tbl_of = {r[1]: r[0] for r in cand}
    names = [r[1] for r in cand]
    X = _sample(con, names, tbl_of)
    kept, out = [], []
    for j, r in enumerate(cand):
        c = float(np.max(np.abs(X[:, kept].T @ X[:, j]))) if kept else 0.0
        if c <= max_corr:
            kept.append(j)
            out.append((r[1], r[0], r[4], c))
            if len(out) == n:
                break
    return out


def write(picked, path=OUT):
    lines = [f'"""Core features for within-race transforms: chosen by varlab.features.core.select on '
             f'{dt.date.today().isoformat()}', f"(top {N_CORE} by one-feature gain, within-race |corr| <= {MAX_CORR}, "
             f"gain >= {MIN_GAIN}; tables {', '.join(EXCLUDE_TABLES)} excluded).", '"""', "CORE = ("]
    lines += [f'    ("{n}", "{t}"),   # gain {g:.4f}, max corr {c:.2f}' for n, t, g, c in picked]
    lines.append(")")
    path.write_text("\n".join(lines) + "\n", newline="\n")
