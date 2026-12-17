"""E15 prototype: field concentration (ent__*), per declared race entry (tools/entropy).

How open is the race, by three probability sources over the field:
  s  E9  P(fastest), feat.bayes_speed.bys__p_win     (every declared entry)
  e  E10 P(leads early), feat.bayes_early.bep__p_lead (every declared entry)
  m  Betfair win mid at the lead (m060), feat.mkt_m060.mkt__p_mid (priced runners; read as stored, as-at by E6)
Each source is renormalised over the entries that have it. Per source X:
  race  X_h entropy, X_hn entropy / ln n, X_hhi Herfindahl sum p^2, X_pmax, X_margin p1 - p2
  dog   X_ratio p / pmax, X_lratio ln(p / pmax), X_top 1 for the most likely entry (ties: all of them)
  inter X_lp_hn ln p x X_hn, X_ratio_hn X_ratio x X_hn (race context a conditional logit can use)
Market against E9 (priced runners, E9 renormalised on them): ms_dh, ms_dhn, ms_dhhi (market minus E9),
ms_kl KL(market || E9).
Race-level values are the same for every entry of the race; an entry without the source gets NaN for its dog-level
values. Kept as a store table even if it adds nothing to the models: a conditioner for posterior uncertainty in
betting (decision 2026-12-17)."""
import numpy as np

SOURCES = {"s": ("feat.bayes_speed", "bys__p_win"), "e": ("feat.bayes_early", "bep__p_lead"),
           "m": ("feat.mkt_m060", "mkt__p_mid")}
RACE = ["h", "hn", "hhi", "pmax", "margin"]
DOG = ["ratio", "lratio", "top"]
INTER = ["lp_hn", "ratio_hn"]
CROSS = ["ms_dh", "ms_dhn", "ms_dhhi", "ms_kl"]
PARTS = {"race": RACE, "dog": DOG, "inter": INTER}
FEATURES = [f"ent__{x}_{c}" for x in SOURCES for c in RACE + DOG + INTER] + [f"ent__{c}" for c in CROSS]
TINY = 1e-12


def _ids_sql(race_ids):
    return "" if race_ids is None else f" AND e.race_id IN ({', '.join(str(int(r)) for r in race_ids)})"


def load(con, events="canon.event", race_ids=None, sources=None, where=""):
    """Declared race entries with p_s, p_e, p_m, sorted by race and runner. sources: {tag: (table, column) or None}
    (None: that source is absent, all NaN)."""
    src = {**SOURCES, **(sources or {})}
    sel, joins = [], []
    for i, (x, tc) in enumerate(src.items()):
        if tc is None:
            sel.append(f"NULL::DOUBLE AS p_{x}")
            continue
        sel.append(f"t{i}.{tc[1]}::DOUBLE AS p_{x}")
        joins.append(f"LEFT JOIN {tc[0]} t{i} USING (race_id, runner_id)")
    q = con.execute(f"""
        SELECT e.source, e.race_id, e.runner_id, e.race_date, {', '.join(sel)}
        FROM {events} e {' '.join(joins)}
        WHERE e.race_kind = 'race'{_ids_sql(race_ids)}{where}
        ORDER BY e.race_id, e.runner_id""").fetchnumpy()
    return {k: (v.filled(np.nan) if v.dtype.kind == "f" else v.data) if np.ma.isMaskedArray(v) else np.asarray(v)
            for k, v in q.items()}


def pad(race, *cols):
    """Rows sorted by race -> (R, K) arrays (NaN padded), and the (row -> r, k) index."""
    st = np.flatnonzero(np.r_[True, race[1:] != race[:-1]]) if len(race) else np.zeros(0, int)
    sz = np.diff(np.append(st, len(race)))
    r = np.repeat(np.arange(len(st)), sz)
    k = np.arange(len(race)) - st[r]
    K = int(sz.max()) if len(sz) else 1
    out = []
    for c in cols:
        a = np.full((len(st), K), np.nan)
        a[r, k] = c
        out.append(a)
    return r, k, out


def _norm(P):
    """Renormalise each row over its finite, non-negative entries (the rest NaN)."""
    P = np.where(np.isfinite(P) & (P >= 0), P, np.nan)
    s = np.nansum(P, 1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(s > 0, P / s, np.nan)


def _entropy(Q):
    with np.errstate(invalid="ignore", divide="ignore"):
        return -np.nansum(np.where(Q > 0, Q * np.log(Q), 0.0), 1)


def concentration(Q):
    """Race-level measures of a (R, K) normalised probability array (NaN = no value)."""
    n = np.isfinite(Q).sum(1)
    has = n >= 1
    h = np.where(has, _entropy(Q), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        hn = np.where(n >= 2, h / np.log(np.maximum(n, 2)), np.nan)
    hhi = np.where(has, np.nansum(Q * Q, 1), np.nan)
    S = np.sort(np.nan_to_num(Q, nan=-1.0), 1)[:, ::-1]
    pmax = np.where(has, S[:, 0], np.nan)
    margin = np.where(n >= 2, S[:, 0] - S[:, min(1, S.shape[1] - 1)], np.nan)
    return {"h": h, "hn": hn, "hhi": hhi, "pmax": pmax, "margin": margin}


def features(d):
    """d from load (sorted by race) -> (ids, {feature: float64 array per entry})."""
    race = np.asarray(d["race_id"])
    r, k, Ps = pad(race, *[d[f"p_{x}"] for x in SOURCES])
    out, Qs, C = {}, {}, {}
    for x, P in zip(SOURCES, Ps):
        Q = _norm(P)
        c = concentration(Q)
        Qs[x], C[x] = Q, c
        q = Q[r, k]
        for n in RACE:
            out[f"ent__{x}_{n}"] = c[n][r]
        pm = c["pmax"][r]
        with np.errstate(invalid="ignore", divide="ignore"):
            ratio = np.where(np.isfinite(q), q / pm, np.nan)
            out[f"ent__{x}_ratio"] = ratio
            out[f"ent__{x}_lratio"] = np.log(np.maximum(ratio, TINY))
            out[f"ent__{x}_top"] = np.where(np.isfinite(q), (q >= pm).astype(float), np.nan)
            out[f"ent__{x}_lp_hn"] = np.log(np.maximum(q, TINY)) * c["hn"][r]
            out[f"ent__{x}_ratio_hn"] = ratio * c["hn"][r]
    # market against E9, on the runners that have both
    both = np.isfinite(Qs["m"]) & np.isfinite(Qs["s"])
    M, S = _norm(np.where(both, Qs["m"], np.nan)), _norm(np.where(both, Qs["s"], np.nan))
    cm, cs = concentration(M), concentration(S)
    with np.errstate(invalid="ignore", divide="ignore"):
        kl = np.nansum(np.where(M > 0, M * (np.log(M) - np.log(np.maximum(S, TINY))), 0.0), 1)
    kl = np.where(both.sum(1) >= 2, kl, np.nan)
    for n, v in (("dh", cm["h"] - cs["h"]), ("dhn", cm["hn"] - cs["hn"]), ("dhhi", cm["hhi"] - cs["hhi"]),
                 ("kl", kl)):
        out[f"ent__ms_{n}"] = np.where(both.sum(1) >= 2, v, np.nan)[r]
    ids = {"source": d["source"], "race_id": race, "runner_id": d["runner_id"]}
    return ids, {f: out[f] for f in FEATURES}
