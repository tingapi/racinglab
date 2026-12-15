"""docs/BAYES_SPEED_METHOD.html: how the Bayesian speed rating (varlab.features.e9, feat.bayes_speed) is calculated
and how it becomes race probabilities, with a worked example on a real 2019 race and one of its dogs, and the
calibration of p_win on the 2017-2019 benchmark races (run spread alone, from cmp.bayes_feat, against the widened
outcome spread, from feat.bayes_speed).
Usage: python tools/bayes_speed/method_report.py [race_id]"""
import html
import json
import math
import re
import sys
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from varlab.features import e1, e9  # noqa: E402

REP = ROOT / "outputs" / "reports"
SERIES, MUTED = "var(--series-1)", "var(--text-secondary)"


def pick_race(con):
    """A 2019 six-runner race where every runner has at least 8 clean runs behind it."""
    return con.execute("""
        SELECT race_id FROM feat.bayes_speed b JOIN canon.event e USING (race_id, runner_id)
        WHERE e.race_date = DATE '2019-11-20' AND e.race_kind = 'race'
        GROUP BY race_id HAVING count(*) = 6 AND min(b.bys__n_runs) >= 8
           AND count(*) FILTER (WHERE e.entry_status = 'ran') = 6
        ORDER BY race_id LIMIT 1""").fetchall()[0][0]


def race_table(con, rid):
    d = e9.load(con, "meas.feat", "canon.event", [rid])
    r = e9.run(d, e9.PARAMS)
    i = np.flatnonzero(d["target"])
    i = i[np.lexsort((d["runner_id"][i], d["race_id"][i]))]
    mu, sp = r["mu"][i], r["sd_pred"][i]
    so = e9.sd_out(sp)
    pr = e9.probabilities(d["race_id"][i], mu, so)
    pr_run = e9.probabilities(d["race_id"][i], mu, sp)
    meta = con.execute(f"""SELECT runner_id, start_pos, finish_pos, race_date, venue_id, distance_m, grade_raw
                           FROM canon.event WHERE race_id = {rid} ORDER BY runner_id""").fetchall()
    rows = []
    for n, k in enumerate(i):
        rid_, trap, fin, day, venue, dist, grade = meta[n]
        rows.append(dict(runner=int(d["runner_id"][k]), trap=trap, fin=fin, mu=mu[n], sd_post=r["sd_post"][k],
                         sd_noise=r["sd_noise"][k], sd_pred=sp[n], sd_out=so[n], n=int(r["n_runs"][k]),
                         p_win=pr["bys__p_win"][n], p_top3=pr["bys__p_top3"][n], p_run=pr_run["bys__p_win"][n],
                         beat_mean=pr["bys__p_beat_mean"][n], beat_min=pr["bys__p_beat_min"][n]))
    return rows, dict(date=meta[0][3], venue=meta[0][4], dist=meta[0][5], grade=meta[0][6])


def dog_trace(con, runner, day):
    """The filter step by step over one dog's runs before `day`."""
    d = e9.load(con, f"(SELECT * FROM meas.feat WHERE runner_id = {runner} AND race_date < DATE '{day}')")
    r = e9.run(d, e9.PARAMS)
    p = e9.PARAMS
    out = []
    for k in range(len(d["x"])):
        x = d["x"][k]
        if not math.isfinite(x):
            continue
        noise = r["sd_noise"][k] ** 2 * (p["k_trl"] if d["trial"][k] else 1.0)
        V = r["sd_post"][k] ** 2 + noise
        K = r["sd_post"][k] ** 2 / V
        out.append(dict(date=str(d["race_date"][k])[:10], kind="trial" if d["trial"][k] else "race", x=x,
                        m=r["mu"][k], sd=r["sd_post"][k], noise=math.sqrt(noise), K=K, post=r["mu"][k] + K * (x - r["mu"][k])))
    return out


# ---------------------------------------------------------------- charts (inline SVG)

def _scale(lo, hi, a, b):
    return lambda v: a + (v - lo) / (hi - lo) * (b - a)


def trace_svg(tr, final_mu, final_sd):
    W, H, L, R, T, B = 760, 300, 52, 16, 16, 34
    n = len(tr)
    xs = list(range(n)) + [n]
    lo = min(min(t["x"] for t in tr), min(t["m"] - t["sd"] for t in tr)) - 0.3
    hi = max(max(t["x"] for t in tr), max(t["m"] + t["sd"] for t in tr)) + 0.3
    X, Y = _scale(0, n, L, W - R), _scale(lo, hi, H - B, T)
    m = [t["m"] for t in tr] + [final_mu]
    s = [t["sd"] for t in tr] + [final_sd]
    band = " ".join(f"{X(i):.1f},{Y(m[i] + s[i]):.1f}" for i in xs) + " " + \
        " ".join(f"{X(i):.1f},{Y(m[i] - s[i]):.1f}" for i in reversed(xs))
    line = " ".join(f"{X(i):.1f},{Y(m[i]):.1f}" for i in xs)
    grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>'
                   f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" class="tick" text-anchor="end">{v:g}</text>'
                   for v in np.arange(math.ceil(lo), math.floor(hi) + 1, 1.0))
    dots = "".join(
        f'<circle cx="{X(i):.1f}" cy="{Y(t["x"]):.1f}" r="4.5" class="{"obs" if t["kind"] == "race" else "obs trial"}">'
        f'<title>{t["date"]} {t["kind"]}: figure {t["x"]:.2f}; expected {t["m"]:.2f} ± {t["sd"]:.2f}; '
        f'gain {t["K"]:.2f}; after the run {t["post"]:.2f}</title></circle>' for i, t in enumerate(tr))
    lab = (f'<text x="{X(n) - 4:.1f}" y="{T + 12}" class="lab" text-anchor="end">race day: '
           f'{final_mu:.2f} ± {final_sd:.2f}</text>')
    xt = "".join(f'<text x="{X(i):.1f}" y="{H - B + 16}" class="tick" text-anchor="middle">{i + 1}</text>'
                 for i in range(0, n, max(1, n // 12)))
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Expected rating before each clean run, with ±1 s.d. '
            f'band, and the figures run"><g>{grid}</g><polygon points="{band}" class="band"/>'
            f'<polyline points="{line}" class="mean"/>{dots}{lab}{xt}'
            f'<text x="{(L + W - R) / 2}" y="{H - 2}" class="tick" text-anchor="middle">clean run number</text></svg>')


def race_svg(rows, focus):
    W, H, L, R, T, B = 760, 320, 20, 16, 70, 34
    lo = min(r["mu"] - 3 * r["sd_out"] for r in rows)
    hi = max(r["mu"] + 3 * r["sd_out"] for r in rows)
    pk = max(1 / (r["sd_out"] * math.sqrt(2 * math.pi)) for r in rows)
    X, Y = _scale(lo, hi, L, W - R), _scale(0, pk * 1.05, H - B, T)
    xs = np.linspace(lo, hi, 240)
    out, labs = [], []
    for r in sorted(rows, key=lambda r: r["runner"] == focus):
        y = np.exp(-0.5 * ((xs - r["mu"]) / r["sd_out"]) ** 2) / (r["sd_out"] * math.sqrt(2 * math.pi))
        pts = " ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in zip(xs, y))
        cls = "curve focus" if r["runner"] == focus else "curve"
        out.append(f'<polyline points="{pts}" class="{cls}"><title>Trap {r["trap"]}: expected {r["mu"]:.2f}, '
                   f'outcome s.d. {r["sd_out"]:.2f}, P(win) {r["p_win"]:.1%}</title></polyline>')
        labs.append([X(r["mu"]), Y(1 / (r["sd_out"] * math.sqrt(2 * math.pi))) - 6, r])
    labs.sort(key=lambda v: v[0])
    for k in range(1, len(labs)):                       # stagger labels that would touch
        for j in range(k):
            if abs(labs[k][0] - labs[j][0]) < 26 and abs(labs[k][1] - labs[j][1]) < 13:
                labs[k][1] = min(labs[k][1], labs[j][1] - 14)
    for x, y, r in labs:
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" class="lab{" focuslab" if r["runner"] == focus else ""}" '
                   f'text-anchor="middle">T{r["trap"]}</text>')
    ticks = "".join(f'<text x="{X(v):.1f}" y="{H - B + 16}" class="tick" text-anchor="middle">{v:g}</text>'
                    for v in np.arange(math.ceil(lo), math.floor(hi) + 1, 1.0))
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Each runner\'s predicted speed_par in this race">'
            f'<line x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}" class="axis"/>{"".join(out)}{ticks}'
            f'<text x="{(L + W - R) / 2}" y="{H - 2}" class="tick" text-anchor="middle">speed_par in this race '
            f'(higher = faster)</text></svg>')


# ---------------------------------------------------------------- calibration on the benchmark races

def calibration(con):
    q = """
        WITH r AS (SELECT race_id FROM canon.event
                   WHERE race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31' AND race_kind = 'race'
                     AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified') AND (sp_decimal IS NULL
                          OR race_id || '-' || runner_id NOT IN (SELECT race_id || '-' || runner_id FROM canon.market_m060
                          WHERE bf_win_back0 IS NOT NULL AND bf_win_lay0 IS NOT NULL))) = 0),
        x AS (SELECT e.race_id, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won, {col} AS p
              FROM canon.event e JOIN r USING (race_id) JOIN {tbl} b USING (race_id, runner_id)
              WHERE e.entry_status IN ('ran', 'dnf', 'disqualified')),
        y AS (SELECT *, p / sum(p) OVER (PARTITION BY race_id) AS pn, count(*) OVER (PARTITION BY race_id) AS n FROM x)
        SELECT least(floor(pn * 10), 9)::INT AS dec, avg(pn), avg(won), count(*),
               (SELECT avg(ln(pn) + ln(n)) FROM y WHERE won = 1) FROM y GROUP BY 1 ORDER BY 1"""
    run_ = con.execute(q.format(col="b.bz_p_win", tbl="cmp.bayes_feat")).fetchall()
    out_ = con.execute(q.format(col="b.bys__p_win", tbl="feat.bayes_speed")).fetchall()
    rows = "".join(f'<tr><td class="num">{a[1]:.3f}</td><td class="num">{a[2]:.3f}</td>'
                   f'<td class="num">{b[1]:.3f}</td><td class="num">{b[2]:.3f}</td><td class="num">{b[3]:,}</td></tr>'
                   for a, b in zip(run_, out_))
    return rows, run_[0][4], out_[0][4]


def f2(v):
    return f"{v:.2f}"


def main():
    con = duckdb.connect(str(ROOT / "outputs" / "varlab.duckdb"), read_only=True)
    rid = int(sys.argv[1]) if len(sys.argv) > 1 else pick_race(con)
    rows, rc = race_table(con, rid)
    focus = max(rows, key=lambda r: r["p_win"])
    tr = dog_trace(con, focus["runner"], rc["date"])
    p, o = e9.PARAMS, e9.OUTCOME
    calib, ll_run, ll_out = calibration(con)
    race_rows = "".join(
        f'<tr{" class=\"hl\"" if r["runner"] == focus["runner"] else ""}><td>T{r["trap"]}</td><td class="num">{r["n"]}</td>'
        f'<td class="num">{f2(r["mu"])}</td><td class="num">{f2(r["sd_post"])}</td><td class="num">{f2(r["sd_noise"])}</td>'
        f'<td class="num">{f2(r["sd_pred"])}</td><td class="num">{f2(r["sd_out"])}</td>'
        f'<td class="num">{r["p_run"]:.1%}</td><td class="num"><b>{r["p_win"]:.1%}</b></td><td class="num">{r["p_top3"]:.1%}</td>'
        f'<td class="num">{r["beat_mean"]:.2f}</td><td class="num">{r["fin"] if r["fin"] else "–"}</td></tr>'
        for r in sorted(rows, key=lambda r: r["trap"]))
    last = tr[-8:]
    trace_rows = "".join(
        f'<tr><td>{t["date"]}</td><td>{t["kind"]}</td><td class="num">{f2(t["m"])}</td><td class="num">{f2(t["sd"])}</td>'
        f'<td class="num">{f2(t["noise"])}</td><td class="num">{f2(t["x"])}</td><td class="num">{t["x"] - t["m"]:+.2f}</td>'
        f'<td class="num">{f2(t["K"])}</td><td class="num">{f2(t["post"])}</td></tr>' for t in last)
    # one pairwise example: the focus dog against the runner closest to it
    riv = min((r for r in rows if r["runner"] != focus["runner"]), key=lambda r: abs(r["mu"] - focus["mu"]))
    z = (focus["mu"] - riv["mu"]) / math.sqrt(focus["sd_out"] ** 2 + riv["sd_out"] ** 2)
    pb = 0.5 * math.erfc(-z / math.sqrt(2))
    feats = "".join(f"<tr><td><code>{k}</code></td><td>{html.escape(v)}</td></tr>" for k, v in e9.FEATURES.items())
    fill = {
        "STYLE": re.search(r"<style>.*?</style>", (ROOT / "tools" / "report" / "report_template.html").read_text(
            encoding="utf-8"), re.S).group(0),
        "M0": f2(p["m0"]), "SD0": f2(math.sqrt(p["P0"])), "Q": f"{p['q']:.4f}", "Q30": f2(math.sqrt(30 * p["q"])),
        "Q365": f2(math.sqrt(365 * p["q"])), "S": f2(math.sqrt(p["s2"])), "KTRL": f2(p["k_trl"]),
        "NU0": f"{p['nu0']:.0f}", "LAM": f2(o["lam"]), "TAU": f2(o["tau"]),
        "TRL_OFF": ", ".join(f"{k} runner{'s' if k > 1 else ''} {v:+.2f}" for k, v in e1.TRIAL_SPEED_PAR_OFFSET.items()),
        "RACE": f"{rc['date']}, {rc['dist']:.0f} m, grade {html.escape(str(rc['grade']))}", "RACE_ROWS": race_rows,
        "FOCUS_TRAP": str(focus["trap"]), "N_RUNS": str(len(tr)), "TRACE_ROWS": trace_rows,
        "TRACE_SVG": trace_svg(tr, focus["mu"], focus["sd_post"]), "RACE_SVG": race_svg(rows, focus["runner"]),
        "F_MU": f2(focus["mu"]), "F_SP": f2(focus["sd_pred"]), "F_SO": f2(focus["sd_out"]),
        "F_SPOST": f2(focus["sd_post"]), "F_SN": f2(focus["sd_noise"]),
        "R_TRAP": str(riv["trap"]), "R_MU": f2(riv["mu"]), "R_SO": f2(riv["sd_out"]), "PB_Z": f2(z), "PB": f"{pb:.1%}",
        "F_PWIN": f"{focus['p_win']:.1%}", "F_PRUN": f"{focus['p_run']:.1%}",
        "CALIB_ROWS": calib, "LL_RUN": f"{ll_run:.4f}", "LL_OUT": f"{ll_out:.4f}", "FEATURE_ROWS": feats,
    }
    t = (HERE / "method_template.html").read_text(encoding="utf-8")
    for k, v in fill.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", t)
    assert not left, left
    out = ROOT / "docs" / "BAYES_SPEED_METHOD.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out} (race {rid}, trap {focus['trap']})")


if __name__ == "__main__":
    main()
