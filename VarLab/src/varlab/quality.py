"""Data-quality screens (docs/DATA_QUALITY.md; the human, 2026-12-23). DBLab publishes values as GBGB gives them;
VarLab screens out the impossible ones before any measure is built.

Principles: impossible values only (unusual but possible values stay, and meas.run's race-relative caps bound them);
the smallest action (blank a field; drop a run's times but keep its place; leave a race out of history only when
its structure is broken); as-at (a rule reads only the run's own race and the dog's earlier runs); every flag is
recorded in qa.flag and counted per build.

screen(con) runs after canonical.build: the as-published table is kept as canon.event_raw, qa.flag lists every
flag, and canon.event is rewritten with the screened values and a column qa_time. Q0 (the field, the human,
2026-12-25) runs first: an entry that did not take part in a race that counted (a non-runner or void entry, or any
entry of a void or no-result race) is removed from canon.event (kept in canon.event_raw and qa.flag); the other rules
see only the entries Q0 keeps, so canon.event is the field (root CLAUDE.md). The rest of qa_time ('ok', or 'invalid': the run's
times are not credible, so it has no time measures at all; a slow run is not invalid, it simply has no time, which
meas.run reads as well beaten). market_screen(con) writes qa.market: one row per (race, exchange, market, point)
snapshot with its book check (built by varlab.market.build_screen); varlab.market serves only the snapshots
that pass.
"""
import time

# ---- thresholds (docs/DATA_QUALITY.md) ----
WEIGHT_LO, WEIGHT_HI = 18.0, 45.0           # Q1 kg
WEIGHT_JUMP_KG, WEIGHT_JUMP_DAYS = 4.0, 60  # Q1b against the median of the dog's last 3 valid weights
DIST_LO, DIST_HI = 200.0, 1100.0            # Q2 m
SPEED_HI, SPEED_SLOW = 18.5, 9.0            # Q3 m/s: above -> invalid; below -> no time (well beaten)
RACE_SPEED_LO, RACE_SPEED_HI = 13.5, 18.0   # Q3b the race's median finisher speed
TD_FAST, TD_SLOW = 0.10, 0.15              # Q3c the race's winning time against earlier races at the track x distance
TD_DAYS, TD_MIN_RACES = 365, 20            #     (DBLab's note VARLAB_data_screening.md, 2026-12-23)
TIME_ORDER_TOL = 0.05                       # Q7 s: placed ahead but timed this much slower
AGE_LO_DAYS, AGE_HI_DAYS = 426, 2922        # Q5 14 months (GBGB's 15, less the birth month's precision), 8 years
GOING_LO, GOING_HI = -2.0, 2.0              # Q11 going_value
PRICE_LO, PRICE_HI = 1.01, 1000.0           # M2
SP_RATIO = 5.0                              # M3 (flag only)

TOOK_PART = "('ran', 'dnf', 'disqualified')"
NO_FIELD_RACE = "('void', 'no_result')"   # Q0: race statuses with no field
IN_FIELD = f"entry_status IN {TOOK_PART} AND coalesce(race_status, '') NOT IN {NO_FIELD_RACE}"

# rule -> (level, action, description); action: the field blanked, 'times' (qa_time invalid), 'race' (left out of
# history: race_status 'qa_excluded'), 'row' (the entry removed), or 'flag' (recorded only)
RULES = {
    "Q0": ("run", "row", "did not take part in a race that counted (non-runner or void entry, or a void or "
                         "no-result race): removed, kept in canon.event_raw"),
    "Q1": ("run", "weight_kg", f"weight outside {WEIGHT_LO:g}-{WEIGHT_HI:g} kg (0 = not given)"),
    "Q1b": ("run", "weight_kg", f"weight more than {WEIGHT_JUMP_KG:g} kg from the median of the dog's last 3 valid "
                                f"weights, the latest within {WEIGHT_JUMP_DAYS} days"),
    "Q2": ("race", "distance_m", f"distance outside {DIST_LO:g}-{DIST_HI:g} m (0 = not given; short hand-slip trials)"),
    "Q3": ("run", "times", f"run faster than {SPEED_HI:g} m/s"),
    "Q3s": ("run", "finish_time_s", f"run slower than {SPEED_SLOW:g} m/s: no time (well beaten)"),
    "Q3b": ("race", "times", f"race median finisher speed outside {RACE_SPEED_LO:g}-{RACE_SPEED_HI:g} m/s"),
    "Q3c": ("race", "times", f"winning time over {TD_FAST:.0%} faster or {TD_SLOW:.0%} slower than the median winning "
                             f"time of the earlier {TD_DAYS} days' races of the same kind at the track and distance "
                             f"(at least {TD_MIN_RACES})"),
    "Q5": ("run", "born_month", "age at the race under 14 months or over 8 years (or born after the race)"),
    "Q6": ("race", "race", "resulted race with no winner, two winners without a dead heat, under 2 runners, or a trap "
                           "used twice"),
    "Q7": ("race", "times", f"a finisher placed ahead of another but timed over {TIME_ORDER_TOL:g} s slower"),
    "Q8": ("run", "early_time_s", "early (sectional) time <= 0 or >= the finish time"),
    "Q8f": ("run", "finish_time_s", "finish time <= 0"),
    "Q9": ("run", "flag", "the dog ran earlier the same day"),
    "Q10": ("run", "flag", "sex differs from the dog's previous run"),
    "Q11": ("race", "going_value", f"going outside {GOING_LO:g} .. {GOING_HI:g}"),
    "Q12": ("run", "flag", "beaten more than 50 lengths"),
}

FLAG_SQL = f"""
CREATE OR REPLACE {{temp}} TABLE {{flags}} AS
WITH a AS (SELECT * FROM {{src}}),
e AS (SELECT * FROM a WHERE {IN_FIELD}),   -- the other rules see the field only
tp AS (SELECT * FROM e),
spd AS (SELECT race_id, runner_id, distance_m / finish_time_s AS v FROM tp
        WHERE entry_status = 'ran' AND finish_time_s > 0 AND distance_m BETWEEN {DIST_LO} AND {DIST_HI}),
rspd AS (SELECT race_id, median(v) AS mv FROM spd GROUP BY 1),
win AS (SELECT race_id, any_value(race_kind) AS kind, any_value(venue_id) AS trk, any_value(distance_m) AS dst,
               any_value(race_date) AS d, min(finish_time_s) AS wt
        FROM tp WHERE entry_status = 'ran' AND finish_pos = 1 AND finish_time_s > 0
          AND distance_m BETWEEN {DIST_LO} AND {DIST_HI} GROUP BY 1),
td AS (SELECT race_id, wt,
              median(wt) OVER w AS mt, count(*) OVER w AS nr
       FROM win WINDOW w AS (PARTITION BY kind, trk, dst ORDER BY d
                             RANGE BETWEEN INTERVAL {TD_DAYS} DAYS PRECEDING AND INTERVAL 1 DAY PRECEDING)),
wv AS (SELECT race_id, runner_id, race_date, event_seq, weight_kg,
              median(weight_kg) OVER w3 AS mw, max(race_date) OVER w3 AS lastd
       FROM tp WHERE weight_kg BETWEEN {WEIGHT_LO} AND {WEIGHT_HI}
       WINDOW w3 AS (PARTITION BY runner_id ORDER BY event_seq ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING)),
ord AS (SELECT race_id, runner_id, finish_time_s,
               -- the fastest time among the finishers placed strictly behind (dead heats share a position)
               min(finish_time_s) OVER (PARTITION BY race_id ORDER BY finish_pos DESC
                                        RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS best_behind
        FROM tp WHERE entry_status = 'ran' AND finish_time_s > 0 AND finish_pos IS NOT NULL),
st AS (SELECT race_id, any_value(race_kind) AS kind,
              count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) AS nw,
              bool_or(coalesce(dead_heat, FALSE) AND finish_pos = 1) AS dh,
              count(*) FILTER (WHERE entry_status IN {TOOK_PART}) AS nt,
              count(start_pos) FILTER (WHERE entry_status IN {TOOK_PART})
                - count(DISTINCT start_pos) FILTER (WHERE entry_status IN {TOOK_PART}) AS dup_trap
       FROM e WHERE race_status = 'resulted' GROUP BY 1),
seqd AS (SELECT race_id, runner_id, race_date, sex,
                lag(race_date) OVER d AS pdate, lag(sex) OVER d AS psex
         FROM tp WINDOW d AS (PARTITION BY runner_id ORDER BY event_seq))
SELECT race_id, runner_id, 'Q0' AS rule, NULL::DOUBLE AS value FROM a WHERE NOT coalesce({IN_FIELD}, FALSE)
UNION ALL SELECT race_id, runner_id, 'Q1', weight_kg FROM e
  WHERE weight_kg IS NOT NULL AND NOT (weight_kg BETWEEN {WEIGHT_LO} AND {WEIGHT_HI})
UNION ALL SELECT race_id, runner_id, 'Q1b', weight_kg - mw FROM wv
  WHERE mw IS NOT NULL AND race_date - lastd <= {WEIGHT_JUMP_DAYS} AND abs(weight_kg - mw) > {WEIGHT_JUMP_KG}
UNION ALL SELECT race_id, NULL, 'Q2', any_value(distance_m) FROM e
  WHERE distance_m IS NULL OR NOT (distance_m BETWEEN {DIST_LO} AND {DIST_HI}) GROUP BY race_id
UNION ALL SELECT race_id, runner_id, 'Q3', v FROM spd WHERE v > {SPEED_HI}
UNION ALL SELECT race_id, runner_id, 'Q3s', v FROM spd WHERE v < {SPEED_SLOW}
UNION ALL SELECT race_id, NULL, 'Q3b', mv FROM rspd WHERE mv NOT BETWEEN {RACE_SPEED_LO} AND {RACE_SPEED_HI}
UNION ALL SELECT race_id, NULL, 'Q3c', wt / mt - 1 FROM td
  WHERE nr >= {TD_MIN_RACES} AND (wt < (1 - {TD_FAST}) * mt OR wt > (1 + {TD_SLOW}) * mt)
UNION ALL SELECT race_id, runner_id, 'Q5', date_diff('day', born_month, race_date) FROM e
  WHERE born_month IS NOT NULL AND date_diff('day', born_month, race_date) NOT BETWEEN {AGE_LO_DAYS} AND {AGE_HI_DAYS}
UNION ALL SELECT race_id, NULL, 'Q6', nw FROM st
  WHERE kind = 'race' AND (nw = 0 OR (nw > 1 AND NOT dh) OR nt < 2 OR dup_trap > 0)
UNION ALL SELECT race_id, NULL, 'Q7', max(finish_time_s - best_behind) FROM ord
  WHERE finish_time_s > best_behind + {TIME_ORDER_TOL} GROUP BY race_id
UNION ALL SELECT race_id, runner_id, 'Q8', early_time_s FROM e
  WHERE early_time_s IS NOT NULL AND (early_time_s <= 0 OR (finish_time_s > 0 AND early_time_s >= finish_time_s))
UNION ALL SELECT race_id, runner_id, 'Q8f', finish_time_s FROM e WHERE finish_time_s <= 0
UNION ALL SELECT race_id, runner_id, 'Q9', NULL FROM seqd WHERE pdate = race_date
UNION ALL SELECT race_id, runner_id, 'Q10', NULL FROM seqd WHERE psex IS NOT NULL AND sex IS NOT NULL AND sex <> psex
UNION ALL SELECT race_id, NULL, 'Q11', any_value(going_value) FROM e
  WHERE going_value NOT BETWEEN {GOING_LO} AND {GOING_HI} GROUP BY race_id
UNION ALL SELECT race_id, runner_id, 'Q12', lengths_behind_winner FROM tp WHERE lengths_behind_winner > 50
"""


def flags(con, src="canon.event", out="qa.flag", temp=False):
    """Write the flags of `src` to `out`: (race_id, runner_id NULL for a race-level rule, rule, value)."""
    if not temp:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {out.split('.')[0]}")
    con.execute(FLAG_SQL.format(temp="TEMP" if temp else "", flags=out, src=src))
    return out


def screened_sql(src, flag_table, con=None):
    """`src`'s columns with the screened values, plus qa_time; Q0 rows removed."""
    by_col = {}
    for r, (_, act, _) in RULES.items():
        if act not in ("times", "race", "flag", "row"):
            by_col.setdefault(act, []).append(r)
    repl = ", ".join(f"CASE WHEN list_has_any(_q, {rs!r}) THEN NULL ELSE {c} END AS {c}" for c, rs in by_col.items())
    cols = {r[0] for r in con.execute(f"DESCRIBE {src}").fetchall()} if con is not None else set()
    drop = ", n_declared" if "n_declared" in cols else ""   # a declaration count means nothing (Q0)
    return f"""
        WITH f AS (SELECT * FROM {flag_table}),
        fr AS (SELECT race_id, runner_id, list(rule) AS q FROM f WHERE runner_id IS NOT NULL GROUP BY 1, 2),
        fc AS (SELECT race_id, list(rule) AS q FROM f WHERE runner_id IS NULL GROUP BY 1),
        j AS (SELECT e.*, coalesce(fr.q, []::VARCHAR[]) || coalesce(fc.q, []::VARCHAR[]) AS _q FROM {src} e
              LEFT JOIN fr ON fr.race_id = e.race_id AND fr.runner_id = e.runner_id
              LEFT JOIN fc ON fc.race_id = e.race_id)
        SELECT * EXCLUDE (_q{drop}) REPLACE ({repl},
               CASE WHEN list_has_any(_q, ['Q6']) THEN 'qa_excluded' ELSE race_status END AS race_status),
               CASE WHEN list_has_any(_q, ['Q3', 'Q3b', 'Q3c', 'Q7']) THEN 'invalid' ELSE 'ok' END AS qa_time
        FROM j WHERE NOT list_has_any(_q, ['Q0'])"""


def screen(con, table="canon.event", log=print):
    """Keep the as-published table as <table>_raw, write qa.flag, rewrite <table> screened (with qa_time). If
    <table> is already screened, screen again from <table>_raw (a rule changed)."""
    t0 = time.time()
    raw = f"{table}_raw"
    if con.execute(f"""SELECT count(*) FROM duckdb_columns() WHERE schema_name = '{table.split('.')[0]}'
                       AND table_name = '{table.split('.')[1]}' AND column_name = 'qa_time'""").fetchone()[0]:
        log(f"{table} is already screened: screening again from {raw}")
    else:
        con.execute(f"CREATE OR REPLACE TABLE {raw} AS SELECT * FROM {table}")
    flags(con, raw, "qa.flag")
    con.execute(f"CREATE OR REPLACE TABLE {table} AS {screened_sql(raw, 'qa.flag', con)} ORDER BY event_seq, start_pos, runner_id")
    for rule, n in counts(con, "qa.flag"):
        log(f"  {rule:4s} {n:>8,}  {RULES[rule][2]}")
    log(f"{table}: screened ({time.time() - t0:,.0f}s); as published in {raw}")


def counts(con, flag_table):
    return con.execute(f"SELECT rule, count(*) FROM {flag_table} GROUP BY 1 ORDER BY 1").fetchall()


# ---------------------------------------------------------------- market (DATA_NOTES B5-B8 views)

MARKET_SQL = f"""
CREATE OR REPLACE {{temp}} TABLE {{out}} AS
WITH p AS (SELECT race_id, exchange, market, point, dog_id, back0, lay0 FROM {{price}}),
s AS (SELECT race_id, exchange, market, point, count(*) AS n,
             count(*) FILTER (WHERE back0 >= {PRICE_LO} AND lay0 <= {PRICE_HI} AND back0 <= lay0) AS n_sane,
             -- rounded: a book of exactly 1 must not flip with the order the prices are summed in
             round(sum(1 / back0), 9) AS back_book, round(sum(1 / lay0), 9) AS lay_book
      FROM p GROUP BY 1, 2, 3, 4)
SELECT *, CASE
    WHEN n_sane < n THEN 'M2'
    WHEN market = 'WIN' AND n >= 2 AND (back_book < 1 OR lay_book >= 1) THEN 'M1'
    END AS fail
FROM s
"""


def market_screen(con, price, out="qa.market", temp=False):
    """qa.market: per (race, exchange, market, point) snapshot, its runner count, books and the failed rule (NULL =
    passes). M2: a runner without a sane back and lay (1.01 <= back <= lay <= 1000); M1 (win markets): a crossed
    book, back book under 1 or lay book of 1 or more, over the runners priced at that point (not the runners that
    took part: for the current race that is a result). A wide book is real, only thin: it is served (its width is
    a feature, mkt__book and mkt__spread); the human, 2026-12-23. `price`: a price view, given by
    varlab.market.build_screen (the only module that reads the exchange views)."""
    if not temp:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {out.split('.')[0]}")
    con.execute(MARKET_SQL.format(temp="TEMP" if temp else "", out=out, price=price))
    return out
