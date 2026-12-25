"""E6 market features (docs/PILOT.md step 6), from the exchange views through varlab.market only.

  mkt_m060  today's race at the 60 s decision lead (as-at rule 2: only its own snapshots m120 ... m060, read with
            market.current_filter). Betfair win: normalised mid / back / lay probabilities, spread, rank, book,
            money shown at the best prices, matched total, drift from m120 / m090, volatility over m120 ... m060;
            Betfair place (normalised to the number of places); Betdaq win (2018-2023); exacta-implied win and
            top-two probabilities.
  vsm       past races against their market (as-at rule 1: race days before today; the engine reads a key's
            state before the day's history). Price roles (docs/VARIABLE_NOTES.md): a past result is compared
            with that race's **off** price (looking back: the market's last word), not the decision-lead price.
            Per past run priced at the off: how fancied (ln p x n), win and place residuals (result - market
            probability), finishing NFP against the NFP of the market rank; and the moves before the off: steam
            m120 -> m060, late money m060 -> off, the whole move m120 -> off. Decayed means per runner and per
            trainer; the last priced run.

Probabilities: q = 2 / (back + lay) where both prices exist, else 1 / back or 1 / lay; normalised over the field's
runners priced at that point (DATA_NOTES B7: a missing price is not a drifting dog). The field is the runners that
took part (root CLAUDE.md; store 0.8): a price of any other dog is never read, today's race or past. The place
market is normalised to k places, k = the rounded sum of its raw q. Features are NULL where the race is not priced.
DBLab keeps prices only for runners that ran (B6), so the field restriction is a guard (tests/test_field.py).
"""
import numpy as np

from .. import market
from ..engine import kernels as K
from . import e1

DAY0 = e1.DAY0
LEAD = 60
POINT = market.point_at(LEAD)                                    # 'm060': today's race (tradable)
PAST_POINT = "off"                                               # past races against their market (looking back)
CUR_TBL, VSM_TBL, VSM60_TBL = f"mkt_{POINT}", "vsm", f"vsm_{POINT}"
PATH = market.allowed_points(LEAD)                               # m120 ... m060, oldest first
SHRINK_K = 3.0
RNR_DECAYS, TRN_DECAYS = ("hl365d", "all", "hl4r"), ("hl120d", "hl365d")
RNR_MEAS = ("lnpn", "res_win", "res_place", "nfp_vs_mkt", "steam", "late", "move")
TRN_MEAS = ("res_win", "nfp_vs_mkt", "steam", "late", "move")
REF_MEAS = ("lnpn", "res_win", "res_place", "nfp_vs_mkt")      # measured against the reference price


class Ref:
    """A past-race reference price: the table, its prefix, the point and the measures kept. vsm: the off (looking
    back), with the moves; vsm_m060: the decision-lead price of the past race (a pre-off view, the human
    2026-12-24: both are published, ModelLab chooses)."""
    def __init__(self, tbl, prefix, point, rnr, trn, last):
        self.tbl, self.prefix, self.point, self.rnr, self.trn, self.last = tbl, prefix, point, rnr, trn, last


REFS = {VSM_TBL: Ref(VSM_TBL, "vsm", PAST_POINT, RNR_MEAS, TRN_MEAS, ("lnpn", "steam")),
        VSM60_TBL: Ref(VSM60_TBL, "vsm60", POINT, tuple(m for m in RNR_MEAS if m in REF_MEAS),
                       tuple(m for m in TRN_MEAS if m in REF_MEAS), ("lnpn",))}


def _q(b="back0", l="lay0"):  # noqa: E741
    return f"coalesce(2.0 / ({b} + {l}), 1.0 / {b}, 1.0 / {l})"


def _ids_sql(race_ids, col="race_id"):
    if race_ids is None:
        return ""
    return f" AND {col} IN ({', '.join(str(int(r)) for r in race_ids) or 'NULL'})"


def _f(d, c):
    v = d[c]
    return v.astype(np.float64).filled(np.nan) if np.ma.isMaskedArray(v) else np.asarray(v, np.float64)


def _views(con, views):
    return views if views is not None else market.full(con, prefix="e6")   # functions filter themselves (harness)


# ---------------------------------------------------------------- today's race at the lead

CUR_SQL = """
WITH t AS (SELECT source, race_id, runner_id, start_pos FROM {events} WHERE race_kind = 'race'{ids}),
tr AS (SELECT DISTINCT race_id FROM t),
w AS (SELECT race_id, dog_id AS runner_id, point, back0, lay0, coalesce(back0_vol, 0) + coalesce(lay0_vol, 0) AS depth,
             {q} AS q
      FROM {price} WHERE exchange = 'BF' AND market = 'WIN' AND {cur} AND (race_id, dog_id) IN (SELECT race_id, runner_id FROM t)),   -- the field only
wn AS (SELECT *, q / sum(q) OVER (PARTITION BY race_id, point) AS p FROM w WHERE q IS NOT NULL),
wp AS (SELECT race_id, runner_id, {path_cols},
              max(p) FILTER (WHERE point = '{pt}') AS p,
              max(1.0 / back0) FILTER (WHERE point = '{pt}') AS qb, max(1.0 / lay0) FILTER (WHERE point = '{pt}') AS ql,
              max(ln(lay0 / back0)) FILTER (WHERE point = '{pt}') AS spread,
              max(depth) FILTER (WHERE point = '{pt}') AS depth, max(q) FILTER (WHERE point = '{pt}') AS q
       FROM wn GROUP BY 1, 2),
pl AS (SELECT race_id, dog_id AS runner_id, {q} AS q FROM {price}
       WHERE exchange = 'BF' AND market = 'PLACE' AND point = '{pt}' AND {cur} AND (race_id, dog_id) IN (SELECT race_id, runner_id FROM t)),
bd AS (SELECT race_id, dog_id AS runner_id, {q} AS q FROM {price}
       WHERE exchange = 'BD' AND market = 'WIN' AND point = '{pt}' AND {cur} AND (race_id, dog_id) IN (SELECT race_id, runner_id FROM t)),
mk AS (SELECT race_id, max(matched) AS matched FROM {mkt}
       WHERE exchange = 'BF' AND market = 'WIN' AND point = '{pt}' AND {cur} AND race_id IN (SELECT race_id FROM tr)
       GROUP BY 1),
ex AS (SELECT race_id, trap1, trap2, {q} AS q FROM {exacta}
       WHERE exchange = 'BF' AND point = '{pt}' AND {cur} AND race_id IN (SELECT race_id FROM tr)),
exs AS (SELECT race_id, sum(q) AS qq FROM ex GROUP BY 1),
ex1 AS (SELECT race_id, trap1 AS trap, sum(q) AS s FROM ex GROUP BY 1, 2),
ex2 AS (SELECT race_id, trap2 AS trap, sum(q) AS s FROM ex GROUP BY 1, 2)
SELECT t.source, t.race_id, t.runner_id, {path_sel}, wp.p, wp.qb, wp.ql, wp.spread, wp.depth, wp.q,
       pl.q AS q_place, bd.q AS q_bd, mk.matched, ex1.s / exs.qq AS exa_win, (ex1.s + coalesce(ex2.s, 0)) / exs.qq AS exa_top2
FROM t
LEFT JOIN wp USING (race_id, runner_id)
LEFT JOIN pl USING (race_id, runner_id)
LEFT JOIN bd USING (race_id, runner_id)
LEFT JOIN mk USING (race_id)
LEFT JOIN exs USING (race_id)
LEFT JOIN ex1 ON ex1.race_id = t.race_id AND ex1.trap = t.start_pos
LEFT JOIN ex2 ON ex2.race_id = t.race_id AND ex2.trap = t.start_pos
ORDER BY t.race_id, t.runner_id
"""

CUR_FEATURES = {
    "mkt__p_mid": "Betfair win mid probability at the lead, normalised over priced runners",
    "mkt__logp_mid": "log of mkt__p_mid",
    "mkt__p_back": "normalised 1 / best back price",
    "mkt__p_lay": "normalised 1 / best lay price",
    "mkt__spread": "ln(best lay / best back): price uncertainty",
    "mkt__rank": "market rank (1 = shortest mid price)",
    "mkt__book": "race: sum of raw mid probabilities (overround)",
    "mkt__ln_matched": "race: ln(1 + Betfair win matched total)",
    "mkt__depth_share": "share of the race's money shown at the best back and lay",
    "mkt__drift_m120": "ln p_mid at the lead - ln p_mid at m120 (positive = shortened)",
    "mkt__drift_m090": "ln p_mid at the lead - ln p_mid at m090",
    "mkt__vol": "sd of ln p_mid over m120 ... the lead",
    "mkt__p_place": "Betfair place mid probability, normalised to k places",
    "mkt__place_vs_win": "ln p_place - ln p_mid",
    "mkt__bd_p_mid": "Betdaq win mid probability, normalised (2018-2023 only)",
    "mkt__bd_vs_bf": "ln Betdaq p - ln Betfair p",
    "mkt__exa_p_win": "exacta-implied win probability (row sum of the normalised exacta book)",
    "mkt__exa_p_top2": "exacta-implied probability of finishing first or second",
    "mkt__exa_vs_bf": "ln exacta-implied win - ln p_mid",
}


def _race_norm(v, starts, scale=None):
    """v / race sum of v (NaN ignored, NaN where v is NaN); scale: per-race multiplier (len(starts))."""
    s = np.add.reduceat(np.where(np.isnan(v), 0.0, v), starts) if len(starts) else np.zeros(0)
    sizes = np.diff(np.append(starts, len(v)))
    tot = np.repeat(s, sizes)
    out = np.where(tot > 0, v / np.where(tot > 0, tot, 1.0), np.nan)
    if scale is not None:
        out = out * np.repeat(scale, sizes)
    return out, s, sizes


def _rank(v, starts, sizes):
    """Rank 1 = largest v within each race; NaN stays NaN."""
    out = np.full(len(v), np.nan)
    for s, n in zip(starts, sizes):
        x = v[s:s + n]
        ok = ~np.isnan(x)
        if ok.any():
            r = np.empty(ok.sum())
            r[np.argsort(-x[ok], kind="stable")] = np.arange(1, ok.sum() + 1)
            out[s:s + n][ok] = r
    return out


def compute_current(con, events, race_ids=None, views=None):
    v = _views(con, views)
    path_cols = ", ".join(f"max(p) FILTER (WHERE point = '{p}') AS p_{p}" for p in PATH)
    path_sel = ", ".join(f"wp.p_{p}" for p in PATH)
    d = con.execute(CUR_SQL.format(events=events, ids=_ids_sql(race_ids), price=v["price"], mkt=v["market"],
                                   exacta=v["exacta"], q=_q(), cur=market.current_filter(LEAD), pt=POINT,
                                   path_cols=path_cols, path_sel=path_sel)).fetchnumpy()
    rid = np.asarray(d["race_id"])
    if len(rid) == 0:
        return d, {}
    starts = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    sizes = np.diff(np.append(starts, len(rid)))
    q = _f(d, "q")
    p = _f(d, "p")
    lp = np.log(p)
    P = np.column_stack([np.log(_f(d, f"p_{x}")) for x in PATH])
    many = (~np.isnan(P)).sum(1) >= 3
    vol = np.full(len(p), np.nan)
    vol[many] = np.nanstd(P[many], axis=1, ddof=1)
    book = np.add.reduceat(np.where(np.isnan(q), 0, q), starts)
    qp = _f(d, "q_place")
    kp = np.round(np.add.reduceat(np.where(np.isnan(qp), 0, qp), starts))
    p_place, _, _ = _race_norm(qp, starts, np.where(kp >= 1, kp, np.nan))
    p_bd, _, _ = _race_norm(_f(d, "q_bd"), starts)
    p_back, _, _ = _race_norm(_f(d, "qb"), starts)
    p_lay, _, _ = _race_norm(_f(d, "ql"), starts)
    depth, _, _ = _race_norm(_f(d, "depth"), starts)
    exa = _f(d, "exa_win")
    with np.errstate(divide="ignore", invalid="ignore"):
        f = {
            "mkt__p_mid": p, "mkt__logp_mid": lp, "mkt__p_back": p_back, "mkt__p_lay": p_lay,
            "mkt__spread": _f(d, "spread"), "mkt__rank": _rank(p, starts, sizes),
            "mkt__book": np.where(np.isnan(q), np.nan, np.repeat(book, sizes)),
            "mkt__ln_matched": np.log1p(_f(d, "matched")),
            "mkt__depth_share": depth,
            "mkt__drift_m120": lp - np.log(_f(d, "p_m120")), "mkt__drift_m090": lp - np.log(_f(d, "p_m090")),
            "mkt__vol": vol, "mkt__p_place": p_place, "mkt__place_vs_win": np.log(p_place) - lp,
            "mkt__bd_p_mid": p_bd, "mkt__bd_vs_bf": np.log(p_bd) - lp,
            "mkt__exa_p_win": exa, "mkt__exa_p_top2": _f(d, "exa_top2"), "mkt__exa_vs_bf": np.log(exa) - lp,
        }
    f = {k: np.where(np.isfinite(x), x, np.nan).astype(np.float64) for k, x in f.items()}
    return d, f


# ---------------------------------------------------------------- past races against their market

PAST_SQL = """
WITH fld AS (SELECT race_id, runner_id FROM {runs} WHERE race_kind = 'race'),   -- the field: runners that took part
w AS (SELECT race_id, dog_id AS runner_id, point, {q} AS q FROM {price}
           WHERE exchange = 'BF' AND market = 'WIN' AND point IN ('m120', '{pt}', '{off}')
             AND (race_id, dog_id) IN (SELECT race_id, runner_id FROM fld)),
wn AS (SELECT race_id, runner_id, point, q / sum(q) OVER (PARTITION BY race_id, point) AS p,
              count(*) OVER (PARTITION BY race_id, point) AS n FROM w WHERE q IS NOT NULL),
-- p, n: the off (the reference for a past result); p60, p120: the moves before it
wp AS (SELECT race_id, runner_id, max(p) FILTER (WHERE point = '{off}') AS p, max(n) FILTER (WHERE point = '{off}') AS n,
              max(p) FILTER (WHERE point = '{pt}') AS p60, max(p) FILTER (WHERE point = 'm120') AS p120
       FROM wn GROUP BY 1, 2),
wr AS (SELECT *, rank() OVER (PARTITION BY race_id ORDER BY p DESC) AS rk FROM wp WHERE p IS NOT NULL),
pl AS (SELECT race_id, dog_id AS runner_id, {q} AS q FROM {price}
       WHERE exchange = 'BF' AND market = 'PLACE' AND point = '{off}'
         AND (race_id, dog_id) IN (SELECT race_id, runner_id FROM fld)),
pk AS (SELECT race_id, runner_id, q / sum(q) OVER (PARTITION BY race_id) * round(sum(q) OVER (PARTITION BY race_id)) AS pp,
              round(sum(q) OVER (PARTITION BY race_id)) AS k FROM pl WHERE q IS NOT NULL)
SELECT (r.race_date - {day0})::INTEGER AS day, r.event_seq, r.runner_id, e.trainer_id,
       ln(wr.p * wr.n) AS lnpn,
       (coalesce(r.place, 99) = 1)::DOUBLE - wr.p AS res_win,
       CASE WHEN pk.k >= 1 THEN (coalesce(r.place, 99) <= pk.k)::DOUBLE - pk.pp END AS res_place,
       CASE WHEN wr.n >= 2 THEN r.nfp - (0.5 - (wr.rk - 1) / (wr.n - 1)) END AS nfp_vs_mkt,
       ln(wr.p60) - ln(wr.p120) AS steam, ln(wr.p) - ln(wr.p60) AS late, ln(wr.p) - ln(wr.p120) AS move
FROM {runs} r
JOIN wr ON wr.race_id = r.race_id AND wr.runner_id = r.runner_id
JOIN {events} e ON e.race_id = r.race_id AND e.runner_id = r.runner_id
LEFT JOIN pk ON pk.race_id = r.race_id AND pk.runner_id = r.runner_id
WHERE r.race_kind = 'race' AND r.nfp IS NOT NULL AND (r.race_date - {day0}) < {tmax}
ORDER BY day, r.event_seq, r.runner_id
"""


MEAS_DESC = {"lnpn": "ln(p x priced runners) at the off", "res_win": "won - p at the off",
             "res_place": "placed - place p at the off", "nfp_vs_mkt": "NFP - NFP of the market rank at the off",
             "steam": "ln p m060 - ln p m120", "late": "ln p off - ln p m060", "move": "ln p off - ln p m120"}


def _desc(m, ref):
    d = MEAS_DESC[m]
    return d.replace("at the off", f"at {ref.point}") if m in REF_MEAS else d


def vsm_names(tbl=VSM_TBL):
    ref, names = REFS[tbl], {}
    x, at = ref.prefix, ("the off" if ref.point == "off" else ref.point)
    for m in ref.rnr:
        for dc in RNR_DECAYS:
            names[f"{x}__rnr__{m}__{dc}"] = f"runner's past races vs their market: {_desc(m, ref)}, decayed mean ({dc})"
    for m in ref.trn:
        for dc in TRN_DECAYS:
            names[f"{x}__trn__{m}__{dc}"] = f"trainer's past runners vs their market: {_desc(m, ref)}, decayed mean ({dc})"
    names[f"{x}__rnr__n__all"] = f"runner's number of past races with a Betfair win price at {at}"
    for m in ref.last:
        names[f"{x}__rnr__{m}__last"] = f"last race priced at {at}: {_desc(m, ref)}"
    return names


def _decayed(h_key, h_day, h_seq, hv, t_key, t_day, decays):
    dec = [e1.DECAYS[x] for x in decays]
    ev = K.stream(h_key, h_day, h_seq, t_key, t_day)
    nt, m = len(t_key), hv.shape[1]
    om, ow, osd = (np.empty((nt, len(dec), m), np.float32) for _ in range(3))
    K.decayed(*ev, hv, np.array([x.days for x in dec]), np.array([x.runs for x in dec]),
              np.zeros((nt, len(dec), m), np.float32), SHRINK_K, om, ow, osd)
    return om, ow, ev


def _key(v):
    return np.where(np.isnan(v), -1, v).astype(np.int64)


def compute_vsm(con, events, runs, race_ids=None, views=None, tbl=VSM_TBL):
    ref = REFS[tbl]
    v = _views(con, views)
    t = con.execute(f"""SELECT source, race_id, runner_id, trainer_id, (race_date - {DAY0})::INTEGER AS day
                        FROM {events} WHERE race_kind = 'race'{_ids_sql(race_ids)} ORDER BY race_id, runner_id"""
                    ).fetchnumpy()
    if len(t["race_id"]) == 0:
        return t, {}
    tmax = int(np.max(t["day"]))
    h = con.execute(PAST_SQL.format(q=_q(), price=v["price"], pt=POINT, off=ref.point, runs=runs, events=events, day0=DAY0,
                                    tmax=tmax)).fetchnumpy()
    hday, hseq = np.asarray(h["day"], np.int64), np.asarray(h["event_seq"], np.int64)
    tday = np.asarray(t["day"], np.int64)
    feats = {}
    x, rm, tm = ref.prefix, ref.rnr, ref.trn
    hv = np.column_stack([_f(h, m) for m in rm]) if len(hday) else np.zeros((0, len(rm)))
    om, ow, ev = _decayed(np.asarray(h["runner_id"], np.int64), hday, hseq, hv,
                          np.asarray(t["runner_id"], np.int64), tday, RNR_DECAYS)
    for j, dc in enumerate(RNR_DECAYS):
        for c, m in enumerate(rm):
            feats[f"{x}__rnr__{m}__{dc}"] = om[:, j, c].astype(np.float64)
    feats[f"{x}__rnr__n__all"] = ow[:, RNR_DECAYS.index("all"), rm.index("res_win")].astype(np.float64)
    last = np.full((len(tday), 1), -1, np.int64)
    K.last_k(ev[0], ev[2], ev[3], 1, last)
    for m in ref.last:
        y = hv[:, rm.index(m)]
        feats[f"{x}__rnr__{m}__last"] = np.where(last[:, 0] >= 0, y[np.maximum(last[:, 0], 0)] if len(y) else np.nan,
                                                 np.nan)
    hv_t = np.column_stack([_f(h, m) for m in tm]) if len(hday) else np.zeros((0, len(tm)))
    om, _, _ = _decayed(_key(_f(h, "trainer_id")), hday, hseq, hv_t, _key(_f(t, "trainer_id")), tday, TRN_DECAYS)
    for j, dc in enumerate(TRN_DECAYS):
        for c, m in enumerate(tm):
            y = om[:, j, c].astype(np.float64)
            feats[f"{x}__trn__{m}__{dc}"] = np.where(_key(_f(t, "trainer_id")) == -1, np.nan, y)
    return t, feats


# ---------------------------------------------------------------- entry points

def tables():
    return [CUR_TBL, VSM_TBL, VSM60_TBL]


def _names(tbl):
    return CUR_FEATURES if tbl == CUR_TBL else vsm_names(tbl)


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None, views=None):
    if "exchange" not in caps:
        skipped = [(f"{tbl}__*", {"exchange"})]
        return ({}, {}, skipped) if not on_chunk else (None, None, skipped)
    if tbl == CUR_TBL:
        d, feats = compute_current(con, events, race_ids, views)
        ids = {"source": d["source"], "race_id": d["race_id"],
               "runner_id": d["runner_id"]}
    else:
        t, feats = compute_vsm(con, events, runs, race_ids, views, tbl)
        ids = {"source": t["source"], "race_id": t["race_id"], "runner_id": t["runner_id"]}
    if len(ids["race_id"]) == 0:
        return ({}, {}, []) if not on_chunk else (None, None, [])
    if on_chunk:
        on_chunk(ids, feats)
        return None, None, []
    return ids, feats, []


def catalog(tbl, caps):
    if "exchange" not in caps:
        return []
    fam = "market" if tbl == CUR_TBL else "vs_market"
    key = "race" if tbl == CUR_TBL else "rnr"
    return [dict(name=n, family=fam, key=("trn" if "__trn__" in n else key), agg="market",
                 description=d, capabilities=("exchange",)) for n, d in _names(tbl).items()]


def harness_fn(tbl, caps):
    def fn(con, inp, race_ids):
        views = None if inp.price is None else {"price": inp.price, "market": inp.market, "exacta": inp.exacta}
        if views is None and "exchange" in caps:
            return []
        ids, feats, _ = compute(con, tbl, inp.events, inp.runs, race_ids, caps, views=views)
        if not ids:
            return []
        names = sorted(feats)
        cols = [np.asarray(feats[n], np.float32).tolist() for n in names]
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if v != v else v for v in (c[i] for c in cols)]) for i in range(len(ids["race_id"]))]
    return fn
