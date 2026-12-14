"""As-at harness for the legacy build (V4; VarLab's rules, docs/DECISIONS.md).

For a target day D in month M, the variables of D's runs are computed twice from the same state (carried from
`warm_months` earlier months):
  full:      M's rows up to the month end, as the build sees them;
  truncated: rows of days before D, plus D's rows with every post-race input blanked (position, run time, away time,
             the 12 comment flags, and the 'off' prices); nothing after D.
Pass A (the 'off' frame) must give identical values for every variable except the current-race price variables;
those come from pass B (each race's own prices at the decision lead), checked the same way with the lead prices kept.
Control: `ru_nfp` (the run's own finishing result, not a feature) must differ, which shows a leak would be caught.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import build
from .dblab_input import FLAGS
from .market import LEGACY_PRICE_COLUMNS
from .legacy.families.inputs import Period, UpdateCellSource
from .legacy.plan.output import assemble_historic_period, index_request
from .legacy.plan.roll_forward import carry_state, roll_request
from .legacy.plan.runner import run_period
from .legacy.runconfig import Config
from .legacy.adapters.parquet_store import ParquetStateStore

POST_RACE = ("ru_position", "ru_run_time", "ru_sectional") + tuple(FLAGS)
CONTROL = "ru_nfp"


class _Truncated:
    """A reader restricted to days <= day, with day's post-race inputs blanked (`blank`)."""

    def __init__(self, base, day, blank):
        self.base, self.day, self.blank = base, day, blank

    def update_cell(self, start, end):
        df = self.base.update_cell(start, min(end, self.day))
        d = df.meetingDate.dt.date
        df = df[d <= self.day].copy()
        today = (df.meetingDate.dt.date == self.day).to_numpy()
        for c in self.blank:
            if c in df:
                df.loc[today, c] = np.nan
        return df


@dataclass
class Result:
    day: date
    runs: int = 0
    checked: dict = field(default_factory=dict)      # pass -> number of variables compared
    mismatches: dict = field(default_factory=dict)   # variable -> runs differing
    control_differs: bool = False


def _run(b, ctx, cfg, start, end, reader, request, state, extend=None):
    frame = UpdateCellSource(reader, ctx, cfg).months(start, end)
    return run_period(b.registry, b.cache, ctx, cfg, Period(start, end, "walk", start - end), frame, request, state,
                      batch_rows=True, extend_request=extend)


def _day_rows(res, ctx, cfg, day, variables):
    df, _ = assemble_historic_period(res.batch, res.plan, ctx, (res.period.start, res.period.end), [], variables, None,
                                     set(cfg.update_cell_mapping.values()), optimise_results=True,
                                     retain_empty_columns=cfg.retain_empty_columns)
    did = (day - date(1899, 12, 30)).days
    df = df[df["me_race_date_id"].astype(float) == did]
    return df.set_index(["ra_race_id", "rn_dog_id"]).sort_index()


def check(con, day, warm_months=1, lead_s=60, log=print):
    """Harness for one target day. Returns a Result; `mismatches` must be empty and `control_differs` True."""
    b = build.Builder(con, lead_s, log=lambda *a: None)
    start = day.replace(day=1)
    end = (start + pd.offsets.MonthEnd(0)).date()
    first = (pd.Timestamp(start) - pd.DateOffset(months=warm_months)).date()
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        state = ParquetStateStore(root=tmp).load(build.context(first), first, intramonth=False)
        for s, e in build.months(first, start - timedelta(days=1)):
            _, _, _, _, state = b.month(s, e, state)
        ctx = build.context(end)
        cfg = Config(ctx)
        variables = list(cfg.variable_list)
        want = variables + [CONTROL]

        def extend(plan):
            return index_request(plan) + roll_request(plan, variables, ctx)

        out = Result(day)
        full = _run(b, ctx, cfg, start, end, b.reader_off, tuple(want), state, extend)
        cur = set(build.current_race_price_variables(full.plan, variables))
        trunc = _run(b, ctx, cfg, start, day, _Truncated(b.reader_off, day, POST_RACE + tuple(LEGACY_PRICE_COLUMNS)),
                     tuple(want), state, extend)
        f, t = _day_rows(full, ctx, cfg, day, want), _day_rows(trunc, ctx, cfg, day, want)
        if not f.index.equals(t.index):
            raise RuntimeError(f"{day}: runs differ between full and truncated")
        out.runs = len(f)
        compare = [v for v in variables if v not in cur and v in f and v in t]
        out.checked["A"] = len(compare)
        for v in compare:
            x, y = f[v].to_numpy(dtype=float), t[v].to_numpy(dtype=float)
            n = int((~np.isclose(x, y, rtol=0, atol=0, equal_nan=True)).sum())
            if n:
                out.mismatches[v] = n
        out.control_differs = not np.allclose(f[CONTROL].to_numpy(dtype=float), t[CONTROL].to_numpy(dtype=float),
                                              equal_nan=True)
        if cur:
            fb = _run(b, ctx, cfg, start, end, b.reader_lead, tuple(cur), state)
            tb = _run(b, ctx, cfg, start, day, _Truncated(b.reader_lead, day, POST_RACE), tuple(cur), state)
            f2, t2 = _day_rows(fb, ctx, cfg, day, sorted(cur)), _day_rows(tb, ctx, cfg, day, sorted(cur))
            out.checked["B"] = len(cur)
            for v in cur:
                if v in f2 and v in t2:
                    n = int((~np.isclose(f2[v].to_numpy(dtype=float), t2[v].to_numpy(dtype=float), rtol=0, atol=0,
                                         equal_nan=True)).sum())
                    if n:
                        out.mismatches[v] = n
        log(f"{day}: {out.runs} runs; compared {out.checked}; mismatches {len(out.mismatches)}; "
            f"control {CONTROL} differs: {out.control_differs}")
        return out
