"""Canonical schema v0.1 (docs/CANONICAL.md): one row per entry (runner in a race), source-agnostic names.

A source adapter (varlab.sources) supplies every canonical column except event_seq, which `build` adds. Columns of a
capability group the source does not supply are NULL, so feature SQL is the same for every source; a feature that
needs a group the source lacks is skipped and reported. Source-only extras are prefixed `x_` and never used by
features.
"""
from dataclasses import dataclass

VERSION = "0.1"

# (name, DuckDB type, capability group). "core" is required of every source.
COLUMNS = [
    # ordering and provenance
    ("source", "VARCHAR", "core"),
    ("src_build_id", "BIGINT", "core"),
    ("event_seq", "BIGINT", "core"),            # dense rank of (event_ts, race_id), added by build()
    ("event_ts", "TIMESTAMP", "core"),          # UTC; orders events, does not define 'earlier' (race_date does)
    ("event_ts_estimated", "BOOLEAN", "core"),
    # meeting and race
    ("meeting_id", "BIGINT", "core"),
    ("race_id", "BIGINT", "core"),
    ("race_date", "DATE", "core"),              # local racing day: the as-at day rule uses it
    ("race_no", "INTEGER", "core"),
    ("off_utc", "TIMESTAMP", "core"),           # advertised off, UTC; NULL for trials / unknown
    ("off_local", "TIMESTAMP", "core"),
    ("venue_id", "BIGINT", "core"),
    ("race_kind", "VARCHAR", "core"),           # race | trial
    ("race_status", "VARCHAR", "core"),         # resulted | void | no_result
    ("distance_m", "DOUBLE", "core"),
    ("grade_raw", "VARCHAR", "core"),           # as published; groups come later (track-specific in GBGB)
    ("obstacle", "VARCHAR", "core"),            # flat | hurdle | NULL (unknown)
    ("handicap", "BOOLEAN", "core"),
    ("going_raw", "VARCHAR", "core"),
    ("going_value", "DOUBLE", "core"),          # source's numeric going, sign as published (see the adapter)
    ("n_declared", "INTEGER", "core"),
    ("n_ran", "INTEGER", "core"),
    ("prize_1st", "DOUBLE", "core"),
    ("prize_total", "DOUBLE", "core"),
    # entry and result
    ("runner_id", "BIGINT", "core"),            # the participant (dog, horse); one entry per runner per race
    ("entry_status", "VARCHAR", "core"),        # ran | dnf | disqualified | non_runner | void
    ("finish_pos", "INTEGER", "core"),          # as published (dnf / disqualified may carry one)
    ("dead_heat", "BOOLEAN", "core"),
    ("lengths_behind_prev", "DOUBLE", "core"),  # behind the runner in front
    ("lengths_behind_winner", "DOUBLE", "core"),
    ("win_margin_lengths", "DOUBLE", "core"),   # race: winner's margin over second
    ("finish_time_s", "DOUBLE", "core"),
    ("prize_won", "DOUBLE", "core"),
    # start
    ("start_pos", "INTEGER", "start"),          # trap / post / barrier number
    ("start_row", "INTEGER", "start"),          # barrier row (trots); NULL for single-row starts
    ("start_handicap_raw", "VARCHAR", "start"), # e.g. GBGB 'Scr', 'R4'; trots distance handicap
    # sectionals
    ("early_time_s", "DOUBLE", "sectionals"),   # first timing point; where it is depends on the source
    # comments
    ("comment_raw", "VARCHAR", "comments"),     # exactly as published; parsing writes new columns
    # weights
    ("weight_kg", "DOUBLE", "weights"),
    # runner state
    ("sex", "VARCHAR", "runner_state"),
    ("colour", "VARCHAR", "runner_state"),
    ("born_month", "DATE", "runner_state"),
    ("origin", "VARCHAR", "runner_state"),
    ("season_status", "VARCHAR", "season"),
    ("season_date", "DATE", "season"),
    # connections, by role
    ("trainer_id", "BIGINT", "conn.trainer"),
    ("owner_id", "BIGINT", "conn.owner"),
    ("breeder_id", "BIGINT", "conn.breeder"),
    ("jockey_id", "BIGINT", "conn.jockey"),
    ("driver_id", "BIGINT", "conn.driver"),
    ("sire_id", "BIGINT", "conn.sire"),
    ("dam_id", "BIGINT", "conn.dam"),
    # starting price (set at the off: a target or baseline, never an input for the same race)
    ("sp_decimal", "DOUBLE", "sp"),
    ("sp_fav", "BOOLEAN", "sp"),
    ("sp_rank", "INTEGER", "sp"),
    ("sp_n", "INTEGER", "sp"),
]
NAMES = [c for c, _, _ in COLUMNS]
TYPES = {c: t for c, t, _ in COLUMNS}
GROUP_OF = {c: g for c, _, g in COLUMNS}
GROUPS = sorted({g for _, _, g in COLUMNS} | {"exchange"})  # exchange: current-race market via varlab.market

# Known only after the off: blanked for the target race by the as-at harness (with every x_ extra).
RESULT_COLUMNS = [
    "race_status", "n_ran", "win_margin_lengths",
    "entry_status", "finish_pos", "dead_heat", "lengths_behind_prev", "lengths_behind_winner",
    "finish_time_s", "prize_won", "early_time_s", "comment_raw",
    "sp_decimal", "sp_fav", "sp_rank", "sp_n",
    "weight_kg",  # weighed on the day, known to us only from the result (docs/DECISIONS.md 2026-12-16)
]

ENUMS = {
    "race_kind": ("race", "trial"),
    "race_status": ("resulted", "void", "no_result"),
    "obstacle": ("flat", "hurdle"),
    "entry_status": ("ran", "dnf", "disqualified", "non_runner", "void"),
}


class CanonicalError(RuntimeError):
    pass


@dataclass(frozen=True)
class Adapter:
    """A source mapped to the canonical schema.

    sql:          SELECT producing every canonical column except event_seq (extras prefixed x_). May use
                  {build_id}.
    capabilities: group -> note, for every group the source supplies besides core.
    build_id:     fn(con) -> the source build id.
    check:        fn(con) -> None, raises if the source contract fails (run before building).
    contract_version: fn(con) -> the source's contract version (a string), or None.
    """
    name: str
    sql: str
    capabilities: dict
    build_id: object
    check: object = None
    contract_version: object = None


def build(con, adapter, table="canon.event", before_ts=None, check=True, log=print):
    """Create `table` from `adapter`, then validate it and record canon.capabilities and canon.contract.

    before_ts: keep only events before this UTC timestamp (tests). event_seq is ranked before the filter, so a
    truncated table has the same event_seq values as the full one for the rows it keeps.
    """
    if check and adapter.check is not None:
        adapter.check(con)
    unknown = set(adapter.capabilities) - set(GROUPS)
    if unknown:
        raise CanonicalError(f"{adapter.name}: unknown capability groups {sorted(unknown)}")
    schema = table.split(".")[0]
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    build_id = int(adapter.build_id(con))
    sql = adapter.sql.format(build_id=build_id)
    given = [r[0] for r in con.execute(f"DESCRIBE {sql}").fetchall()]
    missing = [c for c in NAMES if c != "event_seq" and c not in given]
    if missing or "event_seq" in given:
        raise CanonicalError(f"{adapter.name}: adapter must give every canonical column except event_seq; "
                             f"missing {missing}" + (", has event_seq" if "event_seq" in given else ""))
    extras = [c for c in given if c not in TYPES]
    cols = ", ".join(NAMES + extras)
    where = f"WHERE event_ts < TIMESTAMP '{before_ts}'" if before_ts is not None else ""
    con.execute(f"""
        CREATE OR REPLACE TABLE {table} AS
        SELECT {cols} FROM (
            SELECT dense_rank() OVER (ORDER BY event_ts, race_id)::BIGINT AS event_seq, * FROM ({sql})
        ) {where}
        ORDER BY event_seq, start_pos, runner_id""")
    validate(con, table, adapter)
    con.execute(f"""CREATE OR REPLACE TABLE {schema}.capabilities
                    (source VARCHAR, grp VARCHAR, supplied BOOLEAN, note VARCHAR)""")
    notes = {"core": "required", **adapter.capabilities}
    con.executemany(f"INSERT INTO {schema}.capabilities VALUES (?, ?, ?, ?)",
                    [(adapter.name, g, g in notes, notes.get(g)) for g in GROUPS])
    n = con.execute(f"SELECT count(*), count(DISTINCT race_id) FROM {table}").fetchone()
    con.execute(f"""CREATE OR REPLACE TABLE {schema}.contract AS
                    SELECT ?::VARCHAR AS canonical_version, ?::VARCHAR AS source, ?::BIGINT AS src_build_id,
                           now()::TIMESTAMP AS built_at, ?::BIGINT AS entries, ?::BIGINT AS races,
                           ?::VARCHAR AS src_contract_version""",
                [VERSION, adapter.name, build_id, n[0], n[1],
                 None if adapter.contract_version is None else str(adapter.contract_version(con))])
    log(f"{table}: {n[0]:,} entries, {n[1]:,} races from {adapter.name} (canonical {VERSION})"
        + (f" (before {before_ts})" if before_ts else ""))
    return n[0]


def validate(con, table, adapter):
    """Columns and types, extras prefixed x_, enum values, and NULL columns for groups the source lacks."""
    have = con.execute(f"SELECT column_name, column_type FROM (DESCRIBE {table})").fetchall()
    have = dict(have)
    problems = [f"{c} missing" for c in NAMES if c not in have]
    problems += [f"{c} is {have[c]}, expected {TYPES[c]}" for c in NAMES if c in have and have[c] != TYPES[c]]
    problems += [f"{c}: extra columns must start with x_" for c in have if c not in TYPES and not c.startswith("x_")]
    if problems:
        raise CanonicalError(f"{adapter.name} -> {table}:\n  " + "\n  ".join(problems))
    for c, allowed in ENUMS.items():
        vals = ", ".join(f"'{v}'" for v in allowed)
        bad = con.execute(f"SELECT DISTINCT {c} FROM {table} WHERE {c} IS NOT NULL AND {c} NOT IN ({vals})").fetchall()
        if bad:
            problems.append(f"{c} has values outside {allowed}: {[b[0] for b in bad]}")
    lacking = [c for c in NAMES if GROUP_OF[c] not in ("core", *adapter.capabilities)]
    if lacking:
        counts = con.execute(f"SELECT {', '.join(f'count({c})' for c in lacking)} FROM {table}").fetchone()
        problems += [f"{c} has values but group {GROUP_OF[c]} is not declared" for c, k in zip(lacking, counts) if k]
    if con.execute(f"SELECT count(*) FROM {table} WHERE source IS DISTINCT FROM ?", [adapter.name]).fetchone()[0]:
        problems.append(f"source must be '{adapter.name}' on every row")
    dup = con.execute(f"SELECT count(*) FROM (SELECT race_id, runner_id FROM {table} GROUP BY ALL HAVING count(*) > 1)"
                      ).fetchone()[0]
    if dup:
        problems.append(f"{dup:,} (race_id, runner_id) pairs appear more than once")
    if problems:
        raise CanonicalError(f"{adapter.name} -> {table}:\n  " + "\n  ".join(problems))


def supplied(con, schema="canon"):
    """Capability groups the built source supplies (core included)."""
    return {g for g, ok in con.execute(f"SELECT grp, supplied FROM {schema}.capabilities").fetchall() if ok}


def result_columns(con, table):
    """Columns the as-at harness blanks for the target race: the canonical results plus every x_ extra (features
    never read extras, so blanking them all is safe)."""
    cols = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    return [c for c in cols if c in RESULT_COLUMNS or c.startswith("x_")]
