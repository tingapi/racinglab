"""Load exchange prices from the tracker's LiveData JSON logs (DATA_NOTES B5).

LiveData (E:\\LOGGER\\TRACKER\\UKGH\\LiveData) holds one JSON file per race per loop
(RaceLoops\\<TRACK>.A.<yyyymmdd>.<n>\\<...>_loop<k>.json), a loop every few seconds from about
240 s before the scheduled off until the market is suspended. Mar 2017 - now.

FIELD ALLOWLIST (strict, user rule 2026-12-09): only exchange price / volume fields and the
fields needed to map a race and its runners are read. Every other field in these files (trainer,
form, breeding, ...) is unreliable and is never extracted, printed or stored. Each file is
projected onto the allowlist below as soon as it is parsed (_project); nothing else leaves it.
The InitialLoads folders (race cards) are not read at all.

Exchanges: "BF" = Betfair (EXCHBF; win, place, exacta; levels 0-1; per-market suspended flag
re_invalidflag) and "BD" = Betdaq (EXCHBD; win, place; levels 0-2; no suspended flag; Jun 2018 -
Jun 2023).

Only snapshot points are stored: "sched", "m015" ... "m120" = the
latest loop with secs to the scheduled off >= T, at most BF_MAX_STALE_S older than the point and
with the Betfair win market valid (not suspended, not in play); "off" = the last such loop, with
off_basis "suspended" (a later loop has the win market suspended) or "log_end".
Prices: -32767, price <= 1 and negative volume -> NULL.

Reading (all sources are read only): ZIP days are read in place; RAR days (Mar 2017 - Apr 2019)
are streamed through `unrar p` and split into JSON objects in memory, so nothing is written to
disk; day folders are read in place (today's is skipped).
"""
import datetime as dt
import json
import os
import re
import subprocess
import zipfile
from concurrent.futures import ProcessPoolExecutor

import pyarrow as pa

from . import config, db

def point_label(t):
    return "sched" if t == 0 else f"m{t:03d}"


# ---- the allowlist: the ONLY keys ever taken from a LiveData file -------------------------------
RACE_KEYS = ("ra_csr_raceid", "me_csr_meetingid", "ra_rawloopcount", "ra_secondstoofficialoff",
             "ra_uk_starttime", "ra_racenumber", "ra_distance", "tr_trackname")
RUN_KEYS = ("ru_startingtrap", "rn_csr_runnerid", "rn_runnername", "rn_csr_runnername")  # dog name: mapping only
EX_KEYS = ("ex_exchange", "ex_pricetype", "ex_side", "ex_marketposition", "ex_price", "ex_volume")
RE_KEYS = ("re_exchange", "re_pricetype", "re_invalidflag", "re_isinplay", "re_totalmatched", "re_requestdate")
EE_KEYS = ("ee_exchange", "ee_pricetype", "ee_side", "ee_marketposition", "ee_price", "ee_volume",
           "ee_r1", "ee_r2", "ee_r3", "ee_r4")


def _project(j):
    """Reduce one parsed loop file to the allowlisted fields. Nothing else is kept."""
    out = {k: j.get(k) for k in RACE_KEYS}
    out["t_run"] = [dict({k: r.get(k) for k in RUN_KEYS},
                         t_runnerexchangeprice=[{k: x.get(k) for k in EX_KEYS}
                                                for x in (r.get("t_runnerexchangeprice") or [])])
                    for r in (j.get("t_run") or [])]
    out["t_raceexchange"] = [{k: x.get(k) for k in RE_KEYS} for x in (j.get("t_raceexchange") or [])]
    out["t_exoticoutcomeexchange"] = [{k: x.get(k) for k in EE_KEYS}
                                      for x in (j.get("t_exoticoutcomeexchange") or [])]
    return out


SCHEMA = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.ld_file (
    rel_path VARCHAR PRIMARY KEY, file_day DATE, kind VARCHAR, fmt VARCHAR, size_bytes BIGINT, mtime TIMESTAMP,
    n_races INTEGER, n_loop_files INTEGER, n_bad_files INTEGER, parse_error VARCHAR, loaded_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS raw.ld_race (
    rel_path VARCHAR, race_dir VARCHAR, file_day DATE, csr_race_id BIGINT, csr_meeting_id BIGINT,
    track_name VARCHAR, race_number INTEGER, distance_m INTEGER, sched_local TIMESTAMP, sched_utc TIMESTAMP,
    n_loops INTEGER, n_dup_loops INTEGER, n_traps INTEGER, first_secs INTEGER, last_secs INTEGER,
    n_invalid_loops INTEGER, off_secs INTEGER, off_basis VARCHAR, off_loop_utc TIMESTAMP, has_betdaq BOOLEAN);
CREATE TABLE IF NOT EXISTS raw.ld_runner (
    rel_path VARCHAR, race_dir VARCHAR, trap INTEGER, csr_runner_id BIGINT, dog_name VARCHAR);
CREATE TABLE IF NOT EXISTS raw.ld_market (
    rel_path VARCHAR, race_dir VARCHAR, point VARCHAR, offset_s INTEGER, loop_no INTEGER, loop_secs INTEGER,
    loop_utc TIMESTAMP, exchange VARCHAR, market VARCHAR, valid BOOLEAN, in_play BOOLEAN, matched DOUBLE);
CREATE TABLE IF NOT EXISTS raw.ld_price (
    rel_path VARCHAR, race_dir VARCHAR, point VARCHAR, exchange VARCHAR, market VARCHAR, trap INTEGER,
    back0 DOUBLE, back0_vol DOUBLE, back1 DOUBLE, back1_vol DOUBLE, back2 DOUBLE, back2_vol DOUBLE,
    lay0 DOUBLE, lay0_vol DOUBLE, lay1 DOUBLE, lay1_vol DOUBLE, lay2 DOUBLE, lay2_vol DOUBLE);
CREATE TABLE IF NOT EXISTS raw.ld_exacta (
    rel_path VARCHAR, race_dir VARCHAR, point VARCHAR, exchange VARCHAR, r1 INTEGER, r2 INTEGER,
    back0 DOUBLE, back0_vol DOUBLE, back1 DOUBLE, back1_vol DOUBLE,
    lay0 DOUBLE, lay0_vol DOUBLE, lay1 DOUBLE, lay1_vol DOUBLE);
"""

EXCH = {"EXCHBF": "BF", "EXCHBD": "BD"}
LEVELS = (0, 1, 2)
PRICE_COLS = [f"{s}{l}{v}" for s in ("back", "lay") for l in LEVELS for v in ("", "_vol")]
EXACTA_COLS = [f"{s}{l}{v}" for s in ("back", "lay") for l in (0, 1) for v in ("", "_vol")]
LOOP_RE = re.compile(r"RaceLoops[\\/](?P<race>[^\\/]+)[\\/][^\\/]+_loop(?P<loop>-?\d+)\.json$", re.I)


def _v(x):
    if x is None or x == "_ERROR_":
        return None
    if isinstance(x, (int, float)) and x == -32767:
        return None
    return x


def _price(x):
    x = _v(x)
    return float(x) if isinstance(x, (int, float)) and x > 1 else None


def _vol(x):
    x = _v(x)
    return float(x) if isinstance(x, (int, float)) and x >= 0 else None


def _iso(x):
    """'2017-06-01T18:56:07.4093114+01:00' -> (local naive, UTC naive); 1900 dates -> None."""
    if not isinstance(x, str) or x.startswith("1900"):
        return None, None
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?([+-]\d\d:\d\d|Z)?$", x.strip())
    if not m:
        return None, None
    local = dt.datetime.fromisoformat(m.group(1) + (m.group(2) or "")[:7].ljust(7, "0") if m.group(2) else m.group(1))
    tz = m.group(3)
    if not tz:
        return local, None
    if tz == "Z":
        return local, local
    sign = 1 if tz[0] == "+" else -1
    return local, local - sign * dt.timedelta(hours=int(tz[1:3]), minutes=int(tz[4:6]))


def _mkt(x):
    return (x or "").upper() or None


def parse_loop(j):
    """One projected loop -> dict(loop, secs, utc, markets, prices, exacta, runners, race)."""
    loop, secs = _v(j.get("ra_rawloopcount")), _v(j.get("ra_secondstoofficialoff"))
    markets, prices, exacta, runners = {}, {}, {}, {}
    utc = None
    for x in j["t_raceexchange"]:
        ex, mk = EXCH.get(x.get("re_exchange")), _mkt(x.get("re_pricetype"))
        if not ex or not mk:
            continue
        inv, inplay = _v(x.get("re_invalidflag")), _v(x.get("re_isinplay"))
        markets[(ex, mk)] = (None if inv is None else inv == 0, None if inplay is None else inplay == 1,
                             _vol(x.get("re_totalmatched")))
        if ex == "BF" and mk == "WIN":
            utc = _iso(x.get("re_requestdate"))[1]
    for r in j["t_run"]:
        trap = _v(r.get("ru_startingtrap"))
        if trap is None:
            continue
        name = _v(r.get("rn_runnername")) or _v(r.get("rn_csr_runnername"))
        runners[trap] = (_v(r.get("rn_csr_runnerid")), name)
        for x in r["t_runnerexchangeprice"]:
            ex, mk, side, lvl = (EXCH.get(x.get("ex_exchange")), _mkt(x.get("ex_pricetype")),
                                 (x.get("ex_side") or "").lower(), _v(x.get("ex_marketposition")))
            if not ex or not mk or side not in ("back", "lay") or lvl not in LEVELS:
                continue
            p = prices.setdefault((ex, mk, trap), {})
            p[f"{side}{lvl}"], p[f"{side}{lvl}_vol"] = _price(x.get("ex_price")), _vol(x.get("ex_volume"))
    for x in j["t_exoticoutcomeexchange"]:
        ex, mk, side, lvl = (EXCH.get(x.get("ee_exchange")), _mkt(x.get("ee_pricetype")),
                             (x.get("ee_side") or "").lower(), _v(x.get("ee_marketposition")))
        if ex is None or mk != "EXACTA" or side not in ("back", "lay") or lvl not in (0, 1) \
                or (_v(x.get("ee_r3")) or 0) or (_v(x.get("ee_r4")) or 0):
            continue
        p = exacta.setdefault((ex, _v(x.get("ee_r1")), _v(x.get("ee_r2"))), {})
        p[f"{side}{lvl}"], p[f"{side}{lvl}_vol"] = _price(x.get("ee_price")), _vol(x.get("ee_volume"))
    race = {k: _v(j.get(k)) for k in ("ra_csr_raceid", "me_csr_meetingid", "ra_uk_starttime", "ra_racenumber",
                                       "ra_distance", "tr_trackname")}
    return dict(loop=loop, secs=secs, utc=utc, markets=markets, prices=prices, exacta=exacta,
                runners=runners, race=race)


def parse_race(loop_docs, rel_path, race_dir, file_day, points=None, max_stale=None):
    """loop_docs: projected loop dicts of one race (any order). Returns (race, runners, markets,
    prices, exacta) rows."""
    points = config.BF_POINTS if points is None else points
    max_stale = config.BF_MAX_STALE_S if max_stale is None else max_stale
    loops, n_dup = {}, 0
    for j in loop_docs:
        lp = parse_loop(j)
        if lp["loop"] is None or lp["secs"] is None:        # -32767 = the initial (card) load
            continue
        if lp["loop"] in loops:
            n_dup += 1
            if (lp["utc"] or dt.datetime.min) <= (loops[lp["loop"]]["utc"] or dt.datetime.min):
                continue
        loops[lp["loop"]] = lp
    if not loops:
        return None
    seq = [loops[n] for n in sorted(loops)]

    def valid(lp):
        v = lp["markets"].get(("BF", "WIN"))
        return v is not None and v[0] is True and v[1] is not True

    last = seq[-1]
    info = last["race"]
    for lp in reversed(seq):                       # mapping fields from the latest loop that has them
        if info.get("ra_uk_starttime") and info.get("tr_trackname"):
            break
        info = lp["race"]
    sched_local, sched_utc = _iso(info.get("ra_uk_starttime"))
    runners = {}
    for lp in seq:                                 # latest name / id per trap
        runners.update({t: v for t, v in lp["runners"].items()})
    race = dict(rel_path=rel_path, race_dir=race_dir, file_day=file_day, csr_race_id=info.get("ra_csr_raceid"),
                csr_meeting_id=info.get("me_csr_meetingid"), track_name=info.get("tr_trackname"),
                race_number=info.get("ra_racenumber"), distance_m=info.get("ra_distance"),
                sched_local=sched_local, sched_utc=sched_utc, n_loops=len(seq), n_dup_loops=n_dup,
                n_traps=len(runners), first_secs=seq[0]["secs"], last_secs=last["secs"],
                n_invalid_loops=sum(1 for lp in seq if not valid(lp)), off_secs=None, off_basis=None,
                off_loop_utc=None, has_betdaq=any(k[0] == "BD" for lp in seq for k in lp["markets"]))

    chosen = []
    vi = [i for i, lp in enumerate(seq) if valid(lp)]
    if vi:
        i = vi[-1]
        race.update(off_secs=seq[i]["secs"], off_loop_utc=seq[i]["utc"],
                    off_basis="suspended" if any(not valid(lp) for lp in seq[i + 1:]) else "log_end")
        chosen.append(("off", None, seq[i]))
    for t in points:
        cand = None
        for lp in seq:
            if lp["secs"] >= t:
                cand = lp
        if cand is not None and valid(cand) and cand["secs"] - t <= max_stale:
            chosen.append((point_label(t), -t, cand))

    mrows, prows, erows = [], [], []
    key = dict(rel_path=rel_path, race_dir=race_dir)
    for point, offset, lp in chosen:
        for (ex, mk), (ok, inplay, matched) in sorted(lp["markets"].items()):
            mrows.append(dict(key, point=point, offset_s=offset, loop_no=lp["loop"], loop_secs=lp["secs"],
                              loop_utc=lp["utc"], exchange=ex, market=mk, valid=ok, in_play=inplay, matched=matched))
        for (ex, mk, trap), p in sorted(lp["prices"].items()):
            prows.append(dict(key, point=point, exchange=ex, market=mk, trap=trap, **{c: p.get(c) for c in PRICE_COLS}))
        for (ex, r1, r2), p in sorted(lp["exacta"].items(), key=lambda kv: (kv[0][0], kv[0][1] or 0, kv[0][2] or 0)):
            erows.append(dict(key, point=point, exchange=ex, r1=r1, r2=r2, **{c: p.get(c) for c in EXACTA_COLS}))
    rrows = [dict(key, trap=t, csr_runner_id=v[0], dog_name=v[1]) for t, v in sorted(runners.items())]
    return race, rrows, mrows, prows, erows


# ---- sources ---------------------------------------------------------------------------------
def _stream_rar(path, chunk=1 << 20, max_obj=64 << 20):
    """Yield (n_files, n_bad, projected loop doc) from a RAR without writing anything to disk:
    `unrar p` writes every loop file to stdout back to back; the JSON objects are split with
    raw_decode. A file that does not parse is skipped by resynchronising on the next '{"'.
    Every object is projected onto the allowlist straight away."""
    p = subprocess.Popen([config.UNRAR_EXE, "p", "-inul", "-x*InitialLoads*", path, "*_loop*.json"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    dec = json.JSONDecoder()
    udec = __import__("codecs").getincrementaldecoder("utf-8")("replace")
    buf, i, eof = "", 0, False
    try:
        while True:
            while i < len(buf) and buf[i] in " \t\r\n﻿":
                i += 1
            if i >= len(buf) and eof:
                break
            if i >= len(buf) or len(buf) - i < 2:
                data = p.stdout.read(chunk)
                buf, i = buf[i:] + udec.decode(data, final=not data), 0
                eof = not data
                continue
            try:
                obj, end = dec.raw_decode(buf, i)
            except ValueError:
                if not eof and len(buf) - i < max_obj:
                    data = p.stdout.read(chunk)          # probably an object cut by the chunk edge
                    buf, i = buf[i:] + udec.decode(data, final=not data), 0
                    eof = not data
                    continue
                nxt = buf.find('{"', i + 1)            # unparseable file: skip to the next object
                yield 1, 1, None
                if nxt < 0:
                    buf, i = "", 0
                else:
                    i = nxt
                continue
            i = end
            if isinstance(obj, dict):
                yield 1, 0, _project(obj)
            if i > chunk * 4:
                buf, i = buf[i:], 0
    finally:
        p.kill()
        p.wait()


class _Reader:
    """Read-only access to one day's loop files: a ZIP (even when named .rar), a day folder, or a
    RAR streamed through `unrar p` (nothing is extracted to disk)."""

    def __init__(self, path):
        self.path, self.z, self.root = path, None, None
        if os.path.isdir(path):
            self.fmt, self.root = "dir", path
        else:
            with open(path, "rb") as f:
                magic = f.read(4)
            if magic[:2] == b"PK":
                self.fmt, self.z = "zip", zipfile.ZipFile(path)
            elif magic == b"Rar!":
                self.fmt = "rar"
            else:
                raise RuntimeError(f"unknown archive format (magic {magic.hex()})")

    def loop_files(self):
        """{race_dir: [name, ...]} for RaceLoops JSON files."""
        names = self.z.namelist() if self.z else [
            os.path.relpath(os.path.join(r, f), self.root) for r, _, fs in os.walk(self.root) for f in fs]
        out = {}
        for n in names:
            m = LOOP_RE.search(n)
            if m:
                out.setdefault(m.group("race"), []).append(n)
        return out

    def read(self, name):
        if self.z:
            return self.z.read(name)
        with open(os.path.join(self.root, name), "rb") as f:
            return f.read()

    def close(self):
        if self.z:
            self.z.close()

    def races(self, day):
        """Yield (race_dir, [projected docs], n_files, n_bad) per race. For a RAR the race folder
        name is rebuilt from the loop's own fields (<TRACK>.A.<yyyymmdd>.<race number>), the same
        name the archive uses."""
        if self.fmt == "rar":
            groups, n_files, n_bad = {}, 0, 0
            for nf, nb, doc in _stream_rar(self.path):
                n_files += nf
                n_bad += nb
                if doc is None:
                    continue
                key = f"{doc.get('tr_trackname')}.A.{day:%Y%m%d}.{doc.get('ra_racenumber')}"
                groups.setdefault(key, []).append(doc)
            for i, (race_dir, docs) in enumerate(sorted(groups.items())):
                yield race_dir, docs, (n_files if i == 0 else 0), (n_bad if i == 0 else 0)
            return
        for race_dir, names in sorted(self.loop_files().items()):
            docs, n_bad = [], 0
            for n in names:
                try:
                    docs.append(_project(json.loads(self.read(n).decode("utf-8-sig", "replace"))))
                except (ValueError, KeyError, zipfile.BadZipFile, OSError):
                    n_bad += 1
            yield race_dir, docs, len(names), n_bad


def _parse_day(args):
    path, rel, day = args
    r = None
    try:
        r = _Reader(path)
        races, runners, markets, prices, exacta = [], [], [], [], []
        n_files = n_bad = 0
        for race_dir, docs, nf, nb in r.races(day):
            n_files += nf
            n_bad += nb
            res = parse_race(docs, rel, race_dir, day)
            if res:
                races.append(res[0]); runners += res[1]; markets += res[2]; prices += res[3]; exacta += res[4]
        return rel, r.fmt, n_files, n_bad, (races, runners, markets, prices, exacta), None
    except Exception as e:  # noqa: BLE001 - reported per day, never stops the load
        return rel, getattr(r, "fmt", None), 0, 0, ([], [], [], [], []), f"{type(e).__name__}: {e}"[:300]
    finally:
        if r is not None:
            r.close()


def _count_races(path):
    """Race folders in a source (used only to pick between two copies of a day)."""
    try:
        if os.path.isdir(path):
            return len({m.group("race") for r, _, fs in os.walk(path) for f in fs
                        for m in [LOOP_RE.search(os.path.join(r, f))] if m})
        with open(path, "rb") as f:
            magic = f.read(4)
        if magic[:2] == b"PK":
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
        elif magic == b"Rar!":
            names = subprocess.run([config.UNRAR_EXE, "lb", path], capture_output=True).stdout.decode(
                "utf-8", "replace").splitlines()
        else:
            return -1
        return len({m.group("race") for n in names for m in [LOOP_RE.search(n)] if m})
    except (zipfile.BadZipFile, OSError):
        return -1


def scan(start=None, end=None, root=None, skip_days=()):
    """(path, rel_path, day, size, mtime, kind) - one source per day. Days with two copies (an
    alternate "<day> (<day2>).rar", or a damaged primary) use the copy with more races. Today's
    folder is skipped (still being written), and so are skip_days (not even listed)."""
    root = root or config.LIVEDATA_ROOT
    arch = os.path.join(root, "0. Archive")
    cands = {}
    entries = [(e, "archive") for e in (os.scandir(arch) if os.path.isdir(arch) else [])]
    un = os.path.join(arch, "1. Unusual")
    entries += [(e, "unusual") for e in (os.scandir(un) if os.path.isdir(un) else [])]
    entries += [(e, "folder") for e in (os.scandir(root) if os.path.isdir(root) else [])]
    today = dt.date.today()
    for e, kind in entries:
        if kind == "folder":
            m = re.fullmatch(r"(\d{8})", e.name) if e.is_dir() else None
        else:
            m = re.fullmatch(r"(\d{8})(?: \((\d{8})\))?\.rar", e.name, re.I) if e.is_file() else None
        if not m:
            continue
        day = dt.datetime.strptime(m.group(1), "%Y%m%d").date()
        if (start and day.isoformat() < start) or (end and day.isoformat() > end) or day >= today \
                or day in skip_days:
            continue
        if kind == "archive" and m.lastindex == 2 and m.group(2):
            kind = "alternate"
        if kind == "folder":
            sizes = [(f.stat().st_size, f.stat().st_mtime) for r, _, fs in os.walk(e.path)
                     for f in os.scandir(r) if f.is_file()]
            size, mtime = sum(s for s, _ in sizes), max((t for _, t in sizes), default=0)
        else:
            st = e.stat()
            size, mtime = st.st_size, st.st_mtime
        rel = os.path.relpath(e.path, root).replace("\\", "/")
        cands.setdefault(day, []).append((e.path, rel, day, size, dt.datetime.fromtimestamp(mtime), kind))
    out = []
    for day, cs in sorted(cands.items()):
        if len(cs) > 1:
            order = {"folder": 0, "archive": 1, "alternate": 2, "unusual": 3}
            cs = sorted(cs, key=lambda c: (-_count_races(c[0]), order[c[5]]))
        out.append(cs[0])
    return out


# ---- load ------------------------------------------------------------------------------------
_TS = pa.timestamp("us")
TABLES = {
    "raw.ld_race": {"rel_path": pa.string(), "race_dir": pa.string(), "file_day": pa.date32(),
                    "csr_race_id": pa.int64(), "csr_meeting_id": pa.int64(), "track_name": pa.string(),
                    "race_number": pa.int32(), "distance_m": pa.int32(), "sched_local": _TS, "sched_utc": _TS,
                    "n_loops": pa.int32(), "n_dup_loops": pa.int32(), "n_traps": pa.int32(),
                    "first_secs": pa.int32(), "last_secs": pa.int32(), "n_invalid_loops": pa.int32(),
                    "off_secs": pa.int32(), "off_basis": pa.string(), "off_loop_utc": _TS, "has_betdaq": pa.bool_()},
    "raw.ld_runner": {"rel_path": pa.string(), "race_dir": pa.string(), "trap": pa.int32(),
                      "csr_runner_id": pa.int64(), "dog_name": pa.string()},
    "raw.ld_market": {"rel_path": pa.string(), "race_dir": pa.string(), "point": pa.string(), "offset_s": pa.int32(),
                      "loop_no": pa.int32(), "loop_secs": pa.int32(), "loop_utc": _TS, "exchange": pa.string(),
                      "market": pa.string(), "valid": pa.bool_(), "in_play": pa.bool_(), "matched": pa.float64()},
    "raw.ld_price": dict({"rel_path": pa.string(), "race_dir": pa.string(), "point": pa.string(),
                          "exchange": pa.string(), "market": pa.string(), "trap": pa.int32()},
                         **{c: pa.float64() for c in PRICE_COLS}),
    "raw.ld_exacta": dict({"rel_path": pa.string(), "race_dir": pa.string(), "point": pa.string(),
                           "exchange": pa.string(), "r1": pa.int32(), "r2": pa.int32()},
                          **{c: pa.float64() for c in EXACTA_COLS}),
}


def _insert(con, table, rows):
    if not rows:
        return
    cols = TABLES[table]
    t = pa.table({k: pa.array([r.get(k) for r in rows], typ) for k, typ in cols.items()})  # noqa: F841
    con.execute(f"INSERT INTO {table} ({', '.join(cols)}) SELECT * FROM t")


def load(start=None, end=None, con=None, workers=None, batch=None, log=print, new_days_only=False):
    """Load new or changed LiveData days. new_days_only (update lite): days already loaded are not
    scanned at all. The tracker only writes today's folder, so a loaded day only changes when it
    is archived or re-copied; a full scan (the default) picks that up."""
    own = con is None
    con = con or db.connect()
    con.execute(SCHEMA)
    held_rows = con.execute("SELECT rel_path, size_bytes, mtime, file_day FROM raw.ld_file").fetchall()
    files = scan(start, end, skip_days={r[3] for r in held_rows} if new_days_only else ())
    held = {r[0]: (r[1], r[2]) for r in held_rows}
    by_day = {}
    for r in held_rows:
        by_day.setdefault(r[3], []).append(r[0])
    todo = [f for f in files if held.get(f[1]) != (f[3], f[4])]
    log(f"livedata: {len(files):,} days {'not yet loaded' if new_days_only else 'in range'}, "
        f"{len(todo):,} new or changed")
    meta = {f[1]: f for f in todo}
    workers = workers or max(1, min(12, (os.cpu_count() or 2) - 2))
    batch = batch or workers * 2
    tot = dict(days=0, races=0, rows=0, errors=0, bad=0)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            args = [(f[0], f[1], f[2]) for f in chunk]
            results = list(ex.map(_parse_day, args))
            now = dt.datetime.now()
            rels = sorted({r[0] for r in results} | {x for f in chunk for x in by_day.get(f[2], [])})
            con.execute("BEGIN TRANSACTION")
            for t in list(TABLES) + ["raw.ld_file"]:
                con.execute(f"DELETE FROM {t} WHERE rel_path IN (SELECT unnest(?))", [rels])
            for rel, fmt, n_files, n_bad, (races, runners, markets, prices, exacta), err in results:
                _, _, day, size, mtime, kind = meta[rel]
                con.execute("INSERT INTO raw.ld_file VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            [rel, day, kind, fmt, size, mtime, len(races), n_files, n_bad, err, now])
                for t, rows in zip(TABLES, (races, runners, markets, prices, exacta)):
                    _insert(con, t, rows)
                tot["races"] += len(races)
                tot["rows"] += len(prices) + len(exacta)
                tot["bad"] += n_bad
                if err:
                    tot["errors"] += 1
                    log(f"  error {rel}: {err}")
            con.execute("COMMIT")
            tot["days"] += len(chunk)
            log(f"  {tot['days']:,}/{len(todo):,} days -> {tot['races']:,} races, {tot['rows']:,} price rows, "
                f"{tot['bad']} unreadable loop files, {tot['errors']} day errors")
    if own:
        con.close()
    return tot


def derive_track_map(con, write=False, log=print):
    """Map each LiveData track name to a GBGB track_id by co-occurrence: LiveData races whose
    scheduled start equals a GBGB race's off time (same date, to the minute) and whose
    distance is equal (separates tracks racing at the same minute, e.g. Wimbledon's last
    night 2017-03-25 alongside Newcastle). Writes
    ref/ld_track_map.csv (for review) when write=True; otherwise only reports."""
    rows = con.execute("""
        WITH c AS (SELECT l.track_name, r.track_id, count(*) AS n
                   FROM raw.ld_race l JOIN core.race r
                     ON r.race_date = l.sched_local::DATE AND (r.race_date + r.off_time)::TIMESTAMP = l.sched_local
                   WHERE r.race_kind = 'race' AND r.distance_m = l.distance_m GROUP BY ALL),
        s AS (SELECT *, n / sum(n) OVER (PARTITION BY track_name) AS share FROM c)
        SELECT s.track_name, s.track_id, t.track_name, s.n, round(s.share, 4)
        FROM s JOIN ref.track t ON t.track_id::INTEGER = s.track_id
        QUALIFY row_number() OVER (PARTITION BY s.track_name ORDER BY s.n DESC) = 1
        ORDER BY 1""").fetchall()
    unmapped = con.execute("""SELECT DISTINCT track_name FROM raw.ld_race
                              WHERE track_name NOT IN (SELECT unnest(?))""", [[r[0] for r in rows]]).fetchall()
    for r in rows:
        log(f"  {r[0]:<16} -> {r[1]:>3} {r[2]:<15} {r[3]:>7,} races  share {r[4]:.3f}")
    for (u,) in unmapped:
        log(f"  {u!s:<16} -> (no GBGB race at the same time)")
    if write:
        import csv as _csv
        path = config.REF_DIR / "ld_track_map.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = _csv.writer(f)
            w.writerow(["ld_track_name", "track_id", "track_name", "n_races", "share", "notes"])
            for r in rows:
                w.writerow(list(r) + ["derived " + dt.date.today().isoformat() + (" CHECK: share < 0.95" if r[4] < 0.95 else "")])
        log(f"  wrote {path}")
    return rows
