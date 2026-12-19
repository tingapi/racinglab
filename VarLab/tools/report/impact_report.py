"""docs/SPEED_BAYES_IMPACT.html: what speed_par version 2 and the Bayesian ratings (E9 bayes_speed, E10 bayes_early)
added, as one ladder on the same 112,002 benchmark races (2017-2019, leave one year out, conditional logit and
LightGBM). Reads the saved per-race scores only (no fitting):
  outputs/reports/compare_vf_ll/        Betfair alone
  outputs/reports/before_after/         B = store before speed_par v2, A = after (tools/speed_v2/before_after.py)
  outputs/reports/bayes/                E9 variants (tools/bayes_speed/compare.py, variants.py)
  outputs/reports/bayes_early/scores/   E9 as built (BS) and E10 prototypes (tools/bayes_early/compare.py)
  outputs/reports/bayes_refine/scores/  E10 with t runs (ET, now in src) (tools/bayes_refine/compare.py)
  outputs/reports/bayes_form/scores/    E11 event rates (BR), E12 trainer form (TF) prototypes (tools/bayes_form)
  outputs/reports/bayes_form/scores_src/  the same re-scored from feat.bayes_rates / feat.bayes_trainer
  outputs/reports/bayes_joint/scores/   the joint pace + finish model, not adopted (tools/bayes_joint/compare.py)
  outputs/reports/change/scores_src/    E13 change of circumstance from feat.circumstance (tools/change)
  outputs/reports/{shape2,entropy,away}/scores/  E14 race shape v2, E15 field concentration, E16 away par v2, not
                                        adopted (tools/shape2, tools/entropy, tools/away; their direct checks in the
                                        same folders' .json)
  outputs/reports/place/scores/         E17 place strength and the stacked win index, not adopted into src
                                        (tools/place; place.json, years/fits.json)
  outputs/reports/weight/scores/        E18 weight against the field, not adopted (tools/weight; direct.json)
  outputs/reports/{age,stack,stack2}/scores/  E19 age and sex (tools/age), the stacking probe by feature set
                                        (tools/stack) and round 2 of stacked indices (tools/stack2; stack2.json)
  outputs/reports/place2/scores/        E17b exact second place (tools/place2; place2.json)
  outputs/reports/nn/scores{,_seed1,_gru}/  the neural feature generator, EMA and GRU long memory (tools/nn: panel__
                                        and walk-forward wf__ scores; NNH = heads only; direct{,_gru}.json, train.json)
All panels share one row order (asserted by their builders against before_after/meta.npz).
Usage: python tools/report/impact_report.py"""
import json
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REP = ROOT / "outputs" / "reports"
YEARS = (2017, 2018, 2019)
MODELS = ("clogit", "lgbm")
MNAME = {"clogit": "Conditional logit", "lgbm": "LightGBM"}
BLUE, ORANGE = "#257de0", "#f47230"


def path(src, cell, model, y):
    if src.startswith("nn:"):   # a network variant's scores (tools/nn, NN_TAG): nn:<tag> -> scores_<tag>/
        return REP / "nn" / f"scores_{src[3:]}" / f"panel__{cell}__{model}__{y}.npy"
    return {"vf": REP / "compare_vf_ll" / f"{model}__{cell}__{y}.npy",
            "B": REP / "before_after" / f"B__{cell}__{model}__{y}.npy",
            "A": REP / "before_after" / f"A__{cell}__{model}__{y}.npy",
            "bayes": REP / "bayes" / f"{cell}__{model}__{y}.npy",
            "early": REP / "bayes_early" / "scores" / f"{cell}__{model}__{y}.npy",
            "refine": REP / "bayes_refine" / "scores" / f"{cell}__{model}__{y}.npy",
            "form": REP / "bayes_form" / "scores" / f"{cell}__{model}__{y}.npy",
            "formsrc": REP / "bayes_form" / "scores_src" / f"{cell}__{model}__{y}.npy",
            "joint": REP / "bayes_joint" / "scores" / f"{cell}__{model}__{y}.npy",
            "chgsrc": REP / "change" / "scores_src" / f"{cell}__{model}__{y}.npy",
            "shape2": REP / "shape2" / "scores" / f"{cell}__{model}__{y}.npy",
            "entropy": REP / "entropy" / "scores" / f"{cell}__{model}__{y}.npy",
            "away": REP / "away" / "scores" / f"{cell}__{model}__{y}.npy",
            "place": REP / "place" / "scores" / f"{cell}__{model}__{y}.npy",
            "weight": REP / "weight" / "scores" / f"{cell}__{model}__{y}.npy",
            "age": REP / "age" / "scores" / f"{cell}__{model}__{y}.npy",
            "stack": REP / "stack" / "scores" / f"{cell}__{model}__{y}.npy",
            "stack2": REP / "stack2" / "scores" / f"{cell}__{model}__{y}.npy",
            "place2": REP / "place2" / "scores" / f"{cell}__{model}__{y}.npy",
            "nn": REP / "nn" / "scores" / f"panel__{cell}__{model}__{y}.npy",
            "nngru": REP / "nn" / "scores_gru" / f"panel__{cell}__{model}__{y}.npy"}[src]


def load(src, cell, model):
    return [np.load(path(src, cell, model, y)) for y in YEARS]


def score(s):
    return float(np.concatenate(s).mean())


def paired(a, b):
    d = np.concatenate(a) - np.concatenate(b)
    se = d.std(ddof=1) / np.sqrt(len(d))
    return {"mu": d.mean(), "lo": d.mean() - 1.96 * se, "hi": d.mean() + 1.96 * se,
            "w": sum(x.mean() > y.mean() for x, y in zip(a, b)), "n": len(d)}


# ---------- the ladders: (label, detail, (src, cell)[, (src, cell) to pair the step against]) ----------
# A step from another script is paired against the same set as refitted in that script (LightGBM refits differ by
# up to ~0.0008 between scripts; conditional logit agrees to 1e-7).
MAIN = [("Betfair 60 s alone", "the market benchmark", ("vf", "BF")),
        ("+ core 80 + comments, old speed_par", "the strongest linear set before this work", ("B", "BF+CORE+CMT")),
        ("speed_par version 2", "every table rebuilt on the new figure", ("A", "BF+CORE+CMT")),
        ("+ E9 Bayesian speed rating", "feat.bayes_speed, 13 bys__ features", ("early", "BF+CORE+CMT+BS")),
        ("+ E10 Bayesian early-pace rating", "feat.bayes_early, 17 bep__ features (t runs)",
         ("refine", "BF+CORE+CMT+BS+ET")),
        ("+ E11 event rates + E12 trainer form", "feat.bayes_rates 56 br__, feat.bayes_trainer 7 btf__",
         ("formsrc", "BF+CORE+CMT+BS+BEP+BR+TF"), ("form", "BF+CORE+CMT+BS+BEP")),
        ("+ E13 change of circumstance", "feat.circumstance, 27 cc__ features (grade, distance, weight)",
         ("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF+CT"), ("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF"))]
SMALL = [("Betfair + speed_par base (3), old", "", ("B", "BF+SPB")),
         ("speed_par version 2", "", ("A", "BF+SPB")),
         ("E9 in place of the base", "13 bys__ features replace the 3 decayed means", ("early", "BF+BS")),
         ("+ E10", "", ("refine", "BF+BS+ET")),
         ("+ E11 event rates", "", ("form", "BF+BS+BEP+BR"), ("form", "BF+BS+BEP")),
         ("E13 in place of E11", "gain over Betfair + E9 + E10", ("chgsrc", "BF+BS+BEP+CT"), ("chgsrc", "BF+BS+BEP"))]
ALL = [("Betfair + every catalog feature, old", "1,551 features", ("B", "BF+ALL")),
       ("speed_par version 2", "", ("A", "BF+ALL")),
       ("+ E9", "", ("early", "BF+ALL+BS")),
       ("+ E10 (normal-noise version)", "", ("early", "BF+ALL+BS+CT")),
       ("E10 with t runs, as built", "in place of the normal-noise version; gain over + E9", ("form", "BF+ALL+BS+BEP"),
        ("early", "BF+ALL+BS")),
       ("+ E11 + E12", "", ("form", "BF+ALL+BS+BEP+BR+TF"), ("form", "BF+ALL+BS+BEP")),
       ("+ E13", "", ("chgsrc", "BF+ALL+BS+BEP+BR+TF+CT"), ("chgsrc", "BF+ALL+BS+BEP+BR+TF"))]
ALONE = [("speed_par base (3 decayed means), old", ("B", "SPB")),
         ("speed_par base, version 2", ("A", "SPB")),
         ("E9 features alone (13)", ("refine", "BS")),
         ("E10 features alone (17)", ("refine", "ET")),
         ("E11 event rates alone (56)", ("form", "BR")),
         ("E12 trainer form alone (7)", ("form", "TF"))]
# the joint pace + finish model (not adopted): (label, new set, base set, models)
JOINT = [("Joint rating, over E9 + E10 alone", "BS+BEP+JR", "BS+BEP", MODELS),
         ("+ simulated race with first-bend crowding", "BS+BEP+JR+JX", "BS+BEP+JR", MODELS),
         ("Crowding race on E9 + E10 unchanged (no joint rating)", "BS+BEP+J0", "BS+BEP", MODELS),
         ("Joint rating, over Betfair + E9 + E10", "BF+BS+BEP+JR", "BF+BS+BEP", MODELS),
         ("+ simulated race with first-bend crowding", "BF+BS+BEP+JR+JX", "BF+BS+BEP+JR", MODELS),
         ("Joint rating + crowding, over the full set", "BF+CORE+CMT+BS+BEP+BR+TF+JR+JX", "BF+CORE+CMT+BS+BEP+BR+TF",
          MODELS),
         ("The same, over every catalog feature + E9-E12", "BF+ALL+BS+BEP+BR+TF+JR+JX", "BF+ALL+BS+BEP+BR+TF",
          ("lgbm",))]

# E14-E16 (not adopted, 2026-12-17): (group or None, label, src, new set, base set, models)
_F = "BF+CORE+CMT+BS+BEP+BR+TF+CT"
_FA = "BF+ALL+BS+BEP+BR+TF+CT"
_FE = lambda e: f"BF+CORE+CMT+BS+{e}+BR+TF+CT"  # noqa: E731
LATER = [("E14 race shape v2 (16 sh2__)", "over Betfair + E9 + E10", "shape2", "BF+BS+BEP+SH2", "BF+BS+BEP", MODELS),
         (None, "over the full set + E13", "shape2", f"{_F}+SH2", _F, MODELS),
         (None, "the old race shape (feat.shp, 18) over the full set + E13, as a control", "shape2", f"{_F}+SHP", _F,
          MODELS),
         (None, "over every catalog feature + E9-E13", "shape2", f"{_FA}+SH2", _FA, ("lgbm",)),
         ("E15 field concentration (34 ent__)", "over Betfair + E9 + E10", "entropy", "BF+BS+BEP+ENT", "BF+BS+BEP",
          MODELS),
         (None, "over the full set + E13", "entropy", f"{_F}+ENT", _F, MODELS),
         (None, "over every catalog feature + E9-E13", "entropy", f"{_FA}+ENT", _FA, ("lgbm",)),
         ("E16 away par v2 (23 bea__)", "in place of E10, over Betfair + E9", "away", "BF+BS+BEA", "BF+BS+BEP",
          MODELS),
         (None, "in place of E10, over the full set + E13", "away", _FE("BEA"), _FE("BEP"), MODELS),
         (None, "added to E10, over the full set + E13", "away", _FE("BEP") + "+BEA", _FE("BEP"), MODELS),
         (None, "over every catalog feature + E9-E13", "away", f"{_FA}+BEA", _FA, ("lgbm",)),
         ("E18 weight against the field (last weight, earlier days only)", "own weight (5 wt__), over the full set + E13",
          "weight", f"{_F}+WTO", _F, MODELS),
         (None, "+ the trap neighbours' and the field's weights (11 wt__)", "weight", f"{_F}+WT", _F, MODELS)]
# E17 (2026-12-17): place strength and the stacked win index, same layout as LATER
_B = "BF+BS+BEP"
PLACE = [("Over Betfair + E9 + E10", "+ the stacked win index (PLW, the control)", "place", f"{_B}+PLW", _B, MODELS),
         (None, "+ the top-3 and bottom-2 indices (PL)", "place", f"{_B}+PL", _B, MODELS),
         (None, "+ the Thurstonian (THU)", "place", f"{_B}+THU", _B, MODELS),
         ("Over the full set + E13", "+ PLW", "place", f"{_F}+PLW", _F, MODELS),
         (None, "+ PL", "place", f"{_F}+PL", _F, MODELS),
         (None, "PL on top of PLW", "place", f"{_F}+PLW+PL", f"{_F}+PLW", MODELS),
         (None, "THU on top of PL", "place", f"{_F}+PL+THU", f"{_F}+PL", MODELS),
         ("Over every catalog feature + E9-E13", "+ PL", "place", f"{_FA}+PL", _FA, ("lgbm",))]
# after E17 (17-18 December): age, the stacking probe and round 2 of stacked indices; same layout as LATER
AFTER = [("E19 age and sex (6 age__; not in the store before)", "sex only, over the full set + E13", "age",
          f"{_F}+SEX", _F, MODELS),
         (None, "the age set, over the full set + E13", "age", f"{_F}+AGE", _F, MODELS),
         ("Stacking probe: indices fitted on the scoring panel, cross-fitted in the fold", "one index over every set",
          "stack", f"{_F}+G", _F, MODELS),
         (None, "seven indices, one per feature set", "stack", f"{_F}+FAM", _F, MODELS),
         (None, "the seven on top of the one", "stack", f"{_F}+G+FAM", f"{_F}+G", MODELS),
         ("Stacked indices, round 2 (fitted on 2015-2016, as PLW)", "PLW, refitted here (as section 8)", "stack2",
          f"{_F}+PLW", _F, MODELS),
         (None, "PLW's field extras on top of PLW (gap to the best, z, rank, spread)", "stack2", f"{_F}+PLW+PLX",
          f"{_F}+PLW", MODELS),
         (None, "segment indices (distance band x field strength), alone", "stack2", f"{_F}+SEG", _F, MODELS),
         (None, "segment indices on top of PLW", "stack2", f"{_F}+PLW+SEG", f"{_F}+PLW", MODELS),
         (None, "learned recency index (last 10 runs), alone", "stack2", f"{_F}+REC", _F, MODELS),
         (None, "learned recency index on top of PLW", "stack2", f"{_F}+PLW+REC", f"{_F}+PLW", MODELS),
         (None, "all of round 2 against the full set + E13", "stack2", f"{_F}+PLW+PLX+SEG+REC", _F, MODELS)]
# E17b: the second-place features on the win panel
SECOND = [("On the win panel (the second-place features, S2)", "on top of PLW, over the full set + E13", "place2",
           f"{_F}+PLW+S2", f"{_F}+PLW", MODELS),
          (None, "on top of PLW + segment + recency indices", "place2", f"{_F}+PLW+SEG+REC+S2", f"{_F}+PLW+SEG+REC",
           MODELS)]
# the neural feature generator (tools/nn) on the panel, heads only (NNH: the dog-vector PCs are fitted per fold and
# their signs flip between folds, so they are left out)
_BEST = f"{_F}+PLW+SEG+REC"
NNP = [("Added to the best set (BEST = the full set + E13 + PLW + SEG + REC)", "+ NN, GRU long memory", "nngru",
        f"{_BEST}+NNH", _BEST, MODELS),
       (None, "+ NN, EMA long memory", "nn", f"{_BEST}+NNH", _BEST, MODELS),
       (None, "GRU against EMA, each on top of BEST", ("nngru", "nn"), f"{_BEST}+NNH", f"{_BEST}+NNH", MODELS),
       ("Over the full set + E13 (no stacked indices)", "+ NN, GRU", "nngru", f"{_F}+NNH", _F, MODELS),
       (None, "+ NN, EMA", "nn", f"{_F}+NNH", _F, MODELS),
       ("Instead of the hand-built features: Betfair + NN only", "GRU, against the full set + E13", "nngru", "BF+NNH",
        _F, MODELS),
       (None, "EMA, against the full set + E13", "nn", "BF+NNH", _F, MODELS),
       (None, "GRU, against BEST", "nngru", "BF+NNH", _BEST, MODELS),
       ("All 28 features, PCs included (the flaw)", "+ NN, GRU, on top of BEST", "nngru", f"{_BEST}+NN", _BEST,
        MODELS)]
# the network's open points (19 December: tools/nn/overnight.sh, nodog.sh, tools/refit), each on top of BEST
_ALL = "BF+ALL+BS+BEP+BR+TF+CT+PLW+SEG+REC"
NN2 = [("Seeds", "seed 1 against seed 0", ("nn:gru_s1", "nngru"), f"{_BEST}+NNH", f"{_BEST}+NNH", MODELS),
       (None, "two seeds averaged against seed 0", ("nn:gru2s", "nngru"), f"{_BEST}+NNH", f"{_BEST}+NNH", MODELS),
       ("Loss", "top-3 Plackett–Luce against the win cross-entropy", ("nn:gru_pl3", "nngru"), f"{_BEST}+NNH",
        f"{_BEST}+NNH", MODELS),
       ("No dog embedding", "one seed, against the current network (seed 0)", ("nn:gru_nodog", "nngru"),
        f"{_BEST}+NNH", f"{_BEST}+NNH", MODELS),
       (None, "its seed 1 against its seed 0", ("nn:gru_nodog_s1", "nn:gru_nodog"), f"{_BEST}+NNH",
        f"{_BEST}+NNH", MODELS),
       (None, "two seeds averaged, against the current network (seed 0)", ("nn:gru_nodog2s", "nngru"),
        f"{_BEST}+NNH", f"{_BEST}+NNH", MODELS),
       (None, "two seeds averaged, against the current network averaged over two seeds",
        ("nn:gru_nodog2s", "nn:gru2s"), f"{_BEST}+NNH", f"{_BEST}+NNH", MODELS),
       ("PLW, SEG, REC refitted on later years (with the current network)", "expanding, 2015 to Y − 1",
        "nngru", f"{_F}+PSRE+NNH", f"{_BEST}+NNH", MODELS),
       (None, "rolling, Y − 2 and Y − 1", "nngru", f"{_F}+PSRR+NNH", f"{_BEST}+NNH", MODELS)]
NN2_ALL = ("The final model (every catalog feature + PLW + SEG + REC, LightGBM)",
           "no dog, two seeds, against the current network", ("nn:gru_nodog2s", "nngru"), f"{_ALL}+NNH",
           f"{_ALL}+NNH", ("lgbm",))


def nn2_facts():
    """Section 11b: the network's open points: panel table, walk-forward table, direct log P(winner)."""
    rows = NN2 + ([NN2_ALL] if path("nn:gru_nodog2s", NN2_ALL[3], "lgbm", 2019).exists() else [])
    wfd = lambda src: REP / "nn" / ("scores_gru" if src == "nngru" else f"scores_{src[3:]}")  # noqa: E731
    h = ('<table><tr><th>Walk-forward</th><th class="num">Conditional logit</th><th class="num">LightGBM</th></tr>')
    for grp, lab, src, new, base, ms in rows:
        a_s, b_s = (src, src) if isinstance(src, str) else src
        if grp:
            h += f'<tr><td colspan="3"><b>{grp}</b></td></tr>'
        h += f"<tr><td>{lab}</td>"
        for m in MODELS:
            if m not in ms:
                h += "<td></td>"
                continue
            a = [np.load(wfd(a_s) / f"wf__{new}__{m}__{y}.npy") for y in (2018, 2019)]
            b = [np.load(wfd(b_s) / f"wf__{base}__{m}__{y}.npy") for y in (2018, 2019)]
            h += diffcell(paired(a, b))
        h += "</tr>"
    dr = {t: json.loads((REP / "nn" / f"direct_{t}.json").read_text()) for t in
          ("gru", "gru_s1", "gru2s", "gru_pl3", "gru_nodog", "gru_nodog2s", "gru_notrn")}
    by = lambda t, y: f'{dr[t]["by_year"][str(y)]["NN"]:.4f}'  # noqa: E731
    d = dr["gru"]
    dt = ('<table><tr><th>Network</th><th class="num">2017</th><th class="num">2018</th><th class="num">2019</th>'
          '<th class="num">All</th></tr>')
    for t, lab in (("gru", "current (GRU, seed 0)"), ("gru_s1", "seed 1"), ("gru2s", "two seeds averaged"),
                   ("gru_pl3", "top-3 Plackett–Luce loss"), ("gru_nodog", "no dog embedding"),
                   ("gru_nodog2s", "no dog embedding, two seeds averaged")):
        dt += (f"<tr><td>{lab}</td>" + "".join(f'<td class="num">{by(t, y)}</td>' for y in (2017, 2018, 2019)) +
               f'<td class="num">{dr[t]["NN"]:.4f}</td></tr>')
    dt += (f'<tr><td>no trainer embedding (2019 only)</td><td></td><td></td><td class="num">{by("gru_notrn", 2019)}'
           f'</td><td></td></tr><tr><td>PLW</td><td></td><td></td><td></td><td class="num">{d["PLW"]:.4f}</td></tr>'
           f'<tr><td>Betfair m060</td><td></td><td></td><td></td><td class="num">{d["Betfair m060"]:.4f}</td></tr>'
           '</table>')
    return {"NN2_PANEL_TABLE": later_table(rows), "NN2_WF_TABLE": h + "</table>", "NN2_DIRECT": dt}


# the years check: the same win index fitted on other years, each over the full set + E13
YEARS_CHK = [("2015–2016 (PLW)", "PLW"), ("2016 only", "W16"), ("2015–2016 + fold years", "WEXT"),
             ("fold years only", "WIN")]
# E10's mean log P(lead) of the early leader on 2015-2016 (fit_lam with PARAMS; e10.OUTCOME's note)
E10_LEAD_LL = -1.37489


def ladder(steps, models=MODELS):
    out = []
    for m in models:
        s = [load(*st[2], m) for st in steps]
        rows = [{"label": steps[0][0], "detail": steps[0][1], "score": score(s[0])}]
        for i in range(1, len(s)):
            base = load(*steps[i][3], m) if len(steps[i]) > 3 else s[i - 1]
            rows.append({"label": steps[i][0], "detail": steps[i][1], "score": score(s[i]), **paired(s[i], base)})
        out.append((m, rows, paired(s[-1], s[1] if steps is MAIN else s[0])))
    return out


# ---------- html pieces ----------
def f4(x, sign=False):
    return f"{x:+.4f}" if sign else f"{x:.4f}"


def diffcell(r):
    cls = "good" if r["lo"] > 0 else "bad" if r["hi"] < 0 else ""
    return (f'<td class="num {cls}">{f4(r["mu"], True)}<br><span class="sub">{r["lo"]:+.4f} to {r["hi"]:+.4f}'
            f'</span><br><span class="sub">better in {r["w"]} of 3 years</span></td>')


def ladder_table(lad):
    (_, r1, _), (_, r2, _) = lad
    h = ('<table><tr><th rowspan="2">Step</th><th colspan="2" class="num">Conditional logit</th>'
         '<th colspan="2" class="num">LightGBM</th></tr><tr><th class="num">score</th><th class="num">step gain'
         '</th><th class="num">score</th><th class="num">step gain</th></tr>')
    for a, b in zip(r1, r2):
        det = f'<br><span class="sub">{a["detail"]}</span>' if a["detail"] else ""
        h += (f'<tr><td>{a["label"]}{det}</td><td class="num">{f4(a["score"])}</td>'
              f'{diffcell(a) if "mu" in a else "<td></td>"}<td class="num">{f4(b["score"])}</td>'
              f'{diffcell(b) if "mu" in b else "<td></td>"}</tr>')
    return h + "</table>"


def one_model_table(lad):
    m, rows, _ = lad[0]
    h = ('<table><tr><th>Step (LightGBM only)</th><th class="num">score</th><th class="num">step gain</th></tr>')
    for a in rows:
        det = f'<br><span class="sub">{a["detail"]}</span>' if a["detail"] else ""
        h += (f'<tr><td>{a["label"]}{det}</td><td class="num">{f4(a["score"])}</td>'
              f'{diffcell(a) if "mu" in a else "<td></td>"}</tr>')
    return h + "</table>"


def step_chart(lad):
    """Grouped horizontal bars: the gain of each step over the one before, 95% interval whiskers, both models."""
    labels = [r["label"].lstrip("+ ").replace(" Bayesian", "").replace(" rating", "") for r in lad[0][1][2:]]
    labels.append("All together")
    vals = {m: [r for r in rows[2:]] + [tot] for m, rows, tot in lad}
    W, left, right, top, bh, gap, grp = 720, 200, 70, 34, 16, 2, 20
    vmax = max(r["hi"] for m in vals for r in vals[m]) * 1.08
    pw = W - left - right
    x = lambda v: left + v / vmax * pw
    H = top + len(labels) * (2 * bh + gap + grp) + 26
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Gain of each step in nats per race" '
         f'style="max-width:{W}px;font:12.5px system-ui,sans-serif">']
    for t in np.arange(0, vmax, 0.001):
        s.append(f'<line x1="{x(t):.1f}" y1="{top - 6}" x2="{x(t):.1f}" y2="{H - 24}" stroke="var(--line)"/>'
                 f'<text x="{x(t):.1f}" y="{H - 8}" text-anchor="middle" fill="var(--text-secondary)">'
                 f'{t:.3f}</text>')
    s.append(f'<text x="{left}" y="14" fill="var(--text-secondary)">gain over the step before, nats per race '
             f'(whisker: 95% interval)</text>')
    for i, lab in enumerate(labels):
        y0 = top + i * (2 * bh + gap + grp)
        s.append(f'<text x="{left - 10}" y="{y0 + bh + 4}" text-anchor="end" fill="var(--text-primary)">{lab}</text>')
        for j, (m, col) in enumerate(zip(MODELS, (BLUE, ORANGE))):
            r = vals[m][i]
            yy = y0 + j * (bh + gap)
            w = max(x(r["mu"]) - left, 1)
            s.append(f'<g><title>{MNAME[m]}: {r["mu"]:+.4f} ({r["lo"]:+.4f} to {r["hi"]:+.4f}), better in '
                     f'{r["w"]} of 3 years</title>'
                     f'<path d="M{left},{yy} h{w - 4:.1f} a4,4 0 0 1 4,4 v{bh - 8} a4,4 0 0 1 -4,4 h-{w - 4:.1f} z" '
                     f'fill="{col}"/>'
                     f'<line x1="{x(r["lo"]):.1f}" x2="{x(r["hi"]):.1f}" y1="{yy + bh / 2}" y2="{yy + bh / 2}" '
                     f'stroke="var(--text-primary)" stroke-width="1.5"/>'
                     f'<text x="{x(r["hi"]) + 6:.1f}" y="{yy + bh - 4}" fill="var(--text-secondary)">'
                     f'{r["mu"]:+.4f}</text></g>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:{BLUE}"></i>conditional logit</span>'
           f'<span><i style="background:{ORANGE}"></i>LightGBM</span></div>')
    return leg + "".join(s)


def joint_table():
    h = ('<table><tr><th>Added</th><th class="num">Conditional logit</th><th class="num">LightGBM</th></tr>')
    for lab, new, base, ms in JOINT:
        h += f"<tr><td>{lab}</td>" + "".join(
            diffcell(paired(load("joint", new, m), load("joint", base, m))) if m in ms else "<td></td>"
            for m in MODELS) + "</tr>"
    return h + "</table>"


def later_table(rows=None):
    h = ('<table><tr><th>Added</th><th class="num">Conditional logit</th><th class="num">LightGBM</th></tr>')
    for grp, lab, src, new, base, ms in (LATER if rows is None else rows):
        if grp:
            h += f'<tr><td colspan="3"><b>{grp}</b></td></tr>'
        h += f"<tr><td>{lab}</td>" + "".join(
            diffcell(paired(load(src if isinstance(src, str) else src[0], new, m),
                            load(src if isinstance(src, str) else src[1], base, m))) if m in ms else "<td></td>"
            for m in MODELS) + "</tr>"
    return h + "</table>"


def later_facts():
    sh = json.loads((REP / "shape2" / "shape2.json").read_text())["direct"]
    en = json.loads((REP / "entropy" / "entropy.json").read_text())["direct"]
    aw = json.loads((REP / "away" / "away.json").read_text())
    ms = en["ms"]["deciles"]
    r = aw["ratings"]
    return {"SH_CROWD": f'{sh["sh2__crowd"]["gain"]:+.4f}', "SH_JOINT": f'{sh["jp_int__p_crowded"]["gain"]:+.4f}',
            "SH_SHP": f'{sh["shp__crowd_risk"]["gain"]:+.4f}', "SH_R0": f'{sh["deciles"][0]["rate"]:.0%}',
            "SH_R9": f'{sh["deciles"][-1]["rate"]:.0%}',
            "EN_S0H": f'{en["s"]["deciles"][0]["entropy"]:.3f}', "EN_S0L": f'{en["s"]["deciles"][0]["logloss"]:.3f}',
            "EN_KL0": f'{ms[0]["edge"]:+.3f}', "EN_KL9": f'{ms[-1]["edge"]:+.3f}',
            "AW_SD": f'{aw["allowance"]["sd"] * 100:.2f}%', "AW_E10": f"{E10_LEAD_LL:.5f}",
            "AW_BEN": f'{r["ben"]["lead_ll"]:.5f}', "AW_BEA": f'{r["bea"]["lead_ll"]:.5f}',
            "AW_CT": f'{r["bea"]["params"]["c_trk"]:.2f}', "AW_CD": f'{r["bea"]["params"]["c_dst"]:.2f}'}


def after_facts():
    d = json.loads((REP / "stack2" / "stack2.json").read_text())
    sg, dr = d["seg"]["segments"], d["direct"]
    best = lambda m: paired(load("stack2", f"{_F}+PLW+PLX+SEG+REC", m), load("stack2", _F, m))  # noqa: E731
    bc, bl = best("clogit"), best("lgbm")
    return {"S2_SPR": f'{sg["sprint"]["gain_2016_by_ridge"][str(sg["sprint"]["ridge"])]:+.4f}',
            "S2_MID": f'{sg["middle"]["gain_2016_by_ridge"][str(sg["middle"]["ridge"])]:+.4f}',
            "S2_STM": f'{sg["std_mid"]["gain_2016_by_ridge"][str(sg["std_mid"]["ridge"])]:+.4f}',
            "S2_STY": f'{sg["stayer"]["fit_races"]:,}',
            "S2_DPLW": f'{dr["plw"]:.4f}', "S2_DSEG": f'{dr["seg"]:.4f}', "S2_DREC": f'{dr["rec"]:.4f}',
            "S2_BEST_C": f4(bc["mu"], True), "S2_BEST_L": f4(bl["mu"], True),
            "S2_BEST_L_CI": f'{bl["lo"]:+.4f} to {bl["hi"]:+.4f}',
            "S2_SCORE_L": f4(score(load("stack2", f"{_F}+PLW+PLX+SEG+REC", "lgbm"))),
            "S2_SCORE_PLW": f4(score(load("stack2", f"{_F}+PLW", "lgbm")))}


def second_table():
    d = json.loads((REP / "place2" / "place2.json").read_text())["direct"]
    g, mk = d["gains"], d["market"]
    cell = lambda r: (f'<td class="num {"good" if r["lo"] > 0 else ""}">{r["gain"]:+.4f}<br><span class="sub">'  # noqa: E731
                      f'{r["lo"]:+.4f} to {r["hi"]:+.4f}</span></td>')
    rows = [("Harville with a temperature (one factor on PLW)", "over Harville", g["H1 temperature"]),
            ("+ a placer deviation on PLW's 374 inputs", "over Harville", g["H2 offset"]),
            ("", "over the temperature alone", g["H2 offset vs H1"]),
            ("A separate stage-2 logit instead", "over the deviation model", g["H3 free vs H2"]),
            ("Betfair m060 as Harville strengths, with its own temperature", "over Betfair's Harville (2018–2019)",
             mk["gains"]["temperature vs Harville"]),
            ("+ our placer deviation", "over Betfair with the temperature", mk["gains"]["+ H2 dev vs temperature"])]
    h = ('<table><tr><th>Model of 2nd place</th><th>against</th><th class="num">log P(2nd | winner), per race'
         '</th></tr>')
    for a, b, r in rows:
        h += f"<tr><td>{a}</td><td>{b}</td>{cell(r)}</tr>"
    return h + "</table>"


def second_chart():
    """P(2nd) by band of P(win), 2017-2019: observed, Harville and the fitted model (three series)."""
    cal = json.loads((REP / "place2" / "place2.json").read_text())["direct"]["calibration"]
    labs = ["< 0.1", "0.1–0.2", "0.2–0.3", "0.3–0.4", "0.4–0.5", "> 0.5"]
    W, H, left, bot, top = 400, 230, 44, 36, 14
    lo, hi = 0.05, 0.32
    x = lambda i: left + 20 + i * (W - left - 40) / (len(cal) - 1)  # noqa: E731
    y = lambda v: H - bot - (v - lo) / (hi - lo) * (H - bot - top)  # noqa: E731
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;font:12px system-ui,sans-serif" '
         'role="img" aria-label="P(2nd) by win chance: observed, Harville and the fitted model">']
    for t in (0.1, 0.15, 0.2, 0.25, 0.3):
        s.append(f'<line x1="{left}" x2="{W - 8}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="var(--line)"/>'
                 f'<text x="{left - 6}" y="{y(t) + 4:.1f}" text-anchor="end" fill="var(--text-secondary)">'
                 f'{t:.0%}</text>')
    for i, lab in enumerate(labs):
        s.append(f'<text x="{x(i):.1f}" y="{H - bot + 16}" text-anchor="middle" fill="var(--text-secondary)">'
                 f'{lab}</text>')
    s.append(f'<text x="{left + (W - left) / 2:.0f}" y="{H - 4}" text-anchor="middle" fill="var(--text-secondary)">'
             'P(win), from PLW</text>')
    for j, col, name in ((3, ORANGE, "Harville"), (4, BLUE, "fitted"), (2, "var(--text-primary)", "observed")):
        pts = " ".join(f"{x(i):.1f},{y(r[j]):.1f}" for i, r in enumerate(cal))
        dash = ' stroke-dasharray="3 3"' if j == 2 else ""
        s.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2"{dash}/>')
        for i, r in enumerate(cal):
            s.append(f'<g><title>{name}, P(win) {labs[i]}: {r[j]:.1%} (n {r[1]:,})</title><circle cx="{x(i):.1f}" '
                     f'cy="{y(r[j]):.1f}" r="4" fill="{col}" stroke="var(--surface, #fff)" stroke-width="2"/></g>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:var(--text-primary)"></i>observed</span>'
           f'<span><i style="background:{ORANGE}"></i>Harville</span>'
           f'<span><i style="background:{BLUE}"></i>temperature + placer deviation</span></div>')
    return leg + "".join(s)


def second_facts():
    d = json.loads((REP / "place2" / "place2.json").read_text())
    dd, t2 = d["direct"], d["direct"]["top2_bernoulli"]
    cal = {c[0]: c for c in dd["calibration"]}
    k = [c for c in cal if c.startswith("(0.4")][0]
    k0 = [c for c in cal if c.startswith("(0.0")][0]
    return {"P2_LAM": f'{d["lambda"]:.2f}', "P2_LAMM": f'{dd["market"]["lambda_m"]:.2f}',
            "P2_RACES": f'{dd["races"]:,}', "P2_FIT": f'{d["fit_races"]:,}', "P2_MRACES": f'{dd["market"]["races"]:,}',
            "P2_O45": f"{cal[k][2]:.1%}", "P2_H45": f"{cal[k][3]:.1%}", "P2_F45": f"{cal[k][4]:.1%}",
            "P2_O0": f"{cal[k0][2]:.1%}", "P2_H0": f"{cal[k0][3]:.1%}",
            "P2_T_MKT": f'{t2["exacta market"]:.4f}', "P2_T_H2": f'{t2["H2"]:.4f}', "P2_T_H0": f'{t2["H0"]:.4f}'}


def nn_wf_table():
    """Walk-forward: the final model trained on the years before the test year (2017 -> 2018, 2017-2018 -> 2019),
    heads-only NN features."""
    ld = lambda d, c, m, ys=(2018, 2019): [np.load(REP / "nn" / d / f"wf__{c}__{m}__{y}.npy") for y in ys]  # noqa: E731
    rows = [("BEST + NN (GRU) against BEST", "scores_gru", f"{_BEST}+NNH", "scores", _BEST),
            ("BEST + NN (EMA) against BEST", "scores", f"{_BEST}+NNH", "scores", _BEST),
            ("GRU against EMA, each on top of BEST", "scores_gru", f"{_BEST}+NNH", "scores", f"{_BEST}+NNH"),
            ("Betfair + NN (GRU) only against the full set + E13", "scores_gru", "BF+NNH", "scores", _F),
            ("All 28 features, PCs included: BEST + NN (GRU) against BEST", "scores_gru", f"{_BEST}+NN", "scores",
             _BEST)]
    h = ('<table><tr><th>Walk-forward</th><th class="num">Conditional logit</th><th class="num">LightGBM</th></tr>')

    def cell(a, b, lab="2018, 2019: "):
        r = paired(a, b)
        cls = "good" if r["lo"] > 0 else "bad" if r["hi"] < 0 else ""
        yrs = ", ".join(f"{(x - z).mean():+.4f}" for x, z in zip(a, b))
        return (f'<td class="num {cls}">{f4(r["mu"], True)}<br><span class="sub">{r["lo"]:+.4f} to {r["hi"]:+.4f}'
                f'</span><br><span class="sub">{lab}{yrs}</span></td>')
    for lab, dn, new, db, base in rows:
        h += f"<tr><td>{lab}</td>" + "".join(cell(ld(dn, new, m), ld(db, base, m)) for m in MODELS) + "</tr>"
    h += ('<tr><td>Seed check: the EMA network for 2019 on another seed, BEST + NN against seed 0 (2019; all 28 '
          'features)</td>' + "".join(cell(ld("scores_seed1", f"{_BEST}+NN", m, (2019,)),
                                          ld("scores", f"{_BEST}+NN", m, (2019,)), "2019: ") for m in MODELS) + "</tr>")
    sc_ = {m: (score(ld("scores", _BEST, m)), score(ld("scores_gru", f"{_BEST}+NNH", m))) for m in MODELS}
    return h + "</table>", sc_


def nn_facts():
    d = json.loads((REP / "nn" / "direct.json").read_text())
    dg = json.loads((REP / "nn" / "direct_gru.json").read_text())
    tr = json.loads((REP / "nn" / "train.json").read_text())
    wf, sc = nn_wf_table()
    pb = {m: (score(load("nn", _BEST, m)), score(load("nngru", f"{_BEST}+NNH", m))) for m in MODELS}
    v = lambda sfx: ", ".join(f'{tr[f"{y}_seed0{sfx}"]["best_val_win_ll"]:.4f}' for y in (2017, 2018, 2019))  # noqa: E731
    return {"NN_WF_TABLE": wf, "NN_PANEL_TABLE": later_table(NNP), "NN_RACES": f'{d["races"]:,}',
            "NN_D_NN": f'{d["NN"]:.4f}', "NN_D_GRU": f'{dg["NN"]:.4f}', "NN_D_PLW": f'{d["PLW"]:.4f}',
            "NN_D_E9": f'{d["E9"]:.4f}', "NN_D_BF": f'{d["Betfair m060"]:.4f}',
            "NN_VAL": v(""), "NN_VAL_GRU": v("_gru"),
            "NN_WF_B_L": f4(sc["lgbm"][0]), "NN_WF_N_L": f4(sc["lgbm"][1]),
            "NN_WF_B_C": f4(sc["clogit"][0]), "NN_WF_N_C": f4(sc["clogit"][1]),
            "NN_P_B_L": f4(pb["lgbm"][0]), "NN_P_N_L": f4(pb["lgbm"][1]),
            "NN_P_B_C": f4(pb["clogit"][0]), "NN_P_N_C": f4(pb["clogit"][1])}


def lag_chart():
    """REC's fitted weight per s.d. on the net speed_par of each of the last 10 runs (one series)."""
    d = json.loads((REP / "stack2" / "stack2.json").read_text())["rec"]["coef"]
    v = [d[f"lag{k}_spn"] for k in range(1, 11)]
    W, H, left, bot, top = 400, 190, 40, 34, 16
    bw = (W - left - 10) / 10
    y = lambda t: H - bot - t / max(v) * (H - bot - top)  # noqa: E731
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;font:12px system-ui,sans-serif" '
         'role="img" aria-label="Learned weight of each past run\'s net speed_par">']
    for t in (0.0, 0.1, 0.2, 0.3):
        if t <= max(v) * 1.05:
            s.append(f'<line x1="{left}" x2="{W - 10}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="var(--line)"/>'
                     f'<text x="{left - 6}" y="{y(t) + 4:.1f}" text-anchor="end" fill="var(--text-secondary)">'
                     f'{t:.1f}</text>')
    for k, b in enumerate(v):
        x0 = left + k * bw + 3
        s.append(f'<g><title>run {k + 1} back: {b:+.3f} per s.d.</title><rect x="{x0:.1f}" y="{y(max(b, 0)):.1f}" '
                 f'width="{bw - 6:.1f}" height="{abs(y(b) - y(0)):.1f}" rx="3" fill="{BLUE}"/>'
                 f'<text x="{x0 + (bw - 6) / 2:.1f}" y="{H - bot + 16}" text-anchor="middle" '
                 f'fill="var(--text-secondary)">{k + 1}</text></g>')
    s.append(f'<text x="{left + (W - left) / 2:.0f}" y="{H - 2}" text-anchor="middle" fill="var(--text-secondary)">'
             'run back (1 = the last run)</text></svg>')
    return "".join(s)


def weight_facts():
    d = json.loads((REP / "weight" / "direct.json").read_text())
    g, dec = d["gains"], d["deciles_in_diff"]
    return {"WG_RATE": f'{d["rate_eval"]:.1%}', "WG_C": f'{g["C vs T"]["gain"]:+.4f}',
            "WG_W": f'{g["C+W vs C"]["gain"]:+.5f}',
            "WG_W_CI": f'{g["C+W vs C"]["lo"]:+.5f} to {g["C+W vs C"]["hi"]:+.5f}',
            "WG_R0": f'{dec[0]["rate"]:.1%}', "WG_R9": f'{dec[-1]["rate"]:.1%}',
            "WG_K0": f'{dec[0]["in_diff"]:+.0f}', "WG_K9": f'{dec[-1]["in_diff"]:+.0f}',
            "WG_AGE": f'{d["w_age_median"]:.0f}'}


def place_facts():
    d = json.loads((REP / "place" / "place.json").read_text())
    f, t = d["fits"], d["thu"]
    tc = {r["thu__sigma"]: r for r in d["direct"]["sigma_terciles"]}
    fa = paired(load("place", f"{_FA}+PL", "lgbm"), load("place", _FA, "lgbm"))
    return {"PL_GW": f'{f["win"]["gain"]:.3f}', "PL_GT": f'{f["top3"]["gain"]:.3f}',
            "PL_GB": f'{f["bot2"]["gain"]:.3f}', "PL_A1": f'{t["a_sigma1"][0]:.2f}', "PL_A2": f'{t["a_sigma1"][1]:.2f}',
            "PL_SL": f'{tc["low"]["bot2"]:.1%}', "PL_SH": f'{tc["high"]["bot2"]:.1%}',
            "PL_SIGL": f'{tc["low"]["sigma"]:.2f}', "PL_SIGH": f'{tc["high"]["sigma"]:.2f}',
            "PL_ALL0": f4(score(load("place", _FA, "lgbm"))), "PL_ALL1": f4(score(load("place", f"{_FA}+PL", "lgbm"))),
            "PL_ALLD": f4(fa["mu"], True)}


def years_chart():
    """The years check: gain over the full set + E13 of the win index by the years it was fitted on, both models."""
    vals = {m: [paired(load("place", f"{_F}+{c}", m), load("place", _F, m)) for _, c in YEARS_CHK] for m in MODELS}
    W, left, right, top, bh, gap, grp = 440, 150, 56, 34, 14, 2, 16
    lo = min(0.0, min(r["lo"] for m in vals for r in vals[m])) * 1.1
    hi = max(r["hi"] for m in vals for r in vals[m]) * 1.08
    pw = W - left - right
    x = lambda v: left + (v - lo) / (hi - lo) * pw  # noqa: E731
    H = top + len(YEARS_CHK) * (2 * bh + gap + grp) + 26
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Gain of the stacked win index by the years '
         f'it was fitted on" style="max-width:{W}px;font:12px system-ui,sans-serif">']
    for tk in np.arange(0, hi, 0.001):
        s.append(f'<line x1="{x(tk):.1f}" y1="{top - 6}" x2="{x(tk):.1f}" y2="{H - 24}" stroke="var(--line)"/>'
                 f'<text x="{x(tk):.1f}" y="{H - 8}" text-anchor="middle" fill="var(--text-secondary)">'
                 f'{tk:.3f}</text>')
    s.append(f'<text x="{left}" y="14" fill="var(--text-secondary)">gain over the full set + E13 (95% interval)'
             f'</text>')
    x0 = x(0)
    for i, (lab, _) in enumerate(YEARS_CHK):
        y0 = top + i * (2 * bh + gap + grp)
        s.append(f'<text x="{left - 10}" y="{y0 + bh + 4}" text-anchor="end" fill="var(--text-primary)">{lab}</text>')
        for j, (m, col) in enumerate(zip(MODELS, (BLUE, ORANGE))):
            r = vals[m][i]
            yy = y0 + j * (bh + gap)
            a, b = sorted((x0, x(r["mu"])))
            w = max(b - a, 1)
            s.append(f'<g><title>{MNAME[m]}: {r["mu"]:+.4f} ({r["lo"]:+.4f} to {r["hi"]:+.4f}), better in '
                     f'{r["w"]} of 3 years</title><rect x="{a:.1f}" y="{yy}" width="{w:.1f}" height="{bh}" rx="3" '
                     f'fill="{col}"/><line x1="{x(r["lo"]):.1f}" x2="{x(r["hi"]):.1f}" y1="{yy + bh / 2}" '
                     f'y2="{yy + bh / 2}" stroke="var(--text-primary)" stroke-width="1.5"/>'
                     f'<text x="{max(x(r["hi"]), x0) + 6:.1f}" y="{yy + bh - 4}" fill="var(--text-secondary)">'
                     f'{r["mu"]:+.4f}</text></g>')
    s.append(f'<line x1="{x0:.1f}" x2="{x0:.1f}" y1="{top - 6}" y2="{H - 24}" stroke="var(--text-secondary)"/>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:{BLUE}"></i>conditional logit</span>'
           f'<span><i style="background:{ORANGE}"></i>LightGBM</span></div>')
    return leg + "".join(s)


def entropy_chart():
    """Mean entropy against the winner's realised log-loss, by decile of normalised entropy (2017-2019): on the
    diagonal = the source is calibrated about how open the race is."""
    en = json.loads((REP / "entropy" / "entropy.json").read_text())["direct"]
    lo, hi = 1.30, 1.80
    W, H, m = 360, 300, 44
    x = lambda v: m + (v - lo) / (hi - lo) * (W - m - 12)  # noqa: E731
    y = lambda v: H - m + 10 - (v - lo) / (hi - lo) * (H - m - 22)  # noqa: E731
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;font:12px system-ui,sans-serif" '
         'role="img" aria-label="Entropy against realised log-loss, E9 and Betfair">']
    for t in (1.3, 1.4, 1.5, 1.6, 1.7, 1.8):
        s.append(f'<line x1="{x(t):.1f}" y1="{y(lo):.1f}" x2="{x(t):.1f}" y2="{y(hi):.1f}" stroke="var(--line)"/>'
                 f'<line x1="{x(lo):.1f}" y1="{y(t):.1f}" x2="{x(hi):.1f}" y2="{y(t):.1f}" stroke="var(--line)"/>'
                 f'<text x="{x(t):.1f}" y="{y(lo) + 16:.1f}" text-anchor="middle" fill="var(--text-secondary)">'
                 f'{t:.1f}</text><text x="{x(lo) - 6:.1f}" y="{y(t) + 4:.1f}" text-anchor="end" '
                 f'fill="var(--text-secondary)">{t:.1f}</text>')
    s.append(f'<line x1="{x(lo)}" y1="{y(lo)}" x2="{x(hi)}" y2="{y(hi)}" stroke="var(--muted)" '
             'stroke-dasharray="4 4"/>')
    s.append(f'<text x="{(x(lo) + x(hi)) / 2:.1f}" y="{H - 4}" text-anchor="middle" fill="var(--text-secondary)">'
             'entropy (expected log-loss)</text><text x="12" y="{0}" fill="var(--text-secondary)" '
             'transform="rotate(-90 12 {0})" text-anchor="middle">winner\'s log-loss</text>'.format(
                 (y(lo) + y(hi)) / 2))
    for k, col, lab in (("m", ORANGE, "Betfair 60 s"), ("s", BLUE, "E9 p_win")):
        pts = [(r["entropy"], r["logloss"]) for r in en[k]["deciles"]]
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(a):.1f},{y(b):.1f}" for i, (a, b) in enumerate(pts))
        s.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"/>')
        for i, (a, b) in enumerate(pts):
            s.append(f'<circle cx="{x(a):.1f}" cy="{y(b):.1f}" r="4.5" fill="{col}" stroke="var(--surface-1)" '
                     f'stroke-width="2"><title>{lab}, decile {i + 1}: entropy {a:.3f}, log-loss {b:.3f}</title>'
                     '</circle>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:{BLUE}"></i>E9 p_win</span>'
           f'<span><i style="background:{ORANGE}"></i>Betfair 60 s</span></div>')
    return leg + "".join(s)


def alone_table():
    h = ('<table><tr><th>Set, fitted alone (no market)</th><th class="num">Conditional logit</th>'
         '<th class="num">LightGBM</th></tr>')
    for lab, (src, cell) in ALONE:
        h += f'<tr><td>{lab}</td>' + "".join(f'<td class="num">{f4(score(load(src, cell, m)))}</td>'
                                              for m in MODELS) + "</tr>"
    return h + "</table>"


def direct_rows():
    """E9 versions from outputs/reports/bayes/direct.json (bz first, bys widened at the time, bn = E9 now); the first
    three early-pace versions' scores are from docs/STATUS.md (their per-race files were not kept apart)."""
    b = json.loads((REP / "bayes" / "direct.json").read_text())
    r = json.loads((REP / "bayes_refine" / "scores" / "direct.json").read_text())
    j = json.loads((REP / "bayes_joint" / "scores" / "direct.json").read_text())
    win = [("First version (normal spread, raw figure)", b["bz"]["gain"]),
           ("Spread widened ×1.97 (sd_out)", b["bys"]["gain"]),
           ("Trouble-corrected figure (BN), now E9", b["bn"]["gain"]),
           ("Joint pace + finish, independent race (not adopted)", j["jp_ind__p_win"]),
           ("Joint pace + finish, first-bend crowding (not adopted)", j["jp_int__p_win"])]
    lead = [("Every measured early time", 0.322), ("Clean runs only", 0.326),
            ("Every time, less a trap allowance", 0.338), ("Clean + trap allowance (first E10)", r["bep"]["gain"]),
            ("+ heavy-tailed (t) runs, now E10", r["et"]["gain"])]
    mk = lambda rows: "".join(f'<tr><td>{a}</td><td class="num">{f4(v)}</td></tr>' for a, v in rows)
    return mk(win), mk(lead), b


def calib_chart(b):
    """Predicted p_win against the observed win rate, per 0.1 band of p_win (bands with 100+ runners)."""
    W, H, m = 360, 300, 44
    x = lambda v: m + v / 0.6 * (W - m - 12)
    y = lambda v: H - m + 10 - v / 0.6 * (H - m - 22)
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px;font:12px system-ui,sans-serif" '
         'role="img" aria-label="Calibration of E9 p_win">']
    for t in (0, 0.2, 0.4, 0.6):
        s.append(f'<line x1="{x(t):.1f}" y1="{y(0):.1f}" x2="{x(t):.1f}" y2="{y(0.6):.1f}" stroke="var(--line)"/>'
                 f'<line x1="{x(0):.1f}" y1="{y(t):.1f}" x2="{x(0.6):.1f}" y2="{y(t):.1f}" stroke="var(--line)"/>'
                 f'<text x="{x(t):.1f}" y="{y(0) + 16:.1f}" text-anchor="middle" fill="var(--text-secondary)">{t:.1f}'
                 f'</text><text x="{x(0) - 6:.1f}" y="{y(t) + 4:.1f}" text-anchor="end" '
                 f'fill="var(--text-secondary)">{t:.1f}</text>')
    s.append(f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(0.6)}" y2="{y(0.6)}" stroke="var(--muted)" '
             'stroke-dasharray="4 4"/>')
    s.append(f'<text x="{(x(0) + x(0.6)) / 2:.1f}" y="{H - 4}" text-anchor="middle" fill="var(--text-secondary)">'
             'predicted p_win</text><text x="12" y="{0}" fill="var(--text-secondary)" '
             'transform="rotate(-90 12 {0})" text-anchor="middle">observed win rate</text>'.format((y(0) + y(0.6)) / 2))
    for k, col, lab in (("bz", ORANGE, "first version"), ("bn", BLUE, "E9 now")):
        pts = [(p, o, n) for p, o, n in b[k]["calibration"] if n >= 100]
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(p):.1f},{y(o):.1f}" for i, (p, o, _) in enumerate(pts))
        s.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"/>')
        for p, o, n in pts:
            s.append(f'<circle cx="{x(p):.1f}" cy="{y(o):.1f}" r="4.5" fill="{col}" stroke="var(--surface-1)" '
                     f'stroke-width="2"><title>{lab}: predicted {p:.3f}, won {o:.3f}, {n:,} runners</title>'
                     '</circle>')
    s.append("</svg>")
    leg = (f'<div class="legend"><span><i style="background:{BLUE}"></i>E9 now</span>'
           f'<span><i style="background:{ORANGE}"></i>first version</span></div>')
    return leg + "".join(s)


def main():
    style = re.search(r"<style>.*?</style>", (HERE / "report_template.html").read_text(encoding="utf-8"),
                      re.S).group(0)
    main_l, small_l, all_l = ladder(MAIN), ladder(SMALL), ladder(ALL, ("lgbm",))
    bf = {m: rows[0]["score"] for m, rows, _ in main_l}
    old = {m: rows[1]["score"] for m, rows, _ in main_l}
    new = {m: rows[-1]["score"] for m, rows, _ in main_l}
    tot = {m: t for m, _, t in main_l}
    win_rows, lead_rows, bdir = direct_rows()
    all_rows = all_l[0][1]
    all_tot = paired(load("chgsrc", "BF+ALL+BS+BEP+BR+TF+CT", "lgbm"), load("B", "BF+ALL", "lgbm"))
    chg = {m: paired(load("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF+CT", m), load("chgsrc", "BF+CORE+CMT+BS+BEP+BR+TF", m))
           for m in MODELS}
    chga = paired(load("chgsrc", "BF+ALL+BS+BEP+BR+TF+CT", "lgbm"), load("chgsrc", "BF+ALL+BS+BEP+BR+TF", "lgbm"))
    form = {m: paired(load("formsrc", "BF+CORE+CMT+BS+BEP+BR+TF", m), load("form", "BF+CORE+CMT+BS+BEP", m))
            for m in MODELS}
    jfull = {m: paired(load("joint", "BF+CORE+CMT+BS+BEP+BR+TF+JR+JX", m),
                       load("joint", "BF+CORE+CMT+BS+BEP+BR+TF", m)) for m in MODELS}
    net = {m: paired(load("A", "BF+CORE+NET", m), load("A", "BF+CORE", m)) for m in MODELS}
    twin = {m: paired(load("early", "BF+CORE+CMT+BS", m), load("bayes", "BF+CORE+CMT+BN", m)) for m in MODELS}
    edge = lambda m: (old[m] - bf[m], new[m] - bf[m])
    e_c, e_l = edge("clogit"), edge("lgbm")
    F = {
        "N": f"{tot['clogit']['n']:,}",
        "TOT_C": f4(tot["clogit"]["mu"], True), "TOT_L": f4(tot["lgbm"]["mu"], True),
        "TOT_C_CI": f'{tot["clogit"]["lo"]:+.4f} to {tot["clogit"]["hi"]:+.4f}',
        "TOT_L_CI": f'{tot["lgbm"]["lo"]:+.4f} to {tot["lgbm"]["hi"]:+.4f}',
        "EDGE_C0": f4(e_c[0]), "EDGE_C1": f4(e_c[1]), "EDGE_CP": f"{(e_c[1] / e_c[0] - 1) * 100:.0f}%",
        "EDGE_L0": f4(e_l[0]), "EDGE_L1": f4(e_l[1]), "EDGE_LP": f"{(e_l[1] / e_l[0] - 1) * 100:.0f}%",
        "BF": f4(bf["clogit"]), "NEW_C": f4(new["clogit"]), "NEW_L": f4(new["lgbm"]),
        "ALL0": f4(all_rows[0]["score"]), "ALL1": f4(all_rows[-1]["score"]), "ALLT": f4(all_tot["mu"], True),
        "ALLT_CI": f'{all_tot["lo"]:+.4f} to {all_tot["hi"]:+.4f}', "ALLT_W": str(all_tot["w"]),
        "FORM_C": f4(form["clogit"]["mu"], True), "FORM_L": f4(form["lgbm"]["mu"], True),
        "JFULL_C": f4(jfull["clogit"]["mu"], True), "JFULL_L": f4(jfull["lgbm"]["mu"], True),
        "JFULL_C_CI": f'{jfull["clogit"]["lo"]:+.4f} to {jfull["clogit"]["hi"]:+.4f}',
        "JFULL_L_CI": f'{jfull["lgbm"]["lo"]:+.4f} to {jfull["lgbm"]["hi"]:+.4f}',
        "JOINT_TABLE": joint_table(),
        "CHG_C": f4(chg["clogit"]["mu"], True), "CHG_L": f4(chg["lgbm"]["mu"], True),
        "CHG_C_CI": f'{chg["clogit"]["lo"]:+.4f} to {chg["clogit"]["hi"]:+.4f}',
        "CHG_L_CI": f'{chg["lgbm"]["lo"]:+.4f} to {chg["lgbm"]["hi"]:+.4f}',
        "CHGA": f4(chga["mu"], True), "CHGA_CI": f'{chga["lo"]:+.4f} to {chga["hi"]:+.4f}',
        "NET_C": f4(net["clogit"]["mu"], True), "NET_L": f4(net["lgbm"]["mu"], True),
        "TWIN_C": f'{twin["clogit"]["mu"]:+.5f}', "TWIN_L": f'{twin["lgbm"]["mu"]:+.4f}',
        "CHART": step_chart(main_l), "MAIN_TABLE": ladder_table(main_l), "SMALL_TABLE": ladder_table(small_l),
        "ALL_TABLE": one_model_table(all_l), "ALONE_TABLE": alone_table(), "WIN_ROWS": win_rows,
        "LEAD_ROWS": lead_rows, "STYLE": style, "CALIB": calib_chart(bdir),
        "LATER_TABLE": later_table(), "ENT_CHART": entropy_chart(), **later_facts(),
        "PLACE_TABLE": later_table(PLACE), "AFTER_TABLE": later_table(AFTER), "LAG_CHART": lag_chart(),
        "SECOND_TABLE": second_table(), "SECOND_CHART": second_chart(), "SECOND_WIN": later_table(SECOND),
        **second_facts(), **nn_facts(), **nn2_facts(),
        **after_facts(), "YEARS_CHART": years_chart(), **place_facts(), **weight_facts(),
    }
    t = (HERE / "impact_template.html").read_text(encoding="utf-8")
    for k, v in F.items():
        t = t.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", t)
    assert not left, left
    out = ROOT / "docs" / "SPEED_BAYES_IMPACT.html"
    out.write_text(t, encoding="utf-8", newline="\n")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
