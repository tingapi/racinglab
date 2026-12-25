"""Build feature tables into the store (feat.*) and record them in feat.catalog."""
import time

from .. import canonical, store
from . import e1, e4, e5, e6, e7, e8, e9, e10, e11, e12, e13, e20, e21

FAMILY_MODULES = [e1, e4, e5, e9, e10, e6, e7, e8, e11, e12, e13, e20, e21]   # e4 reads e1, e7 e1-e6, e13 e9: keep the order


def all_tables():
    return [(m, t) for m in FAMILY_MODULES for t in m.tables()]


def build(con, tables=None, events="canon.event", runs="meas.feat", log=print):
    caps = frozenset(canonical.supplied(con))
    source = con.execute("SELECT source FROM canon.contract").fetchone()[0]
    done = []
    for mod, tbl in all_tables():
        if tables and tbl not in tables:
            continue
        t0 = time.time()
        w = store.TableWriter(con, tbl)
        _, _, skipped = mod.compute(con, tbl, events, runs, caps=caps, on_chunk=w.write)
        entries = mod.catalog(tbl, caps)
        if not w.started:
            log(f"feat.{tbl}: nothing to build for {source}")
            continue
        store.record(con, tbl, entries, skipped, source, events)
        log(f"feat.{tbl}: {w.n:,} rows, {len(entries)} features"
            + (f", {len(skipped)} skipped" if skipped else "") + f" ({time.time() - t0:,.0f}s)")
        done.append(tbl)
    return done
