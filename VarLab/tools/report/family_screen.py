"""Screens every feature table as a family (selection years): alone, added to Betfair + the speed_par base, and added
to Betfair + core 80. Appends tables not yet in outputs/reports/family_screen.csv (delete a row to redo it).
Run: .venv/Scripts/python tools/report/family_screen.py (read-only on outputs/varlab.duckdb; about 1-3 min a table)."""
import csv, time, duckdb
from varlab import config, report
from varlab.features import core_set
con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
tbl_of = dict(con.execute("SELECT name, tbl FROM feat.catalog").fetchall())
core = [n for n, _ in core_set.CORE]
BF, base = report.BF, list(report.SPEED_PAR_BASE)
f = lambda cols: report.screen_set(con, cols, tbl_of)[1]
ref = {"bf+base": f([BF] + base), "bf+core": f([BF] + core)}
out = open(config.VARLAB_DB.parent / "reports" / "family_screen.csv", "a", newline="")
w = csv.writer(out)
done = {r[0] for r in csv.reader(open(config.VARLAB_DB.parent / "reports" / "family_screen.csv"))}
if not done:
    w.writerow(["tbl", "n", "alone", "bf_base_new", "bf_core_new", "ref_bf_base", "ref_bf_core"])
for t in sorted(set(tbl_of.values()) - done):
    new = [n for n, tt in tbl_of.items() if tt == t]
    t0 = time.time()
    extra = [n for n in new if n not in core and n not in base]
    row = [t, len(new), f(new), f([BF] + base + [n for n in new if n not in base]),
           f([BF] + core + extra) if extra else ref["bf+core"], ref["bf+base"], ref["bf+core"]]
    w.writerow(row); out.flush()
    print(t, [round(x, 4) if isinstance(x, float) else x for x in row[1:]], f"{time.time()-t0:.0f}s", flush=True)
