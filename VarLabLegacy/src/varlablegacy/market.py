# Forked from VarLab/src/varlab/market.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
"""Exchange market data (DATA_NOTES B5-B8) under the two as-at rules (VarLab's, adopted here: docs/DECISIONS.md).

This is the only module that reads DBLab's exchange views (src.model.bf_*); contract.py only checks them.
It is part of the dblab_gbgb source's 'exchange' capability: runners join on canon.event.runner_id = dog_id.

1. Past races: every point (including 'off') of races with race_date < the target race's date.
   Nothing from the same day.
2. The current race: only snapshots at or before the decision point, a lead of L seconds before the
   advertised off (L in config.BF_POINTS):  point in the allowed set AND offset_s <= -L AND loop_secs >= L.
   Never 'off', and never model.race_bf (its off flags and counts come from the whole log).

Each function creates TEMP views and returns their names as a dict:
  price  -> model.bf_price    (one row per runner, exchange, market, point)
  market -> model.bf_market   (one row per race, exchange, market, point: matched, valid, in_play)
  exacta -> model.bf_exacta   (one row per race, point, trap pair)
  race   -> model.race_bf     (one row per race; past races only)
"""
import datetime as dt

from . import config

SNAPSHOT_VIEWS = {"price": "bf_price", "market": "bf_market", "exacta": "bf_exacta"}
RACE_VIEW = "race_bf"


def allowed_points(lead_s):
    """Points of the current race usable at decision lead `lead_s` (seconds before the advertised off)."""
    if lead_s not in config.BF_POINTS.values():
        raise ValueError(f"lead {lead_s!r} s is not a snapshot point; use one of {sorted(config.BF_POINTS.values())}")
    return [p for p, s in config.BF_POINTS.items() if s >= lead_s]


def current_filter(lead_s):
    """SQL condition on a snapshot view: rows usable at decision lead `lead_s` (both the point and the loop)."""
    pts = ", ".join(f"'{p}'" for p in allowed_points(lead_s))
    return f"point IN ({pts}) AND offset_s <= {-int(lead_s)} AND loop_secs >= {int(lead_s)}"


def _ids(race_ids):
    ids = [int(r) for r in race_ids]
    return ", ".join(map(str, ids)) if ids else "NULL"


def _date(d):
    if not isinstance(d, dt.date):
        d = dt.date.fromisoformat(str(d))
    return f"DATE '{d.isoformat()}'"


def build_screen(con, out="qa.market"):
    """qa.market: the data-quality check of every snapshot of DBLab's price view (varlablegacy.quality.market_screen,
    VarLab docs/DATA_QUALITY.md M1, M2). Ported from VarLab f471289 (store 0.2)."""
    from . import quality
    return quality.market_screen(con, price=f"src.model.{SNAPSHOT_VIEWS['price']}", out=out)


def screened(con):
    """SQL condition on a price view aliased v: the snapshot passes the data-quality screen (qa.market). TRUE where
    qa.market is not built (synthetic tests). Ported from VarLab f471289 (store 0.2)."""
    has = con.execute("""SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'qa' AND table_name = 'market'
                         AND database_name = current_database()""").fetchone()[0]
    if not has:
        return "TRUE"
    return ("NOT EXISTS (SELECT 1 FROM qa.market q WHERE q.fail IS NOT NULL AND q.race_id = v.race_id "
            "AND q.exchange = v.exchange AND q.market = v.market AND q.point = v.point)")


def _make(con, prefix, snapshot_where, race_where):
    """Create {prefix}_<kind> temp views. *_where: list of OR-ed conditions; empty list -> no rows."""
    names = {}
    ok = screened(con)
    for kind, view in list(SNAPSHOT_VIEWS.items()) + [("race", RACE_VIEW)]:
        conds = race_where if kind == "race" else snapshot_where
        where = " OR ".join(f"({c})" for c in conds) if conds else "FALSE"
        if kind == "price":
            where = f"({where}) AND {ok}"
        name = f"{prefix}_{kind}"
        con.execute(f"CREATE OR REPLACE TEMP VIEW {name} AS SELECT * FROM src.model.{view} v WHERE {where}")
        names[kind] = name
    return names


def full(con, prefix="mkt_full"):
    """Everything, every point. Only for the 'full' side of the as-at harness, never for a feature."""
    return _make(con, prefix, ["TRUE"], ["TRUE"])


def past(con, before_date, prefix="mkt_past"):
    """Past races only: race_date < before_date, every point (rule 1)."""
    cond = f"race_date < {_date(before_date)}"
    return _make(con, prefix, [cond], [cond])


def current_race(con, lead_s, race_ids, prefix="mkt_cur"):
    """The given races' own snapshots at or before decision lead `lead_s` (rule 2). race view is empty."""
    return _make(con, prefix, [f"race_id IN ({_ids(race_ids)}) AND {current_filter(lead_s)}"], [])


def as_at(con, race_date, lead_s, race_ids, prefix="mkt_asat"):
    """What a feature for `race_ids` (all on `race_date`) may see: past races + the current race up to lead_s.
    lead_s None: past races only (no current-race market)."""
    snap = [f"race_date < {_date(race_date)}"]
    if lead_s is not None:
        snap.append(f"race_id IN ({_ids(race_ids)}) AND {current_filter(lead_s)}")
    return _make(con, prefix, snap, [f"race_date < {_date(race_date)}"])


SNAPSHOT_SQL = """
CREATE OR REPLACE TABLE {table} AS
WITH p AS (
    SELECT * FROM src.model.bf_price v WHERE point = '{point}' AND {cur} AND {ok}
), m AS (
    SELECT race_id, matched FROM src.model.bf_market
    WHERE exchange = 'BF' AND market = 'WIN' AND point = '{point}' AND {cur}
)
SELECT e.race_id, e.runner_id, e.race_date, e.start_pos AS trap, '{point}' AS point, {lead}::INTEGER AS lead_s,
       w.back0 AS bf_win_back0, w.back0_vol AS bf_win_back0_vol, w.lay0 AS bf_win_lay0, w.lay0_vol AS bf_win_lay0_vol,
       w.loop_secs AS bf_win_loop_secs, w.name_ok AS bf_name_ok,
       pl.back0 AS bf_place_back0, pl.back0_vol AS bf_place_back0_vol,
       pl.lay0 AS bf_place_lay0, pl.lay0_vol AS bf_place_lay0_vol,
       bd.back0 AS bd_win_back0, bd.lay0 AS bd_win_lay0,
       m.matched AS bf_win_matched
FROM {events} e
LEFT JOIN p w  ON w.race_id = e.race_id AND w.dog_id = e.runner_id AND w.exchange = 'BF' AND w.market = 'WIN'
LEFT JOIN p pl ON pl.race_id = e.race_id AND pl.dog_id = e.runner_id AND pl.exchange = 'BF' AND pl.market = 'PLACE'
LEFT JOIN p bd ON bd.race_id = e.race_id AND bd.dog_id = e.runner_id AND bd.exchange = 'BD' AND bd.market = 'WIN'
LEFT JOIN m ON m.race_id = e.race_id
WHERE e.race_kind = 'race'
ORDER BY e.event_seq, e.start_pos
"""


def point_at(lead_s):
    """The snapshot point exactly at decision lead `lead_s` (e.g. 60 -> 'm060')."""
    allowed_points(lead_s)
    return next(p for p, s in config.BF_POINTS.items() if s == lead_s)


def runner_snapshot(con, lead_s, table=None, events="canon.event", log=print):
    """Table (default canon.market_<point>): one row per runner of `events` (races only) with the current race's
    market exactly at decision lead `lead_s`: BF win and place best back/lay with volumes, Betdaq win best
    back/lay, the BF win market's matched total, and name_ok. NULL where not priced (DATA_NOTES B7: missing is
    not drifting)."""
    point = point_at(lead_s)
    table = table or f"canon.market_{point}"
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    con.execute(SNAPSHOT_SQL.format(table=table, point=point, lead=int(lead_s), events=events,
                                    cur=current_filter(lead_s), ok=screened(con)))
    n = con.execute(f"SELECT count(*), count(bf_win_back0) FROM {table}").fetchone()
    log(f"{table}: {n[0]:,} runner rows, {n[1]:,} with a Betfair win price at {point}")
    return table


def coverage(con, table):
    """Rows per year: runners, and share with a BF win / BF place / Betdaq win price."""
    return con.execute(f"""
        SELECT year(race_date) AS year, count(*) AS runners,
               round(100.0 * count(bf_win_back0) / count(*), 1) AS pct_bf_win,
               round(100.0 * count(bf_place_back0) / count(*), 1) AS pct_bf_place,
               round(100.0 * count(bd_win_back0) / count(*), 1) AS pct_bd_win
        FROM {table} GROUP BY 1 ORDER BY 1""").fetchall()


# --- VarLabLegacy: the legacy update-cell price inputs (docs/MAPPING.md, gate V3a option 1(a)) ------------------------
LEGACY_PRICE_COLUMNS = {   # code name -> (market, column); BF only (legacy's 'one' exchange)
    "ra_exc_one_inc_liv_win_pool": ("WIN", "matched"),
    "ra_exc_one_inc_liv_pla_pool": ("PLACE", "matched"),
    "ru_exc_one_inc_liv_win_bac_pri_0": ("WIN", "back0"),
    "ru_exc_one_inc_liv_win_lay_pri_0": ("WIN", "lay0"),
    "ru_exc_one_inc_liv_win_bac_vol_0": ("WIN", "back0_vol"),
    "ru_exc_one_inc_liv_win_lay_vol_0": ("WIN", "lay0_vol"),
    "ru_exc_one_inc_liv_pla_bac_pri_0": ("PLACE", "back0"),
    "ru_exc_one_inc_liv_pla_lay_pri_0": ("PLACE", "lay0"),
}


def legacy_prices(con, start, end, lead_s=None):
    """One row per (race_id, dog_id) of races dated start..end with the legacy price inputs (LEGACY_PRICE_COLUMNS).

    lead_s=None: the 'off' point, as legacy used. Off prices are known only after the race, so they may serve only as
    PAST-race data (rule 1): the caller uses them for aggregates over earlier days, never for a race's own features.
    lead_s=L: each race's own snapshot exactly at decision lead L (rule 2), usable for its own features.
    Missing points stay NULL (DATA_NOTES B7)."""
    if lead_s is None:
        point, cond = "off", "point = 'off'"
    else:
        point, cond = point_at(lead_s), current_filter(lead_s) + f" AND point = '{point_at(lead_s)}'"
    sel = ",\n".join(
        f"  max(CASE WHEN p.market = '{mk}' THEN p.{col} END) AS {name}" for name, (mk, col) in
        LEGACY_PRICE_COLUMNS.items() if col != "matched")
    return con.execute(f"""
        WITH p AS (SELECT * FROM src.model.bf_price v WHERE exchange = 'BF' AND race_date BETWEEN ? AND ? AND {cond}
                          AND {screened(con)}),
             m AS (SELECT race_id,
                          max(CASE WHEN market = 'WIN' THEN matched END) AS ra_exc_one_inc_liv_win_pool,
                          max(CASE WHEN market = 'PLACE' THEN matched END) AS ra_exc_one_inc_liv_pla_pool
                   FROM src.model.bf_market WHERE exchange = 'BF' AND race_date BETWEEN ? AND ? AND {cond}
                   GROUP BY race_id)
        SELECT p.race_id, p.dog_id, any_value(m.ra_exc_one_inc_liv_win_pool) AS ra_exc_one_inc_liv_win_pool,
               any_value(m.ra_exc_one_inc_liv_pla_pool) AS ra_exc_one_inc_liv_pla_pool,
{sel}
        FROM p LEFT JOIN m USING (race_id) GROUP BY p.race_id, p.dog_id""", [start, end] * 2).df()
