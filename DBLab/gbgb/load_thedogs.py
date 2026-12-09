"""Load thedogs.co.uk meeting result pages (HTML) into raw.td_file / raw.td_run.

The pages were saved the day after each race, so the trainer shown is the race-day
trainer. GBGB's own copies before Apr 2019 were scraped on 30 May 2019 and show the
trainer as at that date (DATA_NOTES S6). The folder is read only: nothing is written there.

Layout: <THEDOGS_DIR>/<yyyymmdd>/<yyyymmdd>_<TRACK>.html. Pages for tracks with no
meeting that day have no results blocks. Each results block has a header (track, date,
off time, grade, distance) and per runner: position, dog name, trap, a detail line
(colour, sex, sire - dam, born, weight, season) and the trainer.
Values are stored verbatim (HTML entities decoded, whitespace collapsed).
"""
import datetime as dt
import html
import os
import re
from concurrent.futures import ProcessPoolExecutor

import pyarrow as pa

from . import config, db

SCHEMA = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.td_file (
    rel_path VARCHAR PRIMARY KEY, folder_day DATE, size_bytes BIGINT, mtime TIMESTAMP,
    n_races INTEGER, n_runs INTEGER, parse_error VARCHAR, loaded_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS raw.td_run (
    rel_path VARCHAR, block_no INTEGER, line_no INTEGER,
    track VARCHAR, date_raw VARCHAR, time_raw VARCHAR, grade VARCHAR, distance VARCHAR,
    fin VARCHAR, dog VARCHAR, trap VARCHAR, trainer VARCHAR, detail_raw VARCHAR, comment_raw VARCHAR);
"""

RUN_FIELDS = ["rel_path", "block_no", "line_no", "track", "date_raw", "time_raw", "grade", "distance",
              "fin", "dog", "trap", "trainer", "detail_raw", "comment_raw"]

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_LINE1 = re.compile(r'<ul class="contents line1">(.*?)</ul>', re.S)
_LINE2 = re.compile(r'<ul class="contents line2">(.*?)</ul>', re.S)
_LINE3 = re.compile(r'<ul class="contents line3">(.*?)</ul>', re.S)
_RUNNER = re.compile(r'<ul class="contents line1">.*?(?=<ul class="contents line1">|$)', re.S)


def _txt(x):
    return _WS.sub(" ", html.unescape(_TAG.sub(" ", x))).strip() if x is not None else None


def _div(cls, block):
    m = re.search(rf'<div class="{cls}">(.*?)</div>', block, re.S)
    return _txt(m.group(1)).rstrip("| ").strip() if m else None


def _li(cls, chunk):
    m = re.search(rf'<li class="{cls}">(.*?)</li>', chunk, re.S)
    return _txt(m.group(1)) if m else None


def parse_page(text, rel_path):
    """Rows (dicts) for every runner on one page; [] for a page with no meeting."""
    rows = []
    blocks = text.split('<div class="resultsBlockHeader')[1:]
    for bno, b in enumerate(blocks, 1):
        hdr = dict(track=_div("track", b), date_raw=_div("date", b), time_raw=_div("datetime", b),
                   grade=_div("grade", b), distance=_div("distance", b))
        for lno, r in enumerate(_RUNNER.findall(b), 1):
            l1 = _LINE1.search(r).group(1)
            l2 = _LINE2.search(r)
            l3 = _LINE3.search(r)
            l2 = l2.group(1) if l2 else ""
            tr = re.search(r"Trainer:\s*</span>(.*?)\)\s*</li>", l2, re.S)
            det = re.search(r'<li class="first essential">(.*?)</li>', l2, re.S)
            com = re.search(r"Comment:</span>(.*?)</li>", l3.group(1), re.S) if l3 else None
            rows.append(dict(rel_path=rel_path, block_no=bno, line_no=lno, **hdr,
                             fin=_li("first essential fin", l1), dog=_li("essential greyhound", l1),
                             trap=_li("trap", l1), trainer=_txt(tr.group(1)) if tr else None,
                             detail_raw=_txt(det.group(1)) if det else None,
                             comment_raw=_txt(com.group(1)) if com else None))
    return rows


def _parse_file(args):
    path, rel = args
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return rel, parse_page(f.read(), rel), None
    except Exception as e:  # noqa: BLE001 - reported per file, never stops the load
        return rel, [], f"{type(e).__name__}: {e}"


def scan(start=None, end=None):
    """(path, rel_path, folder_day, size, mtime) for pages in the date range."""
    root = config.THEDOGS_DIR
    start = (start or config.THEDOGS_START).replace("-", "")
    end = end.replace("-", "") if end else "99999999"
    out = []
    for day in sorted(os.listdir(root)):
        if not (len(day) == 8 and day.isdigit() and start <= day <= end):
            continue
        for e in os.scandir(root / day):
            if e.is_file() and e.name.lower().endswith(".html"):
                st = e.stat()
                out.append((e.path, f"{day}/{e.name}", dt.date(int(day[:4]), int(day[4:6]), int(day[6:])),
                            st.st_size, dt.datetime.fromtimestamp(st.st_mtime)))
    return out


def load(start=None, end=None, con=None, workers=None, batch=2000, log=print):
    own = con is None
    con = con or db.connect()
    con.execute(SCHEMA)
    files = scan(start, end)
    held = {r[0]: (r[1], r[2]) for r in con.execute("SELECT rel_path, size_bytes, mtime FROM raw.td_file").fetchall()}
    todo = [f for f in files if held.get(f[1]) != (f[3], f[4])]
    log(f"thedogs: {len(files):,} pages in range, {len(todo):,} new or changed")
    meta = {f[1]: f for f in todo}
    totals = [0, 0, 0]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            results = list(ex.map(_parse_file, [(f[0], f[1]) for f in chunk], chunksize=50))
            rels = [r[0] for r in results]
            runs = [row for _, rows, _ in results for row in rows]
            now = dt.datetime.now()
            frows = []
            for rel, rows, err in results:
                _, _, day, size, mtime = meta[rel]
                frows.append((rel, day, size, mtime, len({r["block_no"] for r in rows}), len(rows), err, now))
            con.execute("BEGIN TRANSACTION")
            con.execute("DELETE FROM raw.td_run WHERE rel_path IN (SELECT unnest(?))", [rels])
            con.execute("DELETE FROM raw.td_file WHERE rel_path IN (SELECT unnest(?))", [rels])
            con.executemany("INSERT INTO raw.td_file VALUES (?,?,?,?,?,?,?,?)", frows)
            if runs:
                t = pa.table({k: pa.array([r[k] for r in runs], pa.int32() if k in ("block_no", "line_no") else pa.string())
                              for k in RUN_FIELDS})
                con.execute("INSERT INTO raw.td_run SELECT * FROM t")
            con.execute("COMMIT")
            totals[0] += len(chunk)
            totals[1] += len(runs)
            totals[2] += sum(1 for r in results if r[2])
            log(f"  {totals[0]:,}/{len(todo):,} pages -> {totals[1]:,} runner rows, {totals[2]} errors")
    if own:
        con.close()
    return totals
