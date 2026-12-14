"""VariableFilter's comment parsing (VF_SPEC section 2), rebuilt for the comparison.

The vocabulary below is VF's lexicon as data (stems by family, severity prefixes, locations and phases, flags), so the
rebuild parses the same way; the scanner and the per-run columns are written afresh from the spec.
"""
import re

import numpy as np

# (alternatives, event, family). Families: break, line, interf, clear, shape, health.
STEMS = [
    ("QUICKAWAY QUICKAW QAWAY QAW", "qaw", "break"),
    ("SLOWAWAY SLOWAW SAWAY SAW", "saw", "break"),
    ("MODERATELYAWAY MODAWAY MODAW MAW", "modaway", "break"),
    ("MISSEDBREAK MISSEDBRK MSDBREAK MSDBRK MSDBK MISSEDBK", "msdbrk", "break"),
    ("EARLYPACE EPACE EARLYP EP", "ep", "break"),
    ("LACKEDEARLYPACE LACKEDEPACE LCKEPACE LCKEP LACKEDEP BTNFOREP BEATENFOREP", "lckep", "break"),
    ("UPWITHTRAP JUMPEDWELL JPWELL JPDWELL", "upwithtrap", "break"),
    ("SWERVED SWVD SWV", "swv", "break"),
    ("PECKED PKD", "pkd", "break"),
    ("TURNEDINTRAP TRNDINTRAP TURNEDINTP", "turnedintrap", "break"),
    ("RAILED RAILS RLS RAIL", "rails", "line"),
    ("MIDDLE MID", "mid", "line"),
    ("WIDE W", "wide", "line"),
    ("CROWDED CRD CROWD", "crd", "interf"),
    ("BUMPED BMPD BMP BUMP", "bmp", "interf"),
    ("BLOCKED BLKD BLK", "blk", "interf"),
    ("BAULKED BAULK BLKED", "baulk", "interf"),
    ("FORCEDTOCHECK FORCEDTOCK FORCEDTCK FCDTOCHECK FCDTOCK FCDTCK FCDCK FCDTOBCK FCDBCK FTCK FCK CHECKEDSOUGH "
     "CKSOUGH CKSGH CHECKED CHECKING CHKD CKG CK", "ck", "interf"),
    ("FORCEDWIDE FCDVWIDE FCDWIDE FCDVW FCDW", "fcdw", "interf"),
    ("STRUCKINTO STCKINTO STRUCK", "struck", "interf"),
    ("AWKWARD AWK", "awk", "interf"),
    ("CUTIN", "mvdoff", "interf"),
    ("HIT", "hit", "interf"),
    ("STUMBLED STMBLD STB", "stb", "interf"),
    ("BROUGHTDOWN BRTDWN FELL FLL", "fell", "interf"),
    ("KNOCKEDOVER KNOCKEDOFF KO", "ko", "interf"),
    ("HITRAILS HITRLS HITRL", "hitrls", "interf"),
    ("IMPEDED IMPD IMP", "imp", "interf"),
    ("MOVEDOFF MVDOFF", "mvdoff", "interf"),
    ("CLIPPEDHEELS CLIPPEDHLS CLPDHLS CLIPPED", "clipped", "interf"),
    ("TOOKTHEFLOOR TOOKFLOOR SLIPPED SLPD", "slipped", "interf"),
    ("ALWAYSCLEAR CLEARRUN CLRRUN CLRRN CLEAR CLR LFTCLR LEFTCLEAR", "clr", "clear"),
    ("SOONCLEAR SNCLEAR SNCLR", "snclr", "clear"),
    ("MISSEDTROUBLE MSDTROUBLE MISSEDTBL MSDTBL MSDTRBL", "msdtbl", "clear"),
    ("DREWCLEAR DRWCLEAR DRWCLR", "drewclr", "clear"),
    ("ALWAYSLED ALWAYSLD ALED ALD", "ald", "shape"),
    ("SOONLED SOONLD SNLED SNLD", "snld", "shape"),
    ("LEDBRIEFLY LDBRIEFLY LDBRFLY LEDBRFLY", "led", "shape"),
    ("LED LD", "led", "shape"),
    ("ALWAYS2ND ALWAYSSECOND A2ND SOONSECOND SOON2ND SECONDFROM SN2ND 2NDFROM 2NDFR 2ND SECOND", "second", "shape"),
    ("ALWAYSHANDY STAYEDHANDY SOONHANDY AWHANDY AHANDY AHNDY SNHANDY ALWAYSHNDY STYDHNDY SNHNDY HANDY HNDY",
     "handy", "shape"),
    ("DISPUTEDLEAD DISPLEAD DISPLD DISP", "disp", "shape"),
    ("CHALLENGED CHL", "chl", "shape"),
    ("RANONWELL RNONWELL RANONWLL RNONWLL RANONLATE RNONLATE RANONSTRONG RANONSTR RANON RNON RAN", "ranon", "shape"),
    ("FINISHEDWELL FINWELL FINWLL FINVSTR FINSTRONG FINSTR FINBEST STRONGFINISH STRFIN STRONGFIN", "finwell", "shape"),
    ("WONWELL WONWLL WNWLL WONEASILY WONEASY", "wonwell", "shape"),
    ("JUSTHELDON HELDON HLDON HLD", "hldon", "shape"),
    ("EVERYCHANCE EVCHANCE EVCH", "evch", "shape"),
    ("STAYEDON STAYEDBEST STYDBEST STYDBST STYDON STAYED STYD", "styd", "shape"),
    ("CAMEAGAIN CMAG", "cmag", "shape"),
    ("OUTPACED OUTPCD", "outpaced", "shape"),
    ("CAUGHT CGHT", "caught", "shape"),
    ("NEVERSHOWED NVSHOWED NVSHW NEVERSHOWN", "nvshw", "shape"),
    ("GOINGWELL GNGWLL GNGWELL", "gngwell", "shape"),
    ("DISINTERESTED NOTCHASING DINT", "dint", "shape"),
    ("FADED FD", "faded", "shape"),
    ("GREEN", "green", "shape"),
    ("DISQUALIFIED DISQ", "disq", "shape"),
    ("EASED ESD", "eased", "health"),
    ("STOPPED STPD PULLEDUP BROKEDOWN", "stopped", "health"),
    ("FINISHEDLAME FINLAME FINLM LAME FINCRAMPED FINCRMP CRAMPED CRMP", "lame", "health"),
]
SEVERITY = [("VERYBADLY VBADLY VB", 3.0), ("BADLY BAD B", 2.0), ("VERY V", 2.0), ("SLIGHTLY SLTLY SLT", 0.5)]
# (alternatives, location, phase): 1 start / run-up, 2 first bends, 3 later bends, 4 run-in, 0 unknown
LOCATIONS = [
    ("START STT STRT", "stt", 1), ("RUNUP RNUP", "runup", 1),
    ("1ST", "b1", 2), ("1/4", "q1", 2), ("1/2", "q2", 3), ("3/4", "q3", 3),
    ("1", "b1", 2), ("2", "b2", 2), ("3", "b3", 3), ("4", "b4", 3), ("5", "b5", 3), ("6", "b6", 3), ("7", "b7", 3),
    ("8", "b8", 3), ("RUNIN RNIN", "runin", 4), ("NEARLINE NEARLN NRLINE NRLN", "nrln", 4), ("LINE", "line", 4),
    ("EARLY E", "early", 2), ("BENDS STRAIGHTS", "bends", 0), ("H", "hurdle", 0), ("LATE", "late", 4),
    ("TH'OUT THROUGHOUT THRUOUT", "thout", 0),
]
CONNECTORS = "FROM FR TILL TIL TO T"
FLAGS = {"HNDTM": "handtime", "HANDTIME": "handtime", "HT": "handtime", "HANDTIMED": "handtime",
         "TKREC": "tkrec", "TRACKRECORD": "tkrec", "HANDSLIP": "handslip", "HS": "handslip",
         "REQUL": "requal", "REQ": "requal"}

STEM = {a: (ev, fam) for alts, ev, fam in STEMS for a in alts.split()}
SEV = {a: m for alts, m in SEVERITY for a in alts.split()}
LOC = {a: (nm, ph) for alts, nm, ph in LOCATIONS for a in alts.split()}


def _alternation(words):
    return "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True))


_RX = re.compile(
    r"(?P<flag>\([^)]*\))"
    rf"|(?P<sev>{_alternation(SEV)})?(?P<stem>{_alternation(STEM)})"
    rf"|(?P<loc>{_alternation(LOC)})"
    rf"|(?P<conn>{_alternation(CONNECTORS.split())})"
    r"|(?P<sep>[\s,&\-\.;:/]+)"
    rf"|(?P<sevonly>{_alternation(SEV)})")

INTERF = sorted({ev for _, ev, f in STEMS if f == "interf"})
BREAK = sorted({ev for _, ev, f in STEMS if f == "break"})
SHAPE = sorted({ev for _, ev, f in STEMS if f == "shape"})
HEALTH = sorted({ev for _, ev, f in STEMS if f == "health"})
FLAG_NAMES = sorted(set(FLAGS.values()) | {"other"})
LINE_VALUE = {"rails": 0.0, "mid": 1.0, "wide": 2.0}
COLUMNS = ([f"brk_{e}" for e in BREAK] + [f"if_{e}" for e in INTERF] + [f"if_ph{p}" for p in range(5)]
           + [f"sh_{e}" for e in SHAPE] + [f"hl_{e}" for e in HEALTH] + [f"fl_{f}" for f in FLAG_NAMES]
           + ["clr", "led_early", "led_late", "line_start", "line_end", "if_any", "n_events", "unparsed"])


def scan(text):
    """Left-to-right scan -> (events, flags, unparsed characters). An event is [name, family, severity, phases,
    locations]; a location attaches to the events still without one (else the last event), never across a comma."""
    s, i = text.upper(), 0
    events, flags, bad, waiting = [], [], 0, []
    while i < len(s):
        m = _RX.match(s, i)
        if not m or m.end() == i:
            bad, i = bad + 1, i + 1
            continue
        i = m.end()
        if m["flag"]:
            flags.append(FLAGS.get(re.sub(r"[^A-Z0-9]", "", m["flag"]), "other"))
        elif m["stem"]:
            ev, fam = STEM[m["stem"]]
            e = [ev, fam, SEV[m["sev"]] if m["sev"] else 1.0, [], []]
            events.append(e)
            waiting = [x for x in waiting if not x[3]] + [e]
        elif m["loc"]:
            nm, ph = LOC[m["loc"]]
            for x in [x for x in waiting if not x[3]] or waiting[-1:]:
                x[3].append(ph)
                x[4].append(nm)
        elif m["sep"] and "," in m["sep"]:
            waiting = []
        elif m["sevonly"] and events:
            events[-1][2] = SEV[m["sevonly"]]
    return events, flags, bad


def parse(text):
    """Per-run columns (COLUMNS) for one comment."""
    events, flags, bad = scan(text or "")
    r = dict.fromkeys(COLUMNS, 0.0)
    lines = []
    for ev, fam, sev, phs, locs in events:
        if fam == "break":
            r[f"brk_{ev}"] += sev
        elif fam == "line":
            lines.append(LINE_VALUE[ev] + (1.0 if ev == "wide" and sev >= 2 else 0.0))
        elif fam == "interf":
            r[f"if_{ev}"] += sev
            for p in phs or [0]:
                r[f"if_ph{p}"] += sev / max(len(phs), 1)
        elif fam == "clear":
            r["clr"] = 1.0
        elif fam == "shape":
            r[f"sh_{ev}"] = 1.0
            if ev in ("led", "snld", "ald"):
                if ev == "ald" or (ev == "snld" and not locs) or (locs and locs[0] in ("stt", "runup", "b1", "q1", "early")):
                    r["led_early"] = 1.0
                if ev == "ald" or any(x in ("runin", "nrln", "line", "late") for x in locs):
                    r["led_late"] = 1.0
        else:
            r[f"hl_{ev}"] = 1.0
    for f in flags:
        r[f"fl_{f}"] = 1.0
    r["line_start"] = lines[0] if lines else np.nan
    r["line_end"] = lines[-1] if lines else np.nan
    r["if_any"] = float(any(r[f"if_{e}"] > 0 for e in INTERF))
    r["n_events"] = float(len(events))
    r["unparsed"] = float(bad)
    return r
