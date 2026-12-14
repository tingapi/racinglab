"""C01 derivative steps of the historic orders (V008-V011, V020, V021): symbolic plan + kernels.

Spec card: docs/migration/variables/C01.md. Legacy ``PyVarCalculatorStatic.py``:
``_CalcFirstOrderHistoricVariableDerivatives`` (370-528), ``_CalcSecondOrderHistoricVariableDerivatives`` (554-609),
``_CalcThirdOrderHistoricVariableDerivatives`` (632-689), ``_CalcFourthOrderHistoricVariableDerivatives`` (712-758),
``_CalcRunInterferenceRisk`` (1380-1400), ``_CalcWeightedDifferenceFromNeighbours`` (1402-1429).

Each legacy derivative step walks the order's result frames (rows in call-site order, perms in legacy order) and
(a) adds columns to the result frames (**group level**: ``inv``, ``plus_10``, ``logadj``), (b) joins chosen result
columns into the period frame and derives **run-level** columns. :func:`plan_order` replays that walk on names only
(schema = what legacy's frame + result frames hold) and returns one :class:`Op` per output name; the family turns them
into nodes. Group-level ops run inside the row's kernel call on the result frames (a run whose group is absent
stays NaN,
as legacy's left join leaves it); run-level ops run in one derivative call per order, after the order's rows.

Fixed-in-code lists (suffixes, seeds, thresholds, the six order-4 pairs) are in ``constants`` (C01 block); kernels take
names from the ops, never hard-coded columns. DISC-010 (approved): the order-1 winner-position join uses ``hdkp`` where
legacy's typo ``hkdkp`` (Static:444) means the ``hdkp`` crossings never exist.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.aggregates import add_race_aggregates_and_screen, get_higher_level_aggregates
from varlablegacy.legacy.kernels.numerics import legacy_log
from varlablegacy.legacy.kernels.outcome import loc_new_column
from varlablegacy.legacy.kernels.positions import add_normalised_position


@dataclass(frozen=True)
class FrameInfo:
    """One result frame of an order: the row, its perm label / grouped keys, and its columns in legacy order."""

    row_id: str
    label: str
    grouped: tuple[str, ...]
    columns: tuple[str, ...]


@dataclass(frozen=True)
class Op:
    """One derivative output. ``level`` 'group' (computed on ``frame`` inside the row call) or 'run'
    (derivative call)."""

    name: str
    kind: str
    level: str
    inputs: tuple[str, ...]
    params: dict = field(default_factory=dict, compare=False, hash=False)
    frame: FrameInfo | None = None


def _label(col: str) -> str:
    return col.split("_")[0]


def _from_distance(col: str) -> bool:
    """Legacy ``utils.VariableDerivedFromElement(x, RaceElement.Distance)``: the distance tag in the label part."""
    return k.DISTANCE_TAG in _label(col)


# ============================================================================================ symbolic plan
def plan_order(level: int, frames: Sequence[FrameInfo], schema: Collection[str], sport: str) -> list[Op]:
    """Ops of the derivative step of order ``level`` (Straight), in legacy order. ``schema`` = names available after
    the order's rows (stage <= 5 columns, earlier orders, this order's result columns); ``frames``: this order's
    frames."""
    if level == 1:
        return _plan_first(frames, set(schema), sport)
    if level == 2:
        return _plan_second(frames, set(schema))
    if level == 3:
        return _plan_third(frames, set(schema))
    if level == 4:
        return _plan_fourth(set(schema))
    return []


def _plan_first(frames: Sequence[FrameInfo], schema: set, sport: str) -> list[Op]:
    ops: list[Op] = []
    joined: set[str] = set()                 # result columns legacy joins into the period frame (this step)
    race_vars: list[tuple[str, tuple[str, ...]]] = []
    for fr in frames:
        cols = list(fr.columns)
        run_counts = [c for c in cols if c.startswith(k.HISTORIC_LABEL_PREFIX) and c.endswith(k.C01_RUN_COUNT_SUFFIX)]
        for c in run_counts:                                                     # Static:403
            name = f"{_label(c)}_inv_{c}_plus_1"
            ops.append(Op(name, "inv", "group", (c,), frame=fr))
            cols.append(name)
        if run_counts and k.TOP_THREE in schema:                                 # Static:408
            for c in run_counts:
                ops.append(Op(f"{k.TOP_THREE}_divby_{c}_plus_1", "count_divby", "run", (k.TOP_THREE, c),
                              {"offset": 1.0}))
        joined.update(run_counts)
        for x in [c for c in cols if c.startswith(k.HISTORIC_LABEL_PREFIX) and c.endswith(k.C01_WINS_VS_EXPECTED)]:
            cnt = x
            for suf in k.C01_WINS_VS_EXPECTED:                                   # Static:418 (chained replaces)
                cnt = cnt.replace(suf, k.C01_SUM_RUN_COUNT)
            if cnt in cols:                                                      # Static:419-420
                name = f"{x}_divby_{cnt}_plus_10"
                ops.append(Op(name, "plus_10", "group", (x, cnt), frame=fr))
                cols.append(name)
        for x in [c for c in cols if c.startswith(k.HISTORIC_LABEL_PREFIX) and c.endswith(k.C01_LOG_SUFFIXES)]:
            name = f"{_label(x)}_logadj_{x}"                                     # Static:437
            ops.append(Op(name, "logadj", "group", (x,), frame=fr))
            cols.append(name)
        if all(c in cols for c in k.C01_COMMENT_AGGREGATES):                     # Static:440-442
            joined.update(k.C01_COMMENT_AGGREGATES)
        for c in cols:                                                           # Static:444-462 (+ DISC-010)
            if c in k.C01_WINNER_POSITION_AGGREGATES or c in k.C01_FRAME_AGGREGATES:
                joined.add(c)
        joined.update(c for c in cols if c.endswith(k.C01_SPEED_AGGREGATES) and _from_distance(c))   # Static:464
        for suffix, codes in k.C01_RACE_AGGREGATES:                              # Static:468-472
            for x in cols:
                if x.endswith(suffix) and x not in joined:     # not yet in the frame (run counts joined above)
                    joined.add(x)
                    race_vars.append((x, codes))
    for m in k.C01_RACE_NORMALISED:                                              # Static:474-481
        for prefix in k.C01_WINNER_POSITION_PREFIXES:
            h = f"{prefix}_rw120_mea_ru_winner_by_{m}"
            if m in schema and h in joined:
                for word, cmp, value in k.C01_POSITION_BANDS:
                    ops.append(Op(f"ru_{word}_{m}_by_{h}", "band", "run", (m, h), {"cmp": cmp, "value": value}))
    rai, wid = k.C01_COMMENT_AGGREGATES
    if rai in joined and wid in joined:                                          # Static:483-488
        for band in ("high", "low"):
            for agg in (rai, wid):
                ops.append(Op(f"ru_{band}_ru_ntp_by_{agg}", "product", "run", (f"ru_{band}_ru_ntp", agg)))
        keys = k.C01_INTERFERENCE_KEYS_HARNESS if sport == "HarnessRacing" else k.C01_INTERFERENCE_KEYS
        ops.append(Op(k.C01_INTERFERENCE_NAME, "interference", "run", (rai, wid, *keys["sort"]),
                      {"keys": keys}))
    nfp, count = k.C01_NFP_EQ_05_INPUTS                                          # Static:490-491
    if nfp in joined and count in joined:
        ops.append(Op(f"{nfp}_eq_05_by_{count}", "band", "run", (nfp, count), {"cmp": "eq", "value": 0.5}))
    weight = k.C01_NEIGHBOUR_VARIABLE                                            # Static:493-494 (V021)
    if weight in joined:
        ops.append(Op(f"ru_prox_mea_{weight}", "prox", "run", (weight, *k.C01_NEIGHBOUR_KEYS)))
    dob = k.C01_DOB_AGGREGATE                                                    # Static:496-498
    if dob in joined:
        ops.append(Op(f"{k.MEETING_DATE_ID}_minus_{dob}", "dob", "run", (k.MEETING_DATE_ID, dob)))
    for agg, metric in k.C01_TIME_AGGREGATES:                                    # Static:500-512
        if agg in joined and metric in schema:
            ops.append(Op(f"{metric}_divby_{agg}", "divby", "run", (metric, agg)))
    for s in k.C01_SPEED_METRICS:                                                # Static:514-520
        mean_cols = [c for c in _ordered(joined, frames) if c.startswith(k.HISTORIC_LABEL_PREFIX)
                     and c.endswith(f"mea_ra_max_{s}")]
        if mean_cols and s in schema:
            for c in mean_cols:
                ops.append(Op(f"{s}_divby_{c}", "divby", "run", (s, c)))
    ops.extend(_race_agg_ops(race_vars))                                         # Static:522-524
    return ops


def _ordered(names: set, frames: Sequence[FrameInfo]) -> list[str]:
    """``names`` in legacy frame order: the order they were joined (frames in order, columns in frame order)."""
    seen = []
    for fr in frames:
        seen.extend(c for c in fr.columns if c in names and c not in seen)
    return seen


def _race_agg_ops(race_vars: Sequence[tuple[str, tuple[str, ...]]]) -> list[Op]:
    """V023 ``AddRaceAggregatesAndScreen`` outputs ``ra_<code>_<x>`` (one batched op per derivative step)."""
    allv = tuple(race_vars)
    return [Op(f"{k.RACE_LABEL}_{code}_{x}", "race_agg", "run", (x,), {"aggregates": allv, "column": x, "code": code})
            for x, codes in race_vars for code in codes]


def _plan_second(frames: Sequence[FrameInfo], schema: set) -> list[Op]:
    ops: list[Op] = []
    daily_vars: list[str] = []
    race_vars: list[tuple[str, tuple[str, ...]]] = []
    for fr in frames:                                                            # Static:573-586
        for seed, _codes in k.C01_DAILY_SEEDS:
            daily_vars.extend(c for c in fr.columns if c.endswith("mea_" + seed))
        for suffix, codes in k.C01_RACE_SEEDS_2:
            race_vars.extend((c, codes) for c in fr.columns if c.endswith(suffix))
    seeds = [s for s, _ in k.C01_DAILY_SEEDS if s in schema]                     # Static:588
    if seeds:
        for s in seeds:                                                          # Static:595-601
            for v in [v for v in daily_vars if v.endswith(s)]:
                ops.append(Op(f"{s}_plus_ky_mea_{v}_minus_ky_mea_{s}", "ky", "run",
                              (s, v, k.TRACK_ID, k.MEETING_DATE_ID),
                              {"seeds": tuple(seeds), "vars": tuple(daily_vars)}))
    ops.extend(_race_agg_ops(race_vars))
    return ops


def _plan_third(frames: Sequence[FrameInfo], schema: set) -> list[Op]:
    ops: list[Op] = []
    race_vars: list[tuple[str, tuple[str, ...]]] = []
    for fr in frames:                                                            # Static:649-656
        for suffix, codes in k.C01_RACE_AGGREGATES_3:
            race_vars.extend((c, codes) for c in fr.columns if c.endswith(suffix))
    ranked = {}
    for src in k.C01_RANK_NORM_SOURCES:                                          # Static:659-663 (V022)
        if src in schema:
            ranked[src] = src + "_rank_norm"
            ops.append(Op(src + "_rank_norm", "rank_norm", "run", (src, k.RACE_ID)))
    for h, src in k.C01_RANK_NORM_CROSSINGS:                                     # Static:666-681
        rn = src + "_rank_norm"
        if h in schema and src in ranked:
            for word, cmp, value in k.C01_POSITION_BANDS:
                ops.append(Op(f"{rn}_{word}_by_{h}", "band", "run", (rn, h), {"cmp": cmp, "value": value}))
    ops.extend(_race_agg_ops(race_vars))
    return ops


def _plan_fourth(schema: set) -> list[Op]:
    """Static:721-754: ``a_minus_b`` for each fixed pair whose two columns exist (a: an earlier order, b: order 4).
    Run level: a run whose order-4 group is absent has b = NaN, so a - b = NaN as legacy's join gives."""
    return [Op(f"{a}_minus_{b}", "minus", "run", (a, b)) for a, b in k.C01_FOURTH_ORDER_PAIRS
            if a in schema and b in schema]


# ============================================================================================ kernels
def run_group_ops(frame: pd.DataFrame, ops: Sequence[Op]) -> pd.DataFrame:
    """Group-level ops on one result frame (in legacy order; later ops may read earlier ones). Returns new columns."""
    out = {}

    def col(c):
        return out[c] if c in out else frame[c].to_numpy()

    with np.errstate(divide="ignore", invalid="ignore"):
        for op in ops:
            if op.kind == "inv":                                                 # 1 / (c.replace(NaN, 0) + 1)
                c = col(op.inputs[0])
                out[op.name] = 1 / (np.where(np.isnan(c), c.dtype.type(0), c) + c.dtype.type(1))
            elif op.kind == "plus_10":                                           # x / (c.replace(NaN, 0) + 10)
                x, c = col(op.inputs[0]), col(op.inputs[1])
                out[op.name] = x / (np.where(np.isnan(c), c.dtype.type(0), c) + c.dtype.type(10))
            elif op.kind == "logadj":                                            # np.log(1 + x)
                x = col(op.inputs[0])
                out[op.name] = legacy_log(x.dtype.type(1) + x)
            else:  # pragma: no cover
                raise ValueError(op.kind)
    return pd.DataFrame(out, index=frame.index)


def _band(x: np.ndarray, cmp: str, value: float) -> np.ndarray:
    if cmp == "eq":
        return x == value
    if cmp == "gt":
        return x > value
    if cmp == "lt":
        return x < value
    raise ValueError(cmp)  # pragma: no cover


def run_run_ops(get, n_rows: int, ops: Sequence[Op], starter_column: str) -> dict[str, np.ndarray]:
    """Run-level ops of one derivative step. ``get(name)`` returns a batch column (Series). Batched kinds (race_agg,
    ky) are computed once per step for every op that needs them."""
    out: dict[str, np.ndarray] = {}

    def arr(c):
        return out[c] if c in out else get(c).to_numpy()

    race_ops = [op for op in ops if op.kind == "race_agg"]
    ky_ops = [op for op in ops if op.kind == "ky"]
    with np.errstate(divide="ignore", invalid="ignore"):
        for op in ops:
            kind = op.kind
            if kind == "count_divby":                                            # Static:408
                t, c = arr(op.inputs[0]), arr(op.inputs[1])
                out[op.name] = t / (np.where(np.isnan(c), c.dtype.type(0), c) + c.dtype.type(op.params["offset"]))
            elif kind == "band":                                                 # (x cmp v) * h
                x, h = arr(op.inputs[0]), arr(op.inputs[1])
                out[op.name] = _band(x, op.params["cmp"], op.params["value"]) * h
            elif kind == "product":
                out[op.name] = arr(op.inputs[0]) * arr(op.inputs[1])
            elif kind == "divby":
                out[op.name] = arr(op.inputs[0]) / arr(op.inputs[1])
            elif kind == "minus":
                out[op.name] = arr(op.inputs[0]) - arr(op.inputs[1])
            elif kind == "dob":                                                  # (date - dob) / 365
                out[op.name] = (arr(op.inputs[0]) - arr(op.inputs[1])) / 365
            elif kind == "interference":
                out[op.name] = interference_risk(get, op.inputs[0], op.inputs[1], op.params["keys"])
            elif kind == "prox":
                out[op.name] = weighted_difference_from_neighbours(get, op.inputs[0])
            elif kind == "rank_norm":
                src = pd.DataFrame({k.RACE_ID: get(k.RACE_ID).to_numpy(), op.inputs[0]: arr(op.inputs[0])})
                out[op.name] = add_normalised_position(src, op.inputs[0], op.name)[op.name].to_numpy()
    if race_ops:
        out.update(_race_aggregates(get, race_ops, starter_column))
    if ky_ops:
        out.update(_track_day(get, ky_ops, starter_column))
    return out


def _race_aggregates(get, ops: Sequence[Op], starter_column: str) -> dict[str, np.ndarray]:
    need = {op.params["column"] for op in ops}           # each aggregate depends on its own column only
    aggs = [(x, c) for x, c in ops[0].params["aggregates"] if x in need]
    cols = list(dict.fromkeys([k.RACE_ID, starter_column, k.V023_STARTER_COUNT_PREFIX + starter_column,
                               *(x for x, _ in aggs)]))
    frame = pd.DataFrame({c: get(c).to_numpy() for c in cols})
    res = add_race_aggregates_and_screen(frame, [(x, list(c)) for x, c in aggs], starter_column)
    return {op.name: res[op.name].to_numpy() for op in ops}


def _track_day(get, ops: Sequence[Op], starter_column: str) -> dict[str, np.ndarray]:
    """Order 2 (Static:588-601): V023 track-day aggregates (label ``ky``, cou + mea) of the seeds and variables, then
    ``s_plus_ky_mea_v_minus_ky_mea_s = s + (ky_mea_v - ky_mea_s)`` where both ``ky`` counts exceed 20 (mask rule)."""
    seeds = [s for s in ops[0].params["seeds"] if any(op.inputs[0] == s for op in ops)]
    variables = [v for v in ops[0].params["vars"] if any(op.inputs[1] == v for op in ops)]
    keys = [k.TRACK_ID, k.MEETING_DATE_ID]
    cols = list(dict.fromkeys([*keys, *seeds, *variables]))
    frame = pd.DataFrame({c: get(c).to_numpy() for c in cols})
    aggs = [(s, ["cou", "mea"]) for s in seeds] + [(v, ["cou", "mea"]) for v in variables]
    ky = get_higher_level_aggregates(frame, aggs, keys, k.C01_TRACK_DAY_LABEL, False, starter_column)
    joined = frame[keys].join(ky, on=keys, how="left")
    out = {}
    for op in ops:
        s, v = op.inputs[0], op.inputs[1]
        mask = ((joined[f"{k.C01_TRACK_DAY_LABEL}_cou_{v}"] > k.C01_TRACK_DAY_MIN_COUNT)
                & (joined[f"{k.C01_TRACK_DAY_LABEL}_cou_{s}"] > k.C01_TRACK_DAY_MIN_COUNT)).to_numpy()
        val = frame[s].to_numpy() + (joined[f"{k.C01_TRACK_DAY_LABEL}_mea_{v}"].to_numpy()
                                     - joined[f"{k.C01_TRACK_DAY_LABEL}_mea_{s}"].to_numpy())
        out[op.name] = loc_new_column(mask, val)
    return out


def interference_risk(get, rai: str, wid: str, keys: dict) -> np.ndarray:
    """V020 (Static:1380-1400): rail risk = sum of ``rai`` (NaN -> 0) over the runners sorted after this one with traps
    descending (= higher traps) in the race, wide risk = the same for ``wid`` with traps ascending; returns their sum.

    Legacy sorts (stable, multi-key), takes a groupby ``cumsum`` (pandas 1.1.5 accumulates float32 in float64 and casts
    back: verified 2026-11-28) and subtracts the row's own value (float32). Rows with a NaN race key get NaN."""
    sort_cols, sum_cols = list(keys["sort"]), list(keys["sum"])
    frame = pd.DataFrame({c: get(c).to_numpy() for c in dict.fromkeys([*sort_cols, *sum_cols])})
    n = len(frame)

    def side(values: np.ndarray, ascending_last: bool) -> np.ndarray:
        order = frame.sort_values(sort_cols, ascending=[True] * (len(sort_cols) - 1) + [ascending_last],
                                  kind="stable").index.to_numpy()
        v = np.where(np.isnan(values), values.dtype.type(0), values)
        codes = frame[sum_cols].iloc[order].groupby(sum_cols, sort=False, dropna=True).ngroup().to_numpy()
        res = np.full(n, np.nan, dtype=values.dtype)
        vs, own = v[order].astype(np.float64), v[order]
        for a, b in _blocks(codes):                 # groups are contiguous: the sum keys lead the sort keys
            res[order[a:b]] = np.cumsum(vs[a:b]).astype(values.dtype) - own[a:b]
        return res

    rail = side(get(rai).to_numpy(), False)
    wide = side(get(wid).to_numpy(), True)
    return rail + wide


def weighted_difference_from_neighbours(get, variable: str) -> np.ndarray:
    """V021 (Static:1402-1429): ``v - sum_j w_j v_j / sum_j w_j`` with ``w_j = 1 / |trap - trap_j|`` over the other
    runners j of the race (trap differs, both values not NaN). Per (race, runner); NaN when no such neighbour.

    Legacy: self-merge on the race (left rows in frame order, right rows in frame order), float64 ``distance`` /
    ``weight`` / ``weightByValue``, groupby (race, runner) sums with pandas 1.1.5's naive order (here ``np.bincount``,
    sequential in pair order), mean of ``v`` (the row's own value), left merge back on (race, runner)."""
    race = get(k.RACE_ID).to_numpy()
    runner = get(k.RUNNER_ID).to_numpy()
    trap = get(k.STARTING_TRAP).to_numpy()
    v = get(variable).to_numpy()
    n = len(v)
    codes, _ = pd.factorize(race, use_na_sentinel=True)
    order = np.argsort(np.where(codes < 0, np.iinfo(np.int64).max, codes), kind="stable")
    li, rj = [], []
    for a, b in _blocks(codes[order]):              # inner self-merge on the race: (i, j) in frame order
        idx = order[a:b]
        li.append(np.repeat(idx, len(idx)))
        rj.append(np.tile(idx, len(idx)))
    if not li:
        return np.full(n, np.nan)
    i, j = np.concatenate(li), np.concatenate(rj)
    keep = (trap[i] != trap[j]) & ~np.isnan(v[i]) & ~np.isnan(v[j])
    i, j = i[keep], j[keep]
    dist = np.where(trap[i] > trap[j], (trap[i] - trap[j]).astype(np.float64), (trap[j] - trap[i]).astype(np.float64))
    w = 1 / dist
    wv = w * v[j]
    key = pd.MultiIndex.from_arrays([race[i], runner[i]])
    gcodes, uniq = pd.factorize(key)
    ng = len(uniq)
    sw = np.bincount(gcodes, weights=w, minlength=ng)
    swv = np.bincount(gcodes, weights=wv, minlength=ng)
    first = np.full(ng, -1)
    first[gcodes[::-1]] = i[::-1]
    prox = v[first] - (swv / sw)
    row_key = pd.MultiIndex.from_arrays([race, runner])
    pos = pd.Index(uniq).get_indexer(row_key)
    out = np.full(n, np.nan)
    ok = pos >= 0
    out[ok] = prox[pos[ok]]
    return out


def _blocks(codes: np.ndarray) -> list[tuple[int, int]]:
    """Contiguous runs of equal non-negative codes (negative = NaN key: skipped), as (start, stop)."""
    if len(codes) == 0:
        return []
    cut = np.flatnonzero(np.diff(codes) != 0) + 1
    starts = np.concatenate([[0], cut])
    stops = np.concatenate([cut, [len(codes)]])
    return [(int(a), int(b)) for a, b in zip(starts, stops, strict=True) if codes[a] >= 0]
