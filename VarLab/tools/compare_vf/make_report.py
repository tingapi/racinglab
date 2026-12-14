"""docs/COMMENTS_COMPARISON.html from the comparison outputs (outputs/reports/compare_vf*.json, compare_vf_ll/) and
the template compare_template.html (style from tools/report/report_template.html).
Usage: python tools/compare_vf/make_report.py"""
import json
import re
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REP = ROOT / "outputs" / "reports"
YEARS = (2017, 2018, 2019)
MODELS = ("clogit", "lgbm")
NAME = {"SPB": "VarLab speed_par base", "SPF": "VarLab speed_par in VF's forms",
        "VFNET": "VF net-figure part", "VFRATE": "VF event-rate part", "BEY": "VF Beyer figure", "VL": "VarLab comments", "VF": "VF comments",
        "VFALL": "VF all cm_", "BF": "Betfair 60 s"}


def g(model, cell):
    """Per-race held-out gains (nats vs uniform) over the three folds, concatenated in year order."""
    return np.concatenate([np.load(REP / "compare_vf_ll" / f"{model}__{cell}__{y}.npy") for y in YEARS])


def per_year(model, cell):
    return [float(np.load(REP / "compare_vf_ll" / f"{model}__{cell}__{y}.npy").mean()) for y in YEARS]


def diff(model, a, b):
    """Mean per-race difference a - b with a 95% interval (paired over races) and the years a wins."""
    d = g(model, a) - g(model, b)
    se = d.std(ddof=1) / np.sqrt(len(d))
    wins = sum(x > y for x, y in zip(per_year(model, a), per_year(model, b)))
    return d.mean(), d.mean() - 1.96 * se, d.mean() + 1.96 * se, wins


def label(cell):
    return " + ".join(NAME.get(p, p) for p in cell.split("+"))


def f4(x, sign=False):
    return f"{x:+.4f}" if sign else f"{x:.4f}"


def ci(lo, hi):
    return f'<span class="sub">{lo:+.4f} to {hi:+.4f}</span>'


def speed_table():
    rows = []
    for cell in ("SPB", "SPF", "BEY", "SPF+BEY", "BF", "BF+SPB", "BF+SPF", "BF+BEY", "BF+SPF+BEY"):
        rows.append(f"<tr><td>{label(cell)}</td>" + "".join(
            f'<td class="num">{f4(g(m, cell).mean())}</td>' for m in MODELS) + "</tr>")
    for a, b in (("BEY", "SPF"), ("BF+BEY", "BF+SPF"), ("BEY", "SPB"), ("BF+BEY", "BF+SPB")):
        cells = []
        for m in MODELS:
            mu, lo, hi, w = diff(m, a, b)
            cells.append(f'<td class="num">{f4(mu, True)}<br>{ci(lo, hi)}<br><span class="sub">better in {w} of 3 years</span></td>')
        rows.append(f"<tr><td><b>{label(a)} minus {label(b)}</b></td>{''.join(cells)}</tr>")
    return "\n".join(rows)


BASES = [("", "No base"), ("SPB", "VarLab speed_par base"), ("SPF", "VarLab speed_par, VF's forms"),
         ("BEY", "VF Beyer figure"), ("BF+SPB", "Betfair + speed_par base"),
         ("BF+SPF", "Betfair + speed_par, VF's forms"), ("BF+BEY", "Betfair + Beyer figure")]


def comment_table(model):
    rows = []
    for base, name in BASES:
        pre = base + "+" if base else ""
        b0 = g(model, base).mean() if base else 0.0
        vl, vf, both = (g(model, pre + s).mean() - b0 for s in ("VL", "VF", "VL+VF"))
        mu, lo, hi, w = diff(model, pre + "VL", pre + "VF")
        better = "VarLab" if lo > 0 else "VF" if hi < 0 else "neither (interval spans 0)"
        rows.append(f'<tr><td>{name}</td><td class="num">{f4(b0)}</td><td class="num">{f4(vl, True)}</td>'
                    f'<td class="num">{f4(vf, True)}</td><td class="num">{f4(both, True)}</td>'
                    f'<td class="num">{f4(mu, True)}<br>{ci(lo, hi)}</td><td class="num">{w} of 3</td>'
                    f"<td>{better}</td></tr>")
    return "\n".join(rows)


def offer_table():
    rows = []
    for a, b in (("VFALL", "SPB+VL"), ("BF+VFALL", "BF+SPB+VL")):
        cells = []
        for m in MODELS:
            mu, lo, hi, w = diff(m, b, a)
            cells.append(f'<td class="num">{f4(g(m, b).mean())} vs {f4(g(m, a).mean())}<br>'
                         f'{f4(mu, True)} {ci(lo, hi)}<br><span class="sub">VarLab better in {w} of 3 years</span></td>')
        rows.append(f"<tr><td>{label(b)} <i>vs</i> {label(a)}</td>{''.join(cells)}</tr>")
    for m_cell in ("BF+VFALL+SPB+VL",):
        rows.append(f"<tr><td>Both offers together: {label(m_cell)}</td>" + "".join(
            f'<td class="num">{f4(g(m, m_cell).mean())}<br><span class="sub">{f4(g(m, m_cell).mean() - max(g(m, "BF+VFALL").mean(), g(m, "BF+SPB+VL").mean()), True)} over the better one</span></td>'
            for m in MODELS) + "</tr>")
    return "\n".join(rows)


def split_table():
    rows = []
    for base, name in (("BEY", "VF Beyer figure"), ("BF+BEY", "Betfair + Beyer figure"),
                       ("BF+SPB", "Betfair + speed_par base")):
        cells = []
        for m in MODELS:
            b0 = g(m, base).mean()
            vals = [g(m, f"{base}+{s}").mean() - b0 for s in ("VL", "VFNET", "VFRATE", "VF")]
            cells.append("".join(f'<td class="num">{f4(v, True)}</td>' for v in vals))
        rows.append(f"<tr><td>{name}</td>{cells[0]}<td></td>{cells[1]}</tr>")
    for m in MODELS:
        for s in ("VFNET", "VFRATE"):
            a, b = f"BF+BEY+VL+{s}", "BF+BEY+VL"
            mu, lo, hi, w = diff(m, a, b)
            rows.append(f'<tr><td colspan="10">{m}: VF {NAME[s].split("VF ")[1]} added to Betfair + Beyer + VarLab '
                        f'comments: {f4(mu, True)} {ci(lo, hi)}, better in {w} of 3 years</td></tr>')
    return "\n".join(rows)


def year_table():
    rows = []
    for m in MODELS:
        for cell in ("BF+SPB", "BF+SPB+VL", "BF+SPB+VF", "BF+SPB+VL+VF"):
            rows.append(f"<tr><td>{m}</td><td>{label(cell)}</td>" + "".join(
                f'<td class="num">{f4(v)}</td>' for v in per_year(m, cell)) + "</tr>")
    return "\n".join(rows)


def facts():
    b = json.loads((REP / "compare_vf_build.json").read_text())
    res = json.loads((REP / "compare_vf.json").read_text())
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    corr_run = con.execute("""SELECT corr(v.fig, s.speed_par) FROM cmp.vf_run v JOIN meas.speed_par s
        USING (race_id, runner_id) WHERE v.fig_ok AND s.speed_par IS NOT NULL
        AND year(v.race_date) BETWEEN 2017 AND 2019""").fetchone()[0]
    corr_rating = con.execute("""SELECT corr(f.cm_fig_hl30, h."rnr__speed_par__mean__hl4r") FROM cmp.vf_cmt f
        JOIN feat.hist_speed_par h USING (race_id, runner_id)""").fetchone()[0]
    coef = b["coef"]
    imp = "\n".join(f'<tr><td><code>{k}</code></td><td class="num">{v:+.2f}</td></tr>'
                    for k, v in sorted(coef.items(), key=lambda kv: kv[1]))
    rounds = [v.get("rounds") for k, v in res.items() if k.startswith("lgbm|") and v.get("rounds")]
    return {"PARSED": f"{b['parse']['fully_parsed'] * 100:.1f}%", "IMPACT_RUNS": f"{b['impact_runs']:,}",
            "CORR_RUN": f"{corr_run:.3f}", "CORR_RATING": f"{corr_rating:.3f}", "IMPACT_ROWS": imp,
            "FIG_OK": f"{np.mean(list(b['parse']['fig_ok_by_year'].values())) * 100:.1f}%",
            "ROWS": f"{b['rows']:,}", "BUILD_S": str(b["seconds"]),
            "ROUNDS": f"{int(np.median(rounds))} (range {min(rounds)}-{max(rounds)})" if rounds else "n/a",
            "RACES": f"{len(g('clogit', 'SPB')):,}"}


def notes():
    """Narrative blocks from compare_notes.html: each starts with a line <!-- KEY -->."""
    t = (HERE / "compare_notes.html").read_text(encoding="utf-8")
    parts = re.split(r"^<!-- ([A-Z_]+) -->\s*$", t, flags=re.M)
    return {k: v.strip() for k, v in zip(parts[1::2], parts[2::2])}


def main():
    style = re.search(r"<style>.*?</style>", (ROOT / "tools" / "report" / "report_template.html").read_text(
        encoding="utf-8"), re.S).group(0)
    t = (HERE / "compare_template.html").read_text(encoding="utf-8")
    fill = {"STYLE": style, "SPEED_ROWS": speed_table(), "CMT_ROWS_CLOGIT": comment_table("clogit"),
            "CMT_ROWS_LGBM": comment_table("lgbm"), "OFFER_ROWS": offer_table(), "SPLIT_ROWS": split_table(), "YEAR_ROWS": year_table(),
            **facts(), **notes()}
    for k, v in fill.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", t)
    assert not left, left
    out = ROOT / "docs" / "COMMENTS_COMPARISON.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
