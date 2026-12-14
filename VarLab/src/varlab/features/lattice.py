"""Data-driven choice of crosses and their depth (docs/FEATURE_FRAMEWORK.md 2a), on the selection years only.

The lattice. A node is an anchor entity (runner, trainer, owner, sire, dam) crossed with a set of context dimensions
(track, distance, grade, trap), or a pure context cross. Its depth is the number of dimensions. Its parents are the
nodes one dimension shorter: runner x track x trap has parents runner x track, runner x trap and track x trap.

Stage 1, level by level (depth 1, 2, ... up to MAX_DEPTH, raised by one while a node at the ceiling still passes).
An anchor node is built only if all its anchor parents were kept (pure context nodes are always built). It is kept
only if it passes all three checks:
  - support: share of target runners with any as-at history in the cell (SUPPORT_SHARE) and the median decayed count
    of those that have some (SUPPORT_N), undecayed (runs);
  - variation: method-of-moments random-effects variance of the cells' raw means about the shrink parent's value,
    tau2 = mean(d^2 - s^2 / n), as a ratio to the within-cell run variance s^2 (VAR_RATIO, best measure);
  - added value: within-race conditional logit, all parents' features plus the node's against the parents' alone,
    LL gain per race net of in-sample optimism (columns / 2 races), at least MIN_ADDED.
Connection anchors (trainer, owner, sire, dam) use other dogs' runs only: the target dog's own runs are taken out of
every cell, so a connection cross is not the dog's own form again; and their added-value base also holds the fitted
linear predictor of the kept runner nodes (runner_eta), so a connection cross must add beyond the dog's own form.
Each node's value is its own decayed mean shrunk toward its shrink parent (pseudo-count SHRINK_K), as in E1; the shrink
parent drops the most specific dimension first (SHRINK_DROP).

Stage 2, on the kept nodes: every measure at the full half-life set (DECAYS2; connections DECAYS2_CONN, days only); per node x measure the best decay by
one-feature gain, plus the next best if it adds MIN_ADDED net over it. The chosen set is written to cross_set.py.

Targets: every race entry (ran, dnf, disqualified) of the selection-year races with one winner. History: all runs
before 2020 (the kernels keep each value as-at its race day).
"""
import datetime as dt
import itertools
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import report, store
from ..engine import kernels as K
from . import e1

ANCHORS = {"rnr": "runner_id", "trn": "trainer_id", "own": "owner_id", "sir": "sire_id", "dam": "dam_id"}
ANCHOR_CAPS = {"trn": "conn.trainer", "own": "conn.owner", "sir": "conn.sire", "dam": "conn.dam"}
CONTEXT = {"trk": "venue_id", "dst": "distance_m", "grd": "grade_raw", "trp": "start_pos"}   # name order
CONTEXT_CAPS = {"trp": "start"}
SHRINK_DROP = ("trp", "grd", "dst", "trk")        # the shrink parent drops the first of these present
MEASURES = ("nfp", "win", "time_rel", "speed_par", "early_rel")
DECAYS1 = {"rnr": ("hl365d", "hl4r", "all")}       # stage 1; others use DECAYS1_DEFAULT
DECAYS1_DEFAULT = ("hl120d", "hl365d", "all")
LONG = "all"            # support and variation checks: undecayed, so the count is runs and sd^2 / n is exact
DECAYS2 = ("hl14d", "hl30d", "hl60d", "hl120d", "hl365d", "hl730d", "all", "hl2r", "hl4r", "hl8r")
DECAYS2_CONN = tuple(d for d in DECAYS2 if not d.endswith("r"))   # connections: days only (other dogs' runs)
MAX_DEPTH = 4
SUPPORT_SHARE, SUPPORT_N, VAR_RATIO, MIN_ADDED = 0.10, 1.0, 0.005, 0.0003
SHRINK_K = e1.SHRINK_K
MANUAL_KEEP = {"trn_trk": "the human, 2026-12-14: adds +0.0005 beyond the dog's form, fails variation narrowly"}
CHUNKS = 4
HIST_TO = "2020-01-01"
OUT = Path(__file__).with_name("cross_set.py")

EXTRA_DECAYS = {"hl730d": e1.Decay("hl730d", 730), "hl2r": e1.Decay("hl2r", runs=2), "hl8r": e1.Decay("hl8r", runs=8)}


def decay(name):
    return e1.DECAYS.get(name) or EXTRA_DECAYS[name]


# ---- the lattice ----

@dataclass(frozen=True)
class Node:
    anchor: str | None
    ctx: frozenset

    @property
    def name(self):
        parts = ([self.anchor] if self.anchor else []) + [c for c in CONTEXT if c in self.ctx]
        return "_".join(parts)

    @property
    def depth(self):
        return len(self.ctx) + (1 if self.anchor else 0)

    @property
    def cols(self):
        return tuple(([ANCHORS[self.anchor]] if self.anchor else []) + [CONTEXT[c] for c in CONTEXT if c in self.ctx])

    def caps(self):
        return {CONTEXT_CAPS[c] for c in self.ctx if c in CONTEXT_CAPS} | (
            {ANCHOR_CAPS[self.anchor]} if self.anchor in ANCHOR_CAPS else set())

    def shrink_parent(self):
        """The node this one is shrunk toward: drop the most specific context; None = the fixed prior."""
        for c in SHRINK_DROP:
            if c in self.ctx:
                p = Node(self.anchor, self.ctx - {c})
                return p if p.depth > 0 else None
        return None

    def parents(self):
        """All nodes one dimension shorter (the anchor dropped gives the pure context cross)."""
        out = [Node(self.anchor, self.ctx - {c}) for c in CONTEXT if c in self.ctx]
        if self.anchor and self.ctx:
            out.append(Node(None, self.ctx))
        return [p for p in out if p.depth > 0]


def lattice(anchors=tuple(ANCHORS), max_depth=MAX_DEPTH + 1):
    """Every node up to max_depth: anchors x context subsets, and pure context crosses."""
    out = []
    for r in range(0, len(CONTEXT) + 1):
        for s in itertools.combinations(CONTEXT, r):
            for a in (None,) + tuple(anchors):
                n = Node(a, frozenset(s))
                if 0 < n.depth <= max_depth:
                    out.append(n)
    return sorted(out, key=lambda n: (n.depth, n.anchor or "", n.name))


# ---- checks (pure) ----

def raw_mean(mean, w, prior, k=SHRINK_K):
    """Undo the shrinkage: the cell's own decayed mean (NaN where it has no weight)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(w > 0, (mean * (w + k) - k * prior) / w, np.nan)


def variation(raw, prior, sd, w, min_w=2.0):
    """Method of moments: tau2 = mean((raw - prior)^2 - sd^2 / w) over targets with w >= min_w (and an sd), and the
    ratio tau2 / mean(sd^2). Returns (tau2, ratio, rows used)."""
    ok = (w >= min_w) & ~np.isnan(raw) & ~np.isnan(sd) & ~np.isnan(prior)
    if ok.sum() < 50:
        return np.nan, np.nan, int(ok.sum())
    d2 = (raw[ok] - prior[ok]) ** 2
    s2 = sd[ok].astype(np.float64) ** 2
    tau2 = float(np.mean(d2 - s2 / w[ok]))
    s2m = float(np.mean(s2))
    return tau2, (tau2 / s2m if s2m > 0 else np.nan), int(ok.sum())


def support(w):
    """(share of targets with any history in the cell, median decayed count of those with some)."""
    has = w > 0
    return float(has.mean()), (float(np.median(w[has])) if has.any() else 0.0)


def standardise(v):
    v = np.asarray(v, np.float64)
    ok = ~np.isnan(v)
    if not ok.any():
        return np.zeros_like(v)
    sd = v[ok].std()
    return np.where(ok, (v - v[ok].mean()) / (sd if sd > 0 else 1.0), 0.0)


def added_value(base, child, won, starts):
    """(gross, net) LL gain per race of base + child columns over base alone; net subtracts child columns / 2 races."""
    n_r = len(starts)
    ll_b = report.clogit(base, won, starts)[1] if base.shape[1] else 0.0
    ll_c = report.clogit(np.column_stack([base, child]) if base.shape[1] else child, won, starts)[1]
    gross = ll_c - ll_b
    return gross, gross - child.shape[1] / (2 * n_r)


# ---- data ----

def _targets(con, events="canon.event"):
    """Race entries of selection-year races with exactly one winner, in race order, with the won flag."""
    sel = f"race_date BETWEEN DATE '{store.SELECTION[0]}' AND DATE '{store.SELECTION[1]}'"
    con.execute(f"""CREATE OR REPLACE TEMP TABLE _lat_tgt AS
        WITH r AS (SELECT race_id FROM {events} WHERE {sel} AND race_kind = 'race' AND race_status = 'resulted'
                   GROUP BY 1 HAVING count(*) FILTER (WHERE entry_status = 'ran' AND finish_pos = 1) = 1
                      AND count(*) FILTER (WHERE entry_status IN ('ran', 'dnf', 'disqualified')) >= 2)
        SELECT row_number() OVER (ORDER BY e.race_id, e.runner_id) - 1 AS tix, e.race_id, e.runner_id,
               (e.race_date - {e1.DAY0})::INTEGER AS day, (e.entry_status = 'ran' AND e.finish_pos = 1)::INT AS won,
               {', '.join(sorted((set(ANCHORS.values()) | set(CONTEXT.values())) - {'runner_id'}))}
        FROM {events} e JOIN r USING (race_id)
        WHERE e.entry_status IN ('ran', 'dnf', 'disqualified') AND e.race_kind = 'race'""")
    d = con.execute("SELECT race_id, won FROM _lat_tgt ORDER BY tix").fetchnumpy()
    rid = np.asarray(d["race_id"])
    starts = np.flatnonzero(np.r_[True, rid[1:] != rid[:-1]])
    return np.asarray(d["won"], np.float64), starts


def _hist_sql(runs, events, hist_to=None):
    to = f" AND m.race_date < DATE '{hist_to}'" if hist_to else ""
    return f"""(SELECT m.*, e.trainer_id, e.sire_id, e.dam_id, e.owner_id
                FROM {runs} m JOIN {events} e USING (race_id, runner_id)
                WHERE m.race_kind = 'race'{to})"""


def _raw_sums(h, t, kh, kt, hv, hl_days, hl_runs, nm):
    """Unshrunk decayed sums (X, W, X2) per target for one key: the kernel with pseudo-count 0."""
    nt, nd = len(t["day"]), len(hl_days)
    ev = K.stream(e1._num(h[kh]).astype(np.int64), h["day"].astype(np.int64), h["event_seq"].astype(np.int64),
                  e1._num(t[kt]).astype(np.int64), t["day"].astype(np.int64))
    om = np.empty((nt, nd, nm), np.float32)
    ow, osd = np.empty_like(om), np.empty_like(om)
    K.decayed(*ev, hv, hl_days, hl_runs, np.zeros((nt, nd, nm), np.float32), 0.0, om, ow, osd)
    w = ow.astype(np.float64)
    mu = np.where(w > 0, np.nan_to_num(om.astype(np.float64)), 0.0)
    sd = np.nan_to_num(osd.astype(np.float64))
    return mu * w, w, w * (sd * sd + mu * mu)


def others(all_sums, self_sums, prior, k=SHRINK_K):
    """(mean shrunk to prior, w, sd) of a cell's runs by other dogs: the target dog's own sums taken out."""
    X, W, X2 = (a - b for a, b in zip(all_sums, self_sums))
    W = np.where(W > 1e-6, W, 0.0)
    X = np.where(W > 0, X, 0.0)
    mean = (X + k * prior) / (W + k)
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = np.where(W > 0, X / W, 0.0)
        sd = np.where(W >= 2, np.sqrt(np.maximum(X2 / np.where(W > 0, W, 1) - mu * mu, 0.0)), np.nan)
    return mean.astype(np.float32), W.astype(np.float32), sd.astype(np.float32)


def compute_nodes(con, nodes, decays, measures=MEASURES, runs="meas.feat", events="canon.event", log=print,
                  exclude_self=False, tgt="_lat_tgt", hist_to="search"):
    """Values of `nodes` (one anchor or all pure context) for the targets in _lat_tgt. Shrink parents must be in
    `nodes` before their children. Returns {node: (mean, w, sd)} as (n_tgt, n_dec, n_meas) float32 arrays.
    exclude_self: the target dog's own runs are left out of every cell (connections: other dogs' runs only); needs
    decays in days (a decay in runs counts the cell's runs, which the dog's own runs change).
    tgt: a table of targets (tix 0..n-1, day, the key columns); hist_to: history before this date ('search' =
    HIST_TO, None = all; the kernels keep every value as-at its day either way)."""
    hist_to = HIST_TO if hist_to == "search" else hist_to
    anchors = {n.anchor for n in nodes}
    assert len(anchors) == 1, "one anchor per call"
    anchor = anchors.pop()
    nt = con.execute(f"SELECT count(*) FROM {tgt}").fetchone()[0]
    dec = [decay(d) for d in decays]
    hl_days = np.array([d.days for d in dec], np.float64)
    hl_runs = np.array([d.runs for d in dec], np.float64)
    prior0 = np.array([e1.PRIORS[m] for m in measures], np.float32)
    m_sql = ", ".join(f"{e1.MEASURES[m][0]} AS m_{m}" for m in measures)
    k_sql = ", ".join(f"{e1._key_sql(n.cols)} AS k_{n.name}" for n in nodes)
    if exclude_self:
        assert not hl_runs.any(), "exclude_self needs decays in days"
        k_sql += ", " + ", ".join(f"{e1._key_sql(n.cols + ('runner_id',))} AS s_{n.name}" for n in nodes)
    chunks = CHUNKS if anchor else 1
    acol = ANCHORS[anchor] if anchor else None
    res = {n: tuple(np.full((nt, len(dec), len(measures)), np.nan, np.float32) for _ in range(3)) for n in nodes}
    for c in range(chunks):
        where = f"coalesce({acol}, 0) % {chunks} = {c}" if anchor else "TRUE"
        h = e1._fetch(con, f"""SELECT (race_date - {e1.DAY0})::INTEGER AS day, event_seq, {m_sql}, {k_sql}
                               FROM {_hist_sql(runs, events, hist_to)} WHERE {where} ORDER BY event_seq, runner_id""")
        t = e1._fetch(con, f"SELECT tix, day, {k_sql} FROM {tgt} WHERE {where} ORDER BY tix")
        tix = np.asarray(t["tix"], np.int64)
        if len(tix) == 0:
            continue
        hv = np.column_stack([e1._num(h[f"m_{m}"]).astype(np.float64) for m in measures]) if len(h["day"]) else \
            np.zeros((0, len(measures)))
        local = {}
        for n in nodes:
            sp = n.shrink_parent()
            prior = (np.broadcast_to(prior0, (len(tix), len(dec), len(measures))) if sp is None else local[sp][0])
            if exclude_self:
                args = (hv, hl_days, hl_runs, len(measures))
                local[n] = others(_raw_sums(h, t, f"k_{n.name}", f"k_{n.name}", *args),
                                  _raw_sums(h, t, f"s_{n.name}", f"s_{n.name}", *args), prior.astype(np.float64))
                for a, b in zip(res[n], local[n]):
                    a[tix] = b
                continue
            ev = K.stream(e1._num(h[f"k_{n.name}"]).astype(np.int64), h["day"].astype(np.int64),
                          h["event_seq"].astype(np.int64), e1._num(t[f"k_{n.name}"]).astype(np.int64),
                          t["day"].astype(np.int64))
            om = np.empty((len(tix), len(dec), len(measures)), np.float32)
            ow, osd = np.empty_like(om), np.empty_like(om)
            K.decayed(*ev, hv, hl_days, hl_runs, np.ascontiguousarray(prior, np.float32), SHRINK_K, om, ow, osd)
            local[n] = (om, ow, osd)
            for a, b in zip(res[n], local[n]):
                a[tix] = b
    return res


# ---- stage 1 ----

def node_columns(vals, n_dec):
    """Model columns of a node: standardised mean of each measure x decay, plus log(1 + count) at the first decay."""
    mean, w, _ = vals
    cols = [standardise(mean[:, j, i]) for j in range(n_dec) for i in range(mean.shape[2])]
    cols.append(standardise(np.log1p(np.nan_to_num(w[:, 0, 0]))))
    return np.column_stack(cols)


def stage1(con, anchors=tuple(ANCHORS), caps=frozenset(), max_depth=MAX_DEPTH, log=print, runner_nodes=None):
    """Rows (one per node evaluated) with the three checks and kept; the pure context lattice is always built.
    Connection anchors (not the runner) use other dogs' runs only. runner_nodes: names of kept runner nodes; their
    fitted within-race linear predictor joins every connection node's base for the added-value check."""
    won, starts = _targets(con)
    n_r = len(starts)
    log(f"targets: {len(won):,} runners in {n_r:,} races")
    meas = [m for m in MEASURES if not (set(e1.MEASURES[m][1]) - caps)]
    rows = []

    def ok_caps(n):
        return not (n.caps() - caps)

    # pure context crosses: all of them (few cells), the parents of anchor nodes
    eta = None
    if runner_nodes:
        t0 = time.time()
        eta = runner_eta(con, runner_nodes, meas, won, starts)
        log(f"runner base from {len(runner_nodes)} kept runner nodes ({time.time() - t0:,.0f}s)")
    ctx_nodes = [n for n in lattice(()) if ok_caps(n)]
    t0 = time.time()
    ctx_vals = compute_nodes(con, ctx_nodes, DECAYS1_DEFAULT, meas)
    log(f"context lattice: {len(ctx_nodes)} nodes ({time.time() - t0:,.0f}s)")
    for n in ctx_nodes:
        rows.append(_evaluate(n, ctx_vals, ctx_vals, LONG, DECAYS1_DEFAULT, meas, won, starts, built=True))
        rows[-1]["kept"] = True              # built regardless (2a point 3); the checks are reported only
    for a in anchors:
        if a in ANCHOR_CAPS and ANCHOR_CAPS[a] not in caps:
            log(f"{a}: skipped (no {ANCHOR_CAPS[a]})")
            continue
        decs = DECAYS1.get(a, DECAYS1_DEFAULT)
        conn = a != "rnr"
        ctx_d = ctx_vals if decs == DECAYS1_DEFAULT else compute_nodes(con, ctx_nodes, decs, meas)
        cand = [n for n in lattice((a,), max_depth + 1) if n.anchor == a and ok_caps(n)]
        t0 = time.time()
        vals = compute_nodes(con, cand, decs, meas, exclude_self=conn)
        log(f"{a}: {len(cand)} nodes computed ({time.time() - t0:,.0f}s)")
        allv = {**ctx_d, **vals}
        kept = set()
        limit = max_depth
        for depth in range(1, max_depth + 2):
            level = [n for n in cand if n.depth == depth]
            if not level or depth > limit:
                break
            for n in level:
                anc_parents = [p for p in n.parents() if p.anchor == a]
                if any(p not in kept for p in anc_parents):
                    rows.append(dict(node=n.name, anchor=a, depth=n.depth, built=False, kept=False,
                                     note="a parent was not kept"))
                    continue
                r = _evaluate(n, allv, vals, LONG, decs, meas, won, starts, built=True,
                              extra=eta if conn else None)
                r["kept"] = r["pass_support"] and r["pass_variation"] and r["pass_added"]
                if depth == 1:                   # the anchor itself: always kept (the entity's own form)
                    r["kept"] = True
                if n.name in MANUAL_KEEP and not r["kept"]:
                    r["kept"], r["note"] = True, "kept by hand: " + MANUAL_KEEP[n.name]
                rows.append(r)
                if r["kept"]:
                    kept.add(n)
                log(f"  {n.name:<20} share {r['support_share']:.3f} n {r['support_n']:6.1f}  var {r['var_ratio']:.4f}"
                    f"  added {r['added_net']:+.5f}  {'KEPT' if r['kept'] else '-'}")
            if depth == max_depth and any(n in kept for n in level):
                limit = max_depth + 1
                log(f"  {a}: a node at depth {depth} passed: ceiling raised to {limit}")
        del vals, allv
    return rows


def runner_eta(con, names, meas, won, starts):
    """Within-race linear predictor of the kept runner nodes (stage-1 runner decays), standardised: one column that
    stands for the dog's own form in the connection checks."""
    decs = DECAYS1["rnr"]
    nodes = [n for n in lattice(("rnr",)) if n.anchor == "rnr"]
    need = {n for n in nodes if n.name in names}
    for n in list(need):
        p = n.shrink_parent()
        while p is not None:
            need.add(p)
            p = p.shrink_parent()
    vals = compute_nodes(con, sorted(need, key=lambda n: (n.depth, n.name)), decs, meas)
    X = np.column_stack([node_columns(vals[n], len(decs)) for n in sorted(need, key=lambda n: n.name)
                         if n.name in names])
    b, _ = report.clogit(X, won, starts)
    return standardise(X @ b)[:, None]


def _evaluate(n, allv, own, long, decs, meas, won, starts, built, extra=None):
    mean, w, sd = own[n]
    jl = decs.index(long)
    share, med_n = support(w[:, jl, 0])
    sp = n.shrink_parent()
    ratios = {}
    for i, m in enumerate(meas):
        prior = (np.full(len(won), e1.PRIORS[m], np.float32) if sp is None else allv[sp][0][:, jl, i])
        raw = raw_mean(mean[:, jl, i].astype(np.float64), w[:, jl, i].astype(np.float64), prior.astype(np.float64))
        ratios[m] = variation(raw, prior.astype(np.float64), sd[:, jl, i], w[:, jl, i].astype(np.float64))[1]
    best_ratio = np.nanmax(list(ratios.values())) if any(not np.isnan(v) for v in ratios.values()) else np.nan
    parents = n.parents()
    base = (np.column_stack([node_columns(allv[p], len(decs)) for p in parents]) if parents
            else np.zeros((len(won), 0)))
    if extra is not None:
        base = np.column_stack([extra, base])
    child = node_columns(own[n], len(decs))
    gross, net = added_value(base, child, won, starts)
    return dict(node=n.name, anchor=n.anchor or "ctx", depth=n.depth, built=built,
                shrink_parent=sp.name if sp else "prior", parents=" ".join(p.name for p in parents),
                support_share=share, support_n=med_n, var_ratio=float(best_ratio),
                var_by_measure=" ".join(f"{m}={v:.4f}" for m, v in ratios.items()),
                added_gross=gross, added_net=net,
                pass_support=share >= SUPPORT_SHARE and med_n >= SUPPORT_N,
                pass_variation=bool(best_ratio >= VAR_RATIO), pass_added=net >= MIN_ADDED, note="")


# ---- stage 2: half-lives on the kept nodes ----

def stage2(con, kept_names, caps=frozenset(), log=print):
    """Rows (node, measure, decay, one-feature gain, chosen) for every kept anchor node at DECAYS2."""
    won, starts = _targets(con)
    meas = [m for m in MEASURES if not (set(e1.MEASURES[m][1]) - caps)]
    by_anchor = {}
    for n in lattice():
        if n.name in kept_names and n.anchor:
            by_anchor.setdefault(n.anchor, []).append(n)
    rows = []
    for a, nodes in by_anchor.items():
        need = set(nodes)
        for n in nodes:                       # shrink chain
            p = n.shrink_parent()
            while p is not None:
                need.add(p)
                p = p.shrink_parent()
        order = sorted(need, key=lambda n: (n.depth, n.name))
        t0 = time.time()
        decs = DECAYS2 if a == "rnr" else DECAYS2_CONN
        vals = compute_nodes(con, order, decs, meas, exclude_self=a != "rnr")
        log(f"{a}: {len(order)} nodes at {len(decs)} decays ({time.time() - t0:,.0f}s)")
        for n in nodes:
            mean = vals[n][0]
            for i, m in enumerate(meas):
                cols = {d: standardise(mean[:, j, i]) for j, d in enumerate(decs)}
                gains = {d: report.clogit_1d(x, won, starts)[1] for d, x in cols.items()}
                ranked = sorted(gains, key=lambda d: -gains[d])
                best = ranked[0]
                second, add2 = None, 0.0
                for d in ranked[1:4]:                 # the next three only (each check is a fit)
                    _, net = added_value(cols[best][:, None], cols[d][:, None], won, starts)
                    if net > add2:
                        second, add2 = d, net
                for d in decs:
                    rows.append(dict(node=n.name, measure=m, decay=d, gain=gains[d],
                                     chosen=d == best or (d == second and add2 >= MIN_ADDED),
                                     rank=ranked.index(d) + 1, added_second=add2 if d == second else np.nan))
        del vals
    return rows


def write(stage1_rows, stage2_rows, path=OUT):
    kept = [r for r in stage1_rows if r.get("kept") and r["anchor"] != "ctx"]
    chosen = {}
    for r in stage2_rows:
        if r["chosen"]:
            chosen.setdefault((r["node"], r["measure"]), []).append(r["decay"])
    lines = [f'"""Crosses and half-lives chosen by varlab.features.lattice on {dt.date.today().isoformat()}, selection '
             f'years {store.SELECTION[0][:4]}-{store.SELECTION[1][:4]}.',
             f"Stage 1 checks: support share >= {SUPPORT_SHARE}, median count >= {SUPPORT_N}, variation ratio >= "
             f"{VAR_RATIO}, added value >= {MIN_ADDED} nats / race net; ceiling depth {MAX_DEPTH}.", '"""',
             "CONTEXT_ALL = True     # pure context crosses: all built (FEATURE_FRAMEWORK 2a point 3)", "NODES = ("]
    lines += [f'    "{r["node"]}",   # depth {r["depth"]}, added {r["added_net"]:+.5f}' for r in kept]
    lines += [")", "", "# (node, measure) -> chosen decays", "DECAYS = {"]
    lines += [f'    ("{n}", "{m}"): {tuple(d)!r},' for (n, m), d in sorted(chosen.items())]
    lines.append("}")
    path.write_text("\n".join(lines) + "\n", newline="\n")
