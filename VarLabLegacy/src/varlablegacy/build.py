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
import json
import os
import re
import shutil
import time
from datetime import date, datetime, timedelta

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
from .config import OUT_DIR
from .dblab_input import DBLabReader
from .legacy import api
from .legacy import constants as k
from .legacy.adapters.state_store import PriorState
from .legacy.adapters.parquet_store import ParquetStateStore, read_frame, write_frame
from .legacy.context import Country, RunContext, RunMode, Sport
from .legacy.families.inputs import Period, UpdateCellSource
from .legacy.plan.output import assemble_historic_period, index_request
from .legacy.plan.planner import PlanCache, closure_nodes
from .legacy.plan.roll_forward import carry_state, roll_request
from .legacy.plan.runner import run_period
from .legacy.runconfig import Config

SOURCE = "dblab_gbgb"
STATE_DIR = OUT_DIR / "legacy_state"   # the carried state after each month, for --resume (not in git)
KEEP_STATES = 2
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


def materialise(state):
    """The rolled state with its three frames computed now, holding nothing else.

    Without a store, `carry_state` returns loaders that roll each frame on first access; they keep the month's whole
    result (batch, scratch) and the previous state alive, so every month stayed in memory (42 GB and a growing month
    time by 2016). Rolling all three frames now is legacy's own order with a store (`carry_state(store=...)` rolls
    eagerly), and the inputs are the same: the month's result and the prior frames."""
    frames = {k.STATE_ALLTIME: state.all_time, k.STATE_AGGREGATES: state.aggregates,
              k.STATE_COMPETITOR_AGGREGATES: state.competitor_aggregates}
    return PriorState({w: (lambda f=f: f) for w, f in frames.items()}, source=state.source)


def free_memory_gb():
    """Free physical memory of the machine (Windows GlobalMemoryStatusEx), GB; None elsewhere."""
    import ctypes

    class MemStatus(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                              "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]
    try:
        m = MemStatus()
        m.dwLength = ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return m.ullAvailPhys / 2**30
    except (AttributeError, OSError):
        return None


def empty_state(first):
    """Legacy's empty state (no saved months): an empty store loads the defaults."""
    os.makedirs(STATE_DIR, exist_ok=True)
    return ParquetStateStore(root=str(STATE_DIR / "_empty")).load(context(first), first, intramonth=False)


def save_state(start, end, state, info):
    """The month's carried state, frame by frame (parquet_store's lossless frame format), then `done.json` last as
    the commit marker. Keeps the newest KEEP_STATES months."""
    d = STATE_DIR / f"{start:%Y-%m}"
    shutil.rmtree(d, ignore_errors=True)
    comp = state.competitor_aggregates
    write_frame(str(d / "all_time.parquet"), state.all_time, {"content": "all_time"})
    write_frame(str(d / "aggregates.parquet"), state.aggregates, {"content": "aggregates"})
    for i, f in enumerate(comp):
        write_frame(str(d / f"competitor.{i}.parquet"), f, {"content": "competitor", "i": i})
    with open(d / "done.json", "w", encoding="utf-8", newline="") as fh:
        json.dump({"start": str(start), "end": str(end), "n_competitor": len(comp), **info}, fh)
    saved = sorted(p for p in STATE_DIR.iterdir() if p.is_dir() and (p / "done.json").exists() and p.name[0] != "_")
    for p in saved[:-KEEP_STATES]:
        shutil.rmtree(p, ignore_errors=True)


def load_state(end=None):
    """(end of month, PriorState, info) of the newest committed month (or of the month ending `end`);
    (None, None, None) if there is none."""
    saved = sorted(p for p in STATE_DIR.iterdir() if p.is_dir() and (p / "done.json").exists()
                   and p.name[0] != "_") if STATE_DIR.exists() else []
    if end is not None:
        saved = [p for p in saved if p.name == f"{end:%Y-%m}"]
    if not saved:
        return None, None, None
    d = saved[-1]
    info = json.loads((d / "done.json").read_text(encoding="utf-8"))
    frames = {k.STATE_ALLTIME: read_frame(str(d / "all_time.parquet")),
              k.STATE_AGGREGATES: read_frame(str(d / "aggregates.parquet")),
              k.STATE_COMPETITOR_AGGREGATES: [read_frame(str(d / f"competitor.{i}.parquet"))
                                              for i in range(info["n_competitor"])]}
    state = PriorState({w: (lambda f=f: f) for w, f in frames.items()}, source=f"saved {d.name}")
    return date.fromisoformat(info["end"]), state, info


def _table_of(family):
    return "lg_" + re.sub(r"[^a-z0-9]+", "_", family.lower()).strip("_")


class Builder:
    def __init__(self, con, lead_s=60, log=print):
        self.con, self.lead_s, self.log = con, lead_s, log
        self.registry = api.default_registry()
        self.cache = PlanCache()
        # screen=True: the data-quality screens (qa.flag, qa.market from build-canon) must be in place (store 0.2)
        self.reader_off = DBLabReader(con, screen=True)
        self.reader_lead = DBLabReader(con, price_lead=lead_s, screen=True)
        self.layout = None            # {table: [variables]} fixed by the first month
        self.writers = {}

    def _period(self, ctx, cfg, start, end, reader, request, state, extend):
        frame = UpdateCellSource(reader, ctx, cfg).months(start, end)
        r = run_period(self.registry, self.cache, ctx, cfg, Period(start, end, "walk", start - end), frame,
                       request, state, batch_rows=True, extend_request=extend)
        getattr(self, "timings", []).append(r.timings)
        return r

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
        new_state = materialise(carry_state(a, state, self.registry, ctx, final=False, store=None))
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

    def run(self, first=FIRST_MONTH, last=None, resume=False, stop_at=None, min_free_gb=None):
        """Months `first`..`last`; with `resume`, from the month after the last saved state (rows of later months are
        deleted first). With `stop_at` (a datetime), no month starts that would end after it (estimate: 1.25 x the
        last month). Returns True when the build reached `last` (catalog written), False when it stopped early."""
        last = last or self.con.execute("SELECT data_to FROM src.model.contract").fetchone()[0]
        t_all = time.time()
        cur_all, fam_all = set(), {}
        if resume:
            done, state, info = load_state()
            if done is None:
                raise RuntimeError(f"--resume: no saved state in {STATE_DIR}")
            first = done + timedelta(days=1)
            self.layout = info["layout"]
            cur_all, fam_all = set(info["current"]), info["families"]
            for tbl in self.layout:
                self.con.execute(f"DELETE FROM {store.SCHEMA}.{tbl} WHERE race_id IN "
                                 "(SELECT race_id FROM canon.event WHERE race_date >= ?)", [first])
                w = store.TableWriter(self.con, tbl)
                w.started = True
                self.writers[tbl] = w
            self.log(f"resume from {first:%Y-%m} (state as of {done})")
        else:
            shutil.rmtree(STATE_DIR, ignore_errors=True)
            state = empty_state(first)
        last_t = None
        for start, end in months(first, last):
            if stop_at is not None and last_t is not None and datetime.now() + timedelta(seconds=1.25 * last_t) > stop_at:
                self.log(f"stop: {start:%Y-%m} would end after {stop_at:%H:%M}; continue with --resume")
                return False
            t = time.time()
            self.timings = []
            df, variables, families, cur, state = self.month(start, end, state)
            self.write(df, variables, families)
            cur_all |= set(cur)
            fam_all.update(families)
            save_state(start, end, state, {"layout": self.layout, "current": sorted(cur_all), "families": fam_all})
            state = load_state(end)[1]          # a continuous run reads the same saved state a resumed run would
            last_t = time.time() - t
            top = sorted(self.timings[0].items(), key=lambda x: -x[1])[:3] if self.timings else []
            free = free_memory_gb()
            self.log(f"{start:%Y-%m}: {len(df):,} runs, {len(cur)} current-race price variables, "
                     f"{last_t:,.0f}s (total {time.time() - t_all:,.0f}s); slowest "
                     + ", ".join(f"{n} {v:.0f}s" for n, v in top)
                     + (f"; free memory {free:.1f} GB" if free is not None else ""))
            if min_free_gb is not None and free is not None and free < min_free_gb and end < last:
                self.log(f"pause: free memory {free:.1f} GB < {min_free_gb} GB after {start:%Y-%m}; "
                         "continue with --resume")
                return False
        self.catalog(fam_all, cur_all)
        return True

    def catalog(self, families, current):
        # tables of an earlier layout (a trial run) are not part of this build
        for (tbl,) in self.con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = ? "
                                       "AND table_name LIKE 'lg\\_%' ESCAPE '\\'", [store.SCHEMA]).fetchall():
            if tbl not in self.layout:
                self.con.execute(f"DROP TABLE {store.SCHEMA}.{tbl}")
                self.con.execute(f"DELETE FROM {store.SCHEMA}.catalog WHERE tbl = ?", [tbl])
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


def build(con, first=FIRST_MONTH, last=None, lead_s=60, log=print, resume=False, stop_at=None, min_free_gb=None):
    """Full rebuild of the legacy feature tables (pass-A state starts empty at `first`), or `resume` from the last
    saved month; stops before `stop_at`. True when complete."""
    return Builder(con, lead_s, log).run(first, last, resume, stop_at, min_free_gb)
