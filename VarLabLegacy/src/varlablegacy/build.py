"""V4: the legacy variables over the whole DBLab history -> outputs/varlablegacy.duckdb (VarLab's store layout).

Per calendar month, as legacy's historic path (`legacy.api.historic`) runs it:
  1. pass A ('off' prices): the month's stage-1 frame from DBLab, the plan for the 818 UK variables plus what stage 12
     rolls forward, `run_period` on the carried state, legacy's output assembly (first-run screening, V173 casts),
     then the state rolled forward in memory for the next month;
  2. pass B (prices at the decision lead): the same month with each race's own snapshot at `lead_s`; only the
     current-race price variables are taken from it (`current_race_price_variables`). They depend on the race's own
     prices only; every other variable comes from pass A, where a race's 'off' prices reach only later days'
     aggregates (DECISIONS 2026-12-14, gate V3a 1(a)).
Rows: DBLab race runs (docs/MAPPING.md section 2); key (source, race_id, runner_id) = ('dblab_gbgb', race_id, dog_id).
Tables `feat.lg_<family>` (one per legacy family), `feat.catalog`, `feat.skipped` (varlablegacy.store).
"""
import re
import tempfile
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta
import warnings

with warnings.catch_warnings():
    # The copied code was checked under legacy object-string semantics (Cyber set this for every run); the ratings
    # pool passes the option on to its workers (legacy.plan.ratings_pool.INHERITED_PANDAS_OPTIONS).
    warnings.simplefilter("ignore")
    pd.set_option("future.infer_string", False)

from . import store  # noqa: E402
from .dblab_input import DBLabReader
from .legacy import api
from .legacy.adapters.parquet_store import ParquetStateStore
from .legacy.context import Country, RunContext, RunMode, Sport
from .legacy.families.inputs import Period, UpdateCellSource
from .legacy.plan.output import assemble_historic_period, index_request
from .legacy.plan.planner import PlanCache, closure_nodes
from .legacy.plan.roll_forward import carry_state, roll_request
from .legacy.plan.runner import run_period
from .legacy.runconfig import Config

SOURCE = "dblab_gbgb"
FIRST_MONTH = date(2014, 1, 1)          # DBLab's GBGB data starts 2014-01-06; legacy state starts empty there
PRICE_INPUTS = ("ra_exc_", "ru_exc_")
# families whose nodes aggregate earlier days (a variable that uses one of them is not a current-race variable)
# (first_run is not one: it reads only whether the runner ran before, never an earlier race's prices)
HISTORY_FAMILIES = ("historic", "competitor", "head_to_head", "delta", "days_since", "run_ratings", "matchup_ratings",
                    "gpr_ratings")


def context(day):
    return RunContext(Country.UK, Sport.GreyhoundRacing, RunMode.STATIC, day, is_post_race=True)


def months(first, last):
    m = first.replace(day=1)
    while m <= last:
        yield m, min(m + relativedelta(months=1) - timedelta(days=1), last)
        m += relativedelta(months=1)


def current_race_price_variables(plan, variables):
    """Variables that read price inputs but no earlier day: they are built from the race's own prices only."""
    out = []
    for v in variables:
        if v not in plan.table.nodes:
            continue
        nodes = closure_nodes(plan.table, [v])
        prices = any(n.family == "inputs" and n.name.startswith(PRICE_INPUTS) for n in nodes)
        history = any(n.family.startswith(HISTORY_FAMILIES) for n in nodes)
        if prices and not history:
            out.append(v)
    return out


def _table_of(family):
    return "lg_" + re.sub(r"[^a-z0-9]+", "_", family.lower()).strip("_")


class Builder:
    def __init__(self, con, lead_s=60, log=print):
        self.con, self.lead_s, self.log = con, lead_s, log
        self.registry = api.default_registry()
        self.cache = PlanCache()
        self.reader_off = DBLabReader(con)
        self.reader_lead = DBLabReader(con, price_lead=lead_s)
        self.layout = None            # {table: [variables]} fixed by the first month
        self.writers = {}

    def _period(self, ctx, cfg, start, end, reader, request, state, extend):
        frame = UpdateCellSource(reader, ctx, cfg).months(start, end)
        return run_period(self.registry, self.cache, ctx, cfg, Period(start, end, "walk", start - end), frame,
                          request, state, batch_rows=True, extend_request=extend)

    def month(self, start, end, state):
        ctx = context(end)
        cfg = Config(ctx)
        variables = list(cfg.variable_list)

        def extend(plan):
            return index_request(plan) + roll_request(plan, variables, ctx)

        a = self._period(ctx, cfg, start, end, self.reader_off, tuple(variables), state, extend)
        cur = current_race_price_variables(a.plan, variables)
        if cur:
            b = self._period(ctx, cfg, start, end, self.reader_lead, tuple(cur), state, None)
            for key in ("ra_race_id", "rn_dog_id"):
                if not np.array_equal(a.batch.column(key).to_numpy(), b.batch.column(key).to_numpy()):
                    raise RuntimeError(f"{start:%Y-%m}: pass B rows differ from pass A ({key})")
            a.batch.add({v: b.batch.column(v) for v in cur if v in b.batch})
        df, _ = assemble_historic_period(a.batch, a.plan, ctx, (start, end), [], variables, None,
                                         set(cfg.update_cell_mapping.values()), optimise_results=True,
                                         retain_empty_columns=cfg.retain_empty_columns)
        new_state = carry_state(a, state, self.registry, ctx, final=False, store=None)
        families = {v: a.plan.table.nodes[v].family for v in variables if v in a.plan.table.nodes}
        return df, variables, families, cur, new_state

    def write(self, df, variables, families):
        if self.layout is None:
            self.layout = {}
            for v in variables:
                self.layout.setdefault(_table_of(families.get(v, "unknown")), []).append(v)
        ids = {"source": np.array([SOURCE] * len(df), dtype=object),
               "race_id": df["ra_race_id"].to_numpy(dtype=np.int64),
               "runner_id": df["rn_dog_id"].to_numpy(dtype=np.int64)}
        for tbl, cols in self.layout.items():
            w = self.writers.setdefault(tbl, store.TableWriter(self.con, tbl))
            w.write(ids, {c: (df[c].to_numpy(dtype=np.float32) if c in df else np.full(len(df), np.nan, np.float32))
                          for c in cols})

    def run(self, first=FIRST_MONTH, last=None):
        last = last or self.con.execute("SELECT data_to FROM src.model.contract").fetchone()[0]
        t_all = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            state = ParquetStateStore(root=tmp).load(context(first), first, intramonth=False)   # empty
            cur_all, fam_all = set(), {}
            for start, end in months(first, last):
                t = time.time()
                df, variables, families, cur, state = self.month(start, end, state)
                self.write(df, variables, families)
                cur_all |= set(cur)
                fam_all.update(families)
                self.log(f"{start:%Y-%m}: {len(df):,} runs, {len(cur)} current-race price variables, "
                         f"{time.time() - t:,.0f}s (total {time.time() - t_all:,.0f}s)")
        self.catalog(fam_all, cur_all)
        return time.time() - t_all

    def catalog(self, families, current):
        for tbl, cols in self.layout.items():
            entries = [catalog_entry(v, families.get(v, "unknown"), v in current) for v in cols]
            store.record(self.con, tbl, entries, source=SOURCE)


_RW = re.compile(r"^(?P<label>h[a-z]*)_rw(?P<hl>\d+)_(?P<agg>sum|mea|max|min|cou|runrate|matchuprate|gpr\w*)_(?P<m>.+)$")


def catalog_entry(name, family, current_race_price):
    m = _RW.match(name)
    e = {"name": name, "family": f"legacy:{family}", "since_2014": True,
         "capabilities": ("exchange",) if name.find("_exc_") >= 0 else (),
         "description": "legacy variable (Cyber ccc6c99), DBLab-fed"
                        + ("; current race's exchange prices at the decision lead" if current_race_price else "")}
    if m:
        e.update(key=m["label"], agg=m["agg"], measure=m["m"], decay="none" if m["hl"] == "0" else f"{m['hl']}d")
    return e


def build(con, first=FIRST_MONTH, last=None, lead_s=60, log=print):
    """Full rebuild of the legacy feature tables (pass-A state starts empty at `first`)."""
    return Builder(con, lead_s, log).run(first, last)
