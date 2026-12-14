# Forked from VarLab/src/varlab/sources/dblab_gbgb/__init__.py at commit bc77045 (VarLabLegacy V1); maintained here independently.
"""dblab_gbgb: DBLab's GBGB contract (model.*, read only) -> canonical schema. SQL in adapter.sql."""
from importlib import resources

from ... import canonical, contract


def _sql():
    return resources.files(__package__).joinpath("adapter.sql").read_text(encoding="utf-8")


def _build_id(con):
    return con.execute("SELECT build_id FROM src.model.contract").fetchone()[0]


ADAPTER = canonical.Adapter(
    name="dblab_gbgb",
    sql=_sql(),
    capabilities={
        "start": "trap 1-8 (start_pos); trap_handicap as start_handicap_raw; single row",
        "sectionals": "early_time_s = GBGB sectional, at the first crossing of the finish line (DATA_NOTES F3)",
        "comments": "comment_raw as published (F4)",
        "weights": "weight_kg",
        "runner_state": "sex, colour, birth month from the dog record (D3); origin",
        "season": "season_status / season_date (F5)",
        "conn.trainer": "race-day trainer (S6)",
        "conn.owner": "owner_group_id",
        "conn.sire": "from the dog record (D3)",
        "conn.dam": "from the dog record (D3)",
        "sp": "SP, favourite, market rank (F2); races only",
        "exchange": "Betfair / Betdaq snapshots via varlablegacy.market (B5-B8)",
    },
    build_id=_build_id,
    check=lambda con: contract.check(con, log=lambda *a: None),
)
