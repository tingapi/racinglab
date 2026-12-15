"""docs/SPEED_PAR_V2.html: speed_par version 2 and the trouble-corrected figure, before against after.
Reads outputs/reports/before_after/ (before_after.py), compare_vf_ll/ and compare_vf.json (the ingredient ablation,
tools/compare_vf/compare.py), speed_v2_net.json, the store's meas.trouble_cost, and the narrative blocks in
tools/speed_v2/notes.html (each starts with a line <!-- KEY -->). Style from tools/report/report_template.html.
Usage: python tools/speed_v2/make_report.py"""
import json
import re
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REP = ROOT / "outputs" / "reports"
BA = REP / "before_after"
YEARS = (2017, 2018, 2019)
MODELS = ("clogit", "lgbm")
MNAME = {"clogit": "conditional logit", "lgbm": "LightGBM"}
NAME = {"SPB": "speed_par base (3)", "SPEED": "every speed_par feature", "CMT": "comment features",
        "CORE": "core set (80)", "ALL": "every catalog feature", "NET": "trouble-corrected table (8)", "BF": "Betfair 60 s"}


# ---------- per-race gains ----------
def ba(state, cell, model):
    return np.concatenate([np.load(BA / f"{state}__{cell}__{model}__{y}.npy") for y in YEARS])


def ba_years(state, cell, model):
    return [float(np.load(BA / f"{state}__{cell}__{model}__{y}.npy").mean()) for y in YEARS]


def ab(model, cell):
    return np.concatenate([np.load(REP / "compare_vf_ll" / f"{model}__{cell}__{y}.npy") for y in YEARS])


def ab_years(model, cell):
    return [float(np.load(REP / "compare_vf_ll" / f"{model}__{cell}__{y}.npy").mean()) for y in YEARS]


def paired(a, b, ya, yb):
    d = a - b
    se = d.std(ddof=1) / np.sqrt(len(d))
    return d.mean(), d.mean() - 1.96 * se, d.mean() + 1.96 * se, sum(x > y for x, y in zip(ya, yb))


def f4(x, sign=False):
    return f"{x:+.4f}" if sign else f"{x:.4f}"


def ci(lo, hi):
    return f'<span class="sub">{lo:+.4f} to {hi:+.4f}</span>'


def diffcell(mu, lo, hi, w, span=1):
    cls = "good" if lo > 0 else "bad" if hi < 0 else ""
    return (f'<td class="num {cls}" colspan="{span}">{f4(mu, True)}<br>{ci(lo, hi)}<br>'
            f'<span class="sub">better in {w} of 3 years</span></td>')


def label(cell):
    return " + ".join(NAME.get(p, p) for p in cell.split("+"))


def have(state, cell, model):
    return all((BA / f"{state}__{cell}__{model}__{y}.npy").exists() for y in YEARS)


# ---------- tables ----------
MAIN = ["SPB", "BF+SPB", "SPEED", "BF+SPEED", "BF+CMT", "BF+SPB+CMT", "BF+CORE", "BF+CORE+CMT", "BF+ALL"]


def main_table():
    rows = []
    for cell in MAIN:
        tds = []
        for m in MODELS:
            if not (have("B", cell, m) and have("A", cell, m)):
                tds.append('<td class="num">–</td><td class="num">–</td><td class="num">–</td>')
                continue
            b, a = ba("B", cell, m), ba("A", cell, m)
            tds.append(f'<td class="num">{f4(b.mean())}</td><td class="num">{f4(a.mean())}</td>'
                       + diffcell(*paired(a, b, ba_years("A", cell, m), ba_years("B", cell, m))))
        rows.append(f"<tr><td>{label(cell)}</td>{''.join(tds)}</tr>")
    return "\n".join(rows)


def net_table():
    rows = []
    for cell, base in (("BF+CORE+NET", "BF+CORE"),):
        tds = []
        for m in MODELS:
            a, b = ba("A", cell, m), ba("A", base, m)
            tds.append(f'<td class="num">{f4(a.mean())}</td>'
                       + diffcell(*paired(a, b, ba_years("A", cell, m), ba_years("A", base, m))))
        rows.append(f"<tr><td>{label(base)} <i>plus</i> the trouble-corrected table</td>{''.join(tds)}</tr>")
    return "\n".join(rows)


def table_table():
    """Clogit gain of each feature table over Betfair + speed_par base, before and after (each over its own base)."""
    sets = json.loads(str(np.load(BA / "meta.npz")["sets"]))
    b0, a0 = ba("B", "BF+SPB", "clogit"), ba("A", "BF+SPB", "clogit")
    out = []
    for t in sorted(set(sets["A"]) | set(sets["B"])):
        if not t.startswith("T_"):
            continue
        cell = f"BF+SPB+{t}"
        hb, ha = have("B", cell, "clogit"), have("A", cell, "clogit")
        gb = (ba("B", cell, "clogit") - b0) if hb else None
        ga = (ba("A", cell, "clogit") - a0) if ha else None
        n = len(sets["A"].get(t, sets["B"].get(t, [])))
        if hb and ha:
            yb = [x - y for x, y in zip(ba_years("B", cell, "clogit"), ba_years("B", "BF+SPB", "clogit"))]
            ya = [x - y for x, y in zip(ba_years("A", cell, "clogit"), ba_years("A", "BF+SPB", "clogit"))]
            mu, lo, hi, w = paired(ga, gb, ya, yb)
            d = diffcell(mu, lo, hi, w)
        else:
            mu, d = 0.0, '<td class="num">new</td>'
        out.append((abs(mu), f"<tr><td><code>{t[2:]}</code></td><td class=\"num\">{n}</td>"
                    f"<td class=\"num\">{f4(gb.mean(), True) if gb is not None else '–'}</td>"
                    f"<td class=\"num\">{f4(ga.mean(), True) if ga is not None else '–'}</td>{d}</tr>"))
    out.sort(key=lambda r: -r[0])
    return "\n".join(r for _, r in out)


ABL = [("SPF", "speed_par version 1 in VF's forms (before)"), ("SPV_base", "re-derived, ratio, no changes"),
       ("SPV_log", "log scale"), ("SPV_clean", "clean-run rule (12% band)"), ("SPV_proj", "projection allowance"),
       ("SPV_pc", "projection + clean, ratio scale (<b>chosen</b>)"), ("SPV_all", "projection + clean + log"),
       ("BEY", "VF's Beyer figure, for reference")]


def ablation_table():
    rows = []
    for cell, name in ABL:
        rows.append(f"<tr><td>{name}</td>" + "".join(
            f'<td class="num">{f4(ab(m, c).mean())}</td>' for m in MODELS for c in (cell, "BF+" + cell)) + "</tr>")
    for a, b in (("SPV_pc", "SPF"), ("BF+SPV_pc", "BF+SPF"), ("SPV_all", "SPV_pc"), ("BF+SPV_all", "BF+SPV_pc")):
        rows.append(f"<tr><td><b>{a} minus {b}</b></td>" + "".join(
            diffcell(*paired(ab(m, a), ab(m, b), ab_years(m, a), ab_years(m, b)), span=2) for m in MODELS) + "</tr>")
    return "\n".join(rows)


def net_test_table():
    rows = []
    for a, b, name in (("BF+SPV_pc+SPV_net", "BF+SPV_pc", "net figure over Betfair + version 2"),
                       ("BF+SPV_pc+VL+SPV_net", "BF+SPV_pc+VL", "net figure over Betfair + version 2 + VarLab comments"),
                       ("BF+SPV_pc+VL+VFNET", "BF+SPV_pc+VL", "VF's net-figure part, same base")):
        rows.append(f"<tr><td>{name}</td>" + "".join(
            diffcell(*paired(ab(m, a), ab(m, b), ab_years(m, a), ab_years(m, b))) for m in MODELS) + "</tr>")
    return "\n".join(rows)


def cost_rows():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    rows = con.execute("SELECT term, coef FROM meas.trouble_cost ORDER BY coef").fetchall()
    return "\n".join(f'<tr><td><code>{t}</code></td><td class="num">{c:+.2f}</td></tr>' for t, c in rows), con


def facts(con):
    q = lambda s: con.execute(s).fetchall()[0]  # noqa: E731
    corr, clean, mean = q("""SELECT corr(speed_par, speed_par_v1), avg(clean_run::INT), avg(speed_par)
        FROM meas.speed_par WHERE year(race_date) BETWEEN 2017 AND 2019""") if _has(con, "race_date") else \
        q("""SELECT corr(speed_par, speed_par_v1), avg(clean_run::INT), avg(speed_par) FROM meas.speed_par""")
    p1, p99 = q("SELECT quantile_cont(allowance_proj, 0.01), quantile_cont(allowance_proj, 0.99) FROM meas.speed_par")
    net = json.loads((REP / "speed_v2_net.json").read_text())
    res = json.loads((BA / "results.json").read_text())
    rounds = [v["rounds"] for v in res.values() if v.get("rounds")]
    return {"CORR_V1": f"{corr:.4f}", "CLEAN": f"{clean * 100:.1f}%", "MEAN": f"{mean:.2f}",
            "ALLOW": f"{p1 * 100:+.1f}% to {p99 * 100:+.1f}%", "FIT_RUNS": f"{net['fit_runs']:,}",
            "RACES": f"{len(ba('A', 'SPB', 'clogit')):,}", "FITS": f"{len(res):,}",
            "ROUNDS": f"{int(np.median(rounds))} (range {min(rounds)}–{max(rounds)})" if rounds else "n/a"}


def _has(con, col):
    return bool(con.execute(f"""SELECT 1 FROM information_schema.columns WHERE table_schema = 'meas'
        AND table_name = 'speed_par' AND column_name = '{col}'""").fetchall())


def notes():
    t = (HERE / "notes.html").read_text(encoding="utf-8")
    parts = re.split(r"^<!-- ([A-Z_]+) -->\s*$", t, flags=re.M)
    return {k: v.strip() for k, v in zip(parts[1::2], parts[2::2])}


def main():
    style = re.search(r"<style>.*?</style>", (ROOT / "tools" / "report" / "report_template.html").read_text(
        encoding="utf-8"), re.S).group(0)
    costs, con = cost_rows()
    fill = {"STYLE": style, "MAIN_ROWS": main_table(), "NET_ROWS": net_table(), "TABLE_ROWS": table_table(),
            "ABL_ROWS": ablation_table(), "NETTEST_ROWS": net_test_table(), "COST_ROWS": costs,
            **facts(con), **notes()}
    t = (HERE / "template.html").read_text(encoding="utf-8")
    for k, v in fill.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", t)
    assert not left, left
    out = ROOT / "docs" / "SPEED_PAR_V2.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
