"""VarLab command line.

    python -m varlab.cli check        # attach DBLab read-only and check the model.* contract
    python -m varlab.cli build-base   # check, then build base.event in outputs/varlab.duckdb
"""
import argparse
import sys
import time

from . import base, config, contract, source


def main(argv=None):
    p = argparse.ArgumentParser(prog="varlab")
    p.add_argument("--src-db", default=None, help=f"DBLab database (default {config.SRC_DB})")
    p.add_argument("--db", default=None, help=f"VarLab database (default {config.VARLAB_DB})")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="check DBLab's model.* contract and the DATA_NOTES rules VarLab relies on")
    sub.add_parser("build-base", help="check, then build base.event (one row per runner)")
    a = p.parse_args(argv)
    t0 = time.time()
    try:
        con = source.connect(varlab_db=a.db, src_db=a.src_db)
    except source.SourceUnavailable as e:
        print(f"ERROR: {e}")
        return 2
    try:
        try:
            info = contract.check(con)
        except contract.ContractError as e:
            print(f"ERROR: {e}")
            return 3
        if a.cmd == "build-base":
            base.build(con, build_id=info["build_id"])
    finally:
        con.close()
    print(f"done in {time.time() - t0:,.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
