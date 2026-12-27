"""The upstream stores ModelLab reads, and the contract each must publish.

Each store is attached read-only under its alias and its contract table is checked before anything else is read.
A path can be overridden with an environment variable (MODELLAB_<ALIAS>_PATH), e.g. for tests.
"""
import os
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]          # E:\Claude\RacingLab
HERE = REPO / "ModelLab"
OUTPUTS = HERE / "outputs"
REPORTS = HERE / "reports"


@dataclass(frozen=True)
class Store:
    alias: str            # the ATTACH alias; tables are read as <alias>.<schema>.<table>
    path: Path            # the store file (default; MODELLAB_<ALIAS>_PATH overrides)
    contract: str         # the one-row contract table, schema.table inside the store
    version_col: str      # its version column
    majors: tuple         # accepted major versions; anything else is refused
    readable: tuple       # the schemas the contract publishes; nothing else in the store is read
    doc: str              # where the owner documents the contract
    tables: tuple = ()    # single published tables in a schema that is otherwise internal ("meas.feat")

    def resolved_path(self) -> Path:
        return Path(os.environ.get(f"MODELLAB_{self.alias.upper()}_PATH", self.path))


# VarLab's published benchmark reference files (VarLab/docs/BENCHMARK.md section 8, STORE.md section 3)
VARLAB_BENCHMARK = Path(os.environ.get("MODELLAB_VARLAB_BENCHMARK", REPO / "VarLab" / "outputs" / "benchmark"))

STORES = {
    "dblab": Store(
        alias="dblab",
        path=REPO / "DBLab" / "data" / "gbgb.duckdb",
        contract="model.contract",
        version_col="contract_version",
        majors=(2,),
        readable=("model",),
        doc="DBLab/docs/DATA_NOTES.md (Interface for downstream projects)",
    ),
    "varlab": Store(
        alias="varlab",
        path=REPO / "VarLab" / "outputs" / "varlab.duckdb",
        contract="feat.contract",
        version_col="store_version",
        majors=(0,),
        readable=("feat", "canon"),
        doc="VarLab/docs/STORE.md",
        tables=("meas.feat", "meas.speed_par"),     # published from store 0.8; meas.run, meas.cmt etc. are not
    ),
    "varlablegacy": Store(
        alias="varlablegacy",
        path=REPO / "VarLabLegacy" / "outputs" / "varlablegacy.duckdb",
        contract="legacy.contract",
        version_col="store_version",
        majors=(0,),
        readable=("feat", "canon"),
        doc="VarLabLegacy/docs/STORE.md",
    ),
}
