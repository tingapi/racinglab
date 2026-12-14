"""V033a — output assembly for a static / resulter final period (``docs/migration/variables/V033.md``).

Port of ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorService.py:PrepareDataFrameToReturn`` (lines 392-440)
as called by ``CalcVariablesStatic`` (line 136, ``screenFirstRunElements=False``), plus the window cut of line 138.
First-run screening, ``t_varrecords*`` merges and the historic month loop are V033b.

Legacy joins each result table to the period frame and then drops what was not asked for. Here every result is already
a column of the period ``BatchFrame``, so assembly is a column selection:

* requested = info ∪ model columns; an empty model request is calculate-all (every column kept, no missing check);
* kept = the index fields present (``ELEMENT_KEYS`` order), their companions (``OUTPUT_INDEX_COMPANIONS``), then the
  requested columns present, in batch order;
* requested columns the batch does not hold are logged (legacy's error line) and added as float32 NaN, sorted by name
  (legacy appends them in ``set`` order: hash-seed dependent; gate A decision 3 compares columns by name);
* rows: the window ``[start, end]`` on ``me_local_meetingdateid``, index labels kept (legacy ``.loc``, no reset).

Units: as the selected columns. No DISC ids.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from datetime import date

import numpy as np
import pandas as pd

from varlablegacy.legacy import constants as k
from varlablegacy.legacy.kernels.date_limits import date_id
from varlablegacy.legacy.plan.batch import BatchFrame

log = logging.getLogger(__name__)


def index_fields(columns: Sequence[str]) -> list[str]:
    """V033a: legacy ``GetIndexFields`` + the companions of ``PrepareDataFrameToReturn`` lines 414-419."""
    present = set(columns)
    keys = [c for c in k.ELEMENT_KEYS if c in present]
    companions = [c for c, cond in k.OUTPUT_INDEX_COMPANIONS
                  if c in present and (cond is None or cond in keys)]
    return list(dict.fromkeys(keys + companions))


def index_request(plan) -> list[str]:
    """V033a: the index fields and companions the plan can produce. Legacy's final frame always holds them (V001
    computes ``ra_distancegroup`` whether requested or not), so a static plans them too for the output to keep."""
    nodes = plan.table.nodes
    names = list(k.ELEMENT_KEYS) + [c for c, _ in k.OUTPUT_INDEX_COMPANIONS]
    return [c for c in names if c in nodes]


def output_columns(columns: Sequence[str], info: Sequence[str], model: Sequence[str]) -> tuple[list[str], list[str]]:
    """V033a: (kept columns in output order, requested columns not available) for a batch holding ``columns``.

    ``model == []`` is calculate-all (legacy line 396: ``variableFieldsToReturn = []``): every column, none missing."""
    cols = list(dict.fromkeys(columns))
    if not model:
        return cols, []
    requested = set(info) | set(model)
    idx = index_fields(cols)
    taken = set(idx)
    kept = idx + [c for c in cols if c in requested and c not in taken]
    missing = sorted(requested.difference(cols))
    return kept, missing


def window_mask(batch: BatchFrame, start: date, end: date) -> np.ndarray:
    """Legacy final ``.loc`` on ``me_local_meetingdateid`` within ``[start, end]`` (Service lines 138, 54)."""
    d = batch.column(k.MEETING_DATE_ID)
    return ((d >= date_id(start)) & (d <= date_id(end))).to_numpy()


def assemble_output(batch: BatchFrame, info: Sequence[str], model: Sequence[str], start: date, end: date
                    ) -> pd.DataFrame:
    """V033a: the frame ``CalcVariablesStatic`` returns, from the final period's batch.

    Legacy: ``PyVarCalculatorService.py:PrepareDataFrameToReturn`` (392-440) and line 138."""
    kept, missing = output_columns(batch.columns, info, model)
    if missing:
        log.debug("PrepareDataFrameToReturn: missing cols requested %s", missing)
        log.error(k.OUTPUT_MISSING_LOG.format(n=len(missing)))
    out = batch.to_frame(kept)
    if missing:
        nan = pd.DataFrame(np.full((len(out), len(missing)), np.nan, dtype=k.OUTPUT_MISSING_DTYPE),
                           index=out.index, columns=missing)
        out = pd.concat([out, nan], axis=1)
    return out.loc[window_mask(batch, start, end)]


def _derived_from(name: str, element: str) -> bool:
    """Legacy ``Utils.py:VariableDerivedFromElement``: the element's tag is a substring of the first ``_`` token."""
    return k.ELEMENT_TAG_BY_NAME.get(element, k.UNKNOWN_ELEMENT_STRING) in name.split("_")[0]


def is_info_column(name: str, update_cell_targets: Collection[str]) -> bool:
    """V033b: legacy ``PyVarCalculatorFunctions.py:IsInfoColumn`` (107-135). True when ``name`` is an info column (not
    a modelling variable). ``update_cell_targets``: the renamed update-cell columns (the mapping's values)."""
    if k.INFO_COU_TAG in name:
        return True
    if name in update_cell_targets and name != k.INFO_UPDATE_CELL_EXCEPTION:
        return True
    if name.startswith(k.INFO_PREFIXES) and name != k.INFO_PREFIX_EXCEPTION:
        return True
    if name.startswith(k.INFO_EXC_PREFIX) and name.endswith(k.INFO_EXC_SUFFIXES):
        return True
    if name.startswith(k.INFO_TOT_PREFIX) and (name.endswith(k.INFO_TOT_SUFFIXES) or k.INFO_TOT_FINAL_TAG in name):
        return True
    if name.startswith(k.INFO_RUN_PREFIXES):
        return True
    if name.endswith(k.INFO_DISTANCE_SUFFIXES) and _derived_from(name, "Distance"):
        return True
    if name.startswith(k.HISTORIC_LABEL_PREFIX):
        return not any(_derived_from(name, e) for e in k.INFO_MODEL_ELEMENTS)
    return False


def variable_list(columns: Sequence[str], update_cell_targets: Collection[str]) -> list[tuple[str, bool]]:
    """V033b (S4): ``(name, is_info)`` for every column, as legacy writes to its ``variables.csv`` dump on the last
    historic month (Service lines 409-412, before the column drop). Returned, not written."""
    targets = set(update_cell_targets)
    return [(c, is_info_column(c, targets)) for c in columns]


def screened_keys() -> list[str]:
    """V033b: the element keys of ``ScreenFirstRunElements`` (``Utils.py:891``: Dam, Owner, Sire)."""
    return [k.ELEMENT_KEY_BY_NAME[e] for e in k.SCREEN_FIRST_RUN_ELEMENTS]


def screened_columns(plan, keys: Collection[str]) -> set[str]:
    """V033b: columns legacy joins from a result table indexed by a screened key (``PrepareDataFrameToReturn`` 403-406
    after the screening at 400), so a first-run row gets NaN there (legacy's group-bys drop NaN keys, so no table row
    matches the NaN key; checked on O1's 1,913 result-table columns, 335 of them keyed on Dam/Owner/Sire).

    The table of a family node is its group: a direct node's group keys are among its inputs; a same-frame derivative
    (``op.frame``) is in its frame's table; a run-level derivative is not in a screened table."""
    want = set(keys)
    out = set()
    for name, nd in plan.table.nodes.items():
        if nd.family not in k.SCREEN_RESULT_FAMILIES:
            continue
        op = nd.params.get("op")
        if op is not None and hasattr(op, "frame"):
            grouped = op.frame.grouped if op.frame is not None else ()
        else:
            grouped = nd.inputs
        if want & set(grouped):
            out.add(name)
    return out


def _blank(df: pd.DataFrame, rows: np.ndarray, cols: Sequence[str]) -> None:
    """NaN into ``df.loc[rows, cols]`` with pandas 1.1.5's upcasts (integers to float64, booleans to object)."""
    for c in cols:
        s = df[c]
        if s.dtype.kind in "iu":
            s = s.astype("float64")
        elif s.dtype.kind == "b":
            s = s.astype(object)
        else:
            s = s.copy()
        s[rows] = np.nan
        df[c] = s


def screen_first_run(df: pd.DataFrame, first_run: np.ndarray, keys: Sequence[str], columns: Collection[str]) -> None:
    """V033b: legacy line 400 (keys to NaN on ``ru_first_runnerrun == 1`` rows) and its effect on the joins (the
    ``columns`` of screened result tables come back NaN on those rows). In place; no-op when no row is a first run."""
    if not first_run.any():
        return
    _blank(df, first_run, [c for c in keys if c in df.columns])
    _blank(df, first_run, [c for c in df.columns if c in columns])


def result_table_columns(plan, columns: Collection[str]) -> list[str]:
    """V033b: the ``columns`` legacy holds in its result-table lists (``RESULT_TABLE_FAMILIES``), not in the period
    frame: every node of those families except historic run-level derivatives (other than the order-4 ``minus``)."""
    nodes = plan.table.nodes
    out = []
    for c in columns:
        nd = nodes.get(c)
        if nd is None or nd.family not in k.RESULT_TABLE_FAMILIES:
            continue
        op = nd.params.get("op")
        if (nd.family == "historic" and op is not None and getattr(op, "level", None) == "run"
                and getattr(op, "kind", None) not in k.HISTORIC_RUN_LEVEL_TABLE_KINDS):
            continue
        out.append(c)
    return out


def optimise_result_tables(df: pd.DataFrame, plan, retain_empty_columns: bool = False) -> pd.DataFrame:
    """V033b: legacy's in-place ``OptimiseDataFrames`` on the result lists of a pickled month (Service 250-257, V173):
    float64 -> float32, integral 0/1 and 0..255 no-NaN columns -> uint8, all-null columns dropped (unless
    ``retain_empty_columns``). Applied per column on the frame's result-table columns (each rule is per column; a
    table's all-null column is all-null on every run that joins it). The period-frame columns are not cast (legacy
    pickles a copy of the period frame)."""
    from varlablegacy.legacy.kernels.dtypes import optimise_dataframe

    cols = result_table_columns(plan, df.columns)
    if not cols:
        return df
    opt = optimise_dataframe(df[cols], retain_empty_columns=retain_empty_columns, index_fields=())
    rest = [c for c in df.columns if c not in set(cols)]
    return pd.concat([df[rest], opt], axis=1)


def assemble_historic_period(batch: BatchFrame, plan, ctx, period: tuple[date, date], info: Sequence[str],
                             model: Sequence[str], var_records=None, update_cell_targets: Collection[str] = (),
                             write_variable_list: bool = False, optimise_results: bool = False,
                             retain_empty_columns: bool = False) -> tuple[pd.DataFrame, list[tuple[str, bool]] | None]:
    """V033b: ``PrepareDataFrameToReturn(..., screenFirstRunElements=True)`` for one historic month (Service 392-440).

    ``optimise_results``: the month's results were pickled (legacy ``useGlobalBinaries``), so its result-table columns
    carry the V173 casts (:func:`optimise_result_tables`). Order as legacy: screening, (joins: already batch columns), the variable list (``write_variable_list``: last month
    when the run ends on a month end; returned, not written, S4), the column drop, the ``t_varrecords`` merges, the
    missing columns (float32 NaN, error log). No window cut here (the caller cuts the concatenation)."""
    from varlablegacy.legacy.plan.var_records import attach_var_records

    keys = screened_keys()
    if optimise_results:
        whole = optimise_result_tables(batch.to_frame(list(batch.columns)), plan, retain_empty_columns)
        batch = BatchFrame(whole)
    kept, _ = output_columns(batch.columns, info, model)
    variables = variable_list(batch.columns, update_cell_targets) if write_variable_list else None
    df = batch.to_frame(kept)
    first = batch.column(k.FIRST_RUN_COLUMN).to_numpy() == 1 if k.FIRST_RUN_COLUMN in batch.columns else None
    if first is not None:
        screen_first_run(df, first, keys, screened_columns(plan, keys))
    requested = [] if not model else list(info) + list(model)
    if var_records is not None and any(x.startswith(k.VAR_RECORDS_PREFIX) for x in requested):
        df = attach_var_records(df, ctx, period[0], period[1], requested, var_records)
    missing = [] if not model else sorted(set(requested).difference(df.columns))
    if missing:
        log.debug("PrepareDataFrameToReturn: missing cols requested %s", missing)
        log.error(k.OUTPUT_MISSING_LOG.format(n=len(missing)))
        nan = pd.DataFrame(np.full((len(df), len(missing)), np.nan, dtype=k.OUTPUT_MISSING_DTYPE),
                           index=df.index, columns=missing)
        df = pd.concat([df, nan], axis=1)
    return df, variables

