"""Parsers for the text fields in the GBGB JSON.

Every parser takes the raw text (as stored in the raw layer) and returns typed values.
Empty input returns None. Input in an unknown format raises ParseError, which the core
build records in core.parse_issue (the raw value is always kept, never dropped).
"""
import datetime as dt
import re


class ParseError(ValueError):
    pass


def _blank(s):
    return s is None or str(s).strip() == ""


# ----------------------------------------------------------------------------- basics

def to_int(s):
    if _blank(s):
        return None
    try:
        f = float(s)
    except ValueError:
        raise ParseError(f"not a number: {s!r}")
    if f != int(f):
        raise ParseError(f"not an integer: {s!r}")
    return int(f)


def to_float(s):
    if _blank(s):
        return None
    try:
        return float(str(s).strip())
    except ValueError:
        raise ParseError(f"not a number: {s!r}")


def to_weight(s, lo=18.0, hi=45.0):
    """Race-day weight in kg, or None when blank, 0 (GBGB's "not given") or outside lo..hi
    (keying errors such as 2666 for 26.66). Text that is not a number raises ParseError."""
    w = to_float(s)
    return w if w is not None and lo <= w <= hi else None


def to_bool(s):
    if _blank(s):
        return None
    v = str(s).strip().lower()
    if v in ("true", "1"):
        return True
    if v in ("false", "0"):
        return False
    raise ParseError(f"not a boolean: {s!r}")


def parse_date_dmy(s):
    """'14/06/2025' -> date(2025, 6, 14)."""
    if _blank(s):
        return None
    try:
        return dt.datetime.strptime(s.strip(), "%d/%m/%Y").date()
    except ValueError:
        raise ParseError(f"bad date: {s!r}")


def parse_time(s):
    """'10:41:00' or '10:41' -> time(10, 41)."""
    if _blank(s):
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s.strip())
    if not m:
        raise ParseError(f"bad time: {s!r}")
    h, mi, se = int(m[1]), int(m[2]), int(m[3] or 0)
    if h > 23 or mi > 59 or se > 59:
        raise ParseError(f"bad time: {s!r}")
    return dt.time(h, mi, se)


def racetime_number(t):
    """Off time as minutes after midnight: 10:15 -> 615. Used to join Betfair markets."""
    return None if t is None else t.hour * 60 + t.minute


_MONTHS3 = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def parse_born(s):
    """dogBorn 'Jul-2023' -> date(2023, 7, 1)."""
    if _blank(s):
        return None
    m = re.fullmatch(r"([A-Za-z]{3})-(\d{4})", s.strip())
    if not m or m[1].title() not in _MONTHS3:
        raise ParseError(f"bad dogBorn: {s!r}")
    return dt.date(int(m[2]), _MONTHS3[m[1].title()], 1)


# ----------------------------------------------------------------------------- prices

_SP = re.compile(r"(\d+)\s*/\s*(\d+)\s*([A-Z]*)")
_EVENS = re.compile(r"(?:EVS|EVENS|EVEN|EVNS)\s*([A-Z]*)", re.I)


def parse_sp(s):
    """Starting price.

    '4/5F' -> (4, 5, 1.8, 'F');  'EvensF' -> (1, 1, 2.0, 'F');  '/' or '' -> None.
    Returns (numerator, denominator, decimal_odds, flag) where flag is the letters after
    the price: 'F' favourite, 'JF' joint favourite, 'CF' co-favourite, or '' for none.
    """
    if _blank(s) or s.strip() == "/":
        return None
    v = s.strip()
    m = _SP.fullmatch(v)
    if m:
        num, den, flag = int(m[1]), int(m[2]), m[3]
    else:
        m = _EVENS.fullmatch(v)
        if not m:
            raise ParseError(f"bad SP: {s!r}")
        num, den, flag = 1, 1, m[1].upper()
    if den == 0:
        raise ParseError(f"bad SP: {s!r}")
    if flag not in ("", "F", "JF", "CF"):
        raise ParseError(f"bad SP flag: {s!r}")
    return num, den, round(1 + num / den, 4), flag


_MONEY = r"[^\d|]*?([\d,]+(?:\.\d+)?)"  # currency marker is U+FFFD in the source (mangled £)


def _money(x):
    return float(x.replace(",", ""))


_BET = re.compile(r"\(\s*([\d\-\s]+?)\s*\)\s*" + _MONEY + r"\s*")


def parse_bet(s):
    """Forecast/tricast -> list of (combination, dividend).

    '(3-5) £10.07' -> [('3-5', 10.07)]
    '(2-1) £4.57, (2-4) £21.46' -> two results (dead heats give more than one)
    Returns None if blank."""
    if _blank(s):
        return None
    out = []
    for part in re.split(r",\s*(?=\()", s.strip()):
        m = _BET.fullmatch(part.strip())
        if not m:
            raise ParseError(f"bad forecast/tricast: {s!r}")
        out.append((re.sub(r"\s", "", m[1]), _money(m[2])))
    return out


# ----------------------------------------------------------------------------- distances & going

# Lengths used for the short margin codes. Change here if you prefer other values.
MARGIN_CODES = {"DH": 0.0, "SH": 0.05, "HD": 0.1, "NK": 0.2}
MARGIN_STATUS_CODES = {"DIS", "DNF", "NR", "RO", "FELL", "BD"}


def parse_btn(s):
    """Beaten distance (lengths behind the dog in front).

    '2 1/4' -> (2.25, None);  'SH' -> (0.05, 'SH');  'DIS' -> (None, 'DIS');  '' -> None.
    Returns (lengths, code).
    """
    if _blank(s):
        return None
    v = s.strip().upper()
    if v in MARGIN_CODES:
        return MARGIN_CODES[v], v
    if v in MARGIN_STATUS_CODES:
        return None, v
    m = re.fullmatch(r"(?:(\d+)(?:\s+|$))?(?:(\d+)/(\d+))?", v)
    if not m or (m[1] is None and m[2] is None):
        raise ParseError(f"bad beaten distance: {s!r}")
    whole = int(m[1]) if m[1] else 0
    frac = int(m[2]) / int(m[3]) if m[2] else 0.0
    return whole + frac, None


def parse_going(s):
    """Going allowance in hundredths of a second: '-20' -> (-20, -0.20).
    adjusted time = run time + going/100."""
    if _blank(s):
        return None
    v = s.strip()
    if v.upper() == "N":
        return 0, 0.0
    m = re.fullmatch(r"([+-]?\d+)", v)
    if not m:
        raise ParseError(f"bad going: {s!r}")
    g = int(m[1])
    return g, g / 100


# ----------------------------------------------------------------------------- prizes

# One component of a prize string. Amounts follow an optional currency marker (the
# source has a real pound sign in some years and U+FFFD in others).
_CUR = r"[^\d|A-Za-z]*?"
_AMT = r"(\d[\d,]*(?:\.\d+)?)"
_COMPONENTS = [
    ("bgrf", re.compile(r"\(\s*BGRF\s+added\s*" + _CUR + _AMT + r"\s*\)", re.I)),
    ("trainers", re.compile(r"Trainers\s*=?\s*\|?\s*" + _CUR + _AMT, re.I)),
    ("place", re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\s*" + _CUR + _AMT, re.I)),
    ("others", re.compile(r"\bOthers?\s*" + _CUR + _AMT, re.I)),
    ("total", re.compile(r"\b(?:Race\s+)?Total\s*" + _CUR + _AMT, re.I)),
]
# Text that may sit between components and means nothing for the amounts.
_DECORATION = re.compile(r"(?:[|,+\s�£]|&\s*Trophy|\+\s*Trophy|Trophy)+", re.I)
_CUTOFF_TAIL = re.compile(
    r"(?:\b(?:R|Ra|Rac|Race|Race\s*T\w*|T|To|Tot\w*|O|Ot|Oth\w*|Trainers?\s*=?|\d{1,2}(?:st|nd|rd|th)?))\W*$", re.I)
TRUNCATION_LEN = 95  # source strings are cut at about 100 characters
_GAP = "\x00"


def parse_prizes(s):
    """Race prize string -> dict.

    Formats seen include:
      '1st £120 | Others £40 Race Total £280'
      '1st £115 | 2nd £34 | Others £31 | Race Total £273'
      '1st £56 | Others £20 (BGRF added £30)'
      '1st £500 | 2nd £100 | Others £75 | Trainers = | £100 | Race Total'
      '1st £17500 & Trophy | 2nd £2500 | 3rd £1000'
      '1st £35 | 2nd £15 | 3rd £15 | 4th £15 | 5th £15 | 6th £15 | Race T'   (cut off)
    The string is scanned for known components. Text left over at the END is treated as
    a cut-off (truncated = True); unexplained text elsewhere raises ParseError.
    Returns {'places': {1: 120.0, ...}, 'others', 'trainers', 'bgrf_added',
             'total_stated', 'truncated'} with None for anything not given.
    """
    if _blank(s):
        return None
    raw = s.rstrip()
    out = {"places": {}, "others": None, "trainers": None, "bgrf_added": None,
           "total_stated": None, "truncated": False}
    used = [False] * len(raw)
    for kind, rx in _COMPONENTS:
        for m in rx.finditer(raw):
            if any(used[m.start():m.end()]):
                continue
            for i in range(m.start(), m.end()):
                used[i] = True
            if kind == "place":
                out["places"].setdefault(int(m[1]), _money(m[2]))
            elif kind == "others":
                out["others"] = _money(m[1])
            elif kind == "total":
                out["total_stated"] = _money(m[1])
            elif kind == "trainers":
                out["trainers"] = _money(m[1])
            elif kind == "bgrf":
                out["bgrf_added"] = _money(m[1])
    # what is left once the components are blanked out
    left = "".join(_GAP if u else ch for ch, u in zip(raw, used))
    pieces = [(m.start(), m.group()) for m in re.finditer("[^" + _GAP + "]+", left)]
    leftovers = [(i, t) for i, t in pieces if not _DECORATION.fullmatch(t)]
    if leftovers:
        last_i, last_t = leftovers[-1]
        at_end = all(_DECORATION.fullmatch(t) for i, t in pieces if i > last_i)
        if len(leftovers) == 1 and at_end and (len(s) >= TRUNCATION_LEN or _CUTOFF_TAIL.search(last_t.strip())):
            out["truncated"] = True
        else:
            raise ParseError(f"bad prize text {[t for _, t in leftovers]} in {s!r}")
    if len(s) >= TRUNCATION_LEN:
        out["truncated"] = True
    if not out["places"] and out["others"] is None and out["total_stated"] is None:
        raise ParseError(f"no prize values in {s!r}")
    return out


def allocate_prizes(prizes, positions_ran, n_declared):
    """Work out prize_won per finishing position and check the race total.

    prizes:         result of parse_prizes (or None)
    positions_ran:  finishing positions of dogs that ran (ints >= 1), one per dog
    n_declared:     number of dogs declared (including non-runners)

    Rule agreed with the user: listed places get their amount; every other dog that ran
    gets 'Others'. The stated total decides which runner count it was based on.
    Dead heats: dogs sharing position p (k of them) split the prizes for p..p+k-1 equally.
    Returns (amounts, total_calc, unallocated, check): amounts is a list aligned with
    positions_ran; check is ok_declared / ok_ran / truncated / no_total / mismatch / no_prizes.
    """
    if not prizes:
        return [None] * len(positions_ran), None, None, "no_prizes"
    places = prizes["places"]
    others = prizes["others"] or 0.0
    counts = {}
    for p in positions_ran:
        counts[p] = counts.get(p, 0) + 1
    share = {p: sum(places.get(slot, others) for slot in range(p, p + k)) / k for p, k in counts.items()}
    amounts = [round(share[p], 2) for p in positions_ran]
    n_ran = len(positions_ran)
    total_calc = sum(share[p] * k for p, k in counts.items())
    # candidate totals the source may have used
    listed_sum = sum(places.values())
    n_listed = len(places)
    cand_declared = listed_sum + others * max(0, n_declared - n_listed)
    cand_ran = listed_sum + others * max(0, n_ran - n_listed)
    stated = prizes["total_stated"]
    unallocated = 0.0
    if prizes["truncated"] and (stated is None or stated < listed_sum):
        check = "truncated"
    elif stated is None:
        check = "no_total"
    elif abs(stated - cand_declared) < 0.005:
        check = "ok_declared"
        unallocated = round(stated - total_calc, 2)
    elif abs(stated - cand_ran) < 0.005:
        check = "ok_ran"
        unallocated = round(stated - total_calc, 2)
    else:
        check = "mismatch"
    return amounts, round(total_calc, 2), unallocated, check


# ----------------------------------------------------------------------------- season

_SEASON_MONTHS = {"JA": 1, "FB": 2, "FE": 2, "MR": 3, "MA": 3, "AP": 4, "MY": 5, "JN": 6,
                  "JY": 7, "JL": 7, "AU": 8, "SP": 9, "SE": 9, "OC": 10, "NV": 11, "NO": 11, "DE": 12}


def _season_date(day, mon, yy):
    mo = _SEASON_MONTHS.get(mon.upper())
    if mo is None:
        raise ParseError(f"bad season month {mon!r}")
    y = 2000 + int(yy) if len(yy) == 2 else int(yy)
    return dt.date(y, mo, int(day) if day else 1)


def parse_season(s):
    """dogSeason -> (status, date, date_is_month_only).

    '02.Sp.24'          -> ('Season', 2024-09-02, False)
    'Unknown'           -> ('Unknown', None, False)
    'Suppressed'        -> ('Suppressed', None, False)
    'Spayed Ap.24'      -> ('Spayed', 2024-04-01, True)
    'FalseHt 20.Sp.24'  -> ('FalseHeat', 2024-09-20, False)
    'WhelpdLttr Ja.25'  -> ('WhelpedLitter', 2025-01-01, True)
    'Inoc B 28.Fb.25'   -> ('Inoculated', 2025-02-28, False)
    """
    if _blank(s):
        return None
    v = s.strip()
    if v.lower() in ("unknown", "suppressed"):
        return v.title(), None, False
    prefixes = [("FalseHt", "FalseHeat"), ("WhelpdLttr", "WhelpedLitter"), ("Spayed", "Spayed"),
                ("Inoc B", "Inoculated"), ("Inoc", "Inoculated"), ("Retired", "Retired"),
                ("Unknown", "Unknown")]  # 'Unknown 08.Jy.25' = unknown status with a date
    status = "Season"
    for pre, name in prefixes:
        if v.lower().startswith(pre.lower()):
            status, v = name, v[len(pre):].strip()
            break
    m = re.fullmatch(r"(?:(\d{1,2})\.)?([A-Za-z]{2})\.?(\d{2}|\d{4})", v)
    if not m:
        raise ParseError(f"bad dogSeason: {s!r}")
    try:
        return status, _season_date(m[1], m[2], m[3]), m[1] is None
    except ValueError as e:
        raise ParseError(f"bad dogSeason date: {s!r} ({e})")


# ----------------------------------------------------------------------------- owners

_TITLES = {"mr": "Mr", "mrs": "Mrs", "ms": "Ms", "miss": "Miss", "dr": "Dr", "messrs": "Messrs"}


def split_owners(s):
    """'Mr A Loraso,mr N Savva' -> ['Mr A Loraso', 'Mr N Savva'].

    Splits on commas and fixes the case of a leading title only. Other text is kept as
    written (cleaned of extra spaces)."""
    from .normalize import clean_name
    s = clean_name(s)
    if s is None:
        return []
    out = []
    for part in s.split(","):
        p = clean_name(part)
        if not p:
            continue
        first, _, rest = p.partition(" ")
        if first.lower() in _TITLES:
            p = _TITLES[first.lower()] + (" " + rest if rest else "")
        out.append(p)
    return out
