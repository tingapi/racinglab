"""docs/BAYES_SPEED.html: does a Bayesian speed rating (expected speed_par, its uncertainty, and the race
probabilities it implies) add value? Reads outputs/reports/bayes/ (compare.py), bayes_build.json (build.py), the
before/after results for VarLab's own sets (outputs/reports/before_after/, after state), and tools/bayes_speed/notes.html.
Usage: python tools/bayes_speed/make_report.py"""
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REP = ROOT / "outputs" / "reports"
BZ, BA = REP / "bayes", REP / "before_after"
YEARS = (2017, 2018, 2019)
MODELS = ("clogit", "lgbm")
NAME = {"HL4R": "4-run decayed mean", "MU": "expected rating μ", "UNC": "uncertainty (4)", "PROB": "race probabilities",
        "BZ": "Bayes set (17)", "BP": "Bayes set, pooled noise (16)", "PW": "log p_win alone", "BF": "Betfair 60 s",
        "SPB": "speed_par base (3)", "CORE": "core 80", "CMT": "comments (189)", "ALL": "every feature (1,551)"}


def path(cell, model, y):
    p = BZ / f"{cell}__{model}__{y}.npy"
    return p if p.exists() else BA / f"A__{cell}__{model}__{y}.npy"


def g(cell, model):
    return np.concatenate([np.load(path(cell, model, y)) for y in YEARS])


def years(cell, model):
    return [float(np.load(path(cell, model, y)).mean()) for y in YEARS]


def have(cell, model):
    return all(path(cell, model, y).exists() for y in YEARS)


def f4(x, sign=False):
    return f"{x:+.4f}" if sign else f"{x:.4f}"


def diff(a, b, model, mask=None):
    d = g(a, model) - g(b, model)
    if mask is not None:
        d = d[mask]
    se = d.std(ddof=1) / np.sqrt(len(d))
    w = sum(x > y for x, y in zip(years(a, model), years(b, model)))
    return d.mean(), d.mean() - 1.96 * se, d.mean() + 1.96 * se, w


def dcell(mu, lo, hi, w=None):
    cls = "good" if lo > 0 else "bad" if hi < 0 else ""
    yw = "" if w is None else f'<br><span class="sub">better in {w} of 3 years</span>'
    return f'<td class="num {cls}">{f4(mu, True)}<br><span class="sub">{lo:+.4f} to {hi:+.4f}</span>{yw}</td>'


def label(cell):
    return " + ".join(NAME.get(p, p) for p in cell.split("+"))


def ladder_rows():
    steps = [("HL4R", None), ("MU", "HL4R"), ("MU+UNC", "MU"), ("BZ", "MU+UNC"), ("BP", "BZ"), ("PW", "MU"),
             ("BF+HL4R", None), ("BF+MU", "BF+HL4R"), ("BF+MU+UNC", "BF+MU"), ("BF+BZ", "BF+MU+UNC"),
             ("BF+BP", "BF+BZ")]
    rows = []
    for cell, ref in steps:
        tds = []
        for m in MODELS:
            tds.append(f'<td class="num">{f4(g(cell, m).mean())}</td>')
            tds.append(dcell(*diff(cell, ref, m)) if ref else "<td></td>")
        rows.append(f"<tr><td>{label(cell)}</td><td>{label(ref) if ref else ''}</td>{''.join(tds)}</tr>")
    return "\n".join(rows)


def on_rows():
    rows = []
    for base in ("SPB", "BF+SPB", "BF+CORE", "BF+CORE+CMT", "BF+ALL"):
        tds = []
        for m in MODELS:
            cell = f"{base}+BZ"
            if not (have(cell, m) and have(base, m)):
                tds.append('<td class="num">–</td><td class="num">–</td>')
                continue
            tds.append(f'<td class="num">{f4(g(base, m).mean())}</td>' + dcell(*diff(cell, base, m)))
        rows.append(f"<tr><td>{label(base)}</td>{''.join(tds)}</tr>")
    rows.append(f"<tr><td><i>dog-specific minus pooled noise, on Betfair + core + comments</i></td>"
                + "".join(f"<td></td>{dcell(*diff('BF+CORE+CMT+BZ', 'BF+CORE+CMT+BP', m))}" for m in MODELS) + "</tr>")
    return "\n".join(rows)


def split_rows():
    """Gain of the Bayes set over Betfair + core + comments by the field's least-raced runner and the field's spread."""
    sys.path.insert(0, str(HERE))
    m = np.load(BA / "meta.npz")
    race = m["race"]
    cols = json.loads((BZ / "cols.json").read_text())
    B = np.load(BZ / "B.npy")
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]])
    nmin = np.minimum.reduceat(B[:, cols.index("bz_n_runs")], st)
    mu = B[:, cols.index("bz_mu")].astype(np.float64)
    sizes = np.diff(np.append(st, len(race)))
    mean = np.repeat(np.add.reduceat(mu, st) / sizes, sizes)
    spread = np.sqrt(np.add.reduceat((mu - mean) ** 2, st) / sizes)
    yr = m["year"][st]
    order = np.concatenate([np.flatnonzero(yr == y) for y in YEARS])       # gains are stored year by year
    nmin, spread = nmin[order], spread[order]
    q1, q2 = np.quantile(spread, [1 / 3, 2 / 3])
    groups = [("least-raced runner: 0–2 clean runs", nmin <= 2), ("3–5", (nmin > 2) & (nmin <= 5)), ("6 or more", nmin > 5),
              ("field spread of μ: closest third", spread <= q1), ("middle third", (spread > q1) & (spread <= q2)),
              ("widest third", spread > q2)]
    rows = []
    for name, mk in groups:
        rows.append(f'<tr><td>{name}</td><td class="num">{mk.sum():,}</td>' +
                    "".join(dcell(*diff("BF+CORE+CMT+BZ", "BF+CORE+CMT", mo, mk)[:3]) for mo in MODELS) + "</tr>")
    return "\n".join(rows)


def calib_rows():
    d = json.loads((BZ / "direct.json").read_text())
    rows = []
    for (pz, wz, nz), (pp, wp, _) in zip(d["bz"]["calibration"], d["bp"]["calibration"]):
        rows.append(f'<tr><td class="num">{pz:.3f}</td><td class="num">{wz:.3f}</td><td class="num">{nz:,}</td>'
                    f'<td class="num">{pp:.3f}</td><td class="num">{wp:.3f}</td></tr>')
    return "\n".join(rows), d


def facts(d):
    b = json.loads((REP / "bayes_build.json").read_text())
    pz, pp = b["bz"]["params"], b["bp"]["params"]
    res = json.loads((BZ / "results.json").read_text())
    by = {r["runs"]: r for r in b["by_runs"]}
    return {"M0": f"{pz['m0']:.2f}", "SD0": f"{pz['P0'] ** 0.5:.2f}", "Q30": f"{(pz['q'] * 30) ** 0.5:.2f}",
            "SDN": f"{pz['s2'] ** 0.5:.2f}", "KTRL": f"{pz['k_trl']:.2f}", "NU0": f"{pz['nu0']:.0f}",
            "LL_BZ": f"{b['bz']['holdout_2017']['loglik']:.4f}", "LL_BP": f"{b['bp']['holdout_2017']['loglik']:.4f}",
            "RMSE_BZ": f"{b['rmse_2017_bz_same_rows']:.3f}", "RMSE_HL": f"{b['rmse_2017_hl4r'][0]:.3f}",
            "CORR": f"{b['corr']['hl4r']:.3f}", "ROWS": f"{b['rows']:,}", "FITRUNS": f"{b['bz']['fit']['n_fit']:,}",
            "SDP0": f"{by[0]['sd_post']:.2f}", "SDP5": f"{by[5]['sd_post']:.2f}", "SDP20": f"{by[20]['sd_post']:.2f}",
            "DIRECT_BZ": f"{d['bz']['gain']:.4f}", "DIRECT_BP": f"{d['bp']['gain']:.4f}",
            "SPB_CL": f"{g('SPB', 'clogit').mean():.4f}", "PW_CL": f"{g('PW', 'clogit').mean():.4f}",
            "FITS": f"{len(res):,}", "SDN_POOL": f"{pp['s2'] ** 0.5:.2f}"}


def notes():
    t = (HERE / "notes.html").read_text(encoding="utf-8")
    parts = re.split(r"^<!-- ([A-Z_]+) -->\s*$", t, flags=re.M)
    return {k: v.strip() for k, v in zip(parts[1::2], parts[2::2])}


def main():
    style = re.search(r"<style>.*?</style>", (ROOT / "tools" / "report" / "report_template.html").read_text(
        encoding="utf-8"), re.S).group(0)
    calib, d = calib_rows()
    fill = {"STYLE": style, "LADDER_ROWS": ladder_rows(), "ON_ROWS": on_rows(), "SPLIT_ROWS": split_rows(),
            "CALIB_ROWS": calib, **facts(d), **notes()}
    t = (HERE / "template.html").read_text(encoding="utf-8")
    for k, v in fill.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", t)
    assert not left, left
    out = ROOT / "docs" / "BAYES_SPEED.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
