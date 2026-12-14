"""E8 crosses chosen by the cross and depth search (varlab.features.lattice, FEATURE_FRAMEWORK 2a).

One table per anchor: xs_rnr (the dog x context), xs_trn, xs_own, xs_sir, xs_dam (connections x context, other dogs'
runs only: the dog's own runs are taken out of every cell), and xs_ctx (every pure context cross of track, distance,
grade and trap). Nodes and their half-lives come from features/cross_set.py (in git); a node's shrink parents are
computed too, as in the search, so the values equal the search's.

Per node: the shrunk decayed mean of each chosen measure x decay ({key}__{measure}__mean__{decay}); for crosses (depth
2 and more) its offset from the shrink parent ({key}__{measure}__off__{decay}: how this dog / kennel does in this
context against its overall level); and the undecayed run count ({key}__run__n__all). Keys: the node name (runner,
context), "oth_" + the node name for connections. Features E1 already builds under the same name (same key, measure,
decay and shrinkage) are left out.

As-at: the E1 kernels (a day's runs count from the next day); the harness recomputes from the truncated inputs.
"""
import numpy as np

from . import cross_set, e1
from . import lattice as L

TABLES = {"xs_rnr": "rnr", "xs_trn": "trn", "xs_own": "own", "xs_sir": "sir", "xs_dam": "dam", "xs_ctx": None}
CTX_DECAYS = ("hl365d", "all")             # pure context crosses: every measure at these
BLOCK_YEARS = 2                            # targets per pass (memory: every node x decay x measure x target)
TGT = "_xs_tgt"


def _e1_names():
    out = set()
    for g in e1.GROUPS:
        out |= {n for n, *_ in e1.feature_names(g, g.keys, g.measures)}
    return out


def key_of(node):
    return f"oth_{node.name}" if node.anchor not in (None, "rnr") else node.name


def plan(tbl, caps):
    """(nodes to output, all nodes to compute in order, decays, measures, specs, skipped). specs: (name, node,
    measure, agg, decay); agg mean / off / n."""
    anchor = TABLES[tbl]
    meas = [m for m in L.MEASURES if not (set(e1.MEASURES[m][1]) - caps)]   # "run" (1 per run) is added for counts
    skipped = [(f"*__{m}__*", set(e1.MEASURES[m][1]) - caps) for m in L.MEASURES if m not in meas]
    if anchor is None:
        out = [n for n in L.lattice(()) if not (n.caps() - caps)]
        chosen = {(n, m): CTX_DECAYS for n in out for m in meas}
    else:
        if anchor in L.ANCHOR_CAPS and L.ANCHOR_CAPS[anchor] not in caps:
            return [], [], (), ["run"] + meas, [], [(f"{tbl}__*", {L.ANCHOR_CAPS[anchor]})]
        byname = {n.name: n for n in L.lattice((anchor,), L.MAX_DEPTH + 1)}
        out = [byname[x] for x in cross_set.NODES if x in byname and byname[x].anchor == anchor]
        skipped += [(f"{key_of(n)}__*", n.caps() - caps) for n in out if n.caps() - caps]
        out = [n for n in out if not (n.caps() - caps)]
        chosen = {(n, m): tuple(cross_set.DECAYS.get((n.name, m), ())) for n in out for m in meas}
    need = set(out)
    for n in out:
        p = n.shrink_parent()
        while p is not None:
            need.add(p)
            p = p.shrink_parent()
    order = sorted(need, key=lambda n: (n.depth, n.name))
    used = {d for v in chosen.values() for d in v} | {"all"}
    decays = tuple(d for d in L.DECAYS2 if d in used)
    taken = _e1_names()
    specs = []
    for n in out:
        k = key_of(n)
        specs.append((f"{k}__run__n__all", n, "run", "n", "all"))
        for m in meas:
            for d in chosen[(n, m)]:
                specs.append((f"{k}__{m}__mean__{d}", n, m, "mean", d))
                if n.shrink_parent() is not None:
                    specs.append((f"{k}__{m}__off__{d}", n, m, "off", d))
    specs = [s for s in specs if s[0] not in taken]
    return out, order, decays, ["run"] + meas, specs, skipped


def _blocks(con, events, race_ids):
    if race_ids is not None:
        return [None]
    years = [r[0] for r in con.execute(f"""SELECT DISTINCT year(race_date) FROM {events}
                                            WHERE race_kind = 'race' ORDER BY 1""").fetchall()]
    return [years[i:i + BLOCK_YEARS] for i in range(0, len(years), BLOCK_YEARS)]


def compute(con, tbl, events, runs, race_ids=None, caps=frozenset(), on_chunk=None):
    anchor = TABLES[tbl]
    out, order, decays, meas, specs, skipped = plan(tbl, caps)
    if not specs:
        return ({}, {}, skipped) if not on_chunk else (None, None, skipped)
    cols = sorted((set(L.ANCHORS.values()) | set(L.CONTEXT.values())) - {"runner_id"})
    di, mi = {d: i for i, d in enumerate(decays)}, {m: i for i, m in enumerate(meas)}
    out_ids, out_feats = [], []
    for years in _blocks(con, events, race_ids):
        where = "race_kind = 'race'" + e1._ids_sql(race_ids)
        if years:
            where += f" AND year(race_date) IN ({', '.join(map(str, years))})"
        con.execute(f"""CREATE OR REPLACE TEMP TABLE {TGT} AS
            SELECT row_number() OVER (ORDER BY race_id, runner_id) - 1 AS tix, source, race_id, runner_id,
                   (race_date - {e1.DAY0})::INTEGER AS day, {', '.join(cols)}
            FROM {events} WHERE {where}""")
        ids = con.execute(f"SELECT source, race_id, runner_id FROM {TGT} ORDER BY tix").fetchnumpy()
        if len(ids["race_id"]) == 0:
            continue
        hist_to = f"{max(years) + 1}-01-01" if years else None
        vals = L.compute_nodes(con, order, decays, meas, runs, events, log=lambda *a: None,
                               exclude_self=anchor not in (None, "rnr"), tgt=TGT, hist_to=hist_to)
        feats = {}
        for name, n, m, agg, d in specs:
            mean, w, _ = vals[n]
            if agg == "n":
                feats[name] = w[:, di[d], mi[m]]
            elif agg == "mean":
                feats[name] = mean[:, di[d], mi[m]]
            else:
                feats[name] = mean[:, di[d], mi[m]] - vals[n.shrink_parent()][0][:, di[d], mi[m]]
        del vals
        ids = {k: np.asarray(v) for k, v in ids.items()}
        if on_chunk:
            on_chunk(ids, feats)
        else:
            out_ids.append(ids)
            out_feats.append(feats)
    con.execute(f"DROP TABLE IF EXISTS {TGT}")
    if on_chunk or not out_ids:
        return ({}, {}, skipped) if not on_chunk else (None, None, skipped)
    ids = {c: np.concatenate([x[c] for x in out_ids]) for c in out_ids[0]}
    feats = {n: np.concatenate([x[n] for x in out_feats]) for n in out_feats[0]}
    return ids, feats, skipped


def tables():
    return list(TABLES)


def catalog(tbl, caps):
    _, _, _, _, specs, _ = plan(tbl, caps)
    out = []
    for name, n, m, agg, d in specs:
        who = "other dogs' runs (the dog's own left out)" if n.anchor not in (None, "rnr") else "past race runs"
        what = {"mean": f"mean of {m}", "off": f"mean of {m} minus the shrink parent's "
                f"({n.shrink_parent().name if n.shrink_parent() else 'prior'})", "n": "run count"}[agg]
        out.append(dict(name=name, family="cross", key=key_of(n), measure="run" if agg == "n" else m, agg=agg,
                        decay=d, capabilities=tuple(sorted(n.caps() | set(e1.MEASURES[m][1]))),
                        description=f"{what} over {who} in cell {n.name}, decay {d} (cross search 2a)"))
    return out


def harness_fn(tbl, caps):
    def fn(con, inp, race_ids):
        ids, feats, _ = compute(con, tbl, inp.events, inp.runs, race_ids, caps)
        if not ids:
            return []
        names = sorted(feats)
        cols = [np.asarray(feats[n], np.float32).tolist() for n in names]
        return [(int(ids["race_id"][i]), int(ids["runner_id"][i]),
                 *[None if v != v else v for v in (c[i] for c in cols)]) for i in range(len(ids["race_id"]))]
    return fn
