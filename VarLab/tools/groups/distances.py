"""Distance groupings (docs/PLAN_GROUPS.md, part b): is a 405 m race the same as a 410 m one, across tracks?

The 7 `rnr_trk_dst__*` columns of the step-6 base (E1 hist_rnr: behind_s hl365d, late_rel all / hl4r, run n hl365d;
hist_speed_par: early_speed_par hl4r, speed_par all / hl4r) are rebuilt under other keys with E1's machinery (same
measures, decays, shrinkage):
  td0  track x exact metres: the base key, recomputed (checked against the store)
  d0   exact metres across tracks     d1  20 m bins (nearest multiple of 20: 405 and 410 -> 400)
  d2   50 m bins                      d3  the four lap bands (geo.race.dist_band: sprint ... stayer)
  td1  track x 20 m bin
Cells (scored by tools/groups/harness.py, 3 seeds): BASE; D0-D3 = BASE + the variant's 7 (a cross-track distance
history beside the track one); TD1 = BASE with the 7 rnr_trk_dst columns swapped for track x 20 m bin.
As-at: E1's stream (days < D); a race's group is declared (distance, track) or fixed geometry.

  python -u tools/groups/distances.py features | asat | panel | run | summary
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

sys.path.insert(0, str(H.ROOT / "src"))
from varlab import asat, canonical, config  # noqa: E402
from varlab.features import e1  # noqa: E402

OUT = H.ROOT / "outputs" / "reports" / "groups" / "distances"
HIST_TO = "2020-01-01"
BASE_TD = {"hist": ["rnr_trk_dst__behind_s__mean__hl365d", "rnr_trk_dst__late_rel__mean__all",
                    "rnr_trk_dst__late_rel__mean__hl4r", "rnr_trk_dst__run__n__hl365d"],
           "speed": ["rnr_trk_dst__early_speed_par__mean__hl4r", "rnr_trk_dst__speed_par__mean__all",
                     "rnr_trk_dst__speed_par__mean__hl4r"]}
BASE_COLS = BASE_TD["hist"] + BASE_TD["speed"]
VARIANTS = {"td0": (e1.TRK, e1.DST), "d0": (e1.DST,), "d1": ("d20",), "d2": ("d50",), "d3": ("dist_band",),
            "td1": (e1.TRK, "d20")}
CELLS = ("BASE", "D0", "D1", "D2", "D3", "TD1")
SEEDS = (0, 1, 2)
CAPS = frozenset()


def _names(v):
    return [n.replace("rnr_trk_dst__", f"rnr_{v}__") for n in BASE_COLS]


def make_views(con, events, runs, tag=""):
    bins = "floor(distance_m / 20 + 0.5)::INT * 20 AS d20, floor(distance_m / 50 + 0.5)::INT * 50 AS d50"
    con.execute(f"CREATE OR REPLACE TEMP VIEW ev{tag} AS SELECT *, {bins} FROM {events}")
    con.execute(f"""CREATE OR REPLACE TEMP VIEW rn{tag} AS SELECT m.*, {bins.replace('distance_m', 'm.distance_m')},
                    g.dist_band FROM {runs} m LEFT JOIN geo.race g USING (race_id)
                    WHERE m.race_date < DATE '{HIST_TO}'""")
    return f"ev{tag}", f"rn{tag}"


def _groups(v, cols):
    keys = [e1.Key("rnr", (e1.RNR,))]
    if e1.TRK in cols:
        keys.append(e1.Key("rnr_trk", (e1.RNR, e1.TRK), "rnr"))
    keys.append(e1.Key(f"rnr_{v}", (e1.RNR, *cols), keys[-1].name))
    return [("hist", e1.Group(f"gd_{v}", "historic", e1.RNR, e1.RACE, keys=tuple(keys),
                              measures=("run", "behind_s", "late_rel"), decays=("hl365d", "all", "hl4r"), chunks=8)),
            ("speed", e1.Group(f"gds_{v}", "speed", e1.RNR, e1.RACE, keys=tuple(keys),
                               measures=("run", "early_speed_par", "speed_par"), decays=("all", "hl4r"), chunks=8,
                               counts=False))]


def compute(con, ev, rn, race_ids, log=print):
    out, ref = {}, None
    for v, cols in VARIANTS.items():
        t0 = time.time()
        for part, g in _groups(v, cols):
            ids, f, _ = e1.compute_group(con, g, ev, rn, race_ids, CAPS)
            o = np.lexsort((ids["runner_id"], ids["race_id"]))
            if ref is None:
                ref = (ids["race_id"][o], ids["runner_id"][o])
            assert (ids["race_id"][o] == ref[0]).all() and (ids["runner_id"][o] == ref[1]).all()
            for n in BASE_TD[part]:
                m = n.replace("rnr_trk_dst__", f"rnr_{v}__")
                out[m] = np.asarray(f[m][o], np.float64)
        log(f"  {v} {cols}: {time.time() - t0:,.0f}s")
    return ref[0], ref[1], out


def features():
    import duckdb
    import pandas as pd
    global CAPS
    con = duckdb.connect(str(H.DB), read_only=True)
    CAPS = frozenset(canonical.supplied(con))
    t0 = time.time()
    con.execute(f"CREATE TEMP TABLE bench AS {H.BM.RACES}")
    ids = [r[0] for r in con.execute("SELECT race_id FROM bench").fetchall()]
    ev, rn = make_views(con, "canon.event", "meas.feat")
    d = con.execute("""SELECT d20, count(DISTINCT distance_m) AS n_m, string_agg(DISTINCT distance_m::INT::VARCHAR, ' ')
                       AS metres, count(*) AS races FROM (SELECT DISTINCT race_id, distance_m, d20 FROM rn
                       WHERE race_kind = 'race' AND race_date >= DATE '2017-01-01') GROUP BY d20 HAVING count(*) > 2000
                       ORDER BY d20""").fetchall()
    print("20 m bins with more than 2,000 races, 2017-2019:")
    for r in d:
        print(f"  {r[0]:5d}: {r[3]:7,} races, metres {r[2]}")
    r, n, out = compute(con, ev, rn, ids)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"race_id": r, "runner_id": n, **{k: v.astype(np.float32) for k, v in out.items()}}).to_parquet(
        OUT / "cols.parquet", index=False)
    con.execute(f"CREATE TEMP TABLE gc AS SELECT * FROM read_parquet('{(OUT / 'cols.parquet').as_posix()}')")
    for part, tbl in (("hist", "hist_rnr"), ("speed", "hist_speed_par")):
        for nm in BASE_TD[part]:
            m = nm.replace("rnr_trk_dst__", "rnr_td0__")
            x = con.execute(f"""SELECT max(abs(g.{m} - f.{nm})), count(*) FILTER ((g.{m} IS NULL) <> (f.{nm} IS NULL))
                                FROM gc g JOIN feat.{tbl} f USING (race_id, runner_id)""").fetchone()
            print(f"  td0 vs store {nm}: max |diff| {x[0]:.2e}, NULL mismatches {x[1]}")
    print(f"{len(r):,} rows ({time.time() - t0:,.0f}s); coverage:",
          json.dumps({k: round(float(np.mean(~np.isnan(v))), 3) for k, v in out.items()}))


def asat_check(race_ids=(450338, 597291)):
    import duckdb
    global CAPS
    con = duckdb.connect(str(H.DB), read_only=True)
    con.execute(f"ATTACH '{Path(config.SRC_DB).as_posix()}' AS src (READ_ONLY)")   # the market views (asat.full_inputs)
    CAPS = frozenset(canonical.supplied(con))

    def fn(con, inp, rids):
        ev, rn = make_views(con, inp.events, inp.runs, tag="_a")
        r, n, out = compute(con, ev, rn, list(rids), log=lambda *_: None)
        names = sorted(out)
        return [(int(r[i]), int(n[i]), *[None if out[k][i] != out[k][i] else round(float(out[k][i]), 9) for k in names])
                for i in range(len(r))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", list(race_ids), runs="meas.feat")
    print(f"as-at: {len(race_ids)} races, {len(bad)} mismatches ({time.time() - t0:,.0f}s)")
    for rid, f, t in bad:
        print(" ", rid, f[:2], t[:2])


def cells():
    c = H.columns(OUT)
    base = c["base"] + c["ports"]
    out = {"BASE": base, "TD1": [n for n in base if n not in BASE_COLS] + _names("td1")}
    for v in ("d0", "d1", "d2", "d3"):
        out[v.upper()] = base + _names(v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("features", "asat", "panel", "run", "summary"))
    ap.add_argument("--cells", nargs="+", default=list(CELLS))
    ap.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()
    if a.cmd == "features":
        features()
    elif a.cmd == "asat":
        asat_check()
    elif a.cmd == "panel":
        H.panel(OUT, OUT / "cols.parquet", must_have=BASE_COLS)
        H.write_cells(OUT, cells())
    elif a.cmd == "run":
        H.run(OUT, a.cells, a.seeds, a.workers, a.threads)
    else:
        H.summary(OUT, a.cells, a.seeds, "BASE")


if __name__ == "__main__":
    main()
