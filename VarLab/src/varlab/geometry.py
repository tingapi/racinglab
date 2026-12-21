"""Track geometry (docs/VARIABLE_NOTES.md "Geometry"): lap length per track and period, and per race the distance its
away time covers, laps, bends, distance band, lap-length band and hare side.

Timing (found 2026-12-12): GBGB's away time (`early_time_s`) is clocked when the runners pass the finish line one lap
before the finish, so it covers x = distance - lap, and the last section is exactly one lap. Races shorter than a lap
have no away time. Across a track's distances the median away time follows one start-up curve, t = a + x / v
(a about 0.9 s, v about 17 m/s), so each track's lap can be fitted from its away times: t_d = b_track + d / v with a
common v, and lap = (a - b_track) * v, a taken from tracks whose published lap (DBLab G1) is known.

Lap used: the published figure where it is within LAP_TOL_M of the fitted one, else the fitted one (`lap_source`).
These are physical track constants, fitted once from all years' away times (not form; DECISIONS 2026-12-12).
Without away times or published geometry (e.g. the synthetic trots source) the geometry is NULL.

Tables: geo.period (track x period), geo.race (one row per race: lap, x_early_m, laps, n_bends, bands, hare,
run to the first bend).
"""
import numpy as np

LAP_TOL_M = 5.0
MIN_RACES = 200          # races per track x period x distance used in the fit
DIST_BANDS = (("sprint", 1.0), ("standard", 1.35), ("middle", 1.7), ("stayer", 1e9))   # by laps = distance / lap
LAP_BANDS = (("tight", 360.0), ("medium", 420.0), ("big", 1e9))                       # by lap length (m)


def has_published(con):
    """DBLab's curated geometry (DATA_NOTES G1-G3, contract 2.1 on): track shape, track x distance and the hare."""
    return con.execute("""SELECT count(*) FROM information_schema.tables WHERE table_catalog = 'src'
                          AND table_schema = 'model'
                          AND table_name IN ('track_geometry', 'track_distance', 'track_hare')""").fetchone()[0] == 3


def _race_periods_sql(events, pub):
    """One row per race of `events`: race_id, venue_id, distance_m, race_date, period and published fields."""
    if pub:
        return f"""SELECT e.race_id, e.venue_id, e.distance_m, e.race_date, g.valid_from AS period,
                          g.circumference_m AS lap_pub, h.hare_side AS hare, g.run_to_first_bend_m AS rtfb_track,
                          d.n_bends AS n_bends_pub, d.run_to_first_bend_m AS rtfb_dist
                   FROM (SELECT DISTINCT race_id, venue_id, distance_m, race_date FROM {events}) e
                   LEFT JOIN src.model.track_geometry g ON g.track_id = e.venue_id
                        AND e.race_date BETWEEN g.valid_from AND coalesce(g.valid_to, DATE '9999-12-31')
                   LEFT JOIN src.model.track_distance d ON d.track_id = e.venue_id AND d.distance_m = e.distance_m
                        AND e.race_date BETWEEN d.valid_from AND coalesce(d.valid_to, DATE '9999-12-31')
                   LEFT JOIN src.model.track_hare h ON h.track_id = e.venue_id
                        AND e.race_date BETWEEN h.valid_from AND coalesce(h.valid_to, DATE '9999-12-31')"""
    return f"""SELECT race_id, venue_id, distance_m, race_date, NULL::DATE AS period, NULL::DOUBLE AS lap_pub,
                      NULL::VARCHAR AS hare, NULL::DOUBLE AS rtfb_track, NULL::INTEGER AS n_bends_pub,
                      NULL::DOUBLE AS rtfb_dist
               FROM (SELECT DISTINCT race_id, venue_id, distance_m, race_date FROM {events})"""


def fit_laps(con, runs="meas.run", events="canon.event"):
    """[(venue_id, period, lap_pub, lap_fit, n_distances)] per track x period with enough away times, and (a, v)."""
    pub = has_published(con)
    rows = con.execute(f"""
        WITH rp AS ({_race_periods_sql(events, pub)}),
             r AS (SELECT DISTINCT race_id, med_early_s FROM {runs}
                   WHERE race_kind = 'race' AND med_early_s IS NOT NULL AND med_early_s < 0.5 * med_time_s)
        SELECT rp.venue_id, rp.period, any_value(rp.lap_pub), rp.distance_m, count(*), median(r.med_early_s)
        FROM r JOIN rp USING (race_id) GROUP BY rp.venue_id, rp.period, rp.distance_m
        HAVING count(*) >= {MIN_RACES}""").fetchall()
    groups = sorted({(r[0], r[1]) for r in rows}, key=repr)
    if not groups:
        return [], (np.nan, np.nan)
    gi = {g: i for i, g in enumerate(groups)}
    A = np.zeros((len(rows), len(groups) + 1))
    y = np.array([r[5] for r in rows], float)
    w = np.sqrt(np.array([r[4] for r in rows], float))
    for i, r in enumerate(rows):
        A[i, gi[(r[0], r[1])]] = 1.0
        A[i, -1] = r[3]
    sol = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
    s, b = sol[-1], sol[:-1]
    lap_pub = {(r[0], r[1]): r[2] for r in rows}
    a_est = [b[gi[g]] + lp * s for g, lp in lap_pub.items() if lp is not None]
    a = float(np.median(a_est)) if a_est else 0.94
    v = 1.0 / s
    out = [(g[0], g[1], lap_pub[g], float((a - b[gi[g]]) * v), sum(1 for r in rows if (r[0], r[1]) == g))
           for g in groups]
    return out, (a, float(v))


def _band(col, bands):
    return "CASE " + " ".join(f"WHEN {col} < {hi} THEN '{n}'" for n, hi in bands) + " END"


def build(con, runs="meas.run", events="canon.event", log=print):
    """Create geo.period and geo.race."""
    pub = has_published(con)
    fits, (a, v) = fit_laps(con, runs, events)
    con.execute("CREATE SCHEMA IF NOT EXISTS geo")
    con.execute("""CREATE OR REPLACE TABLE geo.period (venue_id BIGINT, period DATE, lap_pub DOUBLE, lap_fit DOUBLE,
                   n_distances INTEGER, lap_m DOUBLE, lap_source VARCHAR)""")
    rows = []
    for venue, period, lp, lf, nd in fits:
        if lp is not None and abs(lp - lf) <= LAP_TOL_M:
            used, src = lp, "published"
        else:
            used, src = lf, ("fitted, published differs" if lp is not None else "fitted")
        rows.append((venue, period, lp, lf, nd, used, src))
    if rows:
        con.executemany("INSERT INTO geo.period VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    # published laps for periods without enough away times (e.g. sprint-only periods)
    if pub:
        con.execute(f"""INSERT INTO geo.period
            SELECT DISTINCT rp.venue_id, rp.period, rp.lap_pub, NULL, 0, rp.lap_pub, 'published, not fitted'
            FROM ({_race_periods_sql(events, pub)}) rp
            WHERE rp.lap_pub IS NOT NULL AND NOT EXISTS (SELECT 1 FROM geo.period q
                  WHERE q.venue_id = rp.venue_id AND q.period IS NOT DISTINCT FROM rp.period)""")
    con.execute(f"""
        CREATE OR REPLACE TABLE geo.race AS
        WITH rp AS ({_race_periods_sql(events, pub)}),
             j AS (SELECT rp.*, p.lap_m, p.lap_source FROM rp LEFT JOIN geo.period p
                   ON p.venue_id = rp.venue_id AND p.period IS NOT DISTINCT FROM rp.period)
        SELECT race_id, lap_m, lap_source,
               CASE WHEN distance_m > lap_m THEN distance_m - lap_m END AS x_early_m,
               distance_m / lap_m AS laps,
               coalesce(n_bends_pub, floor(4 * distance_m / lap_m)::INTEGER) AS n_bends,
               {_band('distance_m / lap_m', DIST_BANDS)} AS dist_band,
               {_band('lap_m', LAP_BANDS)} AS lap_band,
               hare, coalesce(rtfb_dist, rtfb_track) AS run_to_bend_m
        FROM j""")
    con.execute("CREATE OR REPLACE TABLE geo.fit AS SELECT ?::DOUBLE AS start_lag_s, ?::DOUBLE AS cruise_mps",
                [None if np.isnan(a) else a, None if np.isnan(v) else v])
    n = con.execute("SELECT count(*), count(lap_m) FROM geo.race").fetchone()
    log(f"geo.race: {n[0]:,} races, {n[1]:,} with a lap length; geo.period {len(rows)} fitted "
        f"(start lag {a:.2f} s, cruise {v:.2f} m/s)")
    return n
