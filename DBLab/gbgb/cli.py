"""Command line entry point.

    python -m gbgb.cli load-raw [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--rehash]
"""
import argparse
import datetime as dt
import time

from . import build_core, config, db, load_raw, qa, resolve


def main(argv=None):
    p = argparse.ArgumentParser(prog="gbgb")
    p.add_argument("--db", default=None, help=f"DuckDB file (default {config.DB_PATH})")
    sub = p.add_subparsers(dest="cmd", required=True)

    lr = sub.add_parser("load-raw", help="load new/changed MeetingPages JSON into the raw layer")
    lr.add_argument("--since", help="first day folder to scan, YYYY-MM-DD")
    lr.add_argument("--until", help="last day folder to scan, YYYY-MM-DD")
    lr.add_argument("--rehash", action="store_true", help="hash every file even if size/mtime unchanged")
    lr.add_argument("--workers", type=int, default=None)

    lt = sub.add_parser("load-thedogs", help="load thedogs.co.uk result pages (race-day trainers before Jun 2019)")
    lt.add_argument("--start", help=f"first day, YYYY-MM-DD (default {config.THEDOGS_START})")
    lt.add_argument("--end", help="last day, YYYY-MM-DD (default: all)")
    lt.add_argument("--workers", type=int, default=None)

    ll = sub.add_parser("load-livedata", help="load exchange price snapshots from the tracker's LiveData JSON logs")
    ll.add_argument("--start", help="first day, YYYY-MM-DD (default: all)")
    ll.add_argument("--end", help="last day, YYYY-MM-DD (default: all)")
    ll.add_argument("--workers", type=int, default=None)

    lm = sub.add_parser("ld-track-map", help="derive the LiveData track name -> GBGB track map from loaded data")
    lm.add_argument("--write", action="store_true", help="write ref/ld_track_map.csv (otherwise only report)")

    bc = sub.add_parser("build-core", help="build the core layer from current raw data")
    bc.add_argument("--mode", choices=["full", "incremental"], default="incremental")

    qp = sub.add_parser("qa", help="run quality checks on the core layer")
    qp.add_argument("--legacy", action="store_true", help="list the known (legacy) QA items instead; changes nothing")
    rc = sub.add_parser("resolve-candidates", help="write review/candidates_*.csv of similar names with evidence")
    rc.add_argument("--kinds", default="trainer,parent,owner_group")
    cn = sub.add_parser("check-new-names", help="compare names created since a time with existing names")
    cn.add_argument("--since", help="ISO timestamp, e.g. 2026-12-08T06:00 (default: last 24 hours)")
    ru = sub.add_parser("review-ui", help="open the review viewer for review/candidates_*.csv in a browser")
    ru.add_argument("--port", type=int, default=8765)
    ru.add_argument("--no-browser", action="store_true")
    sub.add_parser("resolve-apply", help="record filled-in review decisions in ref/alias_decisions.csv")

    up = sub.add_parser("update", help="load new/changed files, build core incrementally, run QA")
    up.add_argument("--mode", choices=["lite", "all"], default="lite",
                    help="lite (daily): incremental build, clear new-name pairs decided automatically; "
                         "all (occasional): full build and all candidate lists, no automatic decisions")
    up.add_argument("--since", help="first day folder to scan, YYYY-MM-DD (default: all)")
    up.add_argument("--fetch-days", type=int, default=0,
                    help="first fetch this many complete days (up to yesterday) from the GBGB API (default 0: no fetch)")

    fe = sub.add_parser("fetch", help="download results from the GBGB API into the fetch folder")
    fe.add_argument("--days", type=int, default=7, help="look-back: number of days up to --end (default 7)")
    fe.add_argument("--end", help="last day to fetch, YYYY-MM-DD (default yesterday: complete days only)")
    fe.add_argument("--allow-today", action="store_true", help="allow --end to be today (incomplete day)")
    fe.add_argument("--delay", type=float, default=0.5, help="seconds between requests (default 0.5)")
    fe.add_argument("--dry-run", action="store_true", help="report what would change without writing")

    a = p.parse_args(argv)
    t0 = time.time()
    if a.cmd == "fetch":  # writes JSON files only; never opens the database
        from . import fetch
        fetch.fetch(days=a.days, end=dt.date.fromisoformat(a.end) if a.end else None,
                    delay=a.delay, dry_run=a.dry_run, allow_today=a.allow_today)
        print(f"done in {time.time() - t0:,.1f}s")
        return
    if a.cmd == "review-ui":  # works on the CSV files only; never opens the database
        from . import review_server
        review_server.serve(port=a.port, open_browser=not a.no_browser)
        return
    con = db.connect(a.db)
    try:
        if a.cmd == "load-raw":
            load_raw.load(since=a.since, until=a.until, rehash=a.rehash, workers=a.workers, con=con)
        elif a.cmd == "load-thedogs":
            from . import load_thedogs
            load_thedogs.load(start=a.start, end=a.end, workers=a.workers, con=con)
        elif a.cmd == "load-livedata":
            from . import load_livedata
            load_livedata.load(start=a.start, end=a.end, workers=a.workers, con=con)
        elif a.cmd == "ld-track-map":
            from . import load_livedata
            load_livedata.derive_track_map(con, write=a.write)
        elif a.cmd == "build-core":
            build_core.build(mode=a.mode, con=con)
        elif a.cmd == "qa":
            qa.legacy(con=con) if a.legacy else qa.run(con=con)
        elif a.cmd == "check-new-names":
            since = dt.datetime.fromisoformat(a.since) if a.since else dt.datetime.now() - dt.timedelta(days=1)
            resolve.check_new_names(con, since=since)
            resolve.write_dog_review(con)  # all dogs
        elif a.cmd == "resolve-candidates":
            resolve.write_candidates(con=con, kinds=a.kinds.split(","))
        elif a.cmd == "resolve-apply":
            resolve.apply_decisions()
            resolve.refresh_pending(con)  # so QA shows the decisions now, not after the next update
        elif a.cmd == "update":
            started = dt.datetime.now()
            known_dogs = [r[0] for r in con.execute(
                "SELECT dog_id FROM core.dog").fetchall()] if con.execute(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema='core' AND table_name='dog'"
            ).fetchone()[0] else []
            timed = build_core.timed
            if a.fetch_days:
                from . import fetch
                with timed("fetch"):
                    fetch.fetch(days=a.fetch_days)
            with timed("raw load"):
                load_raw.load(since=a.since, con=con)
            with timed("LiveData load"):
                # exchange prices from LiveData: lite looks back 7 days (days not yet loaded only),
                # all re-checks 60 days (picks up archived or re-copied days)
                ld_days = 7 if a.mode == "lite" else 60
                try:
                    from . import load_livedata
                    load_livedata.load(start=(dt.date.today() - dt.timedelta(days=ld_days)).isoformat(), con=con,
                                       new_days_only=a.mode == "lite")
                except Exception as e:  # noqa: BLE001 - never stops the results update
                    print(f"[WARN] LiveData load failed: {type(e).__name__}: {e}")
            prev_fid = con.execute("SELECT coalesce(max(max_file_id), 0) FROM core.build_log").fetchone()[0] \
                if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='core' "
                               "AND table_name='build_log'").fetchone()[0] else 0
            with timed("core build"):
                build_core.build(mode="incremental" if a.mode == "lite" else "full", con=con)
            with timed("new-name check"):  # new spellings similar to existing names
                n_merged = resolve.check_new_names(con, since=started, auto=a.mode == "lite")
            if n_merged:  # automatic merges of new names: rebuild this run's meetings so they apply now
                with timed("core build (automatic merges)"):
                    build_core.build(mode="incremental", con=con, after_file_id=prev_fid)
            if a.mode == "all":
                with timed("candidate lists"):
                    resolve.write_candidates(con=con)
            with timed("dog check"):
                resolve.check_new_dogs(con, known_dogs)  # new dogIds that look like an existing dog
            with timed("QA"):
                qa.run(con=con)
    finally:
        con.close()
    print(f"done in {time.time() - t0:,.1f}s")


if __name__ == "__main__":
    main()
