"""Grade groupings (docs/PLAN_GROUPS.md, part a): is A1 at one track A1 at another, and does a bespoke grade from the
line-up do better than the official grades?

Each variant key rebuilds the 8 `rnr_grd__*` columns of the step-6 base (E1's hist_rnr machinery: same measures,
decays, shrinkage toward the runner key) plus two flags (last race in the same group; first race in the group), and
the cell swaps them for the base's 8. G0 is the current key recomputed (the control; checked against the store).
  g0  grade_raw across tracks (now)        g1  track x grade_raw       g2  grade letter       g3  track x letter
  g4  E13's level (cc__grd_level of the race) in 8 bins
  g5  bespoke grade: the line-up's strength (mean pre-race E9 rating, bys__mu, of the runners that took part with
      at least one earlier run; NULL with fewer than 3) in 8 bins; g5b the same in 16
Bin cut-points: quantiles over the races of 2015-2016. G5P adds continuous strength columns (bsp__*). SWAP_BESPOKE
(first run as NOGRADE) drops every official-grade column of the base (the 8 rnr_grd, E13's grade levels, steps, track
level, to / from open, open type) and puts g5 + bsp__* in their place; DROP_OFFICIAL drops them with nothing in their
place. Race type (handicap, hurdle, inter-track) stays in both.
As-at: history is E1's stream (days < D); a race's group comes from what is declared (grade, track) or known before
it (E13's level and E9's ratings are as-at in their own harnesses). Checked by asat.check on sample races (`asat`).

  python -u tools/groups/grades.py features            # outputs/reports/groups/grades/cols.parquet
  python -u tools/groups/grades.py asat
  python -u tools/groups/grades.py panel | run [--cells ...] | summary
"""
import argparse
import importlib.util
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from varlab import asat, canonical  # noqa: E402
from varlab.features import e1  # noqa: E402

_s = importlib.util.spec_from_file_location("benchmark", ROOT / "tools" / "benchmark" / "benchmark.py")
BM = importlib.util.module_from_spec(_s)
_s.loader.exec_module(BM)

OUT = ROOT / "outputs" / "reports" / "groups" / "grades"
DB = ROOT / "outputs" / "varlab.duckdb"
PORT_TABLES = ("age_rnr", "pace_rank", "pace_hl7", "beh_trn", "beh_rnr", "vsm_scope")
FIT_FROM, FIT_TO = "2015-01-01", "2016-12-31"
HIST_TO = "2020-01-01"                     # history never needs 2020+ (held out)
TOOK_PART = "('ran', 'dnf', 'disqualified')"
VARIANTS = {"g0": "grade_raw", "g1": "grd_trk", "g2": "grd_let", "g3": "grd_trklet", "g4": "lvl8", "g5": "bsp8",
            "g5b": "bsp16"}
MEAS = ("run", "behind_s", "late_rel", "nfp", "slow", "time_rel", "top3", "win")
DECAYS = ("hl30d", "hl120d", "all", "hl4r")
BASE_GRD = ["rnr_grd__behind_s__mean__hl4r", "rnr_grd__late_rel__mean__hl4r", "rnr_grd__nfp__mean__hl120d",
            "rnr_grd__slow__mean__hl30d", "rnr_grd__time_rel__mean__hl30d", "rnr_grd__time_rel__mean__hl4r",
            "rnr_grd__top3__mean__hl4r", "rnr_grd__win__mean__all"]
OFFICIAL = BASE_GRD + ["cc__grd_level", "cc__grd_level_n", "cc__grd_step", "cc__grd_step3", "cc__grd_num_step",
                       "cc__grd_rise", "cc__grd_drop", "cc__rating_vs_grade", "cc__track_level", "cc__track_step",
                       "cc__to_open", "cc__from_open", "cc__type_open"]
CELLS = ("G0", "G1", "G2", "G3", "G4", "G5", "G5B", "G5P", "SWAP_BESPOKE", "DROP_OFFICIAL")
FITS = [("panel", 2017, (2018, 2019)), ("panel", 2018, (2017, 2019)), ("panel", 2019, (2017, 2018)),
        ("wf", 2018, (2017,))]                                   # wf 2019 = panel 2019


def _var_names(v):
    return [n.replace("rnr_grd__", f"rnr_{v}__") for n in BASE_GRD] + [f"{v}__same_last", f"{v}__first"]


BSP = ["bsp__s", "bsp__rating_vs", "bsp__step", "bsp__vs_usual", "bsp__rise", "bsp__drop"]


# ---- the race groups ----

def cutpoints(con, nbins):
    """Race-level cut-points of E13's level and the line-up strength, fitted on 2015-2016 races (constants)."""
    q = [i / nbins for i in range(1, nbins)]
    lv = con.execute(f"""SELECT quantile_cont(l, {q}) FROM (
        SELECT race_id, any_value(f.cc__grd_level) AS l FROM feat.circumstance f JOIN canon.event e USING (race_id, runner_id)
        WHERE e.race_date BETWEEN DATE '{FIT_FROM}' AND DATE '{FIT_TO}' AND e.race_kind = 'race' GROUP BY race_id)
        WHERE l IS NOT NULL""").fetchone()[0]
    st = con.execute(f"""SELECT quantile_cont(s, {q}) FROM ({_strength_sql('canon.event')})
        WHERE race_date BETWEEN DATE '{FIT_FROM}' AND DATE '{FIT_TO}' AND s IS NOT NULL""").fetchone()[0]
    return lv, st


def _strength_sql(events):
    """Per race: the mean pre-race E9 rating of the runners that took part (canon.event rows; entry_status is a
    result, blanked for the race being predicted) and had raced or trialled before."""
    return f"""SELECT e.race_id, any_value(e.race_date) AS race_date,
                      CASE WHEN count(*) FILTER (b.bys__n_runs > 0) >= 3
                           THEN avg(b.bys__mu) FILTER (b.bys__n_runs > 0) END AS s
               FROM {events} e JOIN feat.bayes_speed b USING (race_id, runner_id)
               WHERE e.race_kind = 'race' GROUP BY e.race_id"""   # canon.event holds the field only (Q0)


def _bin(col, cuts):
    return f"CASE WHEN {col} IS NULL THEN NULL ELSE " + " + ".join(f"({col} > {c})::INT" for c in cuts) + " END"


def make_views(con, events, runs, cuts, tag=""):
    """Temp views ev{tag} (events + race groups) and rn{tag} (runs + race groups) for E1, and rk{tag} (per race)."""
    lv8, st8, st16 = cuts["lv8"], cuts["st8"], cuts["st16"]
    con.execute(f"""CREATE OR REPLACE TEMP TABLE rk{tag} AS
        WITH g AS (SELECT race_id, any_value(venue_id) AS venue_id, any_value(grade_raw) AS grade_raw
                   FROM {events} WHERE race_kind = 'race' GROUP BY race_id),
             l AS (SELECT race_id, any_value(cc__grd_level) AS lvl FROM feat.circumstance
                   WHERE race_id IN (SELECT race_id FROM g) GROUP BY race_id),
             s AS ({_strength_sql(events)})
        SELECT g.race_id,
               CASE WHEN g.grade_raw <> '' THEN g.venue_id::VARCHAR || ':' || g.grade_raw END AS grd_trk,
               nullif(regexp_extract(g.grade_raw, '^[A-Z]+'), '') AS grd_let,
               CASE WHEN regexp_extract(g.grade_raw, '^[A-Z]+') <> ''
                    THEN g.venue_id::VARCHAR || ':' || regexp_extract(g.grade_raw, '^[A-Z]+') END AS grd_trklet,
               {_bin('l.lvl', lv8)} AS lvl8, s.s AS bsp_s, {_bin('s.s', st8)} AS bsp8, {_bin('s.s', st16)} AS bsp16
        FROM g LEFT JOIN l USING (race_id) LEFT JOIN s USING (race_id)""")
    con.execute(f"CREATE OR REPLACE TEMP VIEW ev{tag} AS SELECT e.*, r.* EXCLUDE (race_id) "
                f"FROM {events} e LEFT JOIN rk{tag} r USING (race_id)")
    con.execute(f"CREATE OR REPLACE TEMP VIEW rn{tag} AS SELECT m.*, r.* EXCLUDE (race_id) "
                f"FROM {runs} m LEFT JOIN rk{tag} r USING (race_id) WHERE m.race_date < DATE '{HIST_TO}'")
    return f"ev{tag}", f"rn{tag}"


# ---- the features ----

def _group(v, col):
    return e1.Group(f"grp_{v}", "historic", e1.RNR, e1.RACE,
                    keys=(e1.Key("rnr", (e1.RNR,)), e1.Key(f"rnr_{v}", (e1.RNR, col), "rnr")),
                    measures=MEAS, decays=DECAYS, chunks=8)


def _flags(con, ev, rn, col, race_ids):
    """(race_id, runner_id) -> same_last (last race, an earlier day, in today's group), first (has raced on earlier
    days, never in today's group); NULL when today's group is unknown."""
    ids = f"AND t.race_id IN (SELECT race_id FROM {race_ids})" if race_ids else ""
    return con.execute(f"""
        WITH t AS (SELECT race_id, runner_id, (race_date - {e1.DAY0})::INTEGER AS day, {col} AS g FROM {ev} t
                   WHERE race_kind = 'race' {ids}),
             h AS (SELECT runner_id, (race_date - {e1.DAY0})::INTEGER AS day, arg_max({col}, event_seq) AS g
                   FROM {rn} WHERE race_kind = 'race' GROUP BY runner_id, race_date),
             hg AS (SELECT DISTINCT runner_id, {col} AS g, (race_date - {e1.DAY0})::INTEGER AS day FROM {rn}
                    WHERE race_kind = 'race' AND {col} IS NOT NULL)
        SELECT t.race_id, t.runner_id,
               CASE WHEN t.g IS NULL OR h.day IS NULL OR h.g IS NULL THEN NULL ELSE (h.g = t.g)::DOUBLE END AS same_last,
               CASE WHEN t.g IS NULL OR h.day IS NULL THEN NULL ELSE (hg.day IS NULL)::DOUBLE END AS first
        FROM t ASOF LEFT JOIN h ON t.runner_id = h.runner_id AND t.day > h.day
               ASOF LEFT JOIN hg ON t.runner_id = hg.runner_id AND t.g = hg.g AND t.day > hg.day
        ORDER BY t.race_id, t.runner_id""").fetchnumpy()


def _bsp(con, ev, rn, race_ids, prior):
    """Continuous line-up strength: today's, the dog's rating against it, the step from the last race (and in
    classes: rise / drop by 2+ of the 8), and against the dog's decayed usual (hl365d, E1 shrinkage to the prior)."""
    ids = f"AND t.race_id IN (SELECT race_id FROM {race_ids})" if race_ids else ""
    d = con.execute(f"""
        WITH t AS (SELECT t.race_id, t.runner_id, (t.race_date - {e1.DAY0})::INTEGER AS day, t.bsp_s, t.bsp8, b.bys__mu
                   FROM {ev} t LEFT JOIN feat.bayes_speed b USING (race_id, runner_id) WHERE t.race_kind = 'race' {ids}),
             h AS (SELECT runner_id, (race_date - {e1.DAY0})::INTEGER AS day, arg_max(bsp_s, event_seq) AS s,
                          arg_max(bsp8, event_seq) AS c
                   FROM {rn} WHERE race_kind = 'race' GROUP BY runner_id, race_date)
        SELECT t.race_id, t.runner_id, t.bsp_s AS s, t.bys__mu - t.bsp_s AS rating_vs, t.bsp_s - h.s AS step,
               (t.bsp8 - h.c)::DOUBLE AS cstep
        FROM t ASOF LEFT JOIN h ON t.runner_id = h.runner_id AND t.day > h.day ORDER BY t.race_id, t.runner_id""").fetchnumpy()
    e1.MEASURES["bsp_s"] = ("bsp_s", ())
    e1.PRIORS["bsp_s"] = prior
    g = e1.Group("grp_bsp", "historic", e1.RNR, e1.RACE, keys=(e1.Key("rnr", (e1.RNR,)),),
                 measures=("run", "bsp_s"), decays=("hl365d",), chunks=8)
    ids_, f, _ = e1.compute_group(con, g, ev, rn, _ids(con, race_ids), CAPS)
    o = np.lexsort((ids_["runner_id"], ids_["race_id"]))
    assert (ids_["race_id"][o] == d["race_id"]).all() and (ids_["runner_id"][o] == d["runner_id"]).all()
    num = lambda a: np.asarray(a.filled(np.nan) if np.ma.isMaskedArray(a) else a, np.float64)   # noqa: E731
    cs = num(d["cstep"])
    return d["race_id"], d["runner_id"], {
        "bsp__s": num(d["s"]), "bsp__rating_vs": num(d["rating_vs"]), "bsp__step": num(d["step"]),
        "bsp__vs_usual": num(d["s"]) - f["rnr__bsp_s__mean__hl365d"][o],
        "bsp__rise": np.where(np.isnan(cs), np.nan, (cs >= 2).astype(float)),
        "bsp__drop": np.where(np.isnan(cs), np.nan, (cs <= -2).astype(float))}


CAPS = frozenset()


def _ids(con, race_ids):
    return None if race_ids is None else [r[0] for r in con.execute(f"SELECT race_id FROM {race_ids}").fetchall()]


def compute(con, ev, rn, race_ids, prior, variants=VARIANTS, log=print):
    """All variant columns for the race entries of ev (race_ids: a table of race ids, or None for all)."""
    rid = _ids(con, race_ids)
    out, ref = {}, None
    for v, col in variants.items():
        t0 = time.time()
        ids, f, _ = e1.compute_group(con, _group(v, col), ev, rn, rid, CAPS)
        o = np.lexsort((ids["runner_id"], ids["race_id"]))
        if ref is None:
            ref = (ids["race_id"][o], ids["runner_id"][o])
        assert (ids["race_id"][o] == ref[0]).all() and (ids["runner_id"][o] == ref[1]).all()
        for n in BASE_GRD:
            out[n.replace("rnr_grd__", f"rnr_{v}__")] = np.asarray(f[n.replace("rnr_grd__", f"rnr_{v}__")][o], np.float64)
        fl = _flags(con, ev, rn, col, race_ids)
        assert (fl["race_id"] == ref[0]).all() and (fl["runner_id"] == ref[1]).all()
        for k in ("same_last", "first"):
            a = fl[k]
            out[f"{v}__{k}"] = np.asarray(a.filled(np.nan) if np.ma.isMaskedArray(a) else a, np.float64)
        log(f"  {v} ({col}): {time.time() - t0:,.0f}s")
    r, n, b = _bsp(con, ev, rn, race_ids, prior)
    assert (r == ref[0]).all() and (n == ref[1]).all()
    out.update(b)
    return ref[0], ref[1], out


def _setup(con):
    global CAPS
    CAPS = frozenset(canonical.supplied(con))
    lv8, st8 = cutpoints(con, 8)
    _, st16 = cutpoints(con, 16)
    prior = con.execute(f"""SELECT avg(s) FROM ({_strength_sql('canon.event')})
                            WHERE race_date BETWEEN DATE '{FIT_FROM}' AND DATE '{FIT_TO}'""").fetchone()[0]
    return {"lv8": lv8, "st8": st8, "st16": st16}, prior


def features():
    import duckdb
    import pandas as pd
    con = duckdb.connect(str(DB), read_only=True)
    t0 = time.time()
    cuts, prior = _setup(con)
    print("cut-points:", json.dumps({k: [round(x, 4) for x in v] for k, v in cuts.items()}), f"prior {prior:.4f}", flush=True)
    con.execute(f"CREATE TEMP TABLE bench AS {BM.RACES}")
    con.execute("CREATE TEMP TABLE bench_ids AS SELECT race_id FROM bench")
    ev, rn = make_views(con, "canon.event", "meas.feat", cuts)
    r, n, out = compute(con, ev, rn, "bench_ids", prior)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"race_id": r, "runner_id": n, **{k: v.astype(np.float32) for k, v in out.items()}}).to_parquet(
        OUT / "cols.parquet", index=False)
    (OUT / "cuts.json").write_text(json.dumps({**cuts, "prior": prior}, indent=1), newline="\n")
    # the control against the store: g0 must equal feat.hist_rnr's rnr_grd columns
    con.execute(f"CREATE TEMP TABLE g0 AS SELECT * FROM read_parquet('{(OUT / 'cols.parquet').as_posix()}')")
    for nm in BASE_GRD:
        d = con.execute(f"""SELECT max(abs(g.{nm.replace('rnr_grd__', 'rnr_g0__')} - f.{nm})),
                                   count(*) FILTER ((g.{nm.replace('rnr_grd__', 'rnr_g0__')} IS NULL) <> (f.{nm} IS NULL))
                            FROM g0 g JOIN feat.hist_rnr f USING (race_id, runner_id)""").fetchone()
        print(f"  g0 vs store {nm}: max |diff| {d[0]:.2e}, NULL mismatches {d[1]}")
    cov = {k: float(np.mean(~np.isnan(v))) for k, v in out.items()}
    print(f"{len(r):,} rows ({time.time() - t0:,.0f}s); coverage:", json.dumps({k: round(c, 3) for k, c in cov.items()}))


def asat_check(race_ids=(450338, 597291)):
    """asat.check over sample benchmark races: every variant column on full vs truncated inputs."""
    import duckdb
    from varlab import config
    con = duckdb.connect(str(DB), read_only=True)
    con.execute(f"ATTACH '{Path(config.SRC_DB).as_posix()}' AS src (READ_ONLY)")   # the market views (asat.full_inputs)
    cuts, prior = _setup(con)

    def fn(con, inp, rids):
        con.execute(f"CREATE OR REPLACE TEMP TABLE ids AS SELECT unnest({list(rids)}) AS race_id")
        ev, rn = make_views(con, inp.events, inp.runs, cuts, tag="_a")
        r, n, out = compute(con, ev, rn, "ids", prior, log=lambda *_: None)
        names = sorted(out)
        return [(int(r[i]), int(n[i]), *[None if out[k][i] != out[k][i] else round(float(out[k][i]), 9) for k in names])
                for i in range(len(r))]
    t0 = time.time()
    bad = asat.check(con, fn, "canon.event", list(race_ids), runs="meas.feat")
    print(f"as-at: {len(race_ids)} races, {len(bad)} mismatches ({time.time() - t0:,.0f}s)")
    for rid, f, t in bad:
        print(" ", rid, f[:2], t[:2])


# ---- panel and fits (as tools/weight_ports/check.py) ----

def panel():
    import duckdb
    t0 = time.time()
    con = duckdb.connect(str(DB), read_only=True)
    S = BM.column_sets(con)
    P = BM.build_panel(con, S)
    base = [n for n, _, _ in BM.step_columns(S, 6, "lgbm")]
    assert all(n in base for n in OFFICIAL), [n for n in OFFICIAL if n not in base]
    cols, names, groups = [P["X"][:, P["col"][n]] for n in base], list(base), {}
    for t in PORT_TABLES:
        ns = [r[0] for r in con.execute("SELECT name FROM feat.catalog WHERE tbl = ? ORDER BY name", [t]).fetchall()]
        d = con.execute(f"SELECT {', '.join(f'f.{chr(34)}{n}{chr(34)}' for n in ns)} FROM k "
                        f"LEFT JOIN feat.{t} f USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
        for n in ns:
            v = d[n]
            cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
            names.append(n)
            groups.setdefault("PORTS", []).append(n)
    assert len(groups["PORTS"]) == 71
    con.execute(f"CREATE TEMP TABLE gc AS SELECT * FROM read_parquet('{(OUT / 'cols.parquet').as_posix()}')")
    extra = [c for c in con.execute("SELECT * FROM gc LIMIT 0").fetchnumpy() if c not in ("race_id", "runner_id")]
    d = con.execute(f"SELECT {', '.join(f'g.{chr(34)}{c}{chr(34)}' for c in extra)}, g.race_id IS NULL AS miss FROM k "
                    f"LEFT JOIN gc g USING (race_id, runner_id) ORDER BY k.i").fetchnumpy()
    assert not np.asarray(d["miss"]).any()
    for c in extra:
        v = d[c]
        cols.append(np.asarray(v.filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float32))
        names.append(c)
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "X.npy", np.column_stack(cols))
    np.savez(OUT / "meta.npz", race=P["race"], runner=P["runner"], year=P["year"], won=P["won"])
    (OUT / "columns.json").write_text(json.dumps({"base": base, "names": names, "groups": groups}, indent=0),
                                      newline="\n")
    print(f"{len(P['race']):,} rows, {len(base)} base + 71 ports + {len(extra)} variant columns ({time.time() - t0:,.0f}s)")


def cell_columns(c, cell):
    base = c["base"] + c["groups"]["PORTS"]
    if cell == "SWAP_BESPOKE":            # was NOGRADE (renamed 2026-12-28: it swaps, it does not only remove)
        return [n for n in base if n not in OFFICIAL] + _var_names("g5") + BSP
    if cell == "DROP_OFFICIAL":           # the official-grade columns removed, nothing in their place
        return [n for n in base if n not in OFFICIAL]
    v = {"G5B": "g5b", "G5P": "g5"}.get(cell, cell.lower())
    return [n for n in base if n not in BASE_GRD] + _var_names(v) + (BSP if cell == "G5P" else [])


def _load():
    m = np.load(OUT / "meta.npz")
    c = json.loads((OUT / "columns.json").read_text())
    return {"X": np.load(OUT / "X.npy", mmap_mode="r"), "col": {n: j for j, n in enumerate(c["names"])},
            "race": m["race"], "runner": m["runner"], "year": m["year"], "won": m["won"]}, c


def _sfx(seed):
    return "" if seed == 0 else f"__s{seed}"


def _fit(job):
    cell, scheme, year, train, threads, seed = job
    BM.LGB["seed"] = seed                  # LightGBM's bagging and column sampling; the validation draw stays fixed
    P, c = _load()
    cols = [(n, None, None) for n in cell_columns(c, cell)]
    t0 = time.time()
    r = BM.fit_lgbm(P, cols, list(train), year, threads)
    (OUT / "ll").mkdir(exist_ok=True)
    np.save(OUT / "ll" / f"{cell}__{scheme}_{year}{_sfx(seed)}.npy", np.column_stack([r["race_id"], r["ll"]]))
    return cell, scheme, year, float(np.mean(r["ll"])), r["best_iteration"], len(cols), time.time() - t0


def run(cells, workers, threads, seeds=(0,)):
    jobs = [(c, s, y, tr, threads, sd) for sd in seeds for c in cells for s, y, tr in FITS
            if not (OUT / "ll" / f"{c}__{s}_{y}{_sfx(sd)}.npy").exists()]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for cell, s, y, ll, it, nc, sec in ex.map(_fit, jobs):
            print(f"{time.time() - t0:7,.0f}s  {cell:8s} {s} {y}  mean ll {ll:.5f}  {nc} cols  {it} rounds  ({sec:,.0f}s)",
                  flush=True)


def seeds_summary(cells, seeds, control="G0"):
    """Gains vs the control with each race's log-likelihood averaged over the seeds; also per seed."""
    res = {}
    for scheme, years in (("panel", (2017, 2018, 2019)), ("wf", (2018, 2019))):
        tag = lambda y: f"{'wf' if scheme == 'wf' and y == 2018 else 'panel'}_{y}"   # noqa: E731
        ld = lambda cell, y, sd: np.load(OUT / "ll" / f"{cell}__{tag(y)}{_sfx(sd)}.npy")   # noqa: E731
        for cell in cells:
            if cell == control:
                continue
            g_all, by, per = [], {}, {sd: [] for sd in seeds}
            for y in years:
                a = [ld(control, y, sd) for sd in seeds]
                b = [ld(cell, y, sd) for sd in seeds]
                assert all((x[:, 0] == a[0][:, 0]).all() for x in a + b)
                for sd, x, z in zip(seeds, a, b):
                    per[sd].append(z[:, 1] - x[:, 1])
                g = np.mean([z[:, 1] for z in b], 0) - np.mean([x[:, 1] for x in a], 0)
                by[y] = float(g.mean())
                g_all.append(g)
            g = np.concatenate(g_all)
            se = float(g.std(ddof=1) / np.sqrt(len(g)))
            ps = {sd: float(np.concatenate(v).mean()) for sd, v in per.items()}
            res[f"{cell}__{scheme}"] = {"gain": float(g.mean()), "se": se, "years": by, "per_seed": ps, "races": len(g)}
            print(f"{cell:8s} {scheme:5s} vs {control}, mean of {len(seeds)} seeds: {g.mean():+.5f} (se {se:.5f}, "
                  f"{g.mean() - 1.96 * se:+.5f} .. {g.mean() + 1.96 * se:+.5f})  "
                  + "  ".join(f"{y} {by[y]:+.5f}" for y in years) + "   seeds " + " ".join(f"{v:+.5f}" for v in ps.values()))
    (OUT / "results_seeds.json").write_text(json.dumps(res, indent=1), newline="\n")


def summary(control="G0"):
    res, rows = {}, []
    for scheme, years in (("panel", (2017, 2018, 2019)), ("wf", (2018, 2019))):
        tag = lambda y: f"{'wf' if scheme == 'wf' and y == 2018 else 'panel'}_{y}"   # noqa: E731
        if not all((OUT / "ll" / f"{control}__{tag(y)}.npy").exists() for y in years):
            continue
        base = {y: np.load(OUT / "ll" / f"{control}__{tag(y)}.npy") for y in years}
        for cell in CELLS:
            if cell == control or not all((OUT / "ll" / f"{cell}__{tag(y)}.npy").exists() for y in years):
                continue
            g_all, by = [], {}
            for y in years:
                a, b = base[y], np.load(OUT / "ll" / f"{cell}__{tag(y)}.npy")
                assert (a[:, 0] == b[:, 0]).all()
                g = b[:, 1] - a[:, 1]
                by[y] = float(g.mean())
                g_all.append(g)
            g = np.concatenate(g_all)
            se = float(g.std(ddof=1) / np.sqrt(len(g)))
            res[f"{cell}__{scheme}"] = {"gain": float(g.mean()), "se": se, "years": by, "races": len(g)}
            rows.append(f"{cell},{scheme},{g.mean():+.6f},{se:.6f}," + ",".join(f"{y}:{by[y]:+.6f}" for y in years))
            print(f"{cell:8s} {scheme:5s} vs {control}: {g.mean():+.5f} (se {se:.5f}, {g.mean() - 1.96 * se:+.5f} .. "
                  f"{g.mean() + 1.96 * se:+.5f})  " + "  ".join(f"{y} {by[y]:+.5f}" for y in years))
    (OUT / "results.json").write_text(json.dumps(res, indent=1), newline="\n")
    (OUT / "results.csv").write_text("cell,scheme,gain,se,years\n" + "\n".join(rows) + "\n", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("features", "asat", "panel", "run", "summary", "seeds"))
    ap.add_argument("--seeds", nargs="+", type=int, default=[0])
    ap.add_argument("--cells", nargs="+", default=list(CELLS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()
    {"features": features, "asat": asat_check, "panel": panel, "summary": summary,
     "run": lambda: run(a.cells, a.workers, a.threads, a.seeds),
     "seeds": lambda: seeds_summary(a.cells, a.seeds)}[a.cmd]()


if __name__ == "__main__":
    main()
