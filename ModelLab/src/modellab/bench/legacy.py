"""Do VarLabLegacy's variables add value over VarLab's benchmark? (docs/DECISIONS.md, 2026-12-21)

Baselines: step 2 (Betfair + core 80 + comments) and step 6 (the full non-complex VarLab set) of the replicated
benchmark (bench/varlab.py), with its rows, folds, fills and fit. Step 6 decides what is ported to VarLab.

    modellab bench-legacy load    read the legacy variables for the benchmark rows (opens the VarLabLegacy store)
    modellab bench-legacy run     fit baseline + ALL legacy, and baseline + each legacy family; and each single
                                  variable added to the frozen baseline (a 1-D fit on the baseline's index)
    modellab bench-legacy report  reports/legacy_assessment.md

Legacy NULLs become the training mean (0 after standardising), as VarLab's core columns. Linear (clogit) value only;
LightGBM follows once ModelLab's LightGBM matches VarLab's.
"""
import json
import time
from datetime import datetime

import numpy as np
import pandas as pd

from .. import clogit, scoring
from ..config import OUTPUTS, REPORTS
from ..inputs import open_stores
from . import varlab as bv

OUT = OUTPUTS / "legacy_assessment"
DATA = OUT / "data"
BASELINES = (2, 6)
# distinct fits: (scheme, test year) -> train years; walk-forward 2019 is the panel's 2019 fit
FITS = {("panel", 2017): (2018, 2019), ("panel", 2018): (2017, 2019), ("panel", 2019): (2017, 2018),
        ("walkforward", 2018): (2017,)}
SCHEMES = {"panel": (2017, 2018, 2019), "walkforward": (2018, 2019)}


def _fit_key(scheme, year):
    return ("panel", 2019) if (scheme, year) == ("walkforward", 2019) else (scheme, year)


# ---------------------------------------------------------------- load

def load():
    d, _ = bv.read_data()
    keys = pd.DataFrame({"source": "dblab_gbgb", "race_id": d["race_id"], "runner_id": d["runner_id"],
                         "pos": np.arange(len(d["race_id"]))})
    t0 = time.time()
    with open_stores("varlablegacy") as inp:
        con = inp.con
        cat = con.execute(f"SELECT * FROM {inp.table('varlablegacy', 'feat.catalog')} ORDER BY tbl, name").df()
        con.register("bench_keys", keys)
        con.execute("CREATE TEMP TABLE k AS SELECT * FROM bench_keys")
        n = len(keys)
        X = np.full((n, len(cat)), np.nan, dtype=np.float32)
        names = list(cat.name)
        missing = {}
        for tbl, grp in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in grp.name)
            r = con.execute(f"SELECT k.pos, t.race_id IS NOT NULL AS hit, {sel} FROM k LEFT JOIN "
                            f"{inp.table('varlablegacy', 'feat.' + tbl)} t USING (source, race_id, runner_id) "
                            f"ORDER BY k.pos").fetchnumpy()
            if not np.array_equal(np.asarray(r["pos"]), keys.pos.values):
                raise RuntimeError(f"{tbl}: rows out of order")
            missing[tbl] = int((~np.ma.filled(np.ma.asarray(r["hit"]), False).astype(bool)).sum())
            for c in grp.name:
                X[:, names.index(c)] = bv._f32(r[c])
        provenance = inp.provenance()
    DATA.mkdir(parents=True, exist_ok=True)
    np.save(DATA / "L.npy", X)
    cat.to_parquet(DATA / "catalog.parquet", index=False)
    rows_missing = int(np.isnan(X).all(axis=1).sum())
    meta = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "variables": len(names), "rows": n,
            "missing_rows_per_table": missing, "rows_with_no_legacy_values": rows_missing,
            "provenance": provenance, "seconds": round(time.time() - t0, 1)}
    (DATA / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8", newline="")
    return meta


# ---------------------------------------------------------------- fit

def _std(xtr, xte):
    """Standardise on the training rows (NULLs ignored, sd 0 -> 1), NULLs -> 0, for train and test."""
    a = xtr.astype(np.float64)
    mean, sd = np.nanmean(a, axis=0), np.nanstd(a, axis=0)
    bad = np.isnan(mean)
    mean[bad], sd[bad] = 0.0, 1.0
    sd[sd == 0] = 1.0
    out = []
    for x in (a, xte.astype(np.float64)):
        z = (x - mean) / sd
        z[np.isnan(z)] = 0.0
        out.append(z)
    return out


def _test_ll(z, coef, race_id, won):
    st = clogit.starts_of(race_id)
    return clogit.race_loglik(z @ coef, clogit.winners_of(won, st), st), st


def _lse(eta, st, sizes):
    mx = np.maximum.reduceat(eta, st, axis=0)
    return mx + np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes, axis=0)), st, axis=0))


def single_gains(eta_tr, Ltr, st_tr, win_tr, eta_te, Lte, st_te, win_te, ridge=1e-6, iters=12, chunk=48,
                 train_gain=False):
    """Each legacy column added alone to the frozen baseline index: a 1-D clogit for its coefficient on the training
    rows (offset eta_tr), then the test log P(winner) per race. Returns (coef per column, test ll (races x cols)),
    and with train_gain the training LL gain per race of each column (in-sample: for ranking inside a fold)."""
    n, k = Ltr.shape
    sizes_tr, race_tr = clogit.races(st_tr, n)
    sizes_te, _ = clogit.races(st_te, Lte.shape[0])
    lam = ridge * len(st_tr)
    a_all = np.zeros(k)
    ll_te = np.zeros((len(st_te), k))
    g_tr = np.zeros(k)
    ll0_tr = eta_tr[win_tr] - _lse(eta_tr, st_tr, sizes_tr) if train_gain else None
    for j0 in range(0, k, chunk):
        x = Ltr[:, j0:j0 + chunk]
        a = np.zeros(x.shape[1])
        for _ in range(iters):
            eta = eta_tr[:, None] + x * a
            e = np.exp(eta - np.repeat(np.maximum.reduceat(eta, st_tr, axis=0), sizes_tr, axis=0))
            p = e / np.repeat(np.add.reduceat(e, st_tr, axis=0), sizes_tr, axis=0)
            m = np.add.reduceat(p * x, st_tr, axis=0)
            g = (x[win_tr] - m).sum(0) - lam * a
            h = -(np.add.reduceat(p * x * x, st_tr, axis=0) - m * m).sum(0) - lam
            step = g / h
            a = a - step
            if np.abs(step).max() < 1e-9:
                break
        a_all[j0:j0 + chunk] = a
        if train_gain:
            eta = eta_tr[:, None] + x * a
            g_tr[j0:j0 + chunk] = ((eta[win_tr] - _lse(eta, st_tr, sizes_tr)) - ll0_tr[:, None]).mean(0)
        xt = Lte[:, j0:j0 + chunk]
        eta = eta_te[:, None] + xt * a
        mx = np.maximum.reduceat(eta, st_te, axis=0)
        lse = mx + np.log(np.add.reduceat(np.exp(eta - np.repeat(mx, sizes_te, axis=0)), st_te, axis=0))
        ll_te[:, j0:j0 + chunk] = eta[win_te] - lse
    return (a_all, ll_te, g_tr) if train_gain else (a_all, ll_te)


def run(sets=None):
    d, meta = bv.read_data()
    names, cols = meta["columns"], bv.ref_columns()
    X = d["X"].copy()
    for c, f in bv.e_fills(X, names, cols).items():
        j = names.index(c)
        X[np.isnan(X[:, j]), j] = f["fill"]
    L = np.load(DATA / "L.npy")
    cat = pd.read_parquet(DATA / "catalog.parquet")
    lnames = list(cat.name)
    families = {f: [lnames.index(c) for c in g.name] for f, g in cat.groupby("family", sort=True)}
    blocks = {"ALL": list(range(len(lnames))), **families}
    if sets:
        blocks = {k: v for k, v in blocks.items() if k in sets}
    race_id, year, won = d["race_id"], d["year"], d["won"]
    OUT.mkdir(parents=True, exist_ok=True)
    rows, singles, timing = [], [], {}
    for base in BASELINES:
        bidx = [names.index(c) for c in cols[cols.step == base].sort_values("order").column]
        for (scheme, ty), train in FITS.items():
            tr, te = np.isin(year, train), year == ty
            ztr, zte, _, _ = _std_base(X, bidx, tr, te)
            st_tr = clogit.starts_of(race_id[tr])
            t0 = time.time()
            fb = clogit.fit(ztr, won[tr], st_tr)
            ll_b, st_te = _test_ll(zte, fb.coef, race_id[te], won[te])
            n_te, _ = clogit.races(st_te, int(te.sum()))
            rid = race_id[te][st_te]
            rows.append(_rows(base, "BASE", scheme, ty, rid, n_te, ll_b, fb, 0))
            Ltr, Lte = _std(L[tr], L[te])
            # single variables on the frozen baseline
            win_tr = clogit.winners_of(won[tr], st_tr)
            win_te = clogit.winners_of(won[te], st_te)
            a, ll_s = single_gains(ztr @ fb.coef, Ltr, st_tr, win_tr, zte @ fb.coef, Lte, st_te, win_te)
            d_s = ll_s - ll_b[:, None]
            singles.append(pd.DataFrame({"baseline": base, "scheme": scheme, "test_year": ty, "name": lnames,
                                         "coef": a, "gain_sum": d_s.sum(0), "gain_sq": (d_s ** 2).sum(0),
                                         "races": len(rid)}))
            timing[f"{base}:{scheme}:{ty}:BASE+singles"] = round(time.time() - t0, 1)
            for bname, lidx in blocks.items():
                t0 = time.time()
                f = clogit.fit(np.hstack([ztr, Ltr[:, lidx]]), won[tr], st_tr)
                ll, _ = _test_ll(np.hstack([zte, Lte[:, lidx]]), f.coef, race_id[te], won[te])
                rows.append(_rows(base, bname, scheme, ty, rid, n_te, ll, f, len(lidx)))
                timing[f"{base}:{scheme}:{ty}:{bname}"] = round(time.time() - t0, 1)
                print(f"base {base} {scheme} {ty} {bname}: {f.iterations} it, {timing[f'{base}:{scheme}:{ty}:{bname}']} s",
                      flush=True)
            pd.concat(rows, ignore_index=True).to_parquet(OUT / "races.parquet", index=False)
            pd.concat(singles, ignore_index=True).to_parquet(OUT / "singles.parquet", index=False)
    info = {"made_at": datetime.now().isoformat(timespec="seconds"), "fit_seconds": timing,
            "blocks": {k: len(v) for k, v in blocks.items()}}
    (OUT / "run.json").write_text(json.dumps(info, indent=1), encoding="utf-8", newline="")
    return info


def _std_base(X, bidx, tr, te):
    ztr, mean, sd = bv.standardise(X[tr][:, bidx])
    zte = (X[te][:, bidx].astype(np.float64) - mean) / sd
    zte[np.isnan(zte)] = 0.0
    return ztr, zte, mean, sd


def _rows(base, block, scheme, ty, rid, n_te, ll, f, k):
    return pd.DataFrame({"baseline": base, "block": block, "scheme": scheme, "test_year": ty, "race_id": rid,
                         "ll": ll, "gain": scoring.gain(ll, n_te), "iterations": f.iterations,
                         "converged": f.converged, "legacy_cols": k, "legacy_kept": int(f.kept[-k:].sum()) if k else 0})


# ---------------------------------------------------------------- report

def _expand(r):
    """Per-race rows per scheme: walk-forward 2019 is the panel's 2019 fold."""
    wf19 = r[(r.scheme == "panel") & (r.test_year == 2019)].assign(scheme="walkforward")
    return pd.concat([r, wf19], ignore_index=True)


def block_table(r):
    r = _expand(r)
    out = []
    for (base, scheme), g in r.groupby(["baseline", "scheme"]):
        b = g[g.block == "BASE"].set_index(["test_year", "race_id"]).gain
        for block, h in g[g.block != "BASE"].groupby("block"):
            n = h.set_index(["test_year", "race_id"]).gain.loc[b.index]
            c = scoring.compare(n.values, b.values, years=b.index.get_level_values(0))
            out.append({"baseline": base, "scheme": scheme, "block": block, "cols": int(h.legacy_cols.iloc[0]),
                        "base_score": float(b.mean()), "score": float(n.mean()), **c})
    return pd.DataFrame(out)


def single_table(s):
    wf19 = s[(s.scheme == "panel") & (s.test_year == 2019)].assign(scheme="walkforward")
    s = pd.concat([s, wf19], ignore_index=True)
    g = s.groupby(["baseline", "scheme", "name"])
    t = g.agg(gain_sum=("gain_sum", "sum"), gain_sq=("gain_sq", "sum"), races=("races", "sum")).reset_index()
    t["diff"] = t.gain_sum / t.races
    var = (t.gain_sq / t.races - t["diff"] ** 2) * t.races / (t.races - 1)
    t["half"] = 1.96 * np.sqrt(var.clip(lower=0) / t.races)
    pos = s.assign(pos=s.gain_sum > 0).groupby(["baseline", "scheme", "name"]).pos.agg(["sum", "count"]).reset_index()
    t = t.merge(pos.rename(columns={"sum": "better_years", "count": "years"}), on=["baseline", "scheme", "name"])
    return t


def report():
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    cat = pd.read_parquet(DATA / "catalog.parquet")
    r = pd.read_parquet(OUT / "races.parquet")
    bt = block_table(r)
    st = single_table(pd.read_parquet(OUT / "singles.parquet")).merge(
        cat[["name", "family", "key"]], on="name", how="left")
    bt.to_csv(OUT / "blocks.csv", index=False)
    st.to_csv(OUT / "singles.csv", index=False)
    lg = meta["provenance"]["varlablegacy"]
    L = ["# Do VarLabLegacy's variables add value over VarLab's benchmark? (conditional logit)", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab bench-legacy` (src/modellab/bench/legacy.py). "
         "Baselines: steps 2 and 6 of VarLab's benchmark as replicated by ModelLab (`reports/varlab_benchmark.md`). "
         "Step 6 decides what is ported. Gains are nats per race over the baseline, on the same races; the interval "
         "is 95%; 'years' counts the test years where the legacy model scores higher.", "",
         f"- VarLabLegacy store {lg.get('store_version')} (data {lg.get('data_from')}..{lg.get('data_to')}, "
         f"{lg.get('variables')} variables, legacy code {lg.get('legacy_code')}).",
         f"- Benchmark rows {meta['rows']:,}; rows with no legacy values at all: "
         f"{meta['rows_with_no_legacy_values']:,}. NULLs become the training mean.",
         "- Linear value only (clogit). LightGBM follows once ModelLab's LightGBM matches VarLab's.", "",
         "## Blocks added to the baseline", ""]
    for base in BASELINES:
        L += [f"### Over step {base}", "",
              "| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |", "|---|---|---|---|---|---|"]
        b = bt[bt.baseline == base]
        for block in ["ALL"] + sorted(x for x in b.block.unique() if x != "ALL"):
            p = b[(b.block == block) & (b.scheme == "panel")]
            w = b[(b.block == block) & (b.scheme == "walkforward")]
            if p.empty:
                continue
            p, w = p.iloc[0], w.iloc[0]
            L.append(f"| {block} | {p.cols} | {p['diff']:+.4f} ({p.lo:+.4f} to {p.hi:+.4f}) | {p.better_years}/"
                     f"{p.years} | {w['diff']:+.4f} ({w.lo:+.4f} to {w.hi:+.4f}) | {w.better_years}/{w.years} |")
        L.append("")
    L += ["## Single variables on the frozen baseline (top 25 by panel gain)", "",
          "Each variable alone, its coefficient fitted on the baseline's fixed index (a cheap screen: it ranks, "
          "the block fits above decide).", ""]
    for base in BASELINES:
        p = st[(st.baseline == base) & (st.scheme == "panel")].sort_values("diff", ascending=False)
        w = st[(st.baseline == base) & (st.scheme == "walkforward")].set_index("name")
        L += [f"### Over step {base}", "", "| Variable | Family | Panel gain (95%) | Years | Walk-forward gain | Years |",
              "|---|---|---|---|---|---|"]
        for _, x in p.head(25).iterrows():
            y = w.loc[x["name"]]
            L.append(f"| `{x['name']}` | {x.family} | {x['diff']:+.5f} ({x['diff'] - x.half:+.5f} to "
                     f"{x['diff'] + x.half:+.5f}) | {x.better_years}/{x.years} | {y['diff']:+.5f} | "
                     f"{y.better_years}/{y.years} |")
        sig = p[(p["diff"] - p.half > 0) & (p.better_years == p.years)]
        L += ["", f"Variables with a panel interval above zero and better in every year: {len(sig)} of {len(p)}.", ""]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "legacy_assessment.md").write_text("\n".join(L), encoding="utf-8", newline="")
    return {"blocks": len(bt), "report": str(REPORTS / "legacy_assessment.md")}


# ---------------------------------------------------------------- follow-up (2026-12-21)

FOLLOW = OUTPUTS / "legacy_followup"
TOPK = (10, 25, 50)
COMBO = ("legacy:matchup_ratings", "legacy:run_ratings")


def followup():
    """(1) baseline + matchup + run ratings together; (2) the top k legacy columns, ranked inside each fold by their
    training-set 1-D gain on the frozen baseline (from the historic family, and from all 818), added to the baseline;
    (3) how much of each candidate VarLab's step-6 columns explain (within-race R^2 and the nearest columns)."""
    d, meta = bv.read_data()
    names, cols = meta["columns"], bv.ref_columns()
    X = d["X"].copy()
    for c, f in bv.e_fills(X, names, cols).items():
        j = names.index(c)
        X[np.isnan(X[:, j]), j] = f["fill"]
    L = np.load(DATA / "L.npy")
    cat = pd.read_parquet(DATA / "catalog.parquet")
    lnames = list(cat.name)
    fam = cat.family.values
    combo = [i for i, f in enumerate(fam) if f in COMBO]
    pools = {"historic": [i for i, f in enumerate(fam) if f == "legacy:historic"], "all": list(range(len(lnames)))}
    race_id, year, won = d["race_id"], d["year"], d["won"]
    FOLLOW.mkdir(parents=True, exist_ok=True)
    rows, picks, timing = [], [], {}
    for base in BASELINES:
        bidx = [names.index(c) for c in cols[cols.step == base].sort_values("order").column]
        for (scheme, ty), train in FITS.items():
            tr, te = np.isin(year, train), year == ty
            ztr, zte, _, _ = _std_base(X, bidx, tr, te)
            st_tr = clogit.starts_of(race_id[tr])
            fb = clogit.fit(ztr, won[tr], st_tr)
            ll_b, st_te = _test_ll(zte, fb.coef, race_id[te], won[te])
            n_te, _ = clogit.races(st_te, int(te.sum()))
            rid = race_id[te][st_te]
            rows.append(_rows(base, "BASE", scheme, ty, rid, n_te, ll_b, fb, 0))
            Ltr, Lte = _std(L[tr], L[te])
            win_tr, win_te = clogit.winners_of(won[tr], st_tr), clogit.winners_of(won[te], st_te)
            _, _, gtr = single_gains(ztr @ fb.coef, Ltr, st_tr, win_tr, zte @ fb.coef, Lte, st_te, win_te,
                                     train_gain=True)
            blocks = {"COMBO": combo}
            for pool, idx in pools.items():
                order = [idx[i] for i in np.argsort(-gtr[idx], kind="stable")]
                for k in TOPK:
                    blocks[f"top{k}_{pool}"] = order[:k]
                    picks.append(pd.DataFrame({"baseline": base, "scheme": scheme, "test_year": ty,
                                               "block": f"top{k}_{pool}", "rank": np.arange(1, k + 1),
                                               "name": [lnames[i] for i in order[:k]],
                                               "train_gain": gtr[order[:k]]}))
            for bname, lidx in blocks.items():
                t0 = time.time()
                f = clogit.fit(np.hstack([ztr, Ltr[:, lidx]]), won[tr], st_tr)
                ll, _ = _test_ll(np.hstack([zte, Lte[:, lidx]]), f.coef, race_id[te], won[te])
                rows.append(_rows(base, bname, scheme, ty, rid, n_te, ll, f, len(lidx)))
                timing[f"{base}:{scheme}:{ty}:{bname}"] = round(time.time() - t0, 1)
                print(f"base {base} {scheme} {ty} {bname}: {f.iterations} it, {timing[f'{base}:{scheme}:{ty}:{bname}']} s",
                      flush=True)
            pd.concat(rows, ignore_index=True).to_parquet(FOLLOW / "races.parquet", index=False)
            pd.concat(picks, ignore_index=True).to_parquet(FOLLOW / "picks.parquet", index=False)
    explained = redundancy(X, names, cols, L, lnames, cat)
    explained.to_csv(FOLLOW / "redundancy.csv", index=False)
    (FOLLOW / "run.json").write_text(json.dumps({"made_at": datetime.now().isoformat(timespec="seconds"),
                                                 "fit_seconds": timing}, indent=1), encoding="utf-8", newline="")
    return {"fits": len(timing)}


def load_varlab_catalog():
    """Every published VarLab feature (feat.catalog) for the benchmark rows, into FOLLOW/varlab_all.npy (opens the
    VarLab store read-only for the reads only)."""
    d, _ = bv.read_data()
    keys = pd.DataFrame({"source": "dblab_gbgb", "race_id": d["race_id"], "runner_id": d["runner_id"],
                         "pos": np.arange(len(d["race_id"]))})
    t0 = time.time()
    with open_stores("varlab") as inp:
        con = inp.con
        cat = con.execute(f"SELECT name, family, tbl, capabilities FROM {inp.table('varlab', 'feat.catalog')} "
                          "ORDER BY tbl, name").df()
        con.register("bench_keys", keys)
        con.execute("CREATE TEMP TABLE k AS SELECT * FROM bench_keys")
        V = np.full((len(keys), len(cat)), np.nan, dtype=np.float32)
        names = list(cat.name)
        for tbl, grp in cat.groupby("tbl", sort=False):
            sel = ", ".join(f't."{c}"' for c in grp.name)
            r = con.execute(f"SELECT k.pos, {sel} FROM k LEFT JOIN {inp.table('varlab', 'feat.' + tbl)} t "
                            f"USING (source, race_id, runner_id) ORDER BY k.pos").fetchnumpy()
            if not np.array_equal(np.asarray(r["pos"]), keys.pos.values):
                raise RuntimeError(f"{tbl}: rows out of order")
            for c in grp.name:
                V[:, names.index(c)] = bv._f32(r[c])
        prov = inp.provenance()["varlab"]
    FOLLOW.mkdir(parents=True, exist_ok=True)
    np.save(FOLLOW / "varlab_all.npy", V)
    cat.to_parquet(FOLLOW / "varlab_catalog.parquet", index=False)
    meta = {"loaded_at": datetime.now().isoformat(timespec="seconds"), "features": len(names),
            "seconds": round(time.time() - t0, 1), "varlab": prov}
    (FOLLOW / "varlab_all.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8", newline="")
    return meta


def _within(a, race_id):
    """Each column less its race mean (NULLs -> the column mean first)."""
    a = a.astype(np.float64)
    m = np.nanmean(a, axis=0)
    a = np.where(np.isnan(a), m, a)
    st = clogit.starts_of(race_id)
    sizes, race = clogit.races(st, len(a))
    return a - (np.add.reduceat(a, st, axis=0) / sizes[:, None])[race]


def _r2(G, Gpinv, b, yy):
    return float(b @ Gpinv @ b / yy) if yy > 0 else np.nan


def _space(V):
    """Normalised within-race columns and the pseudo-inverse of their Gram matrix (handles collinear columns)."""
    sd = V.std(0)
    keep = sd > 1e-12
    Vn = V[:, keep] / sd[keep]
    G = Vn.T @ Vn
    return Vn, np.linalg.pinv(G, rcond=1e-10, hermitian=True), keep


def redundancy(X, names, cols, L, lnames, cat, top_singles=40):
    """For the candidates (matchup and run ratings, and the top single variables over step 6), on all benchmark rows,
    within races: R^2 of the candidate on all step-6 VarLab columns and on the whole VarLab catalog (if loaded), and
    its three most correlated catalog columns."""
    d, _ = bv.read_data()
    rid = d["race_id"]
    s6 = list(cols[cols.step == 6].sort_values("order").column)
    V6, P6, k6 = _space(_within(X[:, [names.index(c) for c in s6]], rid))
    full = (FOLLOW / "varlab_all.npy").exists()
    if full and np.load(FOLLOW / "varlab_all.npy", mmap_mode="r").shape[0] != len(rid):
        print("redundancy: the cached VarLab catalog is on other rows (an older store); R^2 on step 6 only")
        full = False
    if full:
        vcat = pd.read_parquet(FOLLOW / "varlab_catalog.parquet")
        VA, PA, kA = _space(_within(np.load(FOLLOW / "varlab_all.npy"), rid))
        anames = [n for n, k in zip(vcat.name, kA) if k]
    else:
        VA, PA, anames = V6, P6, [c for c, k in zip(s6, k6) if k]
    st = single_table(pd.read_parquet(OUT / "singles.parquet"))
    p6 = st[(st.baseline == 6) & (st.scheme == "panel")].sort_values("diff", ascending=False)
    cand = list(dict.fromkeys(list(cat[cat.family.isin(COMBO)].name) + list(p6.name.head(top_singles))))
    C = _within(L[:, [lnames.index(c) for c in cand]], rid)
    fam = cat.set_index("name").family
    out = []
    for j, c in enumerate(cand):
        y = C[:, j]
        yy = float(y @ y)
        row = {"name": c, "family": fam[c], "r2_step6": _r2(None, P6, V6.T @ y, yy),
               "r2_catalog": _r2(None, PA, VA.T @ y, yy) if full else np.nan}
        if yy > 0:
            r = (VA.T @ y) / (np.sqrt(yy) * np.sqrt(len(y)))
            for t_i, t in enumerate(np.argsort(-np.abs(r))[:3]):
                row[f"near{t_i + 1}"], row[f"r{t_i + 1}"] = anames[t], float(r[t])
        out.append(row)
    return pd.DataFrame(out)


def redundancy_only():
    """Recompute redundancy.csv alone (e.g. after loading the full VarLab catalog)."""
    d, meta = bv.read_data()
    names, cols = meta["columns"], bv.ref_columns()
    X = d["X"].copy()
    for c, f in bv.e_fills(X, names, cols).items():
        j = names.index(c)
        X[np.isnan(X[:, j]), j] = f["fill"]
    cat = pd.read_parquet(DATA / "catalog.parquet")
    red = redundancy(X, names, cols, np.load(DATA / "L.npy"), list(cat.name), cat)
    red.to_csv(FOLLOW / "redundancy.csv", index=False)
    return {"candidates": len(red)}


def followup_report():
    r = pd.read_parquet(FOLLOW / "races.parquet")
    bt = block_table(r)
    bt.to_csv(FOLLOW / "blocks.csv", index=False)
    picks = pd.read_parquet(FOLLOW / "picks.parquet")
    red = pd.read_csv(FOLLOW / "redundancy.csv")
    st = single_table(pd.read_parquet(OUT / "singles.parquet"))
    p6 = st[(st.baseline == 6) & (st.scheme == "panel")].set_index("name")
    L = ["# VarLabLegacy follow-up: the two families together, in-fold selection, and overlap with VarLab", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab bench-legacy followup` (src/modellab/bench/legacy.py). "
         "Same baselines, races, folds and fit as `reports/legacy_assessment.md`.", "",
         "## 1-2. Blocks added to the baseline", "",
         "- COMBO: matchup ratings (4) + run ratings (8).",
         "- topK_pool: the K columns with the largest training-set gain on the frozen baseline, chosen inside each fold "
         "from the training years only (pool: the historic family, or all 818), then fitted with the baseline and "
         "scored on the test year.", ""]
    order = ["COMBO"] + [f"top{k}_{p}" for p in ("historic", "all") for k in TOPK]
    for base in BASELINES:
        L += [f"### Over step {base}", "",
              "| Block | Columns | Panel gain (95%) | Years | Walk-forward gain (95%) | Years |", "|---|---|---|---|---|---|"]
        b = bt[bt.baseline == base]
        for block in order:
            p = b[(b.block == block) & (b.scheme == "panel")].iloc[0]
            w = b[(b.block == block) & (b.scheme == "walkforward")].iloc[0]
            L.append(f"| {block} | {p.cols} | {p['diff']:+.4f} ({p.lo:+.4f} to {p.hi:+.4f}) | {p.better_years}/"
                     f"{p.years} | {w['diff']:+.4f} ({w.lo:+.4f} to {w.hi:+.4f}) | {w.better_years}/{w.years} |")
        L.append("")
    stab = picks[(picks.baseline == 6) & (picks.block == "top25_all")]
    freq = stab.groupby("name").size().sort_values(ascending=False)
    L += ["### Which columns the in-fold selection picks (over step 6, top 25 of all, 4 folds)", "",
          f"{(freq == 4).sum()} columns are picked in all 4 folds, {(freq >= 3).sum()} in at least 3.", "",
          "| Column | Folds picked |", "|---|---|"]
    L += [f"| `{n}` | {c} |" for n, c in freq.head(25).items()]
    L += ["", "## 3. How much of each candidate VarLab's step-6 columns already explain", "",
          "Within races, over all benchmark rows: R^2 of the candidate on all 380 step-6 columns (1 = VarLab's set "
          "carries it fully), and its most correlated step-6 columns. Candidates: the matchup and run ratings, and the "
          "40 best single variables over step 6. R^2 on the catalog uses all published VarLab features; the nearest "
          "features are from the catalog. A low R^2 means VarLab has nothing like it.", "",
          "| Candidate | Family | Single gain over step 6 | R^2 on step 6 | R^2 on the catalog | Nearest VarLab "
          "features (r) |", "|---|---|---|---|---|---|"]
    for _, x in red.sort_values("r2_step6").iterrows():
        g = p6["diff"].get(x["name"], np.nan)
        near = ", ".join(f"`{x[f'near{i}']}` ({x[f'r{i}']:+.2f})" for i in (1, 2, 3) if isinstance(x.get(f"near{i}"), str))
        L.append(f"| `{x['name']}` | {x.get('family', '')} | {g:+.5f} | {x.r2_step6:.2f} | {x.r2_catalog:.2f} | {near} |")
    (REPORTS / "legacy_followup.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return {"report": str(REPORTS / "legacy_followup.md")}


# ---------------------------------------------------------------- LightGBM (2026-12-21)

LGB = OUTPUTS / "legacy_lgbm"


def lgbm_run(sets=None, baselines=BASELINES, threads=8, extra=None, resume=False, add=None, out=None, drop=None, params=None):
    """Baseline and baseline + legacy block with LightGBM as the benchmark's (bench/varlab_lgbm.py): the baseline's
    columns in LightGBM's order, then the block's legacy columns raw (NULL = missing); the Betfair start and VarLab's
    validation races per fold. Blocks: ALL, each family, COMBO, and the in-fold top 25 / 50 of all (the clogit
    follow-up's picks for that baseline and fold). Results are appended to LGB/races.parquet (rerun blocks replace).
    add: extra columns {name: array over the benchmark rows} (e.g. rebuilt legacy columns) that `extra` blocks can
    name; out: the results folder (default LGB); drop: baseline columns to leave out of every fit; params: extra
    LightGBM parameters for every fit (e.g. {"seed": 1})."""
    from .. import lgbm
    from . import varlab_lgbm as vg
    d, meta, names, X, _ = vg.filled_X()
    lcols = vg.ref_columns()
    L = np.load(DATA / "L.npy")
    cat = pd.read_parquet(DATA / "catalog.parquet")
    lnames = list(cat.name)
    if add:
        L = np.hstack([L, np.column_stack([np.asarray(v, dtype=L.dtype) for v in add.values()])])
        lnames = lnames + list(add)
    LGB = out or globals()["LGB"]
    fam = {f: [lnames.index(c) for c in g.name] for f, g in cat.groupby("family", sort=True)}
    picks = pd.read_parquet(FOLLOW / "picks.parquet") if (FOLLOW / "picks.parquet").exists() else None
    race_id, year, won = d["race_id"], d["year"], d["won"]
    bf = X[:, names.index(bv.BF)]
    LGB.mkdir(parents=True, exist_ok=True)
    old_r = pd.read_parquet(LGB / "races.parquet") if (LGB / "races.parquet").exists() else None
    old_i = pd.read_parquet(LGB / "importance.parquet") if (LGB / "importance.parquet").exists() else None
    rows, imp, timing = [], [], {}
    for base in baselines:
        bidx = [names.index(c) for c in lcols[lcols.step == base].sort_values("order").column
                if c not in set(drop or ())]
        for (scheme, ty), train in FITS.items():
            tr, te = np.isin(year, train), year == ty
            tri, tei = np.flatnonzero(tr), np.flatnonzero(te)
            valid = np.isin(race_id[tr], vg.validation(scheme, ty))
            st_te = clogit.starts_of(race_id[te])
            n_te, _ = clogit.races(st_te, int(te.sum()))
            rid = race_id[te][st_te]
            blocks = {"BASE": [], "ALL": list(range(len(lnames))), **fam,
                      "COMBO": [i for f in COMBO for i in fam[f]]}
            if picks is not None:
                for k in (25, 50):
                    p = picks[(picks.baseline == base) & (picks.scheme == scheme) & (picks.test_year == ty)
                              & (picks.block == f"top{k}_all")].sort_values("rank")
                    blocks[f"top{k}_all"] = [lnames.index(c) for c in p.name]
            if extra is not None:     # named blocks of legacy columns instead (e.g. the porting themes)
                blocks = {"BASE": [], **{k: [lnames.index(c) for c in v] for k, v in extra.items()}}
            if sets:
                blocks = {k: v for k, v in blocks.items() if k in sets or k == "BASE"}
            for bname, lidx in blocks.items():
                if resume and old_r is not None and ((old_r.baseline == base) & (old_r.block == bname)
                                                     & (old_r.scheme == scheme) & (old_r.test_year == ty)).any():
                    continue
                t0 = time.time()
                Xtr = np.hstack([X[np.ix_(tri, bidx)], L[np.ix_(tri, lidx)]])      # only the block's columns
                f = lgbm.fit(Xtr, won[tr], race_id[tr], bf[tr], valid, {"num_threads": threads, **(params or {})})
                del Xtr
                Xte = np.hstack([X[np.ix_(tei, bidx)], L[np.ix_(tei, lidx)]])
                ll = lgbm.race_ll(lgbm.predict(f, Xte, bf[te]), won[te], st_te)
                rows.append(pd.DataFrame({"baseline": base, "block": bname, "scheme": scheme, "test_year": ty,
                                          "race_id": rid, "ll": ll, "gain": scoring.gain(ll, n_te),
                                          "legacy_cols": len(lidx), "best_iteration": f.best_iteration,
                                          "rounds": f.rounds}))
                g = f.booster.feature_importance("gain", iteration=f.best_iteration)
                imp.append(pd.DataFrame({"baseline": base, "block": bname, "scheme": scheme, "test_year": ty,
                                         "column": [names[i] for i in bidx] + [lnames[i] for i in lidx],
                                         "legacy": [False] * len(bidx) + [True] * len(lidx), "gain_importance": g}))
                timing[f"{base}:{scheme}:{ty}:{bname}"] = round(time.time() - t0, 1)
                print(f"lgbm base {base} {scheme} {ty} {bname}: best {f.best_iteration}, "
                      f"{scoring.gain(ll, n_te).mean():.6f}, {timing[f'{base}:{scheme}:{ty}:{bname}']} s", flush=True)
                if not rows:
                    continue
                r, i = pd.concat(rows, ignore_index=True), pd.concat(imp, ignore_index=True)
                k = ["baseline", "block", "scheme", "test_year"]
                if old_r is not None:
                    done = r[k].drop_duplicates()
                    keep = old_r.merge(done, on=k, how="left", indicator=True)._merge == "left_only"
                    r = pd.concat([old_r[keep.values], r], ignore_index=True)
                    keep = old_i.merge(done, on=k, how="left", indicator=True)._merge == "left_only"
                    i = pd.concat([old_i[keep.values], i], ignore_index=True)
                r.to_parquet(LGB / "races.parquet", index=False)
                i.to_parquet(LGB / "importance.parquet", index=False)
    info = {"made_at": datetime.now().isoformat(timespec="seconds"), "fit_seconds": timing}
    (LGB / f"run_{datetime.now():%Y%m%d_%H%M%S}.json").write_text(json.dumps(info, indent=1), encoding="utf-8",
                                                                 newline="")
    return {"fits": len(timing), "seconds": round(sum(timing.values()))}


def lgbm_report():
    r = pd.read_parquet(LGB / "races.parquet")
    bt = block_table(r)
    bt.to_csv(LGB / "blocks.csv", index=False)
    imp = pd.read_parquet(LGB / "importance.parquet")
    cat = pd.read_parquet(DATA / "catalog.parquet").set_index("name")
    cr = pd.read_csv(OUT / "blocks.csv")
    cf = pd.read_csv(FOLLOW / "blocks.csv") if (FOLLOW / "blocks.csv").exists() else cr.iloc[:0]
    clog = pd.concat([cr, cf], ignore_index=True).drop_duplicates(["baseline", "scheme", "block"])
    base_sc = r[r.block == "BASE"]
    L = ["# Do VarLabLegacy's variables add value over VarLab's benchmark? (LightGBM)", "",
         f"Made {datetime.now():%Y-%m-%d %H:%M} by `modellab bench-legacy lgbm-run|lgbm-report` "
         "(src/modellab/bench/legacy.py). LightGBM as VarLab's benchmark (`reports/varlab_benchmark_lgbm.md`): Betfair "
         "start, VarLab's validation races, early stopping; legacy columns raw, NULL = missing, after the baseline's "
         "columns. Same races and folds as the clogit (`reports/legacy_assessment.md`), whose gains are repeated for "
         "comparison. Gains are nats per race over the LightGBM baseline; the interval is 95%.", ""]
    for base in sorted(r.baseline.unique(), reverse=True):
        b = bt[bt.baseline == base]
        bs = _expand(base_sc[base_sc.baseline == base])
        L += [f"## Over step {base}", "",
              f"Baseline: panel {bs[bs.scheme == 'panel'].gain.mean():.6f}, walk-forward "
              f"{bs[bs.scheme == 'walkforward'].gain.mean():.6f}.", "",
              "| Block | Columns | LightGBM panel (95%) | Years | LightGBM walk-forward (95%) | Years | Clogit panel | "
              "Clogit walk-forward |", "|---|---|---|---|---|---|---|---|"]
        order = ["ALL", "COMBO", "top25_all", "top50_all"]
        for block in order + sorted(x for x in b.block.unique() if x not in order):
            p, w = b[(b.block == block) & (b.scheme == "panel")], b[(b.block == block) & (b.scheme == "walkforward")]
            if p.empty or w.empty:
                continue
            p, w = p.iloc[0], w.iloc[0]
            c = clog[(clog.baseline == base) & (clog.block == block)].set_index("scheme")["diff"]
            cp = f"{c['panel']:+.4f}" if "panel" in c else ""
            cw = f"{c['walkforward']:+.4f}" if "walkforward" in c else ""
            L.append(f"| {block} | {p.cols} | {p['diff']:+.4f} ({p.lo:+.4f} to {p.hi:+.4f}) | {p.better_years}/"
                     f"{p.years} | {w['diff']:+.4f} ({w.lo:+.4f} to {w.hi:+.4f}) | {w.better_years}/{w.years} | "
                     f"{cp} | {cw} |")
        a = imp[(imp.baseline == base) & (imp.block == "ALL")]
        if not a.empty:
            tot = a.groupby(["scheme", "test_year"]).gain_importance.transform("sum")
            a = a.assign(share=a.gain_importance / tot)
            lg = a[a.legacy].groupby("column").share.mean().sort_values(ascending=False)
            L += ["", f"With all 818 added, the legacy columns take {a[a.legacy].groupby(['scheme', 'test_year']).share.sum().mean():.1%} "
                  "of the trees' gain (mean over the 4 fits). The 20 legacy columns with the largest share:", "",
                  "| Column | Family | Share of gain |", "|---|---|---|"]
            L += [f"| `{n}` | {cat.family.get(n, '')} | {s:.2%} |" for n, s in lg.head(20).items()]
        L.append("")
    (REPORTS / "legacy_lgbm.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="")
    return {"report": str(REPORTS / "legacy_lgbm.md")}
