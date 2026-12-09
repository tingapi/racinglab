"""String cleaning and matching keys for names (dogs, trainers, owners, sires, dams, tracks).

clean_name(s): what a person would call the same text — NFKC, trimmed, single spaces. Case kept.
name_key(s):   matching key — upper case, letters and digits only. Two strings with the
               same key are treated as the same name (e.g. 'Ballymac Best', 'BallymacBest',
               'BALLYMAC BEST'). Anything less exact goes to human review, never auto-merged.
"""
import re
import unicodedata

_WS = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^0-9A-Z]")


def clean_name(s):
    if s is None:
        return None
    s = unicodedata.normalize("NFKC", s)
    s = _WS.sub(" ", s).strip()
    return s or None


def name_key(s):
    s = clean_name(s)
    if s is None:
        return None
    # strip accents so 'Ó' and 'O' match
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    k = _NON_ALNUM.sub("", s.upper())
    return k or None
