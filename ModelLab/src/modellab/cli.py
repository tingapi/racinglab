"""modellab check [store ...]: attach the stores read-only, check each contract, print the result.

This opens the real store files. Run it only when no other component is writing to them (DBLab's 06:00 update,
a VarLab or VarLabLegacy build): while it holds a file open, the owner cannot open it for writing.
"""
import argparse
import sys

from .config import STORES
from .inputs import InputError, open_stores


def check(aliases) -> int:
    bad = 0
    for a in aliases:
        try:
            with open_stores(a) as inp:
                c = inp.contracts[a]
                print(f"{a:13} OK    version {c.version}  {c.path}")
                for k, v in c.row.items():
                    print(f"{'':13}       {k} = {v}")
        except InputError as e:
            bad += 1
            print(f"{a:13} FAIL  {type(e).__name__}: {e}")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="modellab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check the upstream stores' contracts (opens the real files)")
    c.add_argument("stores", nargs="*", help=f"any of {', '.join(STORES)} (default: all)")
    b = sub.add_parser("bench-varlab", help="replicate VarLab's pre-complex benchmark (load opens the VarLab store)")
    b.add_argument("what", choices=["load", "run", "compare", "all"])
    b.add_argument("--allow-drift", action="store_true", help="load even if the store changed since the reference")
    lg = sub.add_parser("bench-legacy", help="VarLabLegacy over the benchmark (load opens the VarLabLegacy store)")
    lg.add_argument("what", choices=["load", "run", "report", "all", "followup", "followup-report"])
    lg.add_argument("--sets", nargs="*", help="blocks to fit (default: ALL and every family)")
    args = ap.parse_args(argv)
    if args.cmd == "bench-legacy":
        import json
        from .bench import legacy as bl
        fn = {"load": bl.load, "run": lambda: bl.run(args.sets), "report": bl.report, "followup": bl.followup,
              "followup-report": bl.followup_report}
        for s in (["load", "run", "report"] if args.what == "all" else [args.what]):
            r = fn[s]()
            print(s, json.dumps({k: v for k, v in r.items() if k != "provenance"}, default=str)[:3000])
        return 0
    if args.cmd == "check":
        return check(args.stores or list(STORES))
    if args.cmd == "bench-varlab":
        import json
        from .bench import varlab as bv
        steps = ["load", "run", "compare"] if args.what == "all" else [args.what]
        for s in steps:
            r = bv.load(args.allow_drift) if s == "load" else bv.run() if s == "run" else bv.compare()
            if s == "compare":
                print(f"verdict: {r['verdict']}  (report: ModelLab/reports/varlab_benchmark.md)")
            else:
                print(s, json.dumps({k: v for k, v in r.items() if k not in ("columns", "provenance")}, default=str)[:2000])
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
