"""The E9-E13 variables explained for a human reader (docs/E9_E13_VARIABLES.html): what each family captures, how it
is built (settings read from the modules' PARAMS), a worked example from the store, its columns (from each module's
FEATURES), what it adds (the optimal ladder's steps 3-6), and whether a further Kalman filter would add anything.
Reads varlab.duckdb read-only and saved scores; no fitting.
  python tools/report/variables_report.py"""
import html
import math
import re
import sys
from pathlib import Path

import duckdb
import numpy as np

import impact_report as I
import optimal_report as O

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab import config  # noqa: E402
from varlab.features import e9, e10, e11, e12, e13  # noqa: E402

BLUE, ORANGE = I.BLUE, I.ORANGE
MODS = (("E9", e9, "bys"), ("E10", e10, "bep"), ("E11", e11, "br"), ("E12", e12, "btf"), ("E13", e13, "cc"))


def gains():
    """The optimal ladder's steps 3-6 (E9; E10; E11 + E12; E13), both learners."""
    rows, start, cum = O.ladder()
    edge = cum["lgbm"] - start["lgbm"]
    out = {"EDGE": f"{edge:.4f}", "EDGE_SHARE": f"{0.001 / edge:.0%}"}
    for key, i in (("E9", 2), ("E10", 3), ("E1112", 4), ("E13", 5)):
        for m, tag in (("clogit", "C"), ("lgbm", "L")):
            r = rows[i][m]
            out[f"G_{key}_{tag}"] = f'{r["mu"]:+.4f}'
            out[f"G_{key}_{tag}_W"] = str(r["w"])
    return out


def example_dog(con):
    """A fixed rule: the lowest runner_id whose whole career lies in 2017-2019, with 45-70 clean runs and a break of
    90+ days in 2018-2019 (so the chart shows the rating settling and then widening after a break)."""
    return con.execute("""
        WITH r AS (SELECT runner_id, race_date, clean_run,
                          race_date - lag(race_date) OVER (PARTITION BY runner_id ORDER BY race_date) AS gap
                   FROM meas.feat)
        SELECT runner_id, max(CASE WHEN gap >= 90 AND year(race_date) BETWEEN 2018 AND 2019 THEN race_date END) AS back,
               max(gap) AS gap
        FROM r GROUP BY 1
        HAVING sum(clean_run::INT) BETWEEN 45 AND 70 AND back IS NOT NULL
           AND year(min(race_date)) >= 2017 AND year(max(race_date)) <= 2019
        ORDER BY runner_id LIMIT 1""").fetchone()


def dog_runs(con, dog):
    return con.execute(f"""
        SELECT f.race_date, f.race_kind, f.clean_run, f.speed_par_net, f.place, s.bys__mu, s.bys__sd_post,
               s.bys__sd_pred, s.bys__n_runs, f.race_id
        FROM meas.feat f LEFT JOIN feat.bayes_speed s USING (race_id, runner_id)
        WHERE f.runner_id = {int(dog)} ORDER BY f.race_date, f.race_id""").fetchall()


def e9_chart(runs, back, gap):
    """Each run's figure (dots) and the rating before it (line) with +-1 posterior s.d. (band); one axis."""
    W, H, left, right, top, bot = 720, 300, 52, 16, 28, 44
    d0 = runs[0][0]
    xs = [(r[0] - d0).days for r in runs]
    ys = [r[3] for r in runs if r[3] is not None and r[2]] + [r[5] for r in runs if r[5] is not None]
    lo, hi = math.floor(min(ys) - 0.5), math.ceil(max(ys) + 0.5)
    span = max(xs) or 1
    x = lambda v: left + v / span * (W - left - right)  # noqa: E731
    y = lambda v: top + (hi - v) / (hi - lo) * (H - top - bot)  # noqa: E731
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;font:12px system-ui,sans-serif" role="img" '
         'aria-label="One dog\'s speed figures and its E9 rating before each run">']
    for t in range(lo, hi + 1):
        s.append(f'<line x1="{left}" x2="{W - right}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="var(--line)"/>'
                 f'<text x="{left - 6}" y="{y(t) + 4:.1f}" text-anchor="end" fill="var(--text-secondary)">{t}</text>')
    yr = {}
    for r, xv in zip(runs, xs):
        yr.setdefault(r[0].year, xv)
    for yy, xv in yr.items():
        s.append(f'<text x="{x(xv):.1f}" y="{H - bot + 18}" fill="var(--text-secondary)">{yy}</text>')
    s.append(f'<text x="{left + (W - left - right) / 2:.0f}" y="{H - 6}" text-anchor="middle" '
             'fill="var(--text-secondary)">date of the run</text>')
    rated = [(xv, r) for xv, r in zip(xs, runs) if r[5] is not None]
    up = " ".join(f"{x(xv):.1f},{y(r[5] + r[6]):.1f}" for xv, r in rated)
    dn = " ".join(f"{x(xv):.1f},{y(r[5] - r[6]):.1f}" for xv, r in reversed(rated))
    s.append(f'<polygon points="{up} {dn}" fill="{ORANGE}" fill-opacity="0.18" stroke="none"/>')
    s.append(f'<polyline points="{" ".join(f"{x(xv):.1f},{y(r[5]):.1f}" for xv, r in rated)}" fill="none" '
             f'stroke="{ORANGE}" stroke-width="2"/>')
    bx = x((back - d0).days)
    s.append(f'<line x1="{bx:.1f}" x2="{bx:.1f}" y1="{top}" y2="{H - bot}" stroke="var(--text-secondary)" '
             f'stroke-dasharray="4 4"/><text x="{bx + 6:.1f}" y="{top + 12}" fill="var(--text-secondary)">back after '
             f'{gap} days off: the band widens</text>')
    for xv, r in zip(xs, runs):
        if r[3] is None:
            continue
        kind = "trial" if r[1] != "race" else "race"
        clean = bool(r[2])
        fill = BLUE if clean and kind == "race" else "var(--surface, #fff)"
        stroke = BLUE if clean else "var(--text-secondary)"
        tip = (f"{r[0]:%d %b %Y}, {kind}{'' if clean else ' (not clean: ignored)'}: figure {r[3]:.2f}"
               + (f"; rating before it {r[5]:.2f} ± {r[6]:.2f}" if r[5] is not None else "")
               + (f"; finished {int(r[4])}" if r[4] is not None and kind == "race" else ""))
        s.append(f'<g><title>{html.escape(tip)}</title><circle cx="{x(xv):.1f}" cy="{y(r[3]):.1f}" r="4" '
                 f'fill="{fill}" stroke="{stroke}" stroke-width="2"/></g>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:{BLUE}"></i>clean race run (its figure)</span>'
           '<span><i style="background:transparent;border:2px solid ' + BLUE + '"></i>clean trial</span>'
           '<span><i style="background:transparent;border:2px solid var(--text-secondary)"></i>not clean: '
           'ignored by the filter</span>'
           f'<span><i style="background:{ORANGE}"></i>E9 rating before the run, ± 1 s.d. band</span></div>')
    return leg + "".join(s)


CARD = [("Trap", "start_pos", "{:.0f}"), ("E9 rating", "bys__mu", "{:.2f}"), ("±", "bys__sd_pred", "{:.2f}"),
        ("E9 P(win)", "bys__p_win", "{:.0%}"), ("E10 early", "bep__mu", "{:.2f}"),
        ("E10 P(lead)", "bep__p_lead", "{:.0%}"), ("E10 P(clear both neighbours)", "bep__p_clear", "{:.0%}"),
        ("E11 wins vs expected", "br__win__ae", "{:.2f}"), ("E11 P(slow break)", "br__break_slow__p", "{:.0%}"),
        ("E11 trouble vs expected", "br__tr_any__ae", "{:.2f}"), ("E12 trainer form", "btf__form", "{:+.3f}"),
        ("E13 grade step", "cc__grd_step", "{:+.2f}"), ("E13 rating vs grade", "cc__rating_vs_grade", "{:+.2f}"),
        ("E13 distance vs usual", "cc__dst_vs_usual", "{:+.0%}"), ("Days since the last run or trial (not a feature here)", None, "{:.0f}")]


def race_card(con, race_id, dog):
    q = f"""
        SELECT e.start_pos, s.bys__mu, s.bys__sd_pred, s.bys__p_win, b.bep__mu, b.bep__p_lead, b.bep__p_clear,
               r.br__win__ae, r.br__break_slow__p, r.br__tr_any__ae, t.btf__form, c.cc__grd_step,
               c.cc__rating_vs_grade, c.cc__dst_vs_usual,
               e.race_date - (SELECT max(p.race_date) FROM meas.feat p WHERE p.runner_id = e.runner_id
                              AND p.race_date < e.race_date) AS days_off,
               e.finish_pos, e.runner_id, e.race_date, e.venue_id, e.distance_m, e.grade_raw
        FROM canon.event e JOIN feat.bayes_speed s USING (race_id, runner_id) JOIN feat.bayes_early b USING (race_id, runner_id)
        JOIN feat.bayes_rates r USING (race_id, runner_id) JOIN feat.bayes_trainer t USING (race_id, runner_id)
        JOIN feat.circumstance c USING (race_id, runner_id)
        WHERE e.race_id = {int(race_id)} ORDER BY e.start_pos"""
    rows = con.execute(q).fetchall()

    def val(v, fmt):
        if v is None:
            return ""
        out = fmt.format(v)
        return out.lstrip("+-") if out.strip("-+0.%") == "" else out   # no "-0%" / "+0.00"

    me = lambda r: ' style="font-weight:600"' if r[16] == dog else ""  # noqa: E731
    h = ('<table><tr><th></th>' + "".join(f'<th class="num"{me(r)}>Trap {int(r[0])}</th>' for r in rows) + "</tr>")
    for i, (lab, _, fmt) in enumerate(CARD[1:], 1):
        h += f"<tr><td>{html.escape(lab)}</td>" + "".join(
            f'<td class="num"{me(r)}>{val(r[i], fmt)}</td>' for r in rows) + "</tr>"
    h += ('<tr><td>Result <span class="sub">(not a feature)</span></td>' + "".join(
        f'<td class="num"{me(r)}>{"" if r[15] is None else int(r[15])}</td>' for r in rows) + "</tr>")
    h += "</table>"
    info = rows[0]
    return h, f"{info[17]:%d %B %Y}, {int(info[19])} m, grade {info[20]}"


def shrink_table():
    """E11's Gamma-Poisson shrinkage: (a + A) / (a + E) for a few records, two events with very different a."""
    recs = [(2, 1), (6, 3), (20, 10)]
    h = ('<table><tr><th>Record (done / expected)</th><th class="num">Raw rate</th>'
         f'<th class="num">Slow break (a = {e11.PARAMS["break_slow"][0]:.2f})</th>'
         f'<th class="num">Win (a = {e11.PARAMS["win"][0]:.1f})</th></tr>')
    for A, E in recs:
        h += (f'<tr><td>{A} from {E} expected</td><td class="num">{A / E:.2f}</td>'
              + "".join(f'<td class="num">{(e11.PARAMS[k][0] + A) / (e11.PARAMS[k][0] + E):.2f}</td>'
                        for k in ("break_slow", "win")) + "</tr>")
    return h + "</table>"


def columns(mod):
    return ('<table class="cols-list"><tr><th>Column</th><th>What it is</th></tr>' + "".join(
        f"<tr><td><code>{n}</code></td><td>{html.escape(d)}</td></tr>" for n, d in mod.FEATURES.items())
        + "</table>")


def settings():
    p9, p10, p12 = e9.PARAMS, e10.PARAMS, e12.PARAMS
    f = lambda v: f"{v:.2f}"  # noqa: E731
    return {"E9_NOISE": f(math.sqrt(p9["s2"])), "E9_DRIFT100": f(math.sqrt(p9["q"] * 100)),
            "E9_DRIFT365": f(math.sqrt(p9["q"] * 365)), "E9_PRIOR_SD": f(math.sqrt(p9["P0"])),
            "E9_M0": f"{p9['m0']:.1f}", "E9_KTRL": f"{p9['k_trl']:.1f}", "E9_NU0": f"{p9['nu0']:.0f}",
            "E9_LAM": f"{e9.OUTCOME['lam']:.2f}",
            "E10_NOISE": f(math.sqrt(p10["s2"])), "E10_DRIFT100": f(math.sqrt(p10["q"] * 100)),
            "E10_NUT": f"{p10['nut']:.0f}", "E10_DTRL": f"{p10['d_trl']:.2f}", "E10_K0": f"{e10.K0:.0f}",
            "E10_LAM": f"{e10.OUTCOME['lam']:.2f}",
            "E11_N": str(len(e11.EVENTS)), "E11_K0": f"{e11.K0:.0f}", "E11_K1": f"{e11.K1:.0f}",
            "E11_H_TOP3": f"{e11.PARAMS['top3'][1]:.0f}", "E11_H_TRANY": f"{e11.PARAMS['tr_any'][1]:.0f}",
            "E11_H_RAILS": f"{e11.PARAMS['line_rails'][1]:.0f}",
            "E12_PRIOR_SD": f"{math.sqrt(p12['P0']):.2f}", "E12_DRIFT365": f"{math.sqrt(p12['q'] * 365):.3f}",
            "E12_A_WIN": f"{p12['win'][0]:.0f}", "E12_H_WIN": f"{p12['win'][1] / 365:.0f}",
            "E13_H": f"{e13.H_DAY:.0f}", "E13_KBAND": f"{e13.K_BAND:.0f}",
            **{f"N_{k}": str(len(m.FEATURES)) for k, m, _ in MODS},
            "N_ALL": str(sum(len(m.FEATURES) for _, m, _ in MODS))}


def main():
    style = re.search(r"<style>.*?</style>", (HERE / "report_template.html").read_text(encoding="utf-8"),
                      re.S).group(0)
    con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    dog, back, gap = example_dog(con)
    runs = dog_runs(con, dog)
    ret = next(r for r in runs if r[0] == back and r[1] == "race") if any(
        r[0] == back and r[1] == "race" for r in runs) else next(r for r in runs if r[0] >= back and r[1] == "race")
    card, card_info = race_card(con, ret[9], dog)
    nclean = sum(1 for r in runs if r[2])
    first, last = next(r for r in runs if r[5] is not None), runs[-1]
    before = max((r for r in runs if r[0] < back and r[5] is not None), key=lambda r: r[0])
    F = {"STYLE": style, **gains(), **settings(),
         "E9_CHART": e9_chart(runs, back, gap), "CARD": card, "CARD_INFO": card_info,
         "DOG_RUNS": str(len(runs)), "DOG_CLEAN": str(nclean), "DOG_GAP": str(gap),
         "DOG_SD0": f"{first[6]:.2f}", "DOG_SD_BEFORE": f"{before[6]:.2f}", "DOG_SD_BACK": f"{ret[6]:.2f}",
         "DOG_SD_LAST": f"{last[6]:.2f}", "SHRINK": shrink_table(),
         "DOG_BACK": f"{back:%d %B %Y}", "DOG_RET": f"{ret[0]:%d %B %Y}", "DOG_FIRST": f"{first[0]:%B %Y}",
         "DOG_LAST": f"{last[0]:%B %Y}", "DOG_N0": f"{first[8]:.0f}",
         **{f"COLS_{k}": columns(m) for k, m, _ in MODS}}
    t = (HERE / "variables_template.html").read_text(encoding="utf-8")
    for k, v in F.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", t)
    assert not left, left
    for _, m, _ in MODS:
        assert all(f"<code>{n}</code>" in t for n in m.FEATURES)
    out = ROOT / "docs" / "E9_E13_VARIABLES.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out}  (example dog {dog}: {len(runs)} runs, back {back} after {gap} days)")


if __name__ == "__main__":
    main()
