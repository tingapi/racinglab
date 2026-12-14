"""VarLabLegacy command line.

    python -m varlablegacy.cli check        # attach DBLab read-only and check the model.* contract
    python -m varlablegacy.cli build-canon  # check, then build canon.event (canonical schema) in outputs/varlablegacy.duckdb
    python -m varlablegacy.cli build-market --lead 60   # check, then canon.market_m060 (needs canon.event) + coverage

The legacy variable build (`build-legacy`) is added in V4 (docs/STATUS.md).
"""
import argparse
import sys
import time

from . import canonical, config, contract, market, source, sources


def main(argv=None):
    p = argparse.ArgumentParser(prog="varlablegacy")
    p.add_argument("--src-db", default=None, help=f"DBLab database (default {config.SRC_DB})")
    p.add_argument("--db", default=None, help=f"VarLabLegacy database (default {config.VLL_DB})")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="check DBLab's model.* contract and the DATA_NOTES rules this code relies on")
    sub.add_parser("build-canon", help="check, then build canon.event (canonical schema, one row per entry)")
    bm = sub.add_parser("build-market", help="check, then build canon.market_<point>: each runner's exchange "
                                             "prices at a decision lead (needs canon.event)")
    bm.add_argument("--lead", type=int, default=60,
                    help=f"seconds before the advertised off, one of {sorted(config.BF_POINTS.values())}")
    a = p.parse_args(argv)
    t0 = time.time()
    try:
        con = source.connect(db=a.db, src_db=a.src_db)
    except source.SourceUnavailable as e:
        print(f"ERROR: {e}")
        return 2
    try:
        try:
            contract.check(con)
        except contract.ContractError as e:
            print(f"ERROR: {e}")
            return 3
        if a.cmd == "build-canon":
            canonical.build(con, sources.get("dblab_gbgb"), check=False)  # checked above
        elif a.cmd == "build-market":
            table = market.runner_snapshot(con, a.lead)
            print("year  runners  %bf_win  %bf_place  %bd_win")
            for y, n, w, pl, bd in market.coverage(con, table):
                print(f"{y}  {n:>8,}  {w:>6}  {pl:>8}  {bd:>6}")
    finally:
        con.close()
    print(f"done in {time.time() - t0:,.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
