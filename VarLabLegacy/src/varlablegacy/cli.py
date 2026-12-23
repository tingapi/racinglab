"""VarLabLegacy command line.

    python -m varlablegacy.cli check        # attach DBLab read-only and check the model.* contract
    python -m varlablegacy.cli build-canon  # check, then build canon.event (canonical schema) in outputs/varlablegacy.duckdb, screened
    python -m varlablegacy.cli build-market --lead 60   # check, then canon.market_m060 (needs canon.event) + coverage
    python -m varlablegacy.cli build-legacy [--first 2014-01 --last 2026-11 --lead 60] [--resume] [--stop-at 05:30]
    python -m varlablegacy.cli publish --dblab-builds 36,37   # legacy.contract (the store's version)
    python -m varlablegacy.cli asat-legacy --day 2019-06-15 [--day ...]   # as-at harness of the legacy build
"""
import argparse
import sys
import time

import datetime as dt

from . import canonical, config, contract, market, quality, source, sources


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
    bl = sub.add_parser("build-legacy", help="the legacy variables over the history -> feat.lg_* + feat.catalog "
                                             "(needs canon.event)")
    bl.add_argument("--first", default="2014-01", help="first month YYYY-MM (state starts empty there)")
    bl.add_argument("--last", default=None, help="last month YYYY-MM (default: DBLab's data_to)")
    bl.add_argument("--lead", type=int, default=60, help="decision lead (s) for the current race's prices")
    bl.add_argument("--resume", action="store_true", help="continue from the last saved month (outputs/legacy_state)")
    bl.add_argument("--stop-at", default=None, help="HH:MM: start no month that would end after this time "
                                                    "(e.g. 05:30, before DBLab's 06:00 update)")
    bl.add_argument("--min-free-gb", type=float, default=None,
                    help="pause after any month that leaves less free memory than this (GB)")
    pb = sub.add_parser("publish", help="write legacy.contract from the finished store (V5)")
    pb.add_argument("--dblab-builds", required=True, help="DBLab build ids the build read, e.g. 36,37")
    ah = sub.add_parser("asat-legacy", help="as-at harness of the legacy build for target days")
    ah.add_argument("--day", action="append", required=True, help="target day YYYY-MM-DD (repeatable)")
    ah.add_argument("--warm", type=int, default=1, help="months of state before the target month")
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
            quality.screen(con)          # VarLab's data-quality screens (forked): canon.event_raw, qa.flag
            market.build_screen(con)     # qa.market (M1, M2): varlablegacy.market serves only passing snapshots
        elif a.cmd == "build-legacy":
            from . import build
            first = dt.date.fromisoformat(a.first + "-01")
            last = None
            if a.last:
                y, m = map(int, a.last.split("-"))
                last = (dt.date(y, m, 28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
            stop_at = None
            if a.stop_at:
                hh, mm = map(int, a.stop_at.split(":"))
                now = dt.datetime.now()
                stop_at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if stop_at <= now:
                    stop_at += dt.timedelta(days=1)
            if not build.build(con, first, last, a.lead, resume=a.resume, stop_at=stop_at,
                               min_free_gb=a.min_free_gb):
                print("paused; continue with build-legacy --resume")
                return 3
        elif a.cmd == "publish":
            from . import publish
            print(publish.publish(con, a.dblab_builds).T.to_string(header=False))
        elif a.cmd == "asat-legacy":
            from . import asat_legacy
            bad = 0
            for d in a.day:
                r = asat_legacy.check(con, dt.date.fromisoformat(d), a.warm)
                if r.mismatches or not r.control_differs:
                    bad += 1
                    print("  mismatches:", dict(list(r.mismatches.items())[:20]))
            if bad:
                print(f"ERROR: {bad} target day(s) failed the as-at check")
                return 4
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
