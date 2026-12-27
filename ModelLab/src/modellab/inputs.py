"""Attach the upstream stores read-only and check their contracts before anything else is read.

    with open_stores("dblab", "varlab") as inp:
        t = inp.table("varlab", "feat.catalog")         # "varlab.feat.catalog"; refused if feat is not published
        inp.con.execute(f"SELECT count(*) FROM {t}").fetchone()
        inp.provenance()                                # the contract rows, to store with anything computed

Each store is attached under its alias, READ_ONLY, in an in-memory DuckDB connection that is closed on exit. Keep the
block short: while ModelLab holds a store file open, its owner cannot open it for writing (DuckDB: one writer, and
no writer while another process has the file open).
"""
import datetime as dt
import decimal
from contextlib import contextmanager
from dataclasses import dataclass, field

import duckdb

from .config import STORES, Store


# how DuckDB reports a file held by another process (Linux: the lock; Windows: the file share)
BUSY = ("lock", "being used by another process", "already open")


class InputError(RuntimeError):
    """A store cannot be used."""


class StoreMissing(InputError):
    """The store file does not exist."""


class StoreBusy(InputError):
    """Another process holds the store's write lock (a build or update is running): retry later."""


class ContractError(InputError):
    """The store's contract is missing, malformed or of a major version ModelLab does not support."""


def major(version) -> int:
    """Major version of '2.2', '0.1', 2.2 or 2 -> 2, 0, 2, 2."""
    try:
        return int(str(version).strip().split(".")[0])
    except ValueError:
        raise ContractError(f"unreadable version {version!r}") from None


def _plain(v):
    if isinstance(v, (dt.date, dt.datetime, dt.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


@dataclass(frozen=True)
class Contract:
    alias: str
    path: str
    version: str
    row: dict = field(repr=False)


def attach(con, store: Store) -> Contract:
    """Attach one store read-only and check its contract. Raises StoreMissing, StoreBusy or ContractError."""
    path = store.resolved_path()
    if not path.is_file():
        raise StoreMissing(f"{store.alias}: no store at {path}")
    p = path.as_posix().replace("'", "''")
    try:
        con.execute(f"ATTACH '{p}' AS {store.alias} (READ_ONLY)")
    except duckdb.Error as e:
        msg = str(e)
        if any(k in msg.lower() for k in BUSY):
            raise StoreBusy(f"{store.alias}: {path} is locked by another process (a build or update is running); "
                            "retry later") from e
        raise InputError(f"{store.alias}: cannot attach {path}: {msg}") from e

    schema, table = store.contract.split(".")
    # a table or a view (DBLab's model.contract is a view)
    found = con.execute("SELECT count(*) FROM information_schema.tables WHERE table_catalog = ? AND table_schema = ? "
                        "AND table_name = ?", [store.alias, schema, table]).fetchone()[0]
    if not found:
        raise ContractError(f"{store.alias}: no contract table {store.contract} ({store.doc})")
    cur = con.execute(f"SELECT * FROM {store.alias}.{store.contract}")
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    if len(rows) != 1:
        raise ContractError(f"{store.alias}: {store.contract} has {len(rows)} rows, expected 1")
    row = {c: _plain(v) for c, v in zip(cols, rows[0])}
    if store.version_col not in row or row[store.version_col] is None:
        raise ContractError(f"{store.alias}: {store.contract} has no {store.version_col}")
    version = str(row[store.version_col])
    if major(version) not in store.majors:
        raise ContractError(f"{store.alias}: contract version {version} not supported "
                            f"(ModelLab accepts major {', '.join(map(str, store.majors))}; {store.doc})")
    return Contract(store.alias, str(path), version, row)


class Inputs:
    def __init__(self, con, contracts: dict, stores: dict):
        self.con, self.contracts, self._stores = con, contracts, stores

    def table(self, alias: str, name: str) -> str:
        """Qualified name of a published table ('feat.catalog' -> 'varlab.feat.catalog'). Refuses a store that is
        not attached and a schema the store's contract does not publish (its internals)."""
        if alias not in self.contracts:
            raise InputError(f"{alias} is not attached")
        schema = name.split(".")[0]
        st = self._stores[alias]
        if name != st.contract and schema not in st.readable and name not in st.tables:
            raise InputError(f"{alias}.{name}: schema {schema} is not published by {alias} "
                             f"(published: {', '.join(st.readable + st.tables)})")
        return f"{alias}.{name}"

    def provenance(self) -> dict:
        """The contract row of every attached store, to record with anything computed from them."""
        return {a: {"path": c.path, **c.row} for a, c in self.contracts.items()}


@contextmanager
def open_stores(*aliases, stores: dict = STORES):
    """Attach the named stores (default: all) read-only, check their contracts, and close the connection on exit."""
    aliases = aliases or tuple(stores)
    unknown = [a for a in aliases if a not in stores]
    if unknown:
        raise InputError(f"unknown store(s): {', '.join(unknown)} (known: {', '.join(stores)})")
    con = duckdb.connect()
    try:
        contracts = {a: attach(con, stores[a]) for a in aliases}
        yield Inputs(con, contracts, stores)
    finally:
        con.close()
