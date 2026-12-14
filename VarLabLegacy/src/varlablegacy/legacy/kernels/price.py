"""C03 (V024-V028): price variables, legacy ``PyVarCalculator/PyVarCalculatorPrice.py`` (``VarCalculatorPrice``).

Spec card: docs/migration/variables/C03.md. One pass of ``CalcPriceVariables`` (levels 1-4 and ``_CalcWeightedPrices``).

Two parts:

- :func:`price_layout`: the names legacy can produce for a list of price columns and a column schema, with their kind
  and the columns each one reads. Pure name logic (the generator and the kernel share it), no data.
- :func:`price_variables`: the vectorised kernel. It computes the ``want`` names (the plan's closure inside this
  family) on a narrow frame and returns them, including the **screened** raw price/volume columns, which legacy
  overwrites in place.

Legacy computes a name when ``calcAll | any(name in x for x in request)`` (substring). Here the planner's closure decides
(``want``); the values of a column never depend on which other columns were requested (spec card, *Legacy
implementation*). Numeric semantics follow legacy (pandas 1.1.5):

- ``_prob`` = ``1 / p.replace(0, 1000)`` in ``p``'s dtype, stored in a **float64** column (legacy's ``.loc`` on new
  columns); its race sums are therefore float64. Volume race sums are float32 (V023).
- level 2 screens volumes first (list order), then prices (raw before mid/wgt); ``prob_norm`` divides the screened
  ``_prob`` by the level-1 (unscreened) sum and multiplies by ``P``.
- mid/wgt prices, volume totals and ``_divby_`` volumes are float32; everything from ``prob_norm`` on is float64.
- volume totals: ``DataFrame.sum(axis=1)`` = NaN-as-0 sum accumulated in float32, in frame column order.

DISC ids: suspects S1 (wing-weighted prices never produced, line 290) and S2 (``_tot_thr_`` minus ``_tot_all_`` is the
column minus itself, line 227) are reproduced as legacy behaves (spec card).
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.aggregates import add_race_aggregates_and_screen
from varlablegacy.legacy.kernels.positions import add_normalised_position


@dataclass(frozen=True)
class PriceConfig:
    """Config branches C03 reads (``Utils.py:GetConfigClass``)."""

    starter_column: str                 # StarterColumnToUse
    places_from_column: bool            # P for place/show = ra_numplacespaid (UK, OZ); else 2 / 3 (Price:110)
    tote_totals: bool                   # level 3 '_tot_all_' prices: every country but UK/US (Price:161)
    nan_value: float = float("nan")     # NanToUse

    @property
    def starter_count(self) -> str:
        return k.V023_STARTER_COUNT_PREFIX + self.starter_column


# ---------------------------------------------------------------------------------------------------- name helpers
def pool_type(col: str) -> str:
    """Price:104 ``next(x for x in col.split('_') if x in ['win','pla','sho'])`` (legacy raises when none)."""
    for x in col.split("_"):
        if x in k.POOL_TYPE_TOKENS:
            return x
    raise ValueError(f"C03: no pool type token in {col!r} (legacy raises StopIteration)")


def price_type(col: str) -> str:
    """Price:105 ``next(x ... in ['fin','liv','ltd','sta','pre0'])`` (legacy raises StopIteration when none)."""
    for x in col.split("_"):
        if x in k.PRICE_TYPE_TOKENS:
            return x
    raise ValueError(f"C03: no price type token in {col!r} (legacy raises StopIteration)")


def pool_column(col: str) -> str:
    """Price:106 ``col.replace('ru_','ra_')[0:col.find('_' + pool + '_')] + '_' + pool + '_pool'``."""
    pt = pool_type(col)
    return col.replace("ru_", "ra_")[0:col.find("_" + pt + "_")] + "_" + pt + "_pool"


def to_all(col: str) -> str:
    """'_tot_one_' / '_tot_two_' / '_tot_thr_' -> '_tot_all_' (Price:146, 161, 224)."""
    return col.replace("_tot_one_", "_tot_all_").replace("_tot_two_", "_tot_all_").replace("_tot_thr_", "_tot_all_")


def to_all_s2(col: str) -> str:
    """Price:227 right-hand side: maps one and two only (suspect S2: '_tot_thr_' stays itself)."""
    return col.replace("_tot_one_", "_tot_all_").replace("_tot_two_", "_tot_all_")


def needs_places_column(col: str, cfg: PriceConfig) -> bool:
    return pool_type(col) != "win" and cfg.places_from_column


# --------------------------------------------------------------------------------------------------------- layout
@dataclass
class PriceLayout:
    """Every name legacy can produce for ``price_columns`` on a schema, in legacy creation order.

    ``kind`` maps each output name to its kind; ``reads`` to the columns it reads (sources or other layout names).
    ``prices`` / ``volumes`` are legacy's ``priceColumnsAvailable`` / ``volumeColumnsAvailable`` when everything is
    computed; the kernel filters them by ``want`` as legacy filters by the request.
    """

    p0: list[str]                                         # price columns available (config order)
    prices: list[str] = field(default_factory=list)
    volumes: list[str] = field(default_factory=list)
    kind: dict[str, str] = field(default_factory=dict)
    reads: dict[str, tuple[str, ...]] = field(default_factory=dict)
    info: dict[str, dict] = field(default_factory=dict)   # per-name details used by the kernel
    missing_pools: list[str] = field(default_factory=list)

    def add(self, name: str, kind: str, reads: Sequence[str], **info) -> None:
        if name in self.kind:
            return
        self.kind[name] = kind
        self.reads[name] = tuple(dict.fromkeys(reads))
        self.info[name] = info

    @property
    def names(self) -> list[str]:
        return list(self.kind)


def price_layout(price_columns: Sequence[str], schema: Collection[str], cfg: PriceConfig) -> PriceLayout:
    """Symbolic port of the name derivation in levels 1-4 (no data). ``schema`` = columns present before the call."""
    cols = list(schema)
    present = set(cols)
    p0 = [x for x in price_columns if x in present]
    lay = PriceLayout(p0=p0)
    base = (k.RACE_ID, cfg.starter_column, cfg.starter_count)

    # pools legacy adds as all-NaN columns when missing (Price:107, 128): one node per missing pool, first
    def pool_of(c: str) -> str:
        pc = pool_column(c)
        if pc not in present and pc not in lay.missing_pools:
            lay.missing_pools.append(pc)
        return pc

    def screen(c: str) -> tuple[str, ...]:
        return base + (pool_of(c),) + ((k.PLACES_PAID_COLUMN,) if needs_places_column(c, cfg) else ())

    # level 1: exchange mid / weighted prices and volumes (Price:39-76, 277-309)
    prices = list(p0)
    volumes: list[str] = []
    level1: list[tuple] = []
    for back in [x for x in p0 if x.startswith("ru_exc_") and x.endswith("_bac_pri_0")]:
        layp = back.replace("_bac_", "_lay_")
        if layp not in p0:
            continue
        mid = back.replace("_bac_", "_mid_")
        prices.append(mid)
        level1.append((mid, "mid", (back, layp), {"back": back, "lay": layp}))
        bv, lv = back.replace("_pri_0", "_vol_0"), layp.replace("_pri_0", "_vol_0")
        if not (bv in present and lv in present):
            continue
        volumes += [bv, lv]
        wgt = back.replace("_bac_pri_0", "_wgt_pri_0")
        prices.append(wgt)
        level1.append((wgt, "wgt", (back, bv, layp, lv), {"back": back, "lay": layp, "bv": bv, "lv": lv}))
        # S1: the wing-weighted prices (_bac_pri_wgt, _lay_pri_wgt, _mid_pri_wgt) are never produced (Price:290)
        bvs = [x for x in cols if x in (bv, bv.replace("_vol_0", "_vol_1"))]
        lvs = [x for x in cols if x in (lv, lv.replace("_vol_0", "_vol_1"))]
        if len(bvs) > 1:
            bvt = bv.replace("_vol_0", "_vol_tot")
            volumes.append(bvt)
            level1.append((bvt, "vol_tot", tuple(bvs), {"sources": tuple(bvs)}))
        if len(lvs) > 1:
            lvt = lv.replace("_vol_0", "_vol_tot")
            volumes.append(lvt)
            level1.append((lvt, "vol_tot", tuple(lvs), {"sources": tuple(lvs)}))
        tvt = bv.replace("_bac_vol_0", "_tot_vol_tot")
        volumes.append(tvt)
        level1.append((tvt, "vol_tot", tuple(bvs + lvs), {"sources": tuple(bvs + lvs)}))
    combined = []
    for div in [x for x in p0 if x.startswith("ru_tot_") and x.endswith("_win_div")]:       # Price:79-86
        pool = div.replace("ru_tot_", "ra_tot_").replace("_win_div", "_win_pool")
        opening = (div.replace("_liv_", "_ope_").replace("_fin_", "_ope_").replace("_exc_", "_inc_")
                   .replace("_win_div", "_win_pri"))
        if all(x in present for x in (div, pool, opening)):
            combined.append((div + "_by_" + opening + "_by_" + pool, (div, pool, opening)))

    # screening inputs: computed first so missing pools get their nodes before any reader
    screens = {c: screen(c) for c in prices + volumes}
    for pc in lay.missing_pools:
        lay.add(pc, "pool", ())

    for name, kind, reads, info in level1:
        lay.add(name, kind, reads + screens[name], **info)
    for name, reads in combined:
        lay.add(name, "combined", reads, div=reads[0], pool=reads[1], opening=reads[2])

    # level 2: screened raw volumes and prices (rewrites), volume shares, prob_norm (Price:102-149)
    for v in volumes:
        price = _volume_price(v)
        if v in present:
            lay.add(v, "screened_volume", (v,) + screens[v] + ((price,) if price else ()))
        else:   # a volume total: its screening reads the back/lay price (and the screened vol_0 columns)
            lay.reads[v] = tuple(dict.fromkeys(lay.reads[v] + ((price,) if price else ()) + _tot_vol_reads(v)))
        lay.add(v + "_divby_ra_sum_" + v, "vol_share", (v,), volume=v)
    for p in prices:
        if p in present:
            lay.add(p, "screened_price", (p,) + screens[p])
        lay.add(p + "_prob_norm", "prob_norm", (p,) + ((k.PLACES_PAID_COLUMN,) if needs_places_column(p, cfg)
                                                      else ()), price=p)

    # level 3: '_tot_all_' totals (non-UK/US), logs, place-minus-win (Price:161-204)
    if cfg.tote_totals:
        for total in dict.fromkeys(to_all(x) for x in p0 if x.startswith("ru_tot_")):
            parts = [total.replace("_tot_all_", "_tot_" + x + "_") for x in ("one", "two", "thr")]
            parts = [x for x in parts if x in prices]
            if not parts:
                continue
            reads = tuple(x + "_prob_norm" for x in parts) + tuple(pool_column(x) for x in parts)
            pool_total = pool_column(total)
            lay.add(pool_total, "pool_total", reads, parts=tuple(parts), total=total)
            lay.add(total, "tot_all", reads + (pool_total,), parts=tuple(parts), pool_total=pool_total)
            lay.add(total + "_prob_norm", "tot_all_prob_norm", (total,), price=total)
            prices.append(total)
    for p in prices:
        pn = p + "_prob_norm"
        log = pn + "_log"
        lay.add(log, "log", (pn,), source=pn)
        pt = pool_type(p)
        other = {"pla": ("_pla_", "_win_"), "sho": ("_sho_", "_pla_")}.get(pt)
        if other is not None:
            q = p.replace(*other)
            if q in prices:     # legacy raises KeyError when the counterpart is missing and the name is requested
                minus = pn + "_minus_" + q + "_prob_norm"
                lay.add(minus, "minus", (pn, q + "_prob_norm"), a=pn, b=q + "_prob_norm")
                lay.add(minus + "_log", "log", (minus,), source=minus)

    # level 4 (Price:217-273)
    for v in volumes:
        lay.add(v + "_nvp", "position", (v, k.RACE_ID), source=v)
    has_number, has_grade, has_first = k.RACE_NUMBER in present, k.RACE_GRADE in present, k.FIRST_RUN in present
    for p in prices:
        pn, log = p + "_prob_norm", p + "_prob_norm_log"
        if any(x in p for x in ("_tot_one_", "_tot_two_", "_tot_thr_")) and to_all(p) in prices:
            lay.add(p + "_prob_norm_log_minus_" + to_all(p) + "_prob_norm_log", "tot_minus_all",
                    (log, to_all_s2(p) + "_prob_norm_log"), a=log, b=to_all_s2(p) + "_prob_norm_log")
        lay.add(log + "_ctr", "ctr", (log,) + base, log=log)
        mx = "ra_max_" + pn
        lay.add(log + "_by_" + mx + "_high", "high", (log, pn) + base, log=log, pn=pn)
        lay.add(log + "_by_" + mx + "_low", "low", (log, pn) + base, log=log, pn=pn)
        lay.add(pn + "_divby_" + mx + "_minus_1", "divby_max", (pn,) + base, pn=pn)
        npp = p + "_npp"
        lay.add(npp, "position", (p, k.RACE_ID), source=p)
        lay.add(log + "_by_" + npp + "_eq_05", "npp_eq", (log, npp), log=log, npp=npp)
        if has_number:
            lay.add(log + "_by_inv_" + k.RACE_NUMBER, "inv_number", (log, k.RACE_NUMBER), log=log)
        if has_grade:
            for g in k.PRICE_GRADES:
                lay.add(f"{log}_by_{k.RACE_GRADE}_eq_{g}", "grade", (log, k.RACE_GRADE), log=log, grade=g)
    if has_first:
        for p in prices:
            pn, log = p + "_prob_norm", p + "_prob_norm_log"
            first = pn + "_by_" + k.FIRST_RUN
            lay.add(first, "first", (pn, k.FIRST_RUN), pn=pn)
        for p in prices:
            pn, log = p + "_prob_norm", p + "_prob_norm_log"
            first = pn + "_by_" + k.FIRST_RUN
            lay.add(log + "_by_ra_sum_" + first, "log_by_first_sum", (log, first) + base, log=log, first=first)
    lay.prices, lay.volumes = prices, volumes
    return lay


def _volume_price(v: str) -> str | None:
    """Price:112/114: the price whose race probability sum bands a back/lay volume ('_tot' -> '_0')."""
    if "_bac_" in v or "_lay_" in v:
        return v.replace("_vol_", "_pri_").replace("_tot", "_0")
    return None


def _tot_vol_reads(v: str) -> tuple[str, ...]:
    """Price:116: a '_tot_' volume is screened where the (screened) back or lay vol_0 is NaN."""
    if "_bac_" in v or "_lay_" in v or "_tot_" not in v:
        return ()
    return (v.replace("_tot_", "_bac_").replace("_tot", "_0"), v.replace("_tot_", "_lay_").replace("_tot", "_0"))


# --------------------------------------------------------------------------------------------------------- kernel
def _f(s) -> np.ndarray:
    return np.asarray(s)


def _row_sum_float32_nan0(frame: pd.DataFrame, sources: Sequence[str]) -> np.ndarray:
    """``frame[sources].sum(axis=1)`` of float32 columns under pandas 1.1.5: NaN as 0, float32 accumulation."""
    acc = None
    for c in sources:
        x = _f(frame[c])
        if x.dtype != np.float32:
            raise TypeError(f"C03: volume total source {c!r} is {x.dtype}; only float32 is verified")
        x = np.where(np.isnan(x), np.float32(0), x)
        acc = x.copy() if acc is None else (acc + x).astype(np.float32)
    return acc


def _row_sum_min_count1(frame: pd.DataFrame, sources: Sequence[str]) -> np.ndarray:
    """``frame[sources].sum(axis=1, min_count=1)`` (Price:176-177): NaN as 0, NaN where every source is NaN."""
    arrs = [_f(frame[c]) for c in sources]
    dt = np.result_type(*arrs)
    acc = np.zeros(len(frame), dtype=dt)
    any_valid = np.zeros(len(frame), dtype=bool)
    for x in arrs:
        valid = ~np.isnan(x)
        acc = (acc + np.where(valid, x, 0).astype(dt)).astype(dt)
        any_valid |= valid
    return np.where(any_valid, acc, np.nan).astype(dt)


def _race_aggregates(frame: pd.DataFrame, columns: dict[str, np.ndarray], codes: Mapping[str, Sequence[str]],
                     cfg: PriceConfig) -> dict[str, np.ndarray]:
    """V023 ``AddRaceAggregatesAndScreen`` on a narrow frame: {'ra_<code>_<col>': values per run}."""
    if not codes:
        return {}
    small = pd.DataFrame({k.RACE_ID: frame[k.RACE_ID], cfg.starter_column: frame[cfg.starter_column],
                          **{c: columns[c] for c in codes}})
    tuples = [(c, list(v)) for c, v in codes.items()]
    joined = add_race_aggregates_and_screen(small, tuples, cfg.starter_column)
    return {f"{k.RACE_LABEL}_{code}_{c}": _f(joined[f"{k.RACE_LABEL}_{code}_{c}"]) for c, v in codes.items()
            for code in v}


def price_variables(frame: pd.DataFrame, layout: PriceLayout, want: Collection[str],
                    cfg: PriceConfig) -> dict[str, np.ndarray]:
    """C03 kernel: levels 1-4 of ``CalcPriceVariables`` for the ``want`` names of ``layout``.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorPrice.py:CalcPriceVariables`` and
    ``_CalcPriceVariablesLevelOne..Four`` (lines 19-275), ``_CalcWeightedPrices`` (277-309).
    Units: prices (decimal odds), probabilities, volumes and pools (currency); see the spec card per kind.
    DISC ids: suspects S1, S2 (reproduced).

    ``frame``: one row per run (0..n-1 index), holding the race key, starter column, ``ra_cou_<starter>``, places paid
    (when needed), pools, the raw price/volume columns and the optional columns (grade, race number, first run), in
    batch column order. ``want`` must be closed under ``layout.reads`` (the planner's closure is). Returns every
    ``want`` name: the screened raw columns (overwritten in legacy), and the new columns.
    """
    want = set(want)
    n = len(frame)
    col: dict[str, np.ndarray] = {c: _f(frame[c]) for c in frame.columns}
    S = col[cfg.starter_count]

    def places(c: str) -> np.ndarray:
        """Price:110 ``placeColumnToUse``: float64 ones for win, ra_numplacespaid (UK/OZ) or 2 / 3."""
        pt = pool_type(c)
        if pt == "win":
            return np.ones(n) * 1
        if cfg.places_from_column:
            return col[k.PLACES_PAID_COLUMN]
        return np.ones(n) * k.PLACES_PAID_US_POOL[pt]

    for pc in layout.missing_pools:                       # Price:107/128: pd.Series() -> all-NaN float64
        col[pc] = np.full(n, np.nan, dtype=np.float64)

    # ---- level 1
    # legacy priceColumnsAvailable: the available config columns, plus mid / wgt when computed ('_tot_all_' joins at
    # level 3); volumeColumnsAvailable: the raw vol_0 pairs, plus totals when computed
    prices = [p for p in layout.prices if p in layout.p0 or (layout.kind[p] in ("mid", "wgt") and p in want)]
    volumes = [v for v in layout.volumes if v in frame.columns or v in want]
    for name in layout.names:
        kind = layout.kind[name]
        if name not in want or kind not in ("mid", "wgt", "vol_tot", "combined"):
            continue
        i = layout.info[name]
        if kind == "mid":                                                       # Price:47
            col[name] = (col[i["back"]] + col[i["lay"]]) / 2
        elif kind == "wgt":                                                     # Price:285
            col[name] = ((col[i["back"]] * col[i["bv"]]) + (col[i["lay"]] * col[i["lv"]])) / (col[i["bv"]] + col[i["lv"]])
        elif kind == "vol_tot":                                                 # Price:63, 70, 75
            col[name] = _row_sum_float32_nan0(frame, i["sources"])
        else:                                                                   # Price:86
            d, pool, o = col[i["div"]], col[i["pool"]], col[i["opening"]]
            col[name] = np.where(np.isnan(d) | np.isnan(pool), o,
                                 ((d * pool) + (o * k.PRICE_COMBINED_DIVIDEND_WEIGHT)) / (pool + k.PRICE_COMBINED_DIVIDEND_WEIGHT))
    prob: dict[str, np.ndarray] = {}
    for p in prices:                                                            # Price:89
        x = col[p]
        prob[p] = (1 / np.where(x == 0, x.dtype.type(k.PRICE_ZERO_REPLACEMENT), x)).astype(x.dtype).astype(np.float64)
    agg1 = _race_aggregates(frame, {**{p + "_prob": prob[p] for p in prices}, **{v: col[v] for v in volumes}},
                            {**{p + "_prob": ("sum", "cou") for p in prices}, **{v: ("sum", "cou") for v in volumes}},
                            cfg)

    # ---- level 2 (volumes first, then prices; in list order)
    def band(c: str, s: np.ndarray, P) -> np.ndarray:
        lim = k.OVER_ROUND_PER_RUNNER_LIMIT_EXCHANGE
        if "_bac_" in c:
            return (s < P) | (s > (P + (lim * P * S)))
        if "_lay_" in c:
            return (s > P) | (s < (P - (lim * P * S)))
        return np.zeros(n, dtype=bool)

    def pool_fails(c: str) -> np.ndarray:
        pt, ty = pool_type(c), price_type(c)
        minimum = 0 if ty in k.NO_MIN_POOL_PRICE_TYPES else k.MIN_VIABLE_POOL[pt]
        pool = col[pool_column(c)]
        return np.where(np.isnan(pool), 0, pool) < minimum

    def blank(c: str, mask: np.ndarray) -> None:
        x = col[c]
        if x.dtype.kind != "f":
            raise TypeError(f"C03: screening {c!r} of dtype {x.dtype} (legacy upcasts; unverified)")
        col[c] = np.where(mask, x.dtype.type(cfg.nan_value), x)

    for v in volumes:                                                           # Price:102-121
        P = places(v)
        mask = (agg1["ra_cou_" + v] != S) | (agg1["ra_sum_" + v] == 0) | pool_fails(v)
        blank(v, mask)
        if "_bac_" in v or "_lay_" in v:
            mask = band(v, agg1["ra_sum_" + _volume_price(v) + "_prob"], P)
        elif "_tot_" in v:
            a, b = _tot_vol_reads(v)
            mask = np.isnan(col[a]) | np.isnan(col[b])
        else:
            mask = np.zeros(n, dtype=bool)
        blank(v, mask)
        share = v + "_divby_ra_sum_" + v
        if share in want:
            col[share] = col[v] / agg1["ra_sum_" + v]
    for p in prices:                                                            # Price:123-149
        P = places(p)
        s = agg1["ra_sum_" + p + "_prob"]
        mask = (agg1["ra_cou_" + p + "_prob"] != S) | (prob[p] == 0) | pool_fails(p)
        col[p] = np.where(mask, col[p].dtype.type(cfg.nan_value), col[p])
        prob[p] = np.where(mask, cfg.nan_value, prob[p])
        if p.startswith("ru_exc_"):
            if "_bac_" in p or "_lay_" in p:
                mask = band(p, s, P)
            elif "_mid_" in p:
                mask = np.isnan(col[p.replace("_mid_", "_bac_")]) | np.isnan(col[p.replace("_mid_", "_lay_")])
            elif "_wgt_" in p:
                mask = np.isnan(col[p.replace("_wgt_", "_bac_")]) | np.isnan(col[p.replace("_wgt_", "_lay_")])
            else:
                mask = np.zeros(n, dtype=bool)
        else:
            r = k.OVER_ROUND_PER_RUNNER_RANGE_TOTE
            lo = (r[0][0] * (P == 1)) + (r[1][0] * (P == 2)) + (r[2][0] * (P == 3))
            hi = (r[0][1] * (P == 1)) + (r[1][1] * (P == 2)) + (r[2][1] * (P == 3))
            mask = (s < lo) | (s > hi)
        col[p] = np.where(mask, col[p].dtype.type(cfg.nan_value), col[p])
        prob[p] = np.where(mask, cfg.nan_value, prob[p])
        if p + "_prob_norm" in want:
            col[p + "_prob_norm"] = (prob[p] / s) * P

    # ---- level 3
    for name in layout.names:                                                   # Price:162-180
        if layout.kind[name] != "tot_all" or name not in want:
            continue
        i = layout.info[name]
        tmp_cols, pools = [], []
        for part in i["parts"]:
            pc = pool_column(part)
            if part + "_prob_norm" in col and pc in col:
                tmp_cols.append(col[part + "_prob_norm"] * col[pc])
                pools.append(pc)
        if tmp_cols:
            tmp_frame = pd.DataFrame({f"t{j}": t for j, t in enumerate(tmp_cols)})
            pool_frame = pd.DataFrame({c: col[c] for c in pools})
            col[i["pool_total"]] = _row_sum_min_count1(pool_frame, pools)
            col[name] = col[i["pool_total"]] / _row_sum_min_count1(tmp_frame, list(tmp_frame.columns))
            col[name + "_prob_norm"] = 1 / col[name]
            prices.append(name)
    for name in layout.names:                                                   # Price:186-198
        kind = layout.kind[name]
        if name not in want:
            continue
        i = layout.info[name]
        if kind == "log":
            x = col[i["source"]]
            col[name] = np.log(np.where(x == 0, cfg.nan_value, x))
        elif kind == "minus":                                                   # max(d, 0.001), NaN kept
            d = col[i["a"]] - col[i["b"]]
            col[name] = np.where(d < k.PRICE_MINUS_FLOOR, k.PRICE_MINUS_FLOOR, d).astype(np.float64)
    codes3: dict[str, list[str]] = {}
    for name in layout.names:
        kind = layout.kind[name]
        if name in want and kind in ("high", "low", "divby_max"):
            codes3.setdefault(layout.info[name]["pn"], ["max"])
        if name in want and kind == "ctr":
            codes3.setdefault(layout.info[name]["log"], ["mea"])
    agg3 = _race_aggregates(frame, {c: col[c] for c in codes3}, codes3, cfg)

    # ---- level 4
    for name in layout.names:                                                   # Price:217-255
        kind = layout.kind[name]
        if name not in want:
            continue
        i = layout.info[name]
        if kind == "position":
            src = pd.DataFrame({k.RACE_ID: frame[k.RACE_ID], i["source"]: col[i["source"]]})
            col[name] = _f(add_normalised_position(src, i["source"], name)[name])
        elif kind == "tot_minus_all":
            col[name] = col[i["a"]] - col[i["b"]]
        elif kind == "ctr":
            col[name] = col[i["log"]] - agg3["ra_mea_" + i["log"]]
        elif kind == "high":
            col[name] = col[i["log"]] * (agg3["ra_max_" + i["pn"]] >= k.PRICE_HIGH_THRESHOLD)
        elif kind == "low":
            col[name] = col[i["log"]] * (agg3["ra_max_" + i["pn"]] < k.PRICE_LOW_THRESHOLD)
        elif kind == "divby_max":
            col[name] = (col[i["pn"]] / agg3["ra_max_" + i["pn"]]) - 1
        elif kind == "npp_eq":
            col[name] = col[i["log"]] * (col[i["npp"]] == k.PRICE_NPP_TOP)
        elif kind == "inv_number":
            col[name] = col[i["log"]] * (1 / col[k.RACE_NUMBER])
        elif kind == "grade":
            col[name] = col[i["log"]] * (col[k.RACE_GRADE] == i["grade"])
        elif kind == "first":                                                   # Price:262
            col[name] = col[i["pn"]] * col[k.FIRST_RUN]
    firsts = {layout.info[x]["first"]: ["sum"] for x in layout.names
              if layout.kind[x] == "log_by_first_sum" and x in want}
    agg4 = _race_aggregates(frame, {c: col[c] for c in firsts}, firsts, cfg)     # Price:264-267
    for name in layout.names:                                                   # Price:269-273
        if layout.kind[name] == "log_by_first_sum" and name in want:
            i = layout.info[name]
            col[name] = col[i["log"]] * agg4["ra_sum_" + i["first"]]

    missing = [x for x in want if x not in col]
    if missing:
        raise KeyError(f"C03: wanted names not computed: {missing[:5]}")
    return {x: col[x] for x in layout.names if x in want}       # legacy creation order (layout order)
