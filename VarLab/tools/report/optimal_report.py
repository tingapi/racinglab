"""The recommended win model (docs/OPTIMAL_MODEL.html): the features, the stacked indices and the final learner, as
a ladder of steps on the 112,002 benchmark races of 2017-2019, each step paired against the one before, plus the
walk-forward check of the final model. Reads saved per-race scores only (tools/report/impact_report.py's sources
and outputs/reports/nn/scores_gru/); no fitting.
  python tools/report/optimal_report.py"""
import json
import re
from pathlib import Path

import numpy as np

import impact_report as I

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REP = ROOT / "outputs" / "reports"
F, A = I._F, "BF+ALL+BS+BEP+BR+TF+CT"
BEST = f"{F}+PLW+SEG+REC"
BLUE, ORANGE = I.BLUE, I.ORANGE
NNT = "nn:gru_nodog2s"   # the recommended network: GRU, no dog embedding, two seeds averaged (tools/nn/nodog.sh)

# (label, what it is, (src, cell) new, (src, cell) base, models)
STEPS = [
    ("+ core 80 + comments", "the strongest linear set before this work (old speed figure)",
     ("B", "BF+CORE+CMT"), ("vf", "BF"), I.MODELS),
    ("speed_par version 2", "the speed figure rebuilt, with a trouble-corrected net figure",
     ("A", "BF+CORE+CMT"), ("B", "BF+CORE+CMT"), I.MODELS),
    ("+ E9 speed rating", "Bayesian speed rating per dog (feat.bayes_speed)",
     ("early", "BF+CORE+CMT+BS"), ("A", "BF+CORE+CMT"), I.MODELS),
    ("+ E10 early-pace rating", "Bayesian early-pace rating, heavy-tailed runs (feat.bayes_early)",
     ("form", "BF+CORE+CMT+BS+BEP"), ("early", "BF+CORE+CMT+BS"), I.MODELS),   # the published table, not the
    # prototype (cmp.bayes_refine, 'refine'): +0.0005 too high in LightGBM (tools/benchmark, 2026-12-21)
    ("+ E11 rates + E12 trainer form", "shrunk event rates and trainer form (feat.bayes_rates, feat.bayes_trainer)",
     ("formsrc", "BF+CORE+CMT+BS+BEP+BR+TF"), ("form", "BF+CORE+CMT+BS+BEP"), I.MODELS),
    ("+ E13 change of circumstance", "grade, distance and weight changes (feat.circumstance)",
     ("chgsrc", F), ("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF"), I.MODELS),
    ("+ PLW stacked win index", "a conditional logit on 374 form inputs, fitted on 2015-2016, frozen",
     ("stack2", f"{F}+PLW"), ("stack2", F), I.MODELS),
    ("+ SEG + REC indices", "segment deviations from PLW and a learned recency index, fitted on 2015-2016",
     ("nn", BEST), ("stack2", f"{F}+PLW"), I.MODELS),
    ("+ GRU network", "the neural feature generator's 20 head features, networks trained by date (no dog embedding, "
     "two seeds averaged)", (NNT, f"{BEST}+NNH"), ("nn", BEST), I.MODELS),
    ("every catalog feature", "the 1,551 catalog features in place of core 80 + comments (LightGBM)",
     (NNT, f"{A}+PLW+SEG+REC+NNH"), (NNT, f"{BEST}+NNH"), ("lgbm",)),
]


def wf(cell, m, ys=(2018, 2019)):
    d = "scores_" + NNT[3:] if "NNH" in cell.split("+") else "scores_gru"   # cells without the network: any tag
    return [np.load(REP / "nn" / d / f"wf__{cell}__{m}__{y}.npy") for y in ys]


def ladder():
    rows, cum = [], {m: I.score(I.load("vf", "BF", m)) for m in I.MODELS}
    start = dict(cum)
    for lab, what, new, base, ms in STEPS:
        r = {"label": lab, "what": what}
        for m in I.MODELS:
            if m in ms:
                r[m] = I.paired(I.load(*new, m), I.load(*base, m))
                r[m]["score"] = I.score(I.load(*new, m))
                cum[m] = r[m]["score"]
        rows.append(r)
    return rows, start, cum


def cell(r, w=True):
    if r is None:
        return '<td class="num sub">not fitted</td>'
    cls = "good" if r["lo"] > 0 else "bad" if r["hi"] < 0 else ""
    yrs = f'<br><span class="sub">better in {r["w"]} of 3 years</span>' if w else ""
    return (f'<td class="num {cls}">{r["mu"]:+.4f}<br><span class="sub">{r["lo"]:+.4f} to {r["hi"]:+.4f}</span>'
            f'{yrs}</td>')


def ladder_table(rows, start):
    h = ('<table><tr><th>Step</th><th class="num">Conditional logit<br><span class="sub">gain, 95% interval</span>'
         '</th><th class="num">score</th><th class="num">LightGBM<br><span class="sub">gain, 95% interval</span></th>'
         '<th class="num">score</th></tr>')
    h += (f'<tr><td><b>Betfair at 60 s alone</b><br><span class="sub">the market benchmark</span></td><td></td>'
          f'<td class="num">{start["clogit"]:.4f}</td><td></td><td class="num">{start["lgbm"]:.4f}</td></tr>')
    for i, r in enumerate(rows, 1):
        h += f'<tr><td><b>{i}. {r["label"]}</b><br><span class="sub">{r["what"]}</span></td>'
        for m in I.MODELS:
            h += (cell(r[m]) + f'<td class="num">{r[m]["score"]:.4f}</td>') if m in r else '<td></td><td></td>'
        h += "</tr>"
    return h + "</table>"


def ladder_chart(rows, start):
    """Cumulative score after each step, both models (two series, one axis)."""
    W, H, left, right, top, bot = 720, 300, 52, 16, 16, 92
    n = len(rows) + 1
    vals = {m: [start[m]] + [r[m]["score"] if m in r else None for r in rows] for m in I.MODELS}
    lo, hi = 0.144, 0.172
    x = lambda i: left + 12 + i * (W - left - right - 24) / (n - 1)  # noqa: E731
    y = lambda v: top + (hi - v) / (hi - lo) * (H - top - bot)  # noqa: E731
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;font:12px system-ui,sans-serif" '
         'role="img" aria-label="Score after each step, conditional logit and LightGBM">']
    for t in np.arange(0.145, hi + 1e-9, 0.005):
        s.append(f'<line x1="{left}" x2="{W - right}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="var(--line)"/>'
                 f'<text x="{left - 6}" y="{y(t) + 4:.1f}" text-anchor="end" fill="var(--text-secondary)">'
                 f'{t:.3f}</text>')
    labs = ["Betfair"] + [str(i) for i in range(1, n)]
    for i, lab in enumerate(labs):
        s.append(f'<text x="{x(i):.1f}" y="{H - bot + 16}" text-anchor="middle" fill="var(--text-secondary)">'
                 f'{lab}</text>')
    s.append(f'<text x="{left + (W - left) / 2:.0f}" y="{H - bot + 34}" text-anchor="middle" '
             'fill="var(--text-secondary)">step (as in the table)</text>')
    for m, col in zip(I.MODELS, (BLUE, ORANGE)):
        pts = [(x(i), y(v), v, labs[i]) for i, v in enumerate(vals[m]) if v is not None]
        s.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b, _, _ in pts)}" fill="none" '
                 f'stroke="{col}" stroke-width="2"/>')
        for a, b, v, lab in pts:
            s.append(f'<g><title>{I.MNAME[m]}, step {lab}: {v:.4f}</title><circle cx="{a:.1f}" cy="{b:.1f}" r="4" '
                     f'fill="{col}" stroke="var(--surface, #fff)" stroke-width="2"/></g>')
        a, b, v, _ = pts[-1]
        s.append(f'<text x="{a - 8:.1f}" y="{b - 9:.1f}" text-anchor="end" fill="var(--text-primary)">'
                 f'{v:.4f}</text>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:{BLUE}"></i>conditional logit</span>'
           f'<span><i style="background:{ORANGE}"></i>LightGBM (Betfair offset)</span></div>')
    return leg + "".join(s)


def wf_table():
    rows = [("The core set: Betfair + core 80 + comments + E9-E13", F, None, I.MODELS),
            ("+ PLW + SEG + REC (BEST)", BEST, F, I.MODELS),
            ("+ the GRU network", f"{BEST}+NNH", BEST, I.MODELS),
            ("Every catalog feature in place of core 80 + comments", f"{A}+PLW+SEG+REC+NNH", f"{BEST}+NNH", ("lgbm",))]
    h = ('<table><tr><th>Walk-forward (final model trained on earlier years)</th><th class="num">Conditional logit'
         '</th><th class="num">LightGBM</th></tr>')
    for lab, new, base, ms in rows:
        h += f"<tr><td>{lab}</td>"
        for m in I.MODELS:
            if m not in ms:
                h += '<td class="num sub">not fitted</td>'
                continue
            sc = I.score(wf(new, m))
            if base is None:
                h += f'<td class="num">{sc:.4f}</td>'
                continue
            a, b = wf(new, m), wf(base, m)
            r = I.paired(a, b)
            cls = "good" if r["lo"] > 0 else "bad" if r["hi"] < 0 else ""
            yrs = ", ".join(f"{(p - q).mean():+.4f}" for p, q in zip(a, b))
            h += (f'<td class="num {cls}">{r["mu"]:+.4f} → {sc:.4f}<br><span class="sub">{r["lo"]:+.4f} to '
                  f'{r["hi"]:+.4f}</span><br><span class="sub">2018, 2019: {yrs}</span></td>')
        h += "</tr>"
    return h + "</table>"


def facts(rows, start, cum):
    pr = lambda r: f'{r["mu"]:+.4f}'  # noqa: E731
    stack = {m: I.paired(I.load(NNT, f"{BEST}+NNH", m), I.load("stack2", F, m)) for m in I.MODELS}
    tot = {m: I.paired(I.load(NNT, f"{BEST}+NNH", m), I.load("vf", "BF", m)) for m in I.MODELS}
    lc = {m: I.paired(I.load(NNT, f"{BEST}+NNH", "lgbm"), I.load(NNT, f"{BEST}+NNH", "clogit"))
          for m in ("x",)}["x"]
    final = I.score(I.load(NNT, f"{A}+PLW+SEG+REC+NNH", "lgbm"))
    allf = I.paired(I.load(NNT, f"{A}+PLW+SEG+REC+NNH", "lgbm"), I.load("vf", "BF", "lgbm"))
    d, dg = (json.loads((REP / "nn" / n).read_text()) for n in ("direct.json", f"direct_{NNT[3:]}.json"))
    gain_bf = final - start["lgbm"]
    return {"START_L": f'{start["lgbm"]:.4f}', "START_C": f'{start["clogit"]:.4f}', "FINAL_L": f"{final:.4f}",
            "CORE_L": f'{cum["lgbm"]:.4f}', "BESTNN_C": f'{I.score(I.load(NNT, f"{BEST}+NNH", "clogit")):.4f}',
            "BESTNN_L": f'{I.score(I.load(NNT, f"{BEST}+NNH", "lgbm")):.4f}',
            "F_L": f'{I.score(I.load("stack2", F, "lgbm")):.4f}', "F_C": f'{I.score(I.load("stack2", F, "clogit")):.4f}',
            "STACK_C": pr(stack["clogit"]), "STACK_L": pr(stack["lgbm"]),
            "TOT_L": pr(allf), "TOT_L_CI": f'{allf["lo"]:+.4f} to {allf["hi"]:+.4f}',
            "EDGE_X": f'{gain_bf / start["lgbm"] * 100:.0f}%',
            "LC": pr(lc), "LC_CI": f'{lc["lo"]:+.4f} to {lc["hi"]:+.4f}', "LC_W": str(lc["w"]),
            "D_GRU": f'{dg["NN"]:.4f}', "D_EMA": f'{d["NN"]:.4f}', "D_PLW": f'{d["PLW"]:.4f}',
            "D_BF": f'{d["Betfair m060"]:.4f}', "D_E9": f'{d["E9"]:.4f}',
            "S_PLW_L": pr(rows[6]["lgbm"]), "S_PLW_C": pr(rows[6]["clogit"]),
            "S_SR_L": pr(rows[7]["lgbm"]), "S_SR_C": pr(rows[7]["clogit"]),
            "S_NN_L": pr(rows[8]["lgbm"]), "S_NN_C": pr(rows[8]["clogit"]), "S_ALL_L": pr(rows[9]["lgbm"]),
            "S_ALL_L_CI": f'{rows[9]["lgbm"]["lo"]:+.4f} to {rows[9]["lgbm"]["hi"]:+.4f}',
            "S_ALL_W": str(rows[9]["lgbm"]["w"]), **nodog_all()}


def nodog_all():
    """The final model with the recommended network against the GRU network of 18 December (dog embedding, 1 seed)."""
    c = f"{A}+PLW+SEG+REC+NNH"
    p = I.paired(I.load(NNT, c, "lgbm"), I.load("nngru", c, "lgbm"))
    a = [np.load(REP / "nn" / f"scores_{NNT[3:]}" / f"wf__{c}__lgbm__{y}.npy") for y in (2018, 2019)]
    b = [np.load(REP / "nn" / "scores_gru" / f"wf__{c}__lgbm__{y}.npy") for y in (2018, 2019)]
    w = I.paired(a, b)
    return {"NODOG_ALL": f'{p["mu"]:+.4f} ({p["lo"]:+.4f} to {p["hi"]:+.4f}, {p["w"]} of 3 years)',
            "NODOG_ALL_WF": f'{w["mu"]:+.4f} ({w["lo"]:+.4f} to {w["hi"]:+.4f}, {w["w"]} of 2)'}


def main():
    style = re.search(r"<style>.*?</style>", (HERE / "report_template.html").read_text(encoding="utf-8"),
                      re.S).group(0)
    rows, start, cum = ladder()
    Fv = {"STYLE": style, "LADDER": ladder_table(rows, start), "CHART": ladder_chart(rows, start),
          "WF_TABLE": wf_table(), "N": "112,002", **facts(rows, start, cum)}
    t = (HERE / "optimal_template.html").read_text(encoding="utf-8")
    for k, v in Fv.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", t)
    assert not left, left
    out = ROOT / "docs" / "OPTIMAL_MODEL.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
