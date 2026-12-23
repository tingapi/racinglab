"""Find names that may be the same trainer / sire / dam / owner, with evidence for review.

Nothing is merged here. Names with an identical name_key are already one entity. This
module lists *similar* names, scores the evidence from dog history and writes
review/candidates_<type>.csv. A person fills the 'decision' column (same / different)
and runs `gbgb resolve-apply`, which records decisions in ref/alias_decisions.csv.
The next core build uses them.
"""
import csv
import datetime as dt
from collections import defaultdict

from rapidfuzz import fuzz, process

from . import config, db
from . import parsers as P

REVIEW_COLS = ["entity_type", "a_id", "a_name", "a_key", "a_entries", "b_id", "b_name", "b_key", "b_entries",
               "string_score", "suggested", "evidence", "decision", "notes"]


def _decided(con):
    # read the CSV, not ref.alias_decision: the table is only refreshed by a core build
    path = config.REF_DIR / "alias_decisions.csv"
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {(r["entity_type"], *sorted((r["from_name_key"], r["to_name_key"]))) for r in csv.DictReader(f)}


def _decision_rows():
    """ref/alias_decisions.csv rows, in file order; decided_by blank = a person."""
    path = config.REF_DIR / "alias_decisions.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["decided_by"] = (r.get("decided_by") or "").strip() or "human"
    return rows


def _decisions():
    """ref/alias_decisions.csv as {(type, key, key): row}."""
    return {(r["entity_type"], *sorted((r["from_name_key"], r["to_name_key"]))): r for r in _decision_rows()}


def _write_decisions(rows):
    path = config.REF_DIR / "alias_decisions.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=DECISION_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "decided_by": (r.get("decided_by") or "").strip() or "human"})


# suggestion (text before " (") -> automatic decision; "unclear" pairs always wait for a person
AUTO_DECISION = {"likely same": "same", "likely different": "different"}


def auto_decide(rows, new_keys, log=print):
    """Record automatic decisions for new-name pairs whose suggestion is clear (update lite).

    rows: candidate rows (REVIEW_COLS order) found in this update; new_keys: {(type, key)} of the
    names first seen in it. A 'same' is only made when the merge leaves every existing name where
    it is (the new spelling joins the existing one); otherwise older meetings would change, which
    needs a full build, so the pair waits for a person. Returns the number of automatic merges.
    """
    from .build_core import merge_map
    rows_out = _decision_rows()
    dec = {(r["entity_type"], *sorted((r["from_name_key"], r["to_name_key"]))): r for r in rows_out}

    def mrows():
        return [(r["entity_type"], r["from_name_key"], r["to_name_key"], r["decision"],
                 r.get("from_entries"), r.get("to_entries")) for r in rows_out]

    today = dt.date.today().isoformat()
    n_same = n_diff = n_held = 0
    for r in rows:
        key = (r[0], *sorted((r[3], r[7])))
        d = AUTO_DECISION.get((r[10] or "").split(" (")[0])
        if key in dec or d is None:
            continue
        n = {r[3]: int(r[4] or 0), r[7]: int(r[8] or 0)}
        frm, to = (r[3], r[7]) if n[r[3]] < n[r[7]] else (r[7], r[3])
        row = {"entity_type": r[0], "from_name_key": frm, "to_name_key": to, "decision": d,
               "decided_on": today, "notes": f"auto: {r[10]}", "from_entries": n[frm], "to_entries": n[to],
               "decided_by": "auto"}
        if d == "same":
            before = merge_map(mrows(), log=lambda *_: None)
            rows_out.append(row)
            after = merge_map(mrows(), log=lambda *_: None)
            moved = [k for k in set(before) | set(after) | {(r[0], r[3]), (r[0], r[7])}
                     if k not in new_keys and before.get(k, k[1]) != after.get(k, k[1])]
            if moved:  # an existing name would move: leave it to a person
                rows_out.pop()
                n_held += 1
                log(f"auto: {r[0]} {r[2]} / {r[6]} likely same, but merging would move an existing name "
                    "- left for review")
                continue
            n_same += 1
        else:
            rows_out.append(row)
            n_diff += 1
        dec[key] = row
        log(f"auto: {r[0]} {r[2]} / {r[6]} -> {d}")
    if n_same or n_diff:
        _write_decisions(rows_out)
    log(f"auto decisions: {n_same} same, {n_diff} different, {n_held} left for review (need a full build)")
    return n_same


def _initials_surname(name):
    parts = name.replace(".", " ").split()
    return [p[0].upper() for p in parts[:-1]], (parts[-1].upper() if parts else "")


def _pairs(names, cutoff, block, only_ids=None):
    """Similar-name pairs within blocks. names: list of (id, display, key).

    only_ids: if given, only pairs with at least one member in this set are returned.
    """
    blocks = defaultdict(list)
    for n in names:
        for b in block(n):
            blocks[b].append(n)
    seen = set()
    for members in blocks.values():
        if len(members) < 2:
            continue
        if only_ids is not None and not any(m[0] in only_ids for m in members):
            continue
        disp = [m[1].lower() for m in members]
        scores = process.cdist(disp, disp, scorer=fuzz.ratio, score_cutoff=cutoff, workers=-1)
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                s = scores[i][j]
                if s:
                    a, b = members[i], members[j]
                    k = (min(a[0], b[0]), max(a[0], b[0]))
                    if only_ids is not None and a[0] not in only_ids and b[0] not in only_ids:
                        continue
                    if k not in seen:
                        seen.add(k)
                        yield a, b, float(s)


# ----------------------------------------------------------------------------- trainers

def _trainer_evidence(con, a_id, b_id):
    info_names = dict(con.execute("SELECT trainer_id, display_name FROM core.trainer WHERE trainer_id IN (?, ?)",
                                  [a_id, b_id]).fetchall())
    rows = con.execute("""
        SELECT trainer_id, dog_uid, race_date, track_id FROM core.run
        WHERE trainer_id IN (?, ?) ORDER BY race_date""",
                       [a_id, b_id]).fetchall()
    dogs = {a_id: set(), b_id: set()}
    tracks = {a_id: defaultdict(int), b_id: defaultdict(int)}
    span = {a_id: [None, None], b_id: [None, None]}
    seq = defaultdict(list)
    for tid, dog, d, trk in rows:
        dogs[tid].add(dog)
        tracks[tid][trk] += 1
        s = span[tid]
        s[0] = d if s[0] is None else min(s[0], d)
        s[1] = d if s[1] is None else max(s[1], d)
        seq[dog].append(tid)
    shared = dogs[a_id] & dogs[b_id]
    interleaved = transfers = 0
    for dog in shared:
        changes = sum(1 for x, y in zip(seq[dog], seq[dog][1:]) if x != y)
        if changes >= 2:
            interleaved += 1
        elif changes == 1:
            transfers += 1

    def home(t):
        return max(tracks[t], key=tracks[t].get) if tracks[t] else None

    def share_on(t, trk):
        tot = sum(tracks[t].values())
        return tracks[t].get(trk, 0) / tot if tot else 0

    ha, hb = home(a_id), home(b_id)
    same_home = ha is not None and ha == hb
    track_overlap = round(sum(min(share_on(a_id, k), share_on(b_id, k)) for k in set(tracks[a_id]) | set(tracks[b_id])), 2)
    overlap_days = 0
    if span[a_id][0] and span[b_id][0]:
        lo, hi = max(span[a_id][0], span[b_id][0]), min(span[a_id][1], span[b_id][1])
        overlap_days = max(0, (hi - lo).days)
    na, nb = len(dogs[a_id]), len(dogs[b_id])
    # verdict
    kind = owner_name_diff(info_names[a_id], info_names[b_id])
    compatible = set(kind.split(" + ")) <= _TYPO_KINDS
    if interleaved >= 1 and interleaved >= transfers and (interleaved >= 2 or track_overlap >= 0.3):
        verdict = "likely same (dogs switch back and forth between the two names)"
    elif shared and transfers > interleaved and not compatible:
        verdict = (f"likely different (dogs moved one way; {kind}"
                   + ("; same kennel - looks like a handover)" if same_home else ")"))
    elif shared and transfers > interleaved:
        verdict = f"unclear (dogs moved one way; {kind} - may be the same person renamed)"
    elif not shared and overlap_days >= 14 and min(na, nb) >= 3:
        verdict = "likely different (both active at the same time with separate dogs)"
    elif not shared and overlap_days > 60 and track_overlap < 0.3:
        verdict = "likely different"
    elif not shared and overlap_days == 0 and track_overlap >= 0.6:
        verdict = "unclear (one name may have replaced the other)"
    else:
        verdict = "unclear"
    names = dict(con.execute("SELECT track_id::INT, track_name FROM ref.track").fetchall())
    ev = (f"name difference: {kind}; dogs {na}/{nb}, shared {len(shared)} (interleaved {interleaved}, transfers {transfers}); "
          f"home tracks {names.get(ha, ha)}/{names.get(hb, hb)}; track overlap {track_overlap}; "
          f"active {span[a_id][0]}..{span[a_id][1]} / {span[b_id][0]}..{span[b_id][1]} (overlap {overlap_days} days)")
    return verdict, ev


def trainer_candidates(con, cutoff=85, only_ids=None):
    # GBGB names only: names seen only on thedogs.co.uk are paired by thedogs_trainer_candidates
    names = con.execute("""SELECT trainer_id, display_name, name_key, n_entries FROM core.trainer
                           WHERE trainer_id IN (SELECT DISTINCT trainer_id FROM core.run)""").fetchall()
    info = {n[0]: n for n in names}
    decided = _decided(con)

    def block(n):  # same surname, or same initials+surname prefix
        _, sur = _initials_surname(n[1])
        return [("S", sur[:4])]

    pairs = []
    for a, b, s in _pairs([(n[0], n[1], n[2]) for n in names], cutoff, block, only_ids):
        ia, sa = _initials_surname(a[1])
        ib, sb = _initials_surname(b[1])
        if sa != sb and s < 90:
            continue
        pairs.append((a, b, s))
    have = {tuple(sorted((a[0], b[0]))) for a, b, _ in pairs}
    for (x, y) in entity_switches(con, "trainer_id", "owner_group_id"):  # found through a dog's runs
        if only_ids is not None and x not in only_ids and y not in only_ids:
            continue
        s = fuzz.ratio(info[x][2], info[y][2])
        if (x, y) not in have and s >= 80:
            pairs.append((info[x], info[y], s))

    out = []
    for a, b, s in pairs:
        if ("trainer", *sorted((a[2], b[2]))) in decided:
            continue
        verdict, ev = _trainer_evidence(con, a[0], b[0])
        out.append(["trainer", a[0], a[1], a[2], info[a[0]][3], b[0], b[1], b[2], info[b[0]][3],
                    round(s, 1), verdict, ev, "", ""])
    return out


# ----------------------------------------------------------------------------- sires and dams

def parent_switches(con):
    """Sire/dam pairs seen on the same dog (same dogId) in different runs.

    Returns {(parent_id_a, parent_id_b): {"one_parent": n dogs where only this parent
    changed, "both_parents": n dogs where sire and dam changed together}}. A change of
    one parent between similar names is good evidence of a typo; a change of both is a
    pedigree correction (or a reused dogId) and is not used as name evidence.
    """
    rows = con.execute("""
        SELECT dog_uid, list(DISTINCT sire_id) FILTER (WHERE sire_id IS NOT NULL),
                       list(DISTINCT dam_id)  FILTER (WHERE dam_id  IS NOT NULL)
        FROM core.run GROUP BY dog_uid
        HAVING count(DISTINCT sire_id) > 1 OR count(DISTINCT dam_id) > 1""").fetchall()
    out = defaultdict(lambda: {"one_parent": 0, "both_parents": 0})
    for _, sires, dams in rows:
        both = len(sires) > 1 and len(dams) > 1
        for ids in (sires, dams):
            for i, x in enumerate(ids):
                for y in ids[i + 1:]:
                    out[tuple(sorted((x, y)))]["both_parents" if both else "one_parent"] += 1
    return dict(out)


def write_pedigree_changes(con, log=print):
    """review/dog_pedigree_changes.csv: dogs whose sire or dam differs between runs."""
    rows = con.execute("""
        WITH x AS (
            SELECT r.dog_uid AS dog_id, any_value(r.dog_name_clean) AS dog, s.display_name AS sire, m.display_name AS dam,
                   min(r.race_date) AS first_seen, max(r.race_date) AS last_seen, count(*) AS entries
            FROM core.run r
            LEFT JOIN core.parent_dog s ON s.parent_id = r.sire_id
            LEFT JOIN core.parent_dog m ON m.parent_id = r.dam_id
            GROUP BY r.dog_uid, s.display_name, m.display_name),
        d AS (SELECT dog_id, count(DISTINCT sire) ns, count(DISTINCT dam) nd FROM x GROUP BY 1
              HAVING count(DISTINCT sire) > 1 OR count(DISTINCT dam) > 1)
        SELECT x.dog_id, x.dog, CASE WHEN ns > 1 AND nd > 1 THEN 'both' WHEN ns > 1 THEN 'sire' ELSE 'dam' END,
               x.sire, x.dam, x.first_seen, x.last_seen, x.entries
        FROM x JOIN d USING (dog_id) WHERE x.sire IS NOT NULL OR x.dam IS NOT NULL
        ORDER BY x.dog_id, x.first_seen""").fetchall()
    path = config.REVIEW_DIR / "dog_pedigree_changes.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["dog_id", "dog_name", "changed", "sire", "dam", "first_seen", "last_seen", "entries"])
        w.writerows(rows)
    log(f"{len({r[0] for r in rows})} dogs with a sire/dam change -> {path}")


def parent_candidates(con, cutoff=88, only_ids=None):
    names = con.execute("""SELECT parent_id, display_name, name_key, role,
                                  n_offspring_as_sire + n_offspring_as_dam FROM core.parent_dog""").fetchall()
    info = {n[0]: n for n in names}
    decided = _decided(con)
    # offspring facts per parent: (other parent id, born month, role)
    offs = defaultdict(set)
    births = defaultdict(list)
    litters = defaultdict(set)  # parent -> {(born month, mate)}
    for sire, dam, born in con.execute("SELECT sire_id, dam_id, born_month FROM core.dog WHERE born_month IS NOT NULL").fetchall():
        if sire is not None:
            offs[sire].add(("dam", dam, born))
            births[sire].append(born)
        if dam is not None:
            offs[dam].add(("sire", sire, born))
            births[dam].append(born)
            litters[dam].add((born, sire))

    def block(n):
        return [(n[3] if n[3] != "both" else "x", n[2][:2])]

    switches = parent_switches(con)
    pairs = {tuple(sorted((a[0], b[0]))): (a, b, s)
             for a, b, s in _pairs([(n[0], n[1], n[2], n[3]) for n in names], cutoff, block, only_ids)}
    for (pa, pb), ev in switches.items():  # pairs found only because one dog was listed under both names
        if only_ids is not None and pa not in only_ids and pb not in only_ids:
            continue
        if (pa, pb) not in pairs and ev["one_parent"]:
            a, b = info[pa], info[pb]
            pairs[(pa, pb)] = (a, b, fuzz.ratio(a[2], b[2]))

    out = []
    for a, b, s in pairs.values():
        if ("parent", *sorted((a[2], b[2]))) in decided:
            continue
        sw = switches.get(tuple(sorted((a[0], b[0]))), {"one_parent": 0, "both_parents": 0})
        litter = offs[a[0]] & offs[b[0]]  # same other parent and same birth month = littermates
        same_mate = {(r, o) for r, o, _ in offs[a[0]]} & {(r, o) for r, o, _ in offs[b[0]]}
        ba, bb = births[a[0]], births[b[0]]
        ra = f"{min(ba).year}-{max(ba).year}" if ba else "?"
        rb = f"{min(bb).year}-{max(bb).year}" if bb else "?"
        # a dam cannot have two litters by different sires within ~150 days
        clash = 0
        if info[a[0]][3] != "sire" and info[b[0]][3] != "sire":
            for ba_, sa_ in litters[a[0]]:
                for bb_, sb_ in litters[b[0]]:
                    if sa_ != sb_ and abs((ba_ - bb_).days) < 150:
                        clash += 1
        na_, nb_ = info[a[0]][4], info[b[0]][4]
        minor, major = (ba, bb) if na_ <= nb_ else (bb, ba)
        within = bool(minor and major) and min(major) <= min(minor) and max(minor) <= max(major)
        if s < 80:  # only reached via a dog listed under both; dissimilar names are not typos
            verdict = "unclear"
        elif litter:
            verdict = "likely same (littermates listed under both names)"
        elif sw["one_parent"] and s >= 80 and not clash:
            verdict = "likely same (one dog listed under both names, other parent unchanged)"
        elif clash:
            verdict = "likely different (dam litters by different sires too close together)"
        elif s >= 95 and min(na_, nb_) <= 3 and within:
            verdict = "consistent (rare spelling, offspring born within the other name's breeding years)"
        elif same_mate:
            verdict = "unclear (same mate only; popular sires have many mates)"
        else:
            verdict = "unclear"
        ev = (f"role {info[a[0]][3]}/{info[b[0]][3]}; offspring {info[a[0]][4]}/{info[b[0]][4]}; "
              f"littermate groups shared {len(litter)}; same mates {len(same_mate)}; close-litter clashes {clash}; "
              f"offspring born {ra} / {rb}; dogs listed under both names {sw['one_parent']}"
              f" (+{sw['both_parents']} where both parents changed)")
        if sw["one_parent"] and s < 80 and verdict == "unclear":
            verdict = "unclear (one dog listed under both, but names differ: may be a pedigree correction)"
        out.append(["parent", a[0], a[1], a[2], info[a[0]][4], b[0], b[1], b[2], info[b[0]][4],
                    round(s, 1), verdict, ev, "", ""])
    return out


# ----------------------------------------------------------------------------- owners

_TITLES = {"mr", "mrs", "miss", "ms", "dr", "sir", "lady", "lord", "rev", "master"}
# title changes that are the same person (marriage, Ms/Mrs usage); Mr <-> Mrs/Miss is usually a spouse or child
_SAME_PERSON_TITLES = {frozenset(("miss", "mrs")), frozenset(("mrs", "ms")), frozenset(("miss", "ms"))}
_TYPO_KINDS = {"format only", "surname typo", "initial added/dropped", "same-person title", "name typo",
               "title missing"}


def _persons(group):
    out = []
    for raw in P.split_owners(group) or []:
        t = raw.split()
        title = t[0].lower().rstrip(".") if t and t[0].lower().rstrip(".") in _TITLES else ""
        rest = t[1:] if title else t
        out.append((title, "".join(x[0].upper() for x in rest[:-1]), rest[-1].upper() if rest else "", raw.upper()))
    return out


def _subseq(short, long_):
    it = iter(long_)
    return all(ch in it for ch in short)


def owner_name_diff(a, b):
    """How two owner-group strings differ, person by person."""
    pa, pb = _persons(a), _persons(b)
    ka, kb = {x[3] for x in pa}, {x[3] for x in pb}
    da, db_ = [x for x in pa if x[3] not in kb], [x for x in pb if x[3] not in ka]
    if not da and not db_:
        return "format only"
    if len(da) != len(db_):
        return "member added/removed"
    kinds = set()
    for x in da:
        y = max(db_, key=lambda y: fuzz.ratio(x[3], y[3]))
        if x[2] == y[2] and x[1] == y[1]:
            if not x[0] or not y[0]:
                kinds.add("name typo" if not x[0] and not y[0] else "title missing")
            elif frozenset((x[0], y[0])) in _SAME_PERSON_TITLES:
                kinds.add("same-person title")
            else:
                kinds.add(f"title {'/'.join(sorted((x[0], y[0])))}")
        elif x[0] != y[0] and x[0] and y[0] and frozenset((x[0], y[0])) not in _SAME_PERSON_TITLES:
            kinds.add(f"different person (title {'/'.join(sorted((x[0], y[0])))})")
        elif x[2] == y[2] and len(x[1]) != len(y[1]) and _subseq(*sorted((x[1], y[1]), key=len)):
            kinds.add("initial added/dropped")
        elif x[2] == y[2]:
            kinds.add("different initials")
        elif x[1] == y[1] and x[0] == y[0] and fuzz.ratio(x[2], y[2]) >= 80:
            kinds.add("surname typo")
        elif not x[1] and not y[1] and fuzz.ratio(x[3], y[3]) >= 80:
            kinds.add("name typo")  # syndicates and company names
        else:
            kinds.add("different person")
    return " + ".join(sorted(kinds))


def entity_switches(con, col, other_col):
    """Pairs of similar names that the same dog changed between, from each dog's runs in date order.

    Returns {(id_a, id_b): {"dogs": n, "bounce": n dogs that went A, B, A,
    "other_same": n switches where other_col (owner / trainer) did not change}}.
    A switch that bounces back is the mark of a typo; a one-way switch is a
    transfer (a new owner, or a kennel handed on within a family).
    """
    rows = con.execute(f"""
        SELECT dog_uid, {col}, {other_col} FROM core.run
        WHERE {col} IS NOT NULL ORDER BY dog_uid, race_date, race_id""").fetchall()
    out = defaultdict(lambda: {"dogs": 0, "bounce": 0, "other_same": 0})
    cur, comp = None, []

    def flush():
        seen = set()
        for i in range(len(comp) - 1):
            a, b = comp[i], comp[i + 1]
            k = tuple(sorted((a[0], b[0])))
            ev = out[k]
            if k not in seen:
                ev["dogs"] += 1
                seen.add(k)
            ev["other_same"] += a[1] == b[1]
            if i + 2 < len(comp) and comp[i + 2][0] == a[0]:
                ev["bounce"] += 1

    for dog, x, o in rows:
        if dog != cur:
            flush()
            cur, comp = dog, []
        if not comp or comp[-1][0] != x:
            comp.append((x, o))
    flush()
    return dict(out)


def owner_candidates(con, cutoff=92, only_ids=None):
    names = con.execute("SELECT owner_group_id, display_name, name_key, n_entries FROM core.owner_group").fetchall()
    info = {n[0]: n for n in names}
    decided = _decided(con)
    dogs, trainers, litters = defaultdict(set), defaultdict(set), defaultdict(set)
    for g, d, t, dam, born in con.execute("""
            SELECT DISTINCT r.owner_group_id, r.dog_uid, r.trainer_id, d.dam_id, d.born_month
            FROM core.run r JOIN core.dog d ON d.dog_id = r.dog_uid WHERE r.owner_group_id IS NOT NULL""").fetchall():
        dogs[g].add(d)
        if t is not None:
            trainers[g].add(t)
        if dam is not None and born is not None:
            litters[g].add((dam, born))
    switches = entity_switches(con, "owner_group_id", "trainer_id")

    def block(n):
        return [n[2][:3]]

    pairs = {tuple(sorted((a[0], b[0]))): (a, b, s)
             for a, b, s in _pairs([(n[0], n[1], n[2]) for n in names], cutoff, block, only_ids)}
    for (x, y), ev in switches.items():  # similar names found only through a dog that changed between them
        if only_ids is not None and x not in only_ids and y not in only_ids:
            continue
        if (x, y) not in pairs:
            s = fuzz.ratio(info[x][2], info[y][2])
            if s >= 80:
                pairs[(x, y)] = (info[x], info[y], s)

    out = []
    for a, b, s in pairs.values():
        if ("owner_group", *sorted((a[2], b[2]))) in decided:
            continue
        verdict, ev = owner_evidence(a, b, dogs, trainers, litters, switches)
        out.append(["owner_group", a[0], a[1], a[2], info[a[0]][3], b[0], b[1], b[2], info[b[0]][3],
                    round(s, 1), verdict, ev, "", ""])
    return out


def owner_evidence(a, b, dogs, trainers, litters, switches):
    kind = owner_name_diff(a[1], b[1])
    sw = switches.get(tuple(sorted((a[0], b[0]))), {"dogs": 0, "bounce": 0, "other_same": 0})
    shared = dogs[a[0]] & dogs[b[0]]
    st = trainers[a[0]] & trainers[b[0]]
    sl = litters[a[0]] & litters[b[0]]
    typo_kind = set(kind.split(" + ")) <= _TYPO_KINDS
    if sw["bounce"]:
        verdict = "likely same (a dog switches back and forth between the two names)"
    elif typo_kind and (shared or sl):
        verdict = f"likely same (spelling variant: {kind}; same dogs or littermates)"
    elif typo_kind and st:
        verdict = f"unclear (spelling variant: {kind}; same trainer only)"
    elif typo_kind:
        verdict = f"unclear (spelling variant: {kind}; no shared dogs, trainer or litter)"
    elif shared and not sw["bounce"]:
        verdict = f"unclear ({kind}; dogs moved once - may be a change of owner)"
    else:
        verdict = f"unclear ({kind})"
    ev = (f"name difference: {kind}; dogs {len(dogs[a[0]])}/{len(dogs[b[0]])}, shared {len(shared)}"
          f" (switched {sw['dogs']}, back and forth {sw['bounce']}); shared trainers {len(st)}; shared litters {len(sl)}")
    return verdict, ev


# ----------------------------------------------------------------------------- thedogs.co.uk trainer names

def thedogs_trainer_candidates(con, cutoff=70):
    """Trainer names seen only on thedogs.co.uk pages, paired with similar GBGB trainer names.

    thedogs often shortens initials (N Mcellistrim / N E M Mcellistrim). Evidence:
    - agree: on the same runs, how often GBGB shows the candidate name. GBGB's value is the
      trainer as at 30 May 2019, so a transfer before then lowers this; it is most telling
      for runs close to that date.
    - both on thedogs: whether thedogs itself also uses the candidate name for other dogs in
      the same period. thedogs spells a trainer consistently, so both names in use at the
      same time points to two people.
    """
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='core' AND table_name='run_thedogs'").fetchone()[0]:
        return []
    decided = _decided(con)
    td_only = con.execute("""
        SELECT t.trainer_id, t.display_name, t.name_key, count(*) AS n, min(x.race_date), max(x.race_date)
        FROM core.run_thedogs x JOIN core.trainer t ON t.trainer_id = x.td_trainer_id
        WHERE x.td_trainer_id NOT IN (SELECT DISTINCT trainer_id FROM core.run WHERE trainer_id IS NOT NULL)
        GROUP BY ALL""").fetchall()
    gb = con.execute("""SELECT trainer_id, display_name, name_key, n_entries FROM core.trainer
                        WHERE trainer_id IN (SELECT DISTINCT trainer_id FROM core.run)""").fetchall()
    by_sur = defaultdict(list)
    for g in gb:
        by_sur[_initials_surname(g[1])[1][:4]].append(g)
    agree = defaultdict(lambda: defaultdict(int))  # td-only id -> gbgb trainer id -> runs
    agree_late = defaultdict(lambda: defaultdict(int))
    for a, b, late, n in con.execute("""
            SELECT x.td_trainer_id, r.trainer_id, x.race_date >= DATE '2019-04-01', count(*)
            FROM core.run_thedogs x JOIN core.run r ON r.race_id = x.race_id AND r.dog_id = x.dog_id
            WHERE x.td_trainer_id IS NOT NULL GROUP BY ALL""").fetchall():
        agree[a][b] += n
        if late:
            agree_late[a][b] += n
    out = []
    for a_id, a_name, a_key, n_a, first, last in td_only:
        cands = {g[0]: g for g in by_sur[_initials_surname(a_name)[1][:4]]}
        for b_id, n in agree[a_id].items():  # strong co-occurrence with any name
            if n >= max(3, 0.3 * n_a):
                cands.setdefault(b_id, next(g for g in gb if g[0] == b_id))
        for b_id, b_name, b_key, n_b in cands.values():
            sc = fuzz.ratio(a_name.lower(), b_name.lower())
            share = agree[a_id].get(b_id, 0) / n_a
            if sc < cutoff and share < 0.3:
                continue
            if ("trainer", *sorted((a_key, b_key))) in decided:
                continue
            nl = sum(agree_late[a_id].values())
            share_late = agree_late[a_id].get(b_id, 0) / nl if nl else None
            both = con.execute("""SELECT count(*), count(DISTINCT dog_id) FROM core.run_thedogs
                                  WHERE td_trainer_id = ? AND race_date BETWEEN ? AND ?""", [b_id, first, last]).fetchone()
            kind = owner_name_diff(a_name, b_name)
            compatible = set(kind.split(" + ")) <= _TYPO_KINDS
            if compatible and both[0] == 0 and (share >= 0.5 or (share_late or 0) >= 0.5):
                verdict = f"likely same (thedogs shortens/varies the name: {kind}; GBGB shows this name on the same runs)"
            elif both[1] >= 3:
                verdict = f"likely different (thedogs uses both names at the same time for different dogs; {kind})"
            elif compatible and both[0] == 0:
                verdict = f"unclear (compatible names: {kind}; GBGB agrees on only {share:.0%} of runs)"
            else:
                verdict = f"unclear ({kind})"
            ev = (f"name difference: {kind}; thedogs runs {n_a} ({first}..{last}); GBGB shows this name on "
                  f"{share:.0%} of them" + (f" ({share_late:.0%} from Apr 2019)" if share_late is not None else "")
                  + f"; thedogs also uses the GBGB name in that period on {both[0]} runs / {both[1]} dogs")
            out.append(["trainer", a_id, a_name, a_key, n_a, b_id, b_name, b_key, n_b, round(sc, 1), verdict, ev, "", ""])
    return out


# ----------------------------------------------------------------------------- entry points

def write_candidates(con=None, kinds=("trainer", "parent", "owner_group"), log=print):
    own = con is None
    con = con or db.connect()
    config.REVIEW_DIR.mkdir(exist_ok=True)
    fns = {"trainer": trainer_candidates, "parent": parent_candidates, "owner_group": owner_candidates,
           "thedogs_trainer": thedogs_trainer_candidates}
    for k in kinds:
        rows = fns[k](con)
        rows.sort(key=lambda r: (not r[10].startswith("likely same"), -r[9]))
        path = config.REVIEW_DIR / f"candidates_{k}.csv"
        if path.exists():  # keep marks and notes not yet recorded
            with open(path, encoding="utf-8-sig") as f:
                marks = {(r["entity_type"], *sorted((r["a_key"], r["b_key"]))): (r.get("decision") or "", r.get("notes") or "")
                         for r in csv.DictReader(f) if r.get("decision") or r.get("notes")}
            for r in rows:
                m = marks.get((r[0], *sorted((r[3], r[7]))))
                if m:
                    r[12], r[13] = m
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(REVIEW_COLS)
            w.writerows(rows)
        verdicts = defaultdict(int)
        for r in rows:
            verdicts[r[10].split(" (")[0]] += 1
        log(f"{k}: {len(rows):,} candidate pairs -> {path}  {dict(verdicts)}")
    if "parent" in kinds:
        write_pedigree_changes(con, log)
    if own:
        con.close()


NEW_NAMES_FILE = "candidates_new.csv"
_NEW_KINDS = {"trainer": ("core.trainer", "trainer_id"), "parent": ("core.parent_dog", "parent_id"),
              "owner_group": ("core.owner_group", "owner_group_id")}


def check_new_names(con, since=None, new_ids=None, log=print, auto=False):
    """Compare names first seen since `since` with every existing name of the same kind.

    Run by `update` after the incremental build. A new name with an identical key or an
    approved merge never gets here (it reuses the existing ID); this catches new
    spellings that are only *similar*, such as a one-letter typo of a trainer.
    Pairs go to review/candidates_new.csv (merged with pairs still pending from earlier
    updates; pairs already decided drop out). Decisions there are picked up by
    `resolve-apply` like the other candidate files. Pending pairs are also kept in
    core.name_review_pending for QA.

    since: timestamp; names whose res.entity row was created at or after it are new.
    new_ids: alternatively {entity_type: set of ids} (used for testing).
    auto: decide the clear pairs found now (auto_decide). Automatic decisions stay listed in
    review/candidates_new.csv until a person confirms or changes them.
    Returns the number of automatic merges (0 without auto).
    """
    if new_ids is None:
        new_ids = defaultdict(set)
        for t, i in con.execute("SELECT entity_type, entity_id FROM res.entity WHERE created_at >= ?",
                                [since]).fetchall():
            new_ids[t].add(i)
    fns = {"trainer": trainer_candidates, "parent": parent_candidates, "owner_group": owner_candidates}
    found, new_keys = [], set()
    for kind, (tbl, idc) in _NEW_KINDS.items():
        ids = set(new_ids.get(kind, ()))
        if ids:  # ignore keys that were merged away (their res.entity row has no core row)
            ids &= {r[0] for r in con.execute(f"SELECT {idc} FROM {tbl} WHERE {idc} IN (SELECT unnest(?))",
                                               [list(ids)]).fetchall()}
        rows = fns[kind](con, only_ids=ids) if ids else []
        for r in rows:  # mark which side is the new name
            r[13] = "new: " + ", ".join(n for i, n in ((r[1], r[2]), (r[5], r[6])) if i in ids)
            new_keys |= {(kind, k) for i, k in ((r[1], r[3]), (r[5], r[7])) if i in ids}
        found += rows
        log(f"new-name check: {kind}: {len(ids):,} new names, {len(rows):,} similar to an existing name")

    n_auto = auto_decide(found, new_keys, log) if auto else 0
    path = config.REVIEW_DIR / NEW_NAMES_FILE
    dec = _decisions()
    decided = {k for k, v in dec.items() if v["decided_by"] != "auto"}  # auto ones stay listed
    keep = {}
    if path.exists():  # pairs still pending from earlier updates
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                key = (r["entity_type"], *sorted((r["a_key"], r["b_key"])))
                if key not in decided:
                    keep[key] = [r[c] for c in REVIEW_COLS]
    for r in found:
        key = (r[0], *sorted((r[3], r[7])))
        if key not in decided and key not in keep:
            keep[key] = r
    rows = list(keep.values())
    config.REVIEW_DIR.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(REVIEW_COLS)
        w.writerows(rows)
    n_wait = _write_pending(con, rows, dec)
    log(f"new-name check: {n_wait:,} pairs pending review, {len(rows) - n_wait:,} automatic decisions "
        f"to verify -> {path}")
    return n_auto


def _write_pending(con, rows, dec):
    """core.name_review_pending (read by QA) from review rows (REVIEW_COLS order) not decided by a
    person. Returns the number still waiting (no decision at all; the rest are automatic ones)."""
    con.execute("CREATE OR REPLACE TABLE core.name_review_pending (entity_type VARCHAR, a_name VARCHAR, "
                "b_name VARCHAR, string_score DOUBLE, suggested VARCHAR, notes VARCHAR, checked_at TIMESTAMP, "
                "auto_decision VARCHAR)")
    if rows:
        now = dt.datetime.now()
        con.executemany("INSERT INTO core.name_review_pending VALUES (?,?,?,?,?,?,?,?)",
                        [(r[0], r[2], r[6], float(r[9] or 0), r[10], r[13], now,
                          (dec.get((r[0], *sorted((r[3], r[7])))) or {}).get("decision")) for r in rows])
    return sum(1 for r in rows if (r[0], *sorted((r[3], r[7]))) not in dec)


def refresh_pending(con, log=print):
    """Rebuild core.name_review_pending from review/candidates_new.csv and ref/alias_decisions.csv,
    so QA shows decisions recorded since the last update (by resolve-apply or the review UI).
    The CSV itself is left as it is; update drops decided pairs from it."""
    path = config.REVIEW_DIR / NEW_NAMES_FILE
    dec = _decisions()
    decided = {k for k, v in dec.items() if v["decided_by"] != "auto"}
    rows = []
    if path.exists():
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if (r["entity_type"], *sorted((r["a_key"], r["b_key"]))) not in decided:
                    rows.append([r[c] for c in REVIEW_COLS])
    n_wait = _write_pending(con, rows, dec)
    log(f"pending name list refreshed: {n_wait:,} pairs pending review, {len(rows) - n_wait:,} automatic "
        "decisions to verify")
    return n_wait


DECISION_COLS = ["entity_type", "from_name_key", "to_name_key", "decision", "decided_on", "notes",
                 "from_entries", "to_entries", "decided_by"]


def apply_decisions(log=print):
    """Copy filled-in decisions from review/candidates_*.csv into ref/alias_decisions.csv.

    decision 'same': the name with fewer entries is merged into the one with more. When
    spellings are linked through several pairs, the build merges the whole group into
    the member with the most entries (from_entries / to_entries are kept for that).
    decision 'different': recorded so the pair is not suggested again.
    A decision marked on an automatic one confirms it (same value) or changes it; either way it
    becomes decided_by 'human'. A person's decision is never replaced by an automatic one.
    """
    dec_path = config.REF_DIR / "alias_decisions.csv"
    existing = []
    if dec_path.exists():
        with open(dec_path, encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    by_pair = {(r["entity_type"], *sorted((r["from_name_key"], r["to_name_key"]))): r for r in existing}
    added = changed = 0
    today = dt.date.today().isoformat()
    for path in sorted(config.REVIEW_DIR.glob("candidates_*.csv")):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                key = (r["entity_type"], *sorted((r["a_key"], r["b_key"])))
                n = {r["a_key"]: int(r["a_entries"] or 0), r["b_key"]: int(r["b_entries"] or 0)}
                d = (r.get("decision") or "").strip().lower()
                if key in by_pair:  # backfill counts on rows recorded before they were kept
                    old = by_pair[key]
                    if not old.get("from_entries"):
                        old["from_entries"] = n.get(old["from_name_key"], "")
                        old["to_entries"] = n.get(old["to_name_key"], "")
                    if d in ("same", "different") and d != old["decision"].strip().lower():
                        log(f"changed: {r['entity_type']} {r['a_name']} / {r['b_name']}: {old['decision']} -> {d}")
                        old["notes"] = f"{(r.get('notes') or old['notes']).strip()} (was {old['decision']} on {old['decided_on']})"
                        old["decision"], old["decided_on"], old["decided_by"] = d, today, "human"
                        changed += 1
                    elif d in ("same", "different") and (old.get("decided_by") or "").strip() == "auto":
                        log(f"confirmed: {r['entity_type']} {r['a_name']} / {r['b_name']}: {d}")
                        old["decided_by"], old["decided_on"] = "human", today
                        changed += 1
                    continue
                if d not in ("same", "different"):
                    continue
                frm, to = (r["a_key"], r["b_key"]) if n[r["a_key"]] < n[r["b_key"]] else (r["b_key"], r["a_key"])
                row = {"entity_type": r["entity_type"], "from_name_key": frm, "to_name_key": to,
                       "decision": d, "decided_on": today,
                       "notes": (r.get("notes") or f"{r['a_name']} / {r['b_name']}").strip(),
                       "from_entries": n[frm], "to_entries": n[to], "decided_by": "human"}
                existing.append(row)
                by_pair[key] = row
                added += 1
    _write_decisions(existing)
    log(f"{added} new and {changed} changed decisions recorded in {dec_path}. "
        "Run `build-core --mode full` to apply merges.")
    return added + changed + apply_dog_decisions(log)


# ----------------------------------------------------------------------------- dogs with two dogIds

DOG_REVIEW_FILE = "dog_duplicates.csv"
DOG_REVIEW_COLS = ["group", "suggested", "dog_id", "dog_name", "sex", "colour", "born_month", "sire", "dam",
                   "first_run", "last_run", "gap_days", "race_runs", "trial_runs", "trainers",
                   "suggested_main_dog_id", "decision", "notes"]
DOG_ALIAS_COLS = ["from_dog_id", "to_dog_id", "decision", "decided_on", "notes"]


def _dog_alias_rows():
    path = config.REF_DIR / "dog_alias.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find_dog_duplicates(con, only_ids=None):
    """Groups of dogs (after existing aliases) that share a name they raced under, sire,
    dam and birth month. Littermates cannot share a name, so such a group is almost
    always one dog that GBGB gave a second dogId. Returns a list of groups, each a list
    of review rows (DOG_REVIEW_COLS without group/decision/notes)."""
    recorded = {(int(r["from_dog_id"]), int(r["to_dog_id"])) for r in _dog_alias_rows()
                if r["decision"].strip().lower() == "different"}
    groups = con.execute("""
        WITH dn AS (SELECT DISTINCT dog_uid AS dog_id, dog_name_key FROM core.run)
        SELECT list(DISTINCT d.dog_id ORDER BY d.dog_id)
        FROM dn JOIN core.dog d USING (dog_id)
        WHERE d.sire_id IS NOT NULL AND d.dam_id IS NOT NULL
        GROUP BY dn.dog_name_key, d.sire_id, d.dam_id, d.born_month
        HAVING count(DISTINCT d.dog_id) > 1""").fetchall()
    seen, out = set(), []
    for (ids,) in groups:
        key = frozenset(ids)
        if key in seen or (only_ids is not None and not key & only_ids):
            continue
        seen.add(key)
        rs = con.execute("""
            SELECT d.dog_id, d.dog_name, d.sex, d.colour, d.born_month, s.display_name, m.display_name,
                   d.first_run_date, d.last_run_date, d.n_race_runs, d.n_trial_runs,
                   (SELECT string_agg(DISTINCT t.display_name, '; ') FROM core.run r
                    JOIN core.trainer t USING (trainer_id) WHERE r.dog_uid = d.dog_id)
            FROM core.dog d LEFT JOIN core.parent_dog s ON s.parent_id = d.sire_id
            LEFT JOIN core.parent_dog m ON m.parent_id = d.dam_id
            WHERE d.dog_id IN (SELECT unnest(?)) ORDER BY d.first_run_date""", [list(ids)]).fetchall()
        main = max(rs, key=lambda r: (r[8], r[0]))[0]  # the dogId used most recently
        if all((r[0], main) in recorded for r in rs if r[0] != main):
            continue
        same_race = con.execute("""SELECT count(*) FROM (SELECT race_id FROM core.run WHERE dog_uid IN
                                   (SELECT unnest(?)) GROUP BY 1 HAVING count(DISTINCT dog_uid) > 1)""",
                                [list(ids)]).fetchone()[0]
        overlap = any(rs[i][8] >= rs[j][7] for i in range(len(rs)) for j in range(i + 1, len(rs)))
        if same_race or len({r[2] for r in rs if r[2]}) > 1:
            verdict = "not a duplicate (ran in the same race or sex differs: two dogs, names mixed up)"
        elif overlap:
            verdict = "likely same dog (second dogId used for a spell mid-career)"
        else:
            verdict = "likely same dog (new dogId after a gap)"
        grp = []
        for i, r in enumerate(rs):
            gap = "" if i == 0 else (r[7] - rs[i - 1][8]).days
            grp.append([verdict, r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], gap, r[9], r[10], r[11], main])
        out.append(grp)
    return out


def write_dog_review(con, only_ids=None, log=print):
    """Merge newly found duplicate groups into review/dog_duplicates.csv.

    Groups already in the file stay (with any decisions typed in); groups whose dogIds
    are all recorded in ref/dog_alias.csv drop out. Pending groups also go to
    core.dog_review_pending for QA."""
    path = config.REVIEW_DIR / DOG_REVIEW_FILE
    recorded = {int(r["from_dog_id"]) for r in _dog_alias_rows()}
    existing = defaultdict(list)
    if path.exists():
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                existing[r["group"]].append(r)
    keep, have = [], set()
    for g, rs in existing.items():
        ids = {int(r["dog_id"]) for r in rs}
        main = int(rs[0]["suggested_main_dog_id"])
        if not all(i in recorded for i in ids - {main}):
            keep.append(rs)
        have.add(frozenset(ids))
    new = [g for g in find_dog_duplicates(con, only_ids) if frozenset(r[1] for r in g) not in have]
    nxt = max([int(g) for g in existing] or [0]) + 1
    for g in new:
        keep.append([dict(zip(DOG_REVIEW_COLS, [nxt] + r + ["", ""])) for r in g])
        nxt += 1
    config.REVIEW_DIR.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=DOG_REVIEW_COLS)
        w.writeheader()
        for rs in keep:
            w.writerows(rs)
    con.execute("CREATE OR REPLACE TABLE core.dog_review_pending (grp INTEGER, dog_id BIGINT, dog_name VARCHAR, "
                "suggested VARCHAR, main_dog_id BIGINT)")
    rows = [(int(r["group"]), int(r["dog_id"]), r["dog_name"], r["suggested"], int(r["suggested_main_dog_id"]))
            for rs in keep for r in rs]
    if rows:
        con.executemany("INSERT INTO core.dog_review_pending VALUES (?,?,?,?,?)", rows)
    log(f"dog check: {len(new)} new groups of dogIds that look like one dog; {len(keep)} pending -> {path}")


def check_new_dogs(con, known_ids, log=print):
    """Dogs that were not in core.dog before this update (known_ids), checked against existing dogs."""
    ids = {r[0] for r in con.execute("SELECT dog_id FROM core.dog").fetchall()} - set(known_ids)
    log(f"dog check: {len(ids):,} new dogIds")
    write_dog_review(con, only_ids=ids, log=log)


def apply_dog_decisions(log=print):
    """Copy decisions from review/dog_duplicates.csv into ref/dog_alias.csv.

    A row marked 'same' maps its dog_id to the group's suggested_main_dog_id; 'different'
    is recorded so the group is not flagged again. Takes effect after a full build."""
    review = config.REVIEW_DIR / DOG_REVIEW_FILE
    if not review.exists():
        return 0
    rows = _dog_alias_rows()
    by_from = {r["from_dog_id"]: r for r in rows}
    today = dt.date.today().isoformat()
    added = changed = 0
    with open(review, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d = (r.get("decision") or "").strip().lower()
            if d not in ("same", "different") or r["dog_id"] == r["suggested_main_dog_id"]:
                continue
            note = (r.get("notes") or f"{r['dog_name']}: {r['suggested']}").strip()
            old = by_from.get(r["dog_id"])
            if old is None:
                row = {"from_dog_id": r["dog_id"], "to_dog_id": r["suggested_main_dog_id"], "decision": d,
                       "decided_on": today, "notes": note}
                rows.append(row)
                by_from[r["dog_id"]] = row
                added += 1
            elif old["decision"] != d or old["to_dog_id"] != r["suggested_main_dog_id"]:
                old.update({"to_dog_id": r["suggested_main_dog_id"], "decision": d, "decided_on": today,
                            "notes": f"{note} (was {old['decision']} on {old['decided_on']})"})
                changed += 1
    with open(config.REF_DIR / "dog_alias.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=DOG_ALIAS_COLS)
        w.writeheader()
        w.writerows(rows)
    log(f"dogs: {added} new and {changed} changed decisions recorded in ref/dog_alias.csv")
    return added + changed
