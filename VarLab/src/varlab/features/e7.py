"""E7 within-race transforms (docs/PILOT.md step 7) of the core features (features/core_set.py, chosen by
features.core.select).

For each core feature x and each race, over today's field (all declared runners, as in step 4; a later withdrawal
is a result, so it cannot shape the field), using the runners where x is known:
  trf_rank__x  percentile rank in the field, 0 = lowest, 1 = highest (ties averaged; 0.5 when only one is known)
  trf_dm__x    x - the field mean
  trf_z__x     (x - the field mean) / the field sd (NULL when fewer than two are known or the sd is 0)
Missing x stays missing. Inputs are stored as-at features of today's runners, so the transforms are as-at when
their inputs are; the harness recomputes every input from the truncated inputs to check it.
"""
import numpy as np

from . import core_set, e1, e4, e5, e6

TBL = "trf"
CHUNKS = 8
KINDS = ("rank", "dm", "z")
FIELD_WHERE = "race_kind = 'race'"            # every declared entry of the race (not entry_status: a result)
MODULES = (e1, e4, e5, e6)


def _module(tbl):
    return next(m for m in MODULES if tbl in m.tables())


def available(caps):
    """Core features the source supports: [(name, tbl, capabilities)]."""
    out = []
    by_tbl = {}
    for name, tbl in core_set.CORE:
        if tbl not in by_tbl:
            by_tbl[tbl] = {e["name"]: tuple(e.get("capabilities") or ()) for e in _module(tbl).catalog(tbl, caps)}
        if name in by_tbl[tbl]:
            out.append((name, tbl, by_tbl[tbl][name]))
    return out


def names(caps):
    return [f"trf_{k}__{n}" for n, _, _ in available(caps) for k in KINDS]


def transform(race_id, X):
    """race_id sorted (n,); X (n, m) with NaN = missing. Returns rank, dm, z, each (n, m)."""
    n, m = X.shape
    starts = np.flatnonzero(np.r_[True, race_id[1:] != race_id[:-1]])
    sizes = np.diff(np.append(starts, n))
    grp = np.repeat(np.arange(len(starts)), sizes)
    ok = ~np.isnan(X)
    cnt = np.add.reduceat(ok.astype(np.float64), starts, axis=0)
    s1 = np.add.reduceat(np.where(ok, X, 0.0), starts, axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s1 / cnt
        dm = X - mean[grp]
        s2 = np.add.reduceat(np.where(ok, dm, 0.0) ** 2, starts, axis=0)
        sd = np.sqrt(s2 / (cnt - 1))
        z = np.where((cnt[grp] >= 2) & (sd[grp] > 0), dm / sd[grp], np.nan)
    rank = np.full((n, m), np.nan)
    for j in range(m):
        x = X[:, j]
        o = np.lexsort((x, grp))                          # by race, then value; NaN last within a race
        xs, gs = x[o], grp[o]
        pos = np.arange(n) - starts[gs]                   # 0-based position within the race
        new = np.r_[True, (gs[1:] != gs[:-1]) | (xs[1:] != xs[:-1])]
        run = np.cumsum(new) - 1
        avg = (np.bincount(run, pos) / np.bincount(run))[run]   # ties: mean position
        c = cnt[gs, j]
        r = np.where(c > 1, avg / np.where(c > 1, c - 1, 1), 0.5)
        r[np.isnan(xs)] = np.nan
        rank[o, j] = r
    return rank, dm, z


def _pack(race_id, X, cols):
    rank, dm, z = transform(race_id, X)
    out = {}
    for j, n in enumerate(cols):
        for k, a in zip(KINDS, (rank, dm, z)):
            out[f"trf_{k}__{n}"] = a[:, j]
    return out


def _f(v):
    return v.astype(np.float64).filled(np.nan) if np.ma.isMaskedArray(v) else np.asarray(v, np.float64)


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, values=None):
    """values: None = read the stored feature tables; else a function (race_ids) -> (ids dict, {name: array})
    giving the core features of the field's runners (the harness)."""
    av = available(caps)
    if not av:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    cols = [n for n, _, _ in av]
    tbls = sorted(set(t for _, t, _ in av))
    ids_sql = "" if race_ids is None else f" AND race_id IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"
    out_ids, out_f = [], []
    for c in range(CHUNKS if values is None and race_ids is None else 1):
        chunk = f" AND race_id % {CHUNKS} = {c}" if values is None and race_ids is None else ""
        if values is None:
            joins = " ".join(f"LEFT JOIN feat.{t} USING (race_id, runner_id)" for t in tbls)
            d = con.execute(f"""SELECT e.source, race_id, runner_id, {', '.join(f'"{n}"' for n in cols)}
                                FROM (SELECT source, race_id, runner_id FROM {events}
                                      WHERE {FIELD_WHERE}{ids_sql}{chunk}) e {joins}
                                ORDER BY race_id, runner_id""").fetchnumpy()
            X = np.column_stack([_f(d[n]) for n in cols]) if len(d["race_id"]) else np.zeros((0, len(cols)))
        else:
            d = con.execute(f"""SELECT source, race_id, runner_id FROM {events} WHERE {FIELD_WHERE}{ids_sql}
                                ORDER BY race_id, runner_id""").fetchnumpy()
            vid, vf = values(race_ids)
            key = {(int(a), int(b)): i for i, (a, b) in enumerate(zip(vid["race_id"], vid["runner_id"]))}
            idx = np.array([key.get((int(a), int(b)), -1) for a, b in zip(d["race_id"], d["runner_id"])], np.int64)
            X = np.full((len(idx), len(cols)), np.nan)
            for j, n in enumerate(cols):
                v = _f(vf[n]) if n in vf else np.full(len(vid["race_id"]), np.nan)
                X[idx >= 0, j] = v[idx[idx >= 0]]
        if len(d["race_id"]) == 0:
            continue
        ids = {"source": d["source"], "race_id": np.asarray(d["race_id"]), "runner_id": np.asarray(d["runner_id"])}
        feats = _pack(ids["race_id"], X, cols)
        if on_chunk:
            on_chunk(ids, feats)
        else:
            out_ids.append(ids)
            out_f.append(feats)
    if on_chunk:
        return None, None, []
    if not out_ids:
        return {}, {}, []
    ids = {k: np.concatenate([i[k] for i in out_ids]) for k in out_ids[0]}
    feats = {k: np.concatenate([f[k] for f in out_f]) for k in out_f[0]}
    return ids, feats, []


def tables():
    return [TBL]


def catalog(tbl, caps):
    out = []
    for n, t, need in available(caps):
        for k, d in zip(KINDS, ("percentile rank in today's field", "minus the field mean", "z-score in the field")):
            out.append(dict(name=f"trf_{k}__{n}", family="transforms", key="race", measure=n, agg=k,
                            description=f"{n} ({t}): {d}", capabilities=need))
    return out


def harness_fn(tbl, caps):
    """Recompute every core input from the harness's inputs, then transform."""
    def fn(con, inp, race_ids):
        def values(rids):
            got = {}                                       # name -> {(race, runner): value}
            for t in sorted(set(t for _, t, _ in available(caps))):
                mod = _module(t)
                kw = {}
                if mod is e6:
                    kw["views"] = None if inp.price is None else {"price": inp.price, "market": inp.market,
                                                                  "exacta": inp.exacta}
                ids, f, _ = mod.compute(con, t, inp.events, inp.runs, rids, caps, **kw)
                if not ids:
                    continue
                key = list(zip(np.asarray(ids["race_id"]).tolist(), np.asarray(ids["runner_id"]).tolist()))
                for n, v in f.items():
                    got[n] = dict(zip(key, _f(v).tolist()))
            keys = sorted(set(k for d in got.values() for k in d))
            vid = {"race_id": np.array([k[0] for k in keys], np.int64),
                   "runner_id": np.array([k[1] for k in keys], np.int64)}
            return vid, {n: np.array([d.get(k, np.nan) for k in keys]) for n, d in got.items()}

        ids, feats, _ = compute(con, tbl, inp.events, inp.runs, race_ids, caps, values=values)
        if not ids:
            return []
        nm = sorted(feats)
        cols = [np.asarray(feats[n], np.float32).tolist() for n in nm]
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if v != v else v for v in (c[i] for c in cols)]) for i in range(len(ids["race_id"]))]
    return fn
