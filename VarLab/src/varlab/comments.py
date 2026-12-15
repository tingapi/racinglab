"""E3 comments (docs/PILOT.md step 3; vocabulary in docs/COMMENTS.md): parse `comment_raw` into per-run measures.

Each distinct comma-separated token is parsed once (Python, regex) into cmt.token: a category and label, modifiers
(badly, very), where (bends, run-up, start, run-in, near the line) and, for running lines, the start and end line.
SQL then gathers the tokens of each run into meas.cmt (one row per run with a comment).

Bend notation (Valley Greyhounds / Towcester key): "1" = at the 1st bend; "1/2" = between the 1st and 2nd bends;
"1-2" = from the 1st to the 2nd; "1&2" = at both. Any of these give bend_min .. bend_max. A trouble event is EARLY
when it is at the start, the run-up or starts at bend 1 or 2, and LATE when it reaches bend 3 or later, the run-in or
near the line (a span can be both). "(HT)" (hand-timed, inferred: whole races without away times) and "(Handslip)"
(hand-slipped solo trials, inferred) are markers, not running comments.

Measures depend only on the run's own race (race-level trouble counts are within the race), so the as-at harness
can use them cut to earlier days. Results of the race itself: never inputs for the same race.
"""
import re

import pyarrow as pa

# core (lower case, no punctuation) -> (category, label)
CORES = {}


def _add(cat, label, *names):
    for n in names:
        CORES[n.lower()] = (cat, label)


_add("break", "quick", "QAw", "QuickAway", "QAway", "QkAw")
_add("break", "vquick", "VQAw", "VQuickAway")
_add("break", "slow", "SAw", "SlAw", "SlowAway", "SAway", "SlwAw")
_add("break", "vslow", "VSAw", "VSlAw", "VSlowAway")
_add("break", "missed", "MsdBrk", "MsdBk", "MissedBreak", "MsdBreak")
_add("break", "even", "EvAw", "EvenAway")
_add("pace", "early", "EP", "EPace", "EarlyPace")
_add("pace", "lacked", "LckEP", "LckdEP", "LackedEP", "LckEPace")
_add("lead", "led", "Led", "Ld")
_add("lead", "always", "ALed", "ALd", "AlwaysLed", "AlwLed")
_add("lead", "soon", "SnLd", "SnLed", "SoonLed")
_add("lead", "led_to", "LedTo", "LdTo")
_add("lead", "challenged", "Chl", "Chll", "Chal", "Challenged")
_add("lead", "drew_clear", "DrwClr", "DrewClear", "DrwClear")
_add("lead", "left_clear", "LftClr", "LeftClear")
_add("lead", "held_on", "HldOn", "HeldOn")
_add("trouble", "crowded", "Crd", "Crowded")
_add("trouble", "bumped", "Bmp", "Bumped")
_add("trouble", "baulked", "Blk", "Baulked")
_add("trouble", "checked", "FcdTCk", "FcdToCk", "FcdCk", "FcdCheck", "Ck", "Checked", "Chkd", "Ckd")
_add("trouble", "forced_wide", "FcdWd", "FcdWide", "ForcedWide")
_add("trouble", "impeded", "Imp", "Impeded")
_add("trouble", "knocked_over", "KO", "KnockedOver", "KnkdOvr")
_add("trouble", "fell", "Fell", "Fll", "Fl")
_add("trouble", "stumbled", "Stmb", "Stumbled", "Stmbl")
_add("trouble", "awkward", "Awk", "Awkward")
_add("trouble", "struck_rail", "StkRl", "StruckRail")
_add("trouble", "ran_off", "RnOff", "RanOff")
_add("trouble", "interfered", "DInt", "Int", "Interfered")
_add("trouble", "lame", "Lm", "Lame", "CmOffLm", "CameOffLame")
_add("finish", "ran_on", "RanOn", "RnOn")
_add("finish", "fin_well", "FinWell", "FnWll", "FinWll", "FnWell")
_add("finish", "strong", "StrFn", "StrongFin", "StrFin")
_add("finish", "came_again", "CmAgn", "CameAgain")
_add("finish", "stayed", "Styd", "Stayed", "StydOn")
_add("finish", "faded", "Fdd", "Faded")
_add("finish", "outpaced", "OutP", "Outpaced")
_add("finish", "never_showed", "NvrShwd", "NeverShowed")
_add("finish", "eased", "Eased")
_add("finish", "stopped", "Stppd", "Stopped")
_add("finish", "waited", "Wtd", "Waited")
_add("run", "every_chance", "EvCh", "EveryChance", "EvChance")
_add("run", "clear_run", "ClrRun", "ClearRun", "ClrRn")
_add("run", "missed_trouble", "MsdTrbl", "MissedTrouble")
_add("marker", "hand_timed", "(HT)", "HT", "(HndTm)", "(HandTime)", "(HandTimed)", "(HTm)")
_add("marker", "handslip", "(Handslip)", "Handslip", "(HS)", "(HandSlip)")
_add("marker", "requalify", "(ReQul)", "(ReQual)", "(Requal)")
_add("marker", "no_race", "(NoRace)")
_add("marker", "disqualified", "Disq", "(Disq)")
# variants found in the data (2026-12-12)
_add("break", "slow", "SlowAw", "SlAway", "UpWithTrap", "UpWthTrps", "UpWithTraps", "TndInTrps", "TurnedInTraps")
_add("break", "vslow", "VerySlowAway", "VerySlowAw")
_add("break", "quick", "QuickAw")
_add("break", "vquick", "VeryQuickAway", "VeryQuickAw")
_add("break", "moderate", "ModAw", "ModAway", "ModeratelyAway", "MdAw")
_add("break", "missed", "MissedBrk", "MsdBreak")
_add("pace", "early", "EarlyP", "EPce")
_add("pace", "lacked", "LackedEPace", "LackedEarlyPace", "LckdEPace", "LckEPce")
_add("lead", "handy", "AHandy", "AlwaysHandy", "Handy", "AlwHandy")
_add("lead", "second", "2nd", "2nd ", "Second")
_add("lead", "disputed", "Disp", "Disputed")
_add("lead", "challenged", "ChlTh'out", "ChllThrOut")
_add("finish", "ran_on", "RanOnLate", "RanOnWell", "RnOnLate")
_add("finish", "came_again", "CmAg")
_add("finish", "strong", "FinStr", "WonWell", "StrongFinish")
_add("trouble", "stumbled", "Stb", "Stmbld")
_add("trouble", "checked", "ForcedToCheck", "FcdTo")
_add("trouble", "struck_rail", "HitRls", "HitRails", "HitRl")
_add("trouble", "crowded_mild", "SltCrd", "SlightlyCrowded")
_add("run", "moved_off", "MvdOff", "MovedOff")
_add("run", "green", "Green")
_add("lead", "handy", "SnHandy")
_add("lead", "second", "A2nd", "Always2nd", "Al2nd")
_add("lead", "drew_clear", "SnClr", "SoonClear")
_add("finish", "fin_well", "FinishedWell", "FinWel")
_add("finish", "strong", "RanOnStr", "RanOnStrongly")
_add("break", "slow", "TurnedInTrap", "TndInTrp")
_add("marker", "no_trial", "(NoTrial)")
_add("marker", "track_record", "(TkRec)", "(TrkRec)")
_add("lead", "handy", "AHndy")
_add("lead", "disputed", "DispLead")
_add("lead", "challenged", "ChlE")
_add("lead", "second", "AlwaysSecond")
_add("lead", "drew_clear", "SnClear")
_add("break", "quick", "JpWell", "JumpedWell")
_add("finish", "faded", "Fd")
_add("finish", "strong", "WnWll", "FinVStr", "StydBest")
_add("finish", "ran_on", "RnOnWell")
_add("finish", "stayed", "StayedOn")
_add("finish", "never_showed", "NvShw")
_add("finish", "eased", "Esd")
_add("trouble", "checked", "Checking", "ForcedToCk", "CkSough")
_add("trouble", "lame", "FinLm", "FinLame")
_add("run", "missed_trouble", "MsdTbl")
_add("run", "not_chasing", "NotChasing", "NtChasing", "NotChase")

LINES = {"rls": "rails", "rails": "rails", "railed": "rails", "rl": "rails",
         "mid": "middle", "middle": "middle", "md": "middle",
         "w": "wide", "wide": "wide", "wd": "wide", "vw": "wide", "vwide": "wide"}
LINE_POS = {"rails": 0.0, "middle": 1.0, "wide": 2.0}
TROUBLE_SEVERE = {"fell", "knocked_over", "checked", "baulked", "stumbled", "ran_off", "lame"}

_PLACE = {"rnup": "runup", "runup": "runup", "stt": "start", "start": "start", "rnin": "runin", "runin": "runin",
          "nrln": "nearline", "nearline": "nearline", "nrline": "nearline", "nearln": "nearline",
          "early": "runup"}     # 'LedEarly', 'ChlEarly': early in the race
# a location at the end: bends (1, 1&2, 1/4, 2/3-4, Fr1, To3, 1To3, 1-RnIn), place words, or 'throughout'
_ATOM = r"(?:\d+|RnUp|RunUp|Stt|Start|RnIn|RunIn|NrLn|NearLine|NrLine|NearLn|Early)"
_LOC_RE = re.compile(r"(?:(?:Fr|From|To|T|-)?\s*" + _ATOM + r"(?:\s*(?:[&/\-]|To|T)\s*" + _ATOM + r")*"
                     r"|Th'?out|ThrOut|Throughout)\s*[&]?\s*$", re.I)
_LINE_RE = re.compile(r"^(rls|rails|railed|mid|middle|w|wide|vw|vwide|verywide)"
                      r"(?:to|t|-|2)?(rls|rails|mid|middle|w|wide)?$", re.I)
_MODS = (("verybadly", "badly"), ("vb", "badly"), ("badly", "badly"), ("bd", "badly"), ("b", "badly"),
         ("very", "very"), ("v", "very"), ("slightly", "mild"), ("slt", "mild"))
LINES.update({"vwide": "wide", "verywide": "wide"})


def _item(**kw):
    out = dict(cat=None, label=None, badly=False, very=False, bend_min=None, bend_max=None, runup=False,
               start=False, runin=False, nearline=False, line_start=None, line_end=None)
    out.update(kw)
    return out


def _location(t):
    """(stem, location fields) with the trailing location removed."""
    loc = {}
    m = _LOC_RE.search(t)
    if m and m.start() > 0:
        spec = m.group(0)
        digits = [int(d) for d in re.findall(r"\d+", spec) if 0 < int(d) <= 12]
        if digits:
            loc["bend_min"], loc["bend_max"] = min(digits), max(digits)
        for word, place in _PLACE.items():
            if re.search(word, spec, re.I):
                loc[place] = True
        if re.search(r"th'?out|throughout", spec, re.I):
            loc.update(bend_min=1, bend_max=12, runin=True)
        if re.match(r"\s*(?:To|T)\s*\d", spec, re.I) and "bend_max" in loc:   # 'to bend n': from the start
            loc["bend_min"] = 1
        t = t[:m.start()]
    return t.strip(" &-"), loc


def _word(w):
    """One word (no location): a running line, or a core with an optional modifier. None if unknown."""
    lm = _LINE_RE.match(w)
    if lm:
        a = LINES[lm.group(1).lower()]
        b = LINES[lm.group(2).lower()] if lm.group(2) else a
        return dict(cat="line", label=a if a == b else f"{a}_to_{b}", line_start=a, line_end=b)
    low = w.lower()
    if low in CORES:
        c, lab = CORES[low]
        return dict(cat=c, label=lab)
    for pre, mod in _MODS:
        if low.startswith(pre) and low[len(pre):] in CORES:
            c, lab = CORES[low[len(pre):]]
            if mod == "mild" and lab == "crowded":
                lab = "crowded_mild"
            return dict(cat=c, label=lab, badly=mod == "badly", very=mod == "very")
    return None


def _segment(stem):
    """Split a run-together stem into known words (shortest split), e.g. SAwEP -> SAw + EP, QAwMid, MidCrd."""
    n = len(stem)
    best = [None] * (n + 1)
    best[0] = []
    for i in range(n):
        if best[i] is None:
            continue
        for j in range(i + 1, n + 1):
            w = _word(stem[i:j])
            if w is not None and (best[j] is None or len(best[j]) > len(best[i]) + 1):
                best[j] = best[i] + [w]
    return best[n]


def parse_token(tok):
    """List of items (dicts: cat, label, badly, very, bend_min, bend_max, runup, start, runin, nearline,
    line_start, line_end) for one comma-separated token; [item with cat None] if not understood."""
    t = tok.strip()
    if not t:
        return [_item()]
    if t.lower() in CORES:  # markers and exact cores first, e.g. "(HT)"
        c, lab = CORES[t.lower()]
        return [_item(cat=c, label=lab)]
    parts = []
    for p in re.split(r"&(?=[A-Za-z(])", t):   # Crd&Led1: words joined by '&' (Crd1&RnIn: a location, kept)
        if parts and re.fullmatch(_ATOM, p.strip(), re.I):
            parts[-1] += "&" + p
        elif p.strip():
            parts.append(p)
    items, shared = [], {}
    for p in reversed(parts):               # the location at the end applies to every joined word
        stem, loc = _location(p.strip())
        loc = loc or shared
        shared = loc
        words = _word(stem) and [_word(stem)] or (_segment(stem.replace("-", "")) if len(stem) <= 30 else None)
        if not words:
            return [_item()]
        items = [_item(**w, **loc) for w in words] + items
    return items or [_item()]


def build_tokens(con, events="canon.event", log=print):
    """cmt.token: every distinct token of events.comment_raw, parsed into one or more items, with its count."""
    toks = con.execute(f"""SELECT t, count(*) FROM (SELECT trim(unnest(string_split(comment_raw, ','))) AS t
                           FROM {events} WHERE comment_raw IS NOT NULL) WHERE t <> '' GROUP BY 1""").fetchall()
    names = ["token", "n", "item", "cat", "label", "badly", "very", "bend_min", "bend_max", "runup", "start", "runin",
             "nearline", "line_start", "line_end"]
    rows = []
    for t, n in toks:
        for i, p in enumerate(parse_token(t)):
            rows.append((t, n, i, *(p[c] for c in names[3:])))
    con.execute("CREATE SCHEMA IF NOT EXISTS cmt")
    con.execute("""CREATE OR REPLACE TABLE cmt.token (token VARCHAR, n BIGINT, item INTEGER, cat VARCHAR,
                   label VARCHAR, badly BOOLEAN, very BOOLEAN, bend_min INTEGER, bend_max INTEGER, runup BOOLEAN,
                   start BOOLEAN, runin BOOLEAN, nearline BOOLEAN, line_start VARCHAR, line_end VARCHAR)""")
    if rows:
        tbl = pa.table({c: [r[i] for r in rows] for i, c in enumerate(names)})
        con.register("_tok", tbl)
        con.execute("INSERT INTO cmt.token SELECT * FROM _tok")   # one Arrow insert (executemany is row by row)
        con.unregister("_tok")
    tot = sum(n for _, n in toks)
    ok = con.execute("SELECT sum(n) FROM (SELECT token, any_value(n) AS n FROM cmt.token GROUP BY token "
                     "HAVING bool_and(cat IS NOT NULL))").fetchone()[0] or 0
    log(f"cmt.token: {len(toks):,} distinct tokens, {ok / tot:.1%} of {tot:,} token uses parsed" if tot else
        "cmt.token: no comments")
    return ok / tot if tot else None


_LP = "CASE {c} WHEN 'rails' THEN 0.0 WHEN 'middle' THEN 1.0 WHEN 'wide' THEN 2.0 END"
_SEVERE = ", ".join(f"'{s}'" for s in sorted(TROUBLE_SEVERE))
_EARLY = "(k.start OR k.runup OR k.bend_min <= 2)"
_LATE = "(k.runin OR k.nearline OR k.bend_max >= 3)"

SQL = f"""
CREATE OR REPLACE TABLE {{table}} AS
WITH u AS (
    SELECT race_id, runner_id, unnest(generate_series(1, len(string_split(comment_raw, ',')))) AS pos,
           trim(unnest(string_split(comment_raw, ','))) AS token
    FROM {{events}} WHERE comment_raw IS NOT NULL
), r AS (
    SELECT u.race_id, u.runner_id,
        count(DISTINCT u.pos) AS n_tokens, count(DISTINCT u.pos) FILTER (WHERE k.cat IS NULL) AS n_unparsed,
        bool_or(k.cat = 'break' AND k.label IN ('quick', 'vquick')) AS break_quick,
        bool_or(k.cat = 'break' AND k.label IN ('slow', 'vslow', 'missed')) AS break_slow,
        bool_or(k.cat = 'break' AND k.label = 'moderate') AS break_moderate,
        bool_or(k.cat = 'break' AND k.label = 'missed') AS break_missed,
        bool_or(k.cat = 'pace' AND k.label = 'early') AS early_pace,
        bool_or(k.cat = 'pace' AND k.label = 'lacked') AS lacked_ep,
        bool_or(k.cat = 'lead' AND k.label IN ('led', 'led_to', 'always', 'soon')) AS led,
        bool_or(k.cat = 'lead' AND (k.label IN ('always', 'soon', 'led_to') OR
                (k.label IN ('led', 'disputed', 'second', 'handy') AND {_EARLY})))
            AS led_early,
        bool_or(k.cat = 'lead' AND k.label = 'always') AS always_led,
        bool_or(k.cat = 'lead' AND k.label = 'challenged') AS challenged,
        bool_or(k.cat = 'line' AND (k.line_start = 'rails' OR k.line_end = 'rails')) AS line_rails,
        bool_or(k.cat = 'line' AND (k.line_start = 'middle' OR k.line_end = 'middle')) AS line_middle,
        bool_or(k.cat = 'line' AND (k.line_start = 'wide' OR k.line_end = 'wide')) AS line_wide,
        avg(({_LP.format(c='k.line_start')} + {_LP.format(c='k.line_end')}) / 2) FILTER (WHERE k.cat = 'line')
            AS line_pos,
        count(*) FILTER (WHERE k.cat = 'trouble') AS tr_count,
        bool_or(k.cat = 'trouble') AS tr_any,
        bool_or(k.cat = 'trouble' AND {_EARLY}) AS tr_early,
        bool_or(k.cat = 'trouble' AND {_LATE}) AS tr_late,
        bool_or(k.cat = 'trouble' AND (k.badly OR k.label IN ({_SEVERE}))) AS tr_severe,
        bool_or(k.cat = 'trouble' AND k.label = 'fell') AS tr_fell,
        bool_or(k.cat = 'lead' AND k.label IN ('handy', 'second', 'disputed', 'challenged')) AS prominent,
        bool_or(k.cat = 'finish' AND k.label IN ('ran_on', 'fin_well', 'strong', 'came_again', 'stayed')) AS fin_strong,
        bool_or(k.cat = 'finish' AND k.label IN ('faded', 'outpaced', 'eased', 'stopped', 'never_showed')) AS fin_weak,
        bool_or(k.cat = 'run' AND k.label = 'clear_run') AS clear_run,
        bool_or(k.cat = 'run' AND k.label = 'every_chance') AS every_chance,
        bool_or(k.cat = 'marker' AND k.label = 'hand_timed') AS hand_timed,
        bool_or(k.cat = 'marker' AND k.label = 'handslip') AS handslip,
        bool_or(k.cat = 'marker' AND k.label = 'requalify') AS requalify,
        bool_or(k.cat = 'run' AND k.label = 'not_chasing') AS not_chasing,
        -- the run says nothing about ability: eased, stopped, lame or fell (speed_par is not given; varlab.speed_par)
        bool_or(k.label IN ('eased', 'stopped', 'lame', 'fell')) AS unhealthy
    FROM u LEFT JOIN cmt.token k USING (token)
    GROUP BY u.race_id, u.runner_id
)
SELECT r.*,
    sum(tr_any::INT) OVER w AS race_n_tr,
    sum(tr_early::INT) OVER w - tr_early::INT AS race_others_tr_early,
    sum(tr_any::INT) OVER w = 0 AS race_clean
FROM r WINDOW w AS (PARTITION BY race_id)
"""


def build(con, events="canon.event", table="meas.cmt", log=print):
    """cmt.token and meas.cmt (one row per run with a comment)."""
    build_tokens(con, events, log)
    con.execute("CREATE SCHEMA IF NOT EXISTS " + table.split(".")[0])
    con.execute(SQL.format(table=table, events=events))
    n = con.execute(f"SELECT count(*), sum(n_unparsed) / sum(n_tokens), avg(tr_any::INT), avg(race_clean::INT) "
                    f"FROM {table}").fetchone()
    if n[0]:
        log(f"{table}: {n[0]:,} runs; {n[1]:.1%} of tokens unparsed; trouble in {n[2]:.1%} of runs; "
            f"{n[3]:.1%} of runs in races with no trouble noted")
    return n[0]


FEAT_SQL = """
CREATE OR REPLACE TABLE {table} AS
SELECT f.*, c.* EXCLUDE (race_id, runner_id),
    -- speed_par qualified by the comments (the human, 2026-12-12): clean = no trouble noted for the runner, and not
    -- hand-timed; clean_race = no trouble noted for anyone in the race; traffic = trouble noted for the runner
    CASE WHEN c.tr_any IS FALSE AND NOT coalesce(c.hand_timed, FALSE) THEN f.speed_par END AS speed_par_clean,
    CASE WHEN c.race_clean AND NOT coalesce(c.hand_timed, FALSE) THEN f.speed_par END AS speed_par_cleanrace,
    CASE WHEN c.tr_any THEN f.speed_par END AS speed_par_traffic,
    CASE WHEN c.tr_any IS FALSE THEN f.nfp END AS nfp_clean,
    CASE WHEN c.tr_any THEN f.nfp END AS nfp_traffic,
    -- trouble-corrected speed figure (varlab.trouble): what trouble cost the run, added back
    t.trouble_lost, f.speed_par + coalesce(t.trouble_lost, 0.0) AS speed_par_net   -- no comment: nothing to add
FROM {speed_par} f LEFT JOIN {cmt} c USING (race_id, runner_id) LEFT JOIN ({lost}) t USING (race_id, runner_id)
ORDER BY f.event_seq, f.start_pos, f.runner_id
"""


def combine(con, speed_par="meas.speed_par", cmt="meas.cmt", table="meas.feat", events="canon.event",
            cost="meas.trouble_cost", trouble_costs=True, log=print):
    """meas.feat = meas.speed_par + comment measures + comment-qualified speed vs par: what features are built from.
    Fits the trouble costs (varlab.trouble) first if `cost` does not exist yet (the CLI always refits them);
    trouble_costs=False leaves trouble_lost / speed_par_net NULL."""
    from . import trouble
    if trouble_costs:
        if not con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name || '.' || table_name = ?",
                           [cost]).fetchone()[0]:
            trouble.fit(con, events=events, speed_par=speed_par, table=cost, log=log)
        lost = trouble.lost_sql(events, speed_par, cost)
    else:
        lost = "SELECT NULL::BIGINT AS race_id, NULL::BIGINT AS runner_id, NULL::DOUBLE AS trouble_lost WHERE FALSE"
    con.execute(FEAT_SQL.format(table=table, speed_par=speed_par, cmt=cmt, lost=lost))
    n = con.execute(f"SELECT count(*), count(speed_par_clean), count(speed_par_traffic), count(speed_par_cleanrace) FROM {table}"
                    ).fetchone()
    log(f"{table}: {n[0]:,} runs; speed_par_clean {n[1]:,}, speed_par_traffic {n[2]:,}, speed_par_cleanrace {n[3]:,}")
    return n[0]
