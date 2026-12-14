# Forked from VarLab/src/varlab/contract.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
"""Checks that DBLab's model.* interface is what VarLabLegacy expects.

1. model.contract: a supported major version (config.SUPPORTED_CONTRACT_MAJOR).
2. The model.* columns VarLabLegacy reads exist with the expected types (EXPECTED below).
   Extra columns are fine (a minor version bump adds columns).
3. DATA_NOTES rules VarLabLegacy relies on, each tagged with its DATA_NOTES entry id, checked
   on the data itself.

Any failure stops the build with a clear message (ContractError).
"""
from dataclasses import dataclass

from . import config


class ContractError(RuntimeError):
    pass


# Columns VarLabLegacy reads, with their DuckDB types. Add a column here when code starts using it.
EXPECTED = {
    "run": {
        "race_id": "BIGINT", "meeting_id": "BIGINT", "race_date": "DATE", "track_id": "INTEGER",
        "race_kind": "VARCHAR", "trap": "INTEGER", "trap_handicap": "VARCHAR",
        "dog_id": "BIGINT", "source_dog_id": "BIGINT", "dog_name_key": "VARCHAR",
        "trainer_id": "INTEGER", "trainer_source": "VARCHAR", "trainer_id_gbgb": "INTEGER",
        "owner_group_id": "INTEGER", "sire_id": "INTEGER", "dam_id": "INTEGER",
        "dog_sex": "VARCHAR", "dog_colour": "VARCHAR", "dog_born_month": "DATE", "dog_origin": "VARCHAR",
        "status": "VARCHAR", "position": "INTEGER", "dead_heat": "BOOLEAN",
        "sp_decimal": "DOUBLE", "sp_flag": "VARCHAR", "is_fav": "BOOLEAN",
        "market_pos": "INTEGER", "market_cnt": "INTEGER",
        "btn_lengths": "DOUBLE", "btn_code": "VARCHAR", "cum_btn_lengths": "DOUBLE",
        "run_time": "DOUBLE", "adj_time": "DOUBLE", "sectional": "DOUBLE", "weight_kg": "DOUBLE",
        "comment_raw": "VARCHAR", "season_status": "VARCHAR", "season_date": "DATE", "prize_won": "DOUBLE",
        "pedigree_differs_race_day": "BOOLEAN", "connections_rewritten_later": "BOOLEAN",
        "connections_lag_days": "BIGINT",
    },
    "race": {
        "race_id": "BIGINT", "meeting_id": "BIGINT", "race_date": "DATE", "track_id": "INTEGER",
        "race_kind": "VARCHAR", "status": "VARCHAR", "race_no": "INTEGER", "off_time": "TIME",
        "off_datetime_local": "TIMESTAMP", "off_datetime_utc": "TIMESTAMP", "is_bst": "BOOLEAN",
        "class_raw": "VARCHAR", "distance_m": "DOUBLE", "race_type": "VARCHAR", "handicap": "BOOLEAN",
        "going_raw": "VARCHAR", "going_hundredths": "INTEGER", "prize_1st": "DOUBLE",
        "prize_total_calc": "DOUBLE", "n_declared": "INTEGER", "n_ran": "INTEGER",
        "win_margin_lengths": "DOUBLE",
        "prize_total_stated": "DOUBLE",   # VarLabLegacy: legacy total prize money (mapping/inputs.csv)
    },
    "dog": {"dog_id": "BIGINT", "sire_id": "INTEGER", "dam_id": "INTEGER", "born_month": "DATE"},
    # Exchange views (DATA_NOTES B5-B8), read only through varlablegacy.market.
    "bf_price": {
        "race_id": "BIGINT", "race_date": "DATE", "track_id": "INTEGER", "dog_id": "BIGINT", "trap": "INTEGER",
        "exchange": "VARCHAR", "market": "VARCHAR", "point": "VARCHAR", "offset_s": "INTEGER", "loop_secs": "INTEGER",
        "back0": "DOUBLE", "back0_vol": "DOUBLE", "back1": "DOUBLE", "back1_vol": "DOUBLE",
        "back2": "DOUBLE", "back2_vol": "DOUBLE", "lay0": "DOUBLE", "lay0_vol": "DOUBLE",
        "lay1": "DOUBLE", "lay1_vol": "DOUBLE", "lay2": "DOUBLE", "lay2_vol": "DOUBLE",
        "market_matched": "DOUBLE", "market_valid": "BOOLEAN", "name_ok": "BOOLEAN",
    },
    "bf_market": {
        "race_id": "BIGINT", "race_date": "DATE", "track_id": "INTEGER", "exchange": "VARCHAR", "market": "VARCHAR",
        "point": "VARCHAR", "offset_s": "INTEGER", "loop_secs": "INTEGER", "loop_utc": "TIMESTAMP",
        "valid": "BOOLEAN", "in_play": "BOOLEAN", "matched": "DOUBLE",
    },
    "bf_exacta": {
        "race_id": "BIGINT", "race_date": "DATE", "track_id": "INTEGER", "exchange": "VARCHAR", "point": "VARCHAR",
        "offset_s": "INTEGER", "loop_secs": "INTEGER", "trap1": "INTEGER", "trap2": "INTEGER",
        "back0": "DOUBLE", "back0_vol": "DOUBLE", "back1": "DOUBLE", "back1_vol": "DOUBLE",
        "lay0": "DOUBLE", "lay0_vol": "DOUBLE", "lay1": "DOUBLE", "lay1_vol": "DOUBLE",
    },
    "race_bf": {
        "race_id": "BIGINT", "race_date": "DATE", "track_id": "INTEGER", "has_bf": "BOOLEAN",
        "bf_off_basis": "VARCHAR", "bf_off_secs": "INTEGER", "bf_off_utc": "TIMESTAMP",
        "bf_n_name_mismatch": "INTEGER", "bf_n_ran": "BIGINT",
    },
}

SNAPSHOT_VIEWS = ("bf_price", "bf_market", "bf_exacta")
_POINT_OFFSET = " ".join(f"WHEN '{p}' THEN {-s}" for p, s in config.BF_POINTS.items())
_POINTS = ", ".join(f"'{p}'" for p in config.BF_POINTS)

TRAINER_SOURCES = ("gbgb", "thedogs", "gbgb_late")


@dataclass
class Rule:
    note_id: str      # DATA_NOTES entry (or 'IF' for the interface section)
    name: str
    sql: str          # returns one number: count of violations (0 = pass)


RULES = [
    Rule("D1", "one row per dog per race in model.run (dog_id = main dogId)",
         "SELECT count(*) FROM (SELECT race_id, dog_id FROM src.model.run GROUP BY ALL HAVING count(*) > 1)"),
    Rule("D3", "model.run pedigree equals the dog record (model.dog)",
         """SELECT count(*) FROM src.model.run r JOIN src.model.dog d USING (dog_id)
            WHERE r.sire_id IS DISTINCT FROM d.sire_id OR r.dam_id IS DISTINCT FROM d.dam_id"""),
    Rule("D1", "no duplicate_entry rows in model.run",
         "SELECT count(*) FROM src.model.run WHERE status = 'duplicate_entry'"),
    Rule("S6", f"trainer_source is one of {TRAINER_SOURCES}",
         f"SELECT count(*) FROM src.model.run WHERE trainer_source NOT IN {TRAINER_SOURCES} OR trainer_source IS NULL"),
    Rule("T1", "off_datetime_utc set wherever off_time is set",
         "SELECT count(*) FROM src.model.race WHERE off_time IS NOT NULL AND off_datetime_utc IS NULL"),
    Rule("IF", "every model.run row has its race in model.race",
         "SELECT count(*) FROM src.model.run r ANTI JOIN src.model.race x USING (race_id)"),
]
for _v in SNAPSHOT_VIEWS:
    RULES += [
        Rule("B7", f"model.{_v}: every point is known, and offset_s is the point's seconds before the advertised off",
             f"""SELECT count(*) FROM src.model.{_v} WHERE point IS NULL OR (point <> 'off' AND (
                     point NOT IN ({_POINTS}) OR offset_s IS DISTINCT FROM CASE point {_POINT_OFFSET} END))"""),
        # The guarantee varlablegacy.market's decision-point filter relies on: a snapshot never uses a later loop.
        Rule("B7", f"model.{_v}: no snapshot uses a loop after its point (loop_secs >= -offset_s)",
             f"""SELECT count(*) FROM src.model.{_v}
                 WHERE point <> 'off' AND (loop_secs IS NULL OR loop_secs < -offset_s)"""),
    ]
RULES += [
    Rule("B6", "model.bf_price: one row per runner, exchange, market and point",
         """SELECT count(*) FROM (SELECT race_id, dog_id, exchange, market, point FROM src.model.bf_price
                                  GROUP BY ALL HAVING count(*) > 1)"""),
    Rule("B6", "model.bf_price: every priced runner is in model.run",
         """SELECT count(*) FROM (SELECT DISTINCT race_id, dog_id FROM src.model.bf_price) p
            ANTI JOIN src.model.run r USING (race_id, dog_id)"""),
    Rule("B7", "model.race_bf: one row per race, every race in model.race",
         """SELECT (SELECT count(*) - count(DISTINCT race_id) FROM src.model.race_bf)
                 + (SELECT count(*) FROM src.model.race_bf b ANTI JOIN src.model.race x USING (race_id))"""),
]


def check(con, log=print):
    """Run all checks; return the model.contract row as a dict. Raises ContractError."""
    problems = []
    try:
        row = con.execute("SELECT * FROM src.model.contract").fetchone()
        cols = [d[0] for d in con.description]
    except Exception as e:  # noqa: BLE001
        raise ContractError(f"src.model.contract not readable (DBLab too old or not built?): {e}") from e
    contract = dict(zip(cols, row))
    major = int(str(contract["contract_version"]).split(".")[0])
    if major not in config.SUPPORTED_CONTRACT_MAJOR:
        raise ContractError(f"DBLab model contract {contract['contract_version']} not supported "
                            f"(supported major: {sorted(config.SUPPORTED_CONTRACT_MAJOR)})")
    log(f"contract {contract['contract_version']}, build {contract['build_id']} at {contract['built_at']}, "
        f"data to {contract['data_to']}, DATA_NOTES updated {contract['data_notes_updated']}")

    for view, want in EXPECTED.items():
        have = dict(con.execute("""SELECT column_name, data_type FROM information_schema.columns
                                   WHERE table_catalog = 'src' AND table_schema = 'model' AND table_name = ?""",
                                [view]).fetchall())
        if not have:
            problems.append(f"model.{view} missing")
            continue
        for c, t in want.items():
            if c not in have:
                problems.append(f"model.{view}.{c} missing")
            elif have[c] != t:
                problems.append(f"model.{view}.{c} is {have[c]}, expected {t}")
    if problems:
        raise ContractError("model.* interface changed:\n  " + "\n  ".join(problems))
    log(f"columns: {sum(len(v) for v in EXPECTED.values())} expected columns present with expected types")

    for r in RULES:
        n = con.execute(r.sql).fetchone()[0]
        log(f"  [{'PASS' if n == 0 else 'FAIL'}] {r.note_id}: {r.name}" + (f" ({n:,} rows)" if n else ""))
        if n:
            problems.append(f"{r.note_id}: {r.name}: {n:,} rows")
    if problems:
        raise ContractError("DATA_NOTES rules violated:\n  " + "\n  ".join(problems))
    return contract
