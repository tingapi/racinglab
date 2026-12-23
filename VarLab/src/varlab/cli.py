"""VarLab command line.

    python -m varlab.cli check        # attach DBLab read-only and check the model.* contract
    python -m varlab.cli build-canon  # check, then build canon.event (canonical schema) in outputs/varlab.duckdb,
                                      # screened (varlab.quality: canon.event_raw, qa.flag, qa.market)
    python -m varlab.cli build-measures  # meas.run: bounded per-run measures (needs canon.event)
    python -m varlab.cli build-speed-par   # geo.* + cmt.token + meas.cmt + meas.speed_par: geometry, comments parsed,
                                           # pars, day allowance, speed_par version 2 (needs meas.run)
    python -m varlab.cli build-comments  # meas.trouble_cost (refitted) + meas.feat (needs meas.speed_par)
    python -m varlab.cli build-features [--tables hist_rnr ...]  # feat.* + feat.catalog (needs meas.run)
    python -m varlab.cli build-market --lead 60   # check, then canon.market_m060 (needs canon.event) + coverage
"""
import argparse
import sys
import time

from . import canonical, comments, config, contract, speed_par, geometry, market, measures, quality, source, sources


def main(argv=None):
    p = argparse.ArgumentParser(prog="varlab")
    p.add_argument("--src-db", default=None, help=f"DBLab database (default {config.SRC_DB})")
    p.add_argument("--db", default=None, help=f"VarLab database (default {config.VARLAB_DB})")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="check DBLab's model.* contract and the DATA_NOTES rules VarLab relies on")
    sub.add_parser("build-canon", help="check, then build canon.event (canonical schema, one row per entry)")
    sub.add_parser("build-measures", help="meas.run: bounded per-run measures (NFP, capped time, speed, early / "
                                          "late pace, places gained); needs canon.event")
    sub.add_parser("build-speed-par", help="geo.* and meas.speed_par: track geometry, pars, day allowance, speed vs par")
    sub.add_parser("build-comments", help="cmt.token, meas.cmt and meas.feat: parsed comments, comment-qualified speed vs par")
    bf = sub.add_parser("build-features", help="feature tables feat.* and feat.catalog (needs meas.feat)")
    bf.add_argument("--tables", nargs="*", default=None, help="only these tables (default all)")
    bm = sub.add_parser("build-market", help="check, then build canon.market_<point>: each runner's exchange "
                                             "prices at a decision lead (needs canon.event)")
    bm.add_argument("--lead", type=int, default=60,
                    help=f"seconds before the advertised off, one of {sorted(config.BF_POINTS.values())}")
    a = p.parse_args(argv)
    t0 = time.time()
    try:
        con = source.connect(varlab_db=a.db, src_db=a.src_db)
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
            quality.screen(con)                 # docs/DATA_QUALITY.md: before any measure reads canon.event
            market.build_screen(con)
        elif a.cmd == "build-measures":
            measures.build(con)
        elif a.cmd == "build-speed-par":
            geometry.build(con)
            comments.build(con)              # the clean-run rule reads meas.cmt
            speed_par.build(con)
        elif a.cmd == "build-comments":
            from . import trouble
            comments.build(con)
            trouble.fit(con)
            comments.combine(con)
        elif a.cmd == "build-features":
            from .features import build as fbuild
            fbuild.build(con, a.tables)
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
