"""Builds docs/PILOT_REPORT.html from outputs/reports/family_screen.csv (family_screen.py), report_template.html and
family_notes.html. Prose and the cross-search / half-life numbers live in the template (from docs/STATUS.md and
outputs/reports/lattice_stage*.csv); the family table is generated. Run: .venv/Scripts/python tools/report/make_report.py"""
import csv
import html
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab.features import core_set  # noqa: E402

IN_CORE = Counter(t for _, t in core_set.CORE)
RACES = 112_000   # benchmark races (selection years)

fam = list(csv.DictReader(open(ROOT / "outputs/reports/family_screen.csv")))
for r in fam:
    for k in ("alone", "bf_base_new", "bf_core_new", "ref_bf_base", "ref_bf_core"):
        r[k] = float(r[k])
    r["n"] = int(r["n"])
    r["in_core"] = IN_CORE.get(r["tbl"], 0)
    r["raw_base"] = r["bf_base_new"] - r["ref_bf_base"]
    r["raw_core"] = r["bf_core_new"] - r["ref_bf_core"]
    r["d_base"] = r["raw_base"] - r["n"] / (2 * RACES)                       # net of in-sample optimism
    r["d_core"] = r["raw_core"] - (r["n"] - r["in_core"]) / (2 * RACES)

LABEL = {
    "hist_rnr": ("Historic form", "runner, runner × grade / track / distance / trap: NFP, win, top 3, time, sectionals, behind", 1),
    "seq_rnr": ("Last runs, days since, change", "last 1-3 runs, best / mean of recent speed_par, layoffs, first time at track", 1),
    "trial_rnr": ("Trials (placing, timing)", "trial NFP (3+ runners), trials since last race, days since trial", 1),
    "conn_trn": ("Trainer", "trainer and trainer × track: win, NFP, speed_par, recent strike rate", 1),
    "conn_sir": ("Sire", "sire's runners: win, NFP, speed_par", 1),
    "conn_dam": ("Dam", "dam's runners: win, NFP, speed_par", 1),
    "ctx_trk": ("Context: track × distance × trap", "trap bias", 1),
    "hist_speed_par": ("Speed vs par", "speed vs par: mean / max by runner × track / distance, decays", 2),
    "any_speed_par": ("Speed vs par incl. trials", "race + trial speed_par (trial offset by field size)", 2),
    "trial_speed_par": ("Trial speed_par", "trial-only speed_par", 2),
    "geo_rnr": ("Runner × track geometry", "speed_par and NFP by lap-length band, hare type", 2),
    "ctx_geo": ("Context: geometry", "lap length, run to the first bend, bends (race-level)", 2),
    "ctx_allow": ("Context: day allowance", "the day's track variant (race-level)", 2),
    "cmt_rnr": ("Comments: style and trouble", "run style, breaks, trouble shares from parsed comments", 3),
    "cmt_ctx": ("Comments × trap / track", "style and trouble by trap and track", 3),
    "speed_par_q": ("Comment-qualified speed_par", "clean / clean-race / traffic speed_par and NFP", 3),
    "shp": ("Race shape", "today's field: early-pace rank, neighbours, crossing risk", 4),
    "h2h": ("Head to head", "past meetings with today's opponents", 4),
    "mup": ("Match-up", "quality of opponents faced, beaten and beaten by", 4),
    "elo": ("Glicko ratings", "sequential rating with uncertainty", 5),
    "massey": ("Massey ratings", "weekly solve on NFP and speed_par margins", 5),
    "lsq": ("Run-rating least squares", "runner + trap + sire + dam = seconds behind / speed_par; exact weekly solve", 5),
    "prk": ("PageRank and Keener", "who beat whom, weekly, per game (PageRank 0.035 alone; Keener weak)", 5),
    "mkt_m060": ("Today's market (60 s)", "Betfair win / place / exacta, Betdaq, drift, spread", 6),
    "vsm": ("Past market vs results", "how fancied, residuals, steam and late money", 6),
    "trf": ("Within-race transforms", "rank, minus field mean, z-score of the 80 core features", 7),
    "xs_rnr": ("Crosses: dog × context", "13 chosen crosses of the dog with track / distance / grade / trap, up to depth 4; chosen half-lives, offset from parent", "X"),
    "xs_trn": ("Crosses: trainer (other dogs)", "trainer and trainer × track from the trainer's other dogs' runs", "X"),
    "xs_own": ("Crosses: owner (other dogs)", "owner from the owner's other dogs' runs", "X"),
    "xs_sir": ("Crosses: sire (other dogs)", "sire from the sire's other offspring", "X"),
    "xs_dam": ("Crosses: dam (other dogs)", "dam from the dam's other offspring", "X"),
    "xs_ctx": ("Crosses: context only", "all 15 crosses of track, distance, grade and trap (mostly race-level)", "X"),
}


def verdict(r):
    if r["tbl"] == "mkt_m060":
        return "benchmark", "the market itself: adds little beyond its own mid price"
    if r["d_core"] >= 0.0010:
        return "strong", "adds beyond Betfair + speed_par and still beyond the core 80"
    if r["d_base"] >= 0.0010:
        return "useful", "adds beyond Betfair + speed_par; its best features (in or near the core) carry it"
    if r["d_base"] >= 0.0003:
        return "minor", "small addition"
    return "weak", "little or nothing in a linear screen"


def bar(v, vmax, title):
    w = 0 if vmax <= 0 else max(0.0, v) / vmax * 100
    return f'<div class="bar" title="{html.escape(title)}"><span style="width:{w:.1f}%"></span></div>'


fam.sort(key=lambda r: -r["d_base"])
oth = [r for r in fam if r["tbl"] != "mkt_m060"]
max_alone = max(r["alone"] for r in oth)
max_base = max(r["d_base"] for r in oth)
max_core = max(r["d_core"] for r in oth)
ref_base, ref_core = fam[0]["ref_bf_base"], fam[0]["ref_bf_core"]

rows = []
for r in fam:
    name, desc, step = LABEL.get(r["tbl"], (r["tbl"], "", ""))
    v, why = verdict(r)
    mk = r["tbl"] == "mkt_m060"
    rows.append(f"""<tr>
<td><b>{html.escape(name)}</b><div class="sub">{html.escape(desc)} · <code>feat.{r['tbl']}</code> · {'cross search' if step == 'X' else f'step {step}'}</div></td>
<td class="num">{r['n']}<div class="sub">{r['in_core']} in core</div></td>
<td class="num">{r['alone']:.4f}</td><td>{'' if mk else bar(r['alone'], max_alone, f"{name}: {r['alone']:.4f} nats alone")}</td>
<td class="num">{r['d_base']:+.4f}</td><td>{'' if mk else bar(r['d_base'], max_base, f"{name}: {r['d_base']:+.4f} net ({r['raw_base']:+.4f} before optimism) over BF + speed_par")}</td>
<td class="num">{r['d_core']:+.4f}</td><td>{'' if mk else bar(r['d_core'], max_core, f"{name}: {r['d_core']:+.4f} net ({r['raw_core']:+.4f} before optimism) over BF + core 80")}</td>
<td><span class="tag {v}">{v}</span><div class="sub">{why}</div></td></tr>""")

page = ((HERE / "report_template.html").read_text(encoding="utf-8")
        .replace("{{FAMILY_ROWS}}", "\n".join(rows))
        .replace("{{FAMILY_NOTES}}", (HERE / "family_notes.html").read_text(encoding="utf-8"))
        .replace("{{REF_BASE}}", f"{ref_base:.4f}").replace("{{REF_CORE}}", f"{ref_core:.4f}"))
(ROOT / "docs/PILOT_REPORT.html").write_text(page, encoding="utf-8", newline="\n")
print("written", len(fam), "families")
for r in fam:
    print(f"{r['tbl']:10s} n {r['n']:3d} core {r['in_core']:2d} alone {r['alone']:.4f} base {r['d_base']:+.4f} "
          f"core {r['d_core']:+.4f} {verdict(r)[0]}")
