"""G2: outcome variables levels 1-3 (V004, V005, V006) as one vectorised kernel per period.

Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py:_CalcOutcomeVariablesLevelOne`` (126-183),
``_CalcOutcomeVariablesLevelTwo`` (185-208), ``_CalcOutcomeVariablesLevelThree`` (210-299). Spec cards:
``docs/migration/variables/V004.md``, ``V005.md``, ``V006.md``.

:func:`outcome_layout` lists, from the column schema only, every name the three levels produce, in legacy order, with
the columns each reads (legacy's ``if column in df`` conditions become schema conditions). :func:`outcome_variables`
computes the requested names on a batch frame. Intermediates legacy drops (``ru_second..fourth``, their race sums, the
race max of the finishing position) are computed inside the kernel and never returned.

pandas 1.1.5 / numpy 1.19 semantics reproduced (verified in the legacy venv, spec cards):

- ``.loc[mask, new] = v`` and ``.loc[:, new] = v_on_subset`` on legacy's (always mixed-dtype) frames: the value's dtype
  when every row is set, else float64 with NaN (:func:`loc_new_column`).
- ``.loc[mask, existing] = v`` keeps the column dtype.
- Row loops over ``.values`` promote a float32 element times a Python float to float64; the result is cast to float32
  by ``pd.Series(dtype='float32')`` (:func:`cap_times`).
- Array arithmetic follows numpy type promotion (the same in numpy 1.19 and 2.x for the operations used here).
- float32 ``np.log`` differs between numpy 1.19 and 2.x: :func:`varlablegacy.legacy.kernels.numerics.legacy_log`.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.aggregates import add_race_aggregates_and_screen
from varlablegacy.legacy.kernels.numerics import legacy_log
from varlablegacy.legacy.kernels.positions import add_normalised_position

NAN = float("nan")       # a Python float: numpy treats it as a weak scalar (legacy ``NanToUse = np.nan``)


@dataclass(frozen=True)
class OutcomeConfig:
    """Country x sport config the three levels read (``Utils.py:GetConfigClass``) plus the fixed table of Static:35."""

    starter_column: str
    gain_loss_ratings: tuple[tuple[int, int, float], ...]
    median_race_speed_bounds: tuple[float, float]
    average_floor_speed: float
    max_positional_changes: tuple[tuple[int, int], ...] = k.MAX_POSITIONAL_CHANGES

    @property
    def starter_count(self) -> str:
        return k.V023_STARTER_COUNT_PREFIX + self.starter_column


@dataclass
class OutcomeLayout:
    """Names the three levels produce for a schema, in legacy order; ``reads[name]`` = columns read (batch names);
    ``rewrites`` = raw columns rewritten in place (finishing position, seconds to finish)."""

    names: list[str] = field(default_factory=list)
    reads: dict[str, tuple[str, ...]] = field(default_factory=dict)
    rewrites: set[str] = field(default_factory=set)
    trouble: tuple[str, ...] = ()
    pools: tuple[str, ...] = ()
    prize_chain: tuple[tuple[str, str], ...] = ()

    def add(self, name: str, reads: Iterable[str], rewrite: bool = False) -> None:
        if name in self.reads:                       # a rewrite node gathers the reads of every step that changes it
            self.reads[name] = tuple(dict.fromkeys(self.reads[name] + tuple(reads)))
            return
        self.names.append(name)
        self.reads[name] = tuple(dict.fromkeys(reads))
        if rewrite:
            self.rewrites.add(name)


def _agg_name(code: str, column: str) -> str:
    return f"{k.RACE_LABEL}_{code}_{column}"


def outcome_layout(schema: Iterable[str], cfg: OutcomeConfig) -> OutcomeLayout:
    """Every name ``CalcOutcomeVariables`` produces for ``schema`` (legacy column order, conditions by presence).

    Where legacy would raise ``KeyError`` (a column read without a check, e.g. ``ru_winner`` in L3 without a finishing
    position), the dependent names are not generated (they are missing names, reported by the planner)."""
    cols = list(schema)
    s = set(cols)
    lay = OutcomeLayout()
    race, st = k.RACE_ID, cfg.starter_column
    fp, win = k.FINISHING_POSITION, k.WINNER
    if race not in s or st not in s:
        return lay

    def add(name, reads, rewrite=False):
        lay.add(name, reads, rewrite)
        s.add(name)

    sum_win = _agg_name("sum", win)
    # --- L1 (Static:132-181)
    if fp in s:
        add(fp, (fp, race), rewrite=True)
        add("ru_nfp", (fp, race))
        for name, _op, _v in k.OUTCOME_FLAG_RULES:
            if name not in k.OUTCOME_INTERMEDIATE_FLAGS:
                add(name, (fp,))
        lay.trouble = tuple(c for c in cols if c in k.TROUBLE_COLUMNS)
        if lay.trouble:
            for f in k.TROUBLE_PRODUCT_FLAGS:
                add(f + k.TROUBLE_SUFFIX, (f, *lay.trouble))
        add("ru_logfinishingposition", (fp,))
        if "ru_nrap" in s:
            add("ru_winner_by_ru_nrap", (win, "ru_nrap"))
        add(sum_win, (win, race, st))
        add("ra_hasdeadheat", (sum_win,))
        for p in k.OUTCOME_PROB_COLUMNS:
            if p in s:
                add(f"{win}_minus_{p}", (win, sum_win, p))
    for src, out in k.POST_POSITION_NORMALISED:
        if src in s:
            add(out, (src, race))
    # --- L2 (Static:191-206)
    if k.PRIZE_CHAIN[0][1] in s and fp in s:
        chain = []
        for flag, prize in k.PRIZE_CHAIN:
            if prize not in s:
                break
            chain.append((flag, prize))
        lay.prize_chain = tuple(chain)
        add(k.PRIZE_MONEY_WON, (fp, race, st, win, sum_win, *(p for _f, p in chain)))
    if win in s and k.TOTAL_PRIZE_MONEY in s:
        add(f"{win}_by_{k.TOTAL_PRIZE_MONEY}", (win, sum_win, k.TOTAL_PRIZE_MONEY))
    if win in s and sum_win in s:
        lay.pools = tuple(c for c in cols if c.endswith(k.WIN_POOL_SUFFIXES))
        for pool in lay.pools:
            add(f"{win}_by_{pool}", (win, sum_win, pool))
    # --- L3 A: away times (Static:216-225)
    away, ap, hp, secs = k.AWAY_TIME, k.AWAY_POSITION, k.HOME_POSITION, k.SECONDS_TO_FINISH
    dist = k.DISTANCE
    med_away, min_away = _agg_name("med", away), _agg_name("min", away)
    if away in s:
        add(med_away, (away, race, st))
        add(min_away, (away, race, st))
        add("ru_capawaytime", (away, med_away))
        add("ru_ctrcapawaytime", ("ru_capawaytime", med_away))
        add(_agg_name("min", "ru_capawaytime"), ("ru_capawaytime", race, st))
        if ap not in s:
            add(ap, (away, race))
    # --- L3 B: away position (Static:227-241)
    if ap in s:
        add("ru_nap", (ap, race))
        if win in s:
            add("ru_winner_by_ru_nap", (win, "ru_nap"))
        if fp in s:
            cpc = "ru_countpositionchange"
            add(cpc, (ap, fp))
            add(_agg_name("sum", cpc), (cpc, race, st))
            if cfg.starter_count in s:
                add("ra_max_ru_countpositionchange", (cfg.starter_count,))
                add("ra_entropyrating", (_agg_name("sum", cpc), "ra_max_ru_countpositionchange"))
            add("ru_gainlossrating", (ap, fp))
            add("ru_nglrp", ("ru_gainlossrating", race))
    # --- L3 C + D: finish times (Static:243-279)
    if secs in s and dist in s:
        med_s, min_s = _agg_name("med", secs), _agg_name("min", secs)
        fill = (k.RACE_TIME_SECONDS, k.MARGIN_TO_FIRST) if k.RACE_TIME_SECONDS in s and k.MARGIN_TO_FIRST in s else ()
        base = (secs, race, st, dist, *fill)
        add(secs, base, rewrite=True)
        add(med_s, base)
        add(min_s, base)
        if lay.trouble:
            add("ru_clearspeed", (secs, dist, *lay.trouble))
            add("ru_troublespeed", (secs, dist, *lay.trouble))
        add("ru_capsecondstofinish", (secs, med_s))
        add("ru_ctrcapsecondstofinish", ("ru_capsecondstofinish", med_s))
        add("ru_floorspeed", (dist, "ru_capsecondstofinish"))
        add("ru_capmetresbehind", ("ru_capsecondstofinish", min_s, "ru_floorspeed"))
        add("ru_logcapmetresbehind", ("ru_capmetresbehind",))
        for x in ("ru_floorspeed", "ru_clearspeed", "ru_troublespeed"):
            if x in s:
                add(_agg_name("max", x), (x, race, st))
                add(_agg_name("med", x), (x, race, st))
        add("ru_ctradjfloorspeed", ("ru_floorspeed", _agg_name("med", "ru_floorspeed")))
        if "ru_nfp" in s:
            add("ru_nfp_plus_ru_ctradjfloorspeed", ("ru_nfp", "ru_ctradjfloorspeed"))
        add("ru_adjcapmetresbehind", ("ru_capmetresbehind", "ru_ctradjfloorspeed"))
        add(_agg_name("med", "ru_capmetresbehind"), ("ru_capmetresbehind", race, st))
        add(_agg_name("mea", "ru_logcapmetresbehind"), ("ru_logcapmetresbehind", race, st))
        add("ru_ctrlogcapmetresbehind", ("ru_logcapmetresbehind", _agg_name("mea", "ru_logcapmetresbehind")))
        add("ru_normcapmetresbehind", ("ru_capmetresbehind", _agg_name("med", "ru_capmetresbehind")))
        if away in s:
            add("ru_hometime", (secs, away))
            add("ru_caphometime", ("ru_capsecondstofinish", "ru_capawaytime"))
            add(_agg_name("med", "ru_caphometime"), ("ru_caphometime", race, st))
            add(_agg_name("min", "ru_caphometime"), ("ru_caphometime", race, st))
            add("ru_ctrcaphometime", ("ru_caphometime", _agg_name("med", "ru_caphometime")))
            if hp not in s:
                add(hp, ("ru_caphometime", race))
    # --- L3 E: home position (Static:281-286)
    if hp in s:
        add("ru_nhp", (hp, race))
        if win in s:
            add("ru_winner_by_ru_nhp", (win, "ru_nhp"))
    # --- L3 F: runner weight (Static:288-297)
    w = k.RUNNER_WEIGHT
    if w in s:
        add(_agg_name("med", w), (w, race, st))
        add("ru_normrunnerweight", (w, _agg_name("med", w)))
        add("ru_nrwp", (w, race))
        if win in s:
            add("ru_winner_by_ru_nrwp", (win, "ru_nrwp"))
    return lay


# --- helpers ---------------------------------------------------------------------------------------------------------

def loc_new_column(mask: np.ndarray, values: np.ndarray) -> np.ndarray:
    """pandas 1.1.5 ``df.loc[mask, new] = values`` (or ``df.loc[:, new] = values_on_subset``) on a mixed-dtype frame:
    ``values`` with its dtype when ``mask`` is all True, else float64 with NaN where ``mask`` is False."""
    values = np.asarray(values)
    if mask.all():
        return values
    out = np.full(len(mask), np.nan)
    out[mask] = values[mask]
    return out


def _isnan(x: np.ndarray) -> np.ndarray:
    return np.isnan(x) if x.dtype.kind == "f" else np.zeros(len(x), dtype=bool)


def _race_codes(race: np.ndarray) -> tuple[np.ndarray, int]:
    codes, uniques = pd.factorize(race, use_na_sentinel=True)
    return codes, len(uniques)


def race_max_plus_one_fill(fp: np.ndarray, race: np.ndarray) -> np.ndarray:
    """V004 DNF fill (Static:135-136): ``where(isna(fp), race_max(fp) + 1, fp)`` in fp's dtype; a race with no
    finisher stays NaN (``groupby.max`` keeps the dtype; the merge's NaN race ids never reach here, see V001)."""
    nan = _isnan(fp)
    if not nan.any():
        return fp
    codes, n = _race_codes(race)
    ok = ~nan & (codes >= 0)
    mx = np.full(n, -np.inf)
    np.fmax.at(mx, codes[ok], fp[ok].astype(np.float64))
    mx[np.bincount(codes[ok], minlength=n) == 0] = np.nan
    row_max = np.where(codes >= 0, mx[np.maximum(codes, 0)], np.nan).astype(fp.dtype)
    return np.where(nan, row_max + 1, fp)


def race_rank_min(x: np.ndarray, race: np.ndarray) -> np.ndarray:
    """``df.groupby(race)[x].rank(ascending=True, method='min')`` (float64, NaN stays NaN)."""
    return pd.Series(x).groupby(race).rank(ascending=True, method="min").to_numpy(dtype=np.float64)


def cap_times(a: np.ndarray, m: np.ndarray, high: float, low: float = k.CAP_LOW) -> np.ndarray:
    """Static:218 / 255 row loop: ``m*high if isnan(a) else min(max(a, m*low), m*high)`` in float64 (numpy 1.19 scalar
    promotion of a float32 element times a Python float), cast to float32. Only rows with ``m > 0`` are used by the
    caller, so ``m`` is never NaN there."""
    a64 = a.astype(np.float64)
    m64 = m.astype(np.float64)
    hi = m64 * high
    with np.errstate(invalid="ignore"):
        capped = np.minimum(np.maximum(a64, m64 * low), hi)
    return np.where(np.isnan(a64), hi, capped).astype(np.float32)


def _normalised(race: np.ndarray, x: np.ndarray, out: str) -> np.ndarray:
    src = pd.DataFrame({k.RACE_ID: race, "_x": x})
    return add_normalised_position(src, "_x", out)[out].to_numpy()


def _race_agg(race: np.ndarray, starters: np.ndarray, starter: str, x: np.ndarray, name: str,
              codes: Sequence[str]) -> dict[str, np.ndarray]:
    """V023 ``AddRaceAggregatesAndScreen(df, [(name, codes)], starter)`` on the three columns it reads."""
    if name == starter:  # pragma: no cover - not a call site of these levels
        raise ValueError(name)
    df = pd.DataFrame({k.RACE_ID: race, starter: starters, name: x})
    out = add_race_aggregates_and_screen(df, [(name, list(codes))], starter)
    return {_agg_name(c, name): out[_agg_name(c, name)].to_numpy() for c in codes}


def _lookup(keys: Sequence[np.ndarray], table: Mapping[tuple, float]) -> tuple[np.ndarray, np.ndarray]:
    """Left-merge lookup on exact key equality (values, not dtypes, as pandas compares float and int keys); NaN keys
    never match. Returns (values as float64, matched mask)."""
    n = len(keys[0])
    stacked = np.column_stack([np.asarray(x, dtype=np.float64) for x in keys]) if n else np.empty((0, len(keys)))
    valid = ~np.isnan(stacked).any(axis=1)
    out = np.full(n, np.nan)
    matched = np.zeros(n, dtype=bool)
    if valid.any():
        uniq, inv = np.unique(stacked[valid], axis=0, return_inverse=True)
        vals = np.array([table.get(tuple(u), np.nan) for u in uniq.tolist()], dtype=np.float64)
        hit = np.array([tuple(u) in table for u in uniq.tolist()])
        out[valid] = vals[inv.ravel()]
        matched[valid] = hit[inv.ravel()]
    return out, matched


# --- kernel ----------------------------------------------------------------------------------------------------------

def outcome_variables(frame: pd.DataFrame, layout: OutcomeLayout, want: Collection[str],
                      cfg: OutcomeConfig) -> dict[str, np.ndarray]:
    """G2 kernel: levels 1-3 of ``CalcOutcomeVariables`` for the ``want`` names of ``layout``.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py:_CalcOutcomeVariablesLevelOne..Three``.
    Variable ids: V004 (L1), V005 (L2), V006 (L3). Units: positions, flags, currency, seconds, metres, m/s (spec cards).
    DISC ids: none.

    ``frame``: one row per run (index 0..n-1, rows already in legacy order, see ``families.base.apply_batch_rows``),
    holding every column ``layout.reads`` names for ``want``. ``want`` must be closed under ``layout.reads`` (the
    planner's closure is), so every step below runs only when its own name is wanted. Returns every ``want`` name.
    """
    w = set(want) & set(layout.names)
    if not w:
        return {}
    col: dict[str, np.ndarray] = {c: frame[c].to_numpy() for c in frame.columns}
    race = col[k.RACE_ID]
    st = cfg.starter_column
    starters = col.get(st)

    def agg(x_name: str, codes: Sequence[str]) -> None:
        col.update(_race_agg(race, starters, st, col[x_name], x_name, codes))

    with np.errstate(divide="ignore", invalid="ignore"):
        _level_one(col, layout, w, race, agg)
        _level_two(col, layout, w, agg)
        _level_three(col, layout, w, cfg, race, agg)
    return {n: col[n] for n in layout.names if n in w}


def _trouble(col: dict[str, np.ndarray], trouble: Sequence[str]) -> np.ndarray:
    """``df[trouble].sum(axis=1)`` (skipna; an all-NaN row sums to 0)."""
    return np.nansum(np.column_stack([col[c].astype(np.float64) for c in trouble]), axis=1)


def _level_one(col, layout: OutcomeLayout, w: set, race, agg) -> None:
    """V004 (Static:132-181)."""
    fp_name, win = k.FINISHING_POSITION, k.WINNER
    if fp_name in w:
        col[fp_name] = race_max_plus_one_fill(col[fp_name], race)
    if "ru_nfp" in w:
        col["ru_nfp"] = _normalised(race, col[fp_name], "ru_nfp")
    if any(r[0] in w for r in k.OUTCOME_FLAG_RULES) or k.PRIZE_MONEY_WON in w:
        fp = col[fp_name]
        valid = ~_isnan(fp)
        for name, op, v in k.OUTCOME_FLAG_RULES:
            raw = (fp == v) if op == "eq" else (fp <= v)
            col[name] = loc_new_column(valid, raw.astype(np.uint32))
    if any(f + k.TROUBLE_SUFFIX in w for f in k.TROUBLE_PRODUCT_FLAGS):
        troubled = _trouble(col, layout.trouble) > 0
        for f in k.TROUBLE_PRODUCT_FLAGS:
            col[f + k.TROUBLE_SUFFIX] = col[f] * troubled
    if "ru_logfinishingposition" in w:
        col["ru_logfinishingposition"] = legacy_log(col[fp_name])
    if "ru_winner_by_ru_nrap" in w:
        col["ru_winner_by_ru_nrap"] = col[win] * col["ru_nrap"]
    sum_win = _agg_name("sum", win)
    if sum_win in w:
        agg(win, ["sum"])
        s = col[sum_win]
        if "ra_hasdeadheat" in w:
            col["ra_hasdeadheat"] = loc_new_column(~_isnan(s), (s > 1).astype(np.uint32))
        for p in k.OUTCOME_PROB_COLUMNS:
            name = f"{win}_minus_{p}"
            if name in w:
                pv = col[p]
                col[name] = loc_new_column(~_isnan(pv), col[win] / s - pv)
    for src, out in k.POST_POSITION_NORMALISED:
        if out in w:
            col[out] = _normalised(race, col[src], out)


def _level_two(col, layout: OutcomeLayout, w: set, agg) -> None:
    """V005 (Static:191-206). Shares are true divisions (float64); every term is cast to float32 first.

    DISC-008 (approved fix, human 2026-11-28): in ``ru_prizemoneywon`` a place nobody filled (race sum 0, e.g. a dead
    heat for first or fewer than four finishers) has share 0 instead of legacy's 0/0 = NaN, which blanked the whole
    race. A NaN race sum (screened / unknown result) still gives NaN. The winner-by-total/pool shares are unchanged.
    """
    win = k.WINNER
    sum_win = _agg_name("sum", win)
    if k.PRIZE_MONEY_WON in w:
        total = None
        for flag, prize in layout.prize_chain:
            if flag != win:
                agg(flag, ["sum"])
            race_sum = np.asarray(col[_agg_name("sum", flag)], dtype=np.float64)
            with np.errstate(invalid="ignore", divide="ignore"):
                share = np.where(race_sum == 0, 0.0, col[flag] / race_sum)
            term = (share * col[prize]).astype(np.float32)
            total = term if total is None else total + term
        col[k.PRIZE_MONEY_WON] = total
    for target in (k.TOTAL_PRIZE_MONEY, *layout.pools):
        name = f"{win}_by_{target}"
        if name in w:
            col[name] = ((col[win] / col[sum_win]) * col[target]).astype(np.float32)


def _level_three(col, layout: OutcomeLayout, w: set, cfg: OutcomeConfig, race, agg) -> None:
    """V006 (Static:216-297)."""
    win, fp_name = k.WINNER, k.FINISHING_POSITION
    away, ap, hp, secs, wt = k.AWAY_TIME, k.AWAY_POSITION, k.HOME_POSITION, k.SECONDS_TO_FINISH, k.RUNNER_WEIGHT
    # A: away times (Static:216-225)
    med_away, min_away = _agg_name("med", away), _agg_name("min", away)
    if med_away in w or min_away in w:
        agg(away, ["med", "min"])
    if "ru_capawaytime" in w:
        m = col[med_away]
        mask = m > 0
        col["ru_capawaytime"] = loc_new_column(mask, cap_times(col[away], m, k.CAP_HIGH_AWAY))
        col["ru_ctrcapawaytime"] = loc_new_column(mask, col["ru_capawaytime"] - m)
    if _agg_name("min", "ru_capawaytime") in w:
        agg("ru_capawaytime", ["min"])
    if ap in w:                                       # computed only when not a raw column (layout)
        col[ap] = race_rank_min(col[away], race)
    # B: away position (Static:227-241)
    if "ru_nap" in w:
        col["ru_nap"] = _normalised(race, col[ap], "ru_nap")
    if "ru_winner_by_ru_nap" in w:
        col["ru_winner_by_ru_nap"] = col[win] * col["ru_nap"]
    cpc = "ru_countpositionchange"
    if cpc in w:
        col[cpc] = np.abs(col[ap].astype(np.float32) - col[fp_name].astype(np.float32))
    if _agg_name("sum", cpc) in w:
        agg(cpc, ["sum"])
    if "ra_max_ru_countpositionchange" in w:
        table = {(float(c),): float(v) for c, v in cfg.max_positional_changes}
        vals, matched = _lookup([col[cfg.starter_count]], table)
        col["ra_max_ru_countpositionchange"] = vals.astype(np.int64) if matched.all() else vals
    if "ra_entropyrating" in w:
        mx = col["ra_max_ru_countpositionchange"]
        col["ra_entropyrating"] = loc_new_column(mx > 0, col[_agg_name("sum", cpc)] / mx)
    if "ru_gainlossrating" in w:
        if not cfg.gain_loss_ratings:
            raise NotImplementedError("V006: empty GainLossRatingsToUse (harness) is out of scope (spec card)")
        table = {(float(a), float(f)): float(r) for a, f, r in cfg.gain_loss_ratings}
        col["ru_gainlossrating"], _ = _lookup([col[ap], col[fp_name]], table)
    if "ru_nglrp" in w:
        col["ru_nglrp"] = _normalised(race, col["ru_gainlossrating"], "ru_nglrp")
    # C + D: finish times (Static:243-279); the secs rewrite and its race aggregates are always computed together
    med_s, min_s = _agg_name("med", secs), _agg_name("min", secs)
    if secs in w:
        dist = col[k.DISTANCE]
        s = col[secs]
        if k.RACE_TIME_SECONDS in layout.reads[secs]:
            rt, mg = col[k.RACE_TIME_SECONDS], col[k.MARGIN_TO_FIRST]
            fill = _isnan(s) & ~_isnan(rt) & ~_isnan(np.asarray(dist, dtype=np.float64)) & ~_isnan(mg)
            if fill.any():
                s = s.copy()
                s[fill] = (rt + (mg / ((dist - mg) / rt)))[fill].astype(s.dtype)
        col[secs] = s
        agg(secs, ["med", "min"])
        lo, hi = cfg.median_race_speed_bounds
        speed = dist / col[med_s]
        out = (speed < lo) | (speed > hi)
        if out.any():
            for c in (secs, med_s, min_s):
                v = col[c].copy()
                v[out] = np.nan
                col[c] = v
    if "ru_clearspeed" in w or "ru_troublespeed" in w:
        s, dist = col[secs], col[k.DISTANCE]
        t = _trouble(col, layout.trouble)
        col["ru_clearspeed"] = np.where(_isnan(s) | (t > 0), NAN, dist / s)
        col["ru_troublespeed"] = np.where(_isnan(s) | (t == 0), NAN, dist / s)
    if "ru_capsecondstofinish" in w:
        m = col[med_s]
        mask = m > 0
        col["ru_capsecondstofinish"] = loc_new_column(mask, cap_times(col[secs], m, k.CAP_HIGH_FINISH))
        col["ru_ctrcapsecondstofinish"] = loc_new_column(mask, col["ru_capsecondstofinish"] - m)
    if "ru_floorspeed" in w:
        capsecs = col["ru_capsecondstofinish"]
        pos = capsecs > 0
        col["ru_floorspeed"] = loc_new_column(pos, col[k.DISTANCE] / capsecs)
        col["ru_capmetresbehind"] = loc_new_column(pos, (capsecs - col[min_s]) * col["ru_floorspeed"])
    if "ru_logcapmetresbehind" in w:
        col["ru_logcapmetresbehind"] = legacy_log(1 + col["ru_capmetresbehind"])
    for x in ("ru_floorspeed", "ru_clearspeed", "ru_troublespeed"):
        if _agg_name("max", x) in w or _agg_name("med", x) in w:
            agg(x, ["max", "med"])
    if "ru_ctradjfloorspeed" in w:
        col["ru_ctradjfloorspeed"] = ((col["ru_floorspeed"] + col[_agg_name("med", "ru_floorspeed")]) / 2) \
            - cfg.average_floor_speed
    if "ru_nfp_plus_ru_ctradjfloorspeed" in w:
        col["ru_nfp_plus_ru_ctradjfloorspeed"] = col["ru_nfp"] + col["ru_ctradjfloorspeed"]
    if "ru_adjcapmetresbehind" in w:
        col["ru_adjcapmetresbehind"] = col["ru_capmetresbehind"] + (k.ADJ_CAP_METRES_FACTOR
                                                                    * col["ru_ctradjfloorspeed"])
    med_cmb, mea_lcmb = _agg_name("med", "ru_capmetresbehind"), _agg_name("mea", "ru_logcapmetresbehind")
    if med_cmb in w:
        agg("ru_capmetresbehind", ["med"])
    if mea_lcmb in w:
        agg("ru_logcapmetresbehind", ["mea"])
    if "ru_ctrlogcapmetresbehind" in w:
        col["ru_ctrlogcapmetresbehind"] = loc_new_column(col[mea_lcmb] > 0,
                                                         col["ru_logcapmetresbehind"] - col[mea_lcmb])
    if "ru_normcapmetresbehind" in w:
        col["ru_normcapmetresbehind"] = loc_new_column(col[med_cmb] > 0, col["ru_capmetresbehind"] / col[med_cmb])
    if "ru_hometime" in w:
        col["ru_hometime"] = col[secs] - col[away]
    med_h = _agg_name("med", "ru_caphometime")
    if "ru_caphometime" in w:
        col["ru_caphometime"] = col["ru_capsecondstofinish"] - col["ru_capawaytime"]
    if med_h in w or _agg_name("min", "ru_caphometime") in w:
        agg("ru_caphometime", ["med", "min"])
    if "ru_ctrcaphometime" in w:
        col["ru_ctrcaphometime"] = loc_new_column(col[med_h] > 0, col["ru_caphometime"] - col[med_h])
    if hp in w:                                       # computed only when not a raw column (layout)
        col[hp] = race_rank_min(col["ru_caphometime"], race)
    # E: home position (Static:281-286)
    if "ru_nhp" in w:
        col["ru_nhp"] = _normalised(race, col[hp], "ru_nhp")
    if "ru_winner_by_ru_nhp" in w:
        col["ru_winner_by_ru_nhp"] = col[win] * col["ru_nhp"]
    # F: runner weight (Static:288-297)
    med_w = _agg_name("med", wt)
    if med_w in w:
        agg(wt, ["med"])
    if "ru_normrunnerweight" in w:
        col["ru_normrunnerweight"] = loc_new_column(col[med_w] > 0, (col[wt] / col[med_w]) - 1)
    if "ru_nrwp" in w:
        col["ru_nrwp"] = _normalised(race, col[wt], "ru_nrwp")
    if "ru_winner_by_ru_nrwp" in w:
        col["ru_winner_by_ru_nrwp"] = col[win] * col["ru_nrwp"]
