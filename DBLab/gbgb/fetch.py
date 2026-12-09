"""Fetch GBGB results from the public API into the fetch folder, with a look-back of N days.

For each day from (end - days + 1) to end:
  1. GET /results?page=1&itemsPerPage=1000&date=YYYY-MM-DD -> DatePages/<date>.json
     (lists the winners of every race and trial that day, with their meetingId)
  2. for each meeting listed: GET /results/meeting/<meetingId>
     -> MeetingPages/<meeting date>/<meeting date>.<TRACK NAME UPPER>.<meetingId>.json

Files are saved exactly as the API returns them plus a trailing CRLF, which is the format of
the existing archive, so an unchanged meeting gives byte-identical files. A file is only written
when its content differs from the copy already held (in the fetch folder, or else in the
source archive), so re-fetching the look-back window just picks up corrections. The loader
reads the fetch folder after the source archive, so a changed copy becomes a new revision.

Nothing is ever written under config.READ_ONLY_DIRS (the source archive).
"""
import csv
import datetime as dt
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

from . import config

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class FetchError(Exception):
    pass


def _is_under(path, root):
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def _check_target(path):
    """Refuse to write anywhere except inside the fetch folder, and never in a source folder."""
    if not _is_under(path, config.FETCH_DIR):
        raise FetchError(f"refusing to write outside the fetch folder: {path}")
    for ro in config.READ_ONLY_DIRS:
        if _is_under(path, ro):
            raise FetchError(f"refusing to write into a read-only source folder: {path}")


# Every HTTP outcome in this process: status code (or error type) -> count. 403 / 429 / 503
# here mean GBGB refused or throttled us, even if a retry then worked.
HTTP_STATS = Counter()
BLOCK_CODES = {401, 403, 429, 503}


def _get(url, retries=4, timeout=30):
    """GET with retries and back-off on network errors, 429 and 5xx. Returns bytes."""
    req = urllib.request.Request(url, headers={"User-Agent": config.FETCH_USER_AGENT,
                                               "Accept": "application/json"})
    wait = 2.0
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                HTTP_STATS[r.status] += 1
                return r.read()
        except urllib.error.HTTPError as e:
            HTTP_STATS[e.code] += 1
            if e.code == 404:
                raise FetchError(f"404 for {url}")
            if attempt == retries or (e.code != 429 and e.code < 500):
                raise FetchError(f"HTTP {e.code} for {url}")
            ra = e.headers.get("Retry-After")
            time.sleep(float(ra) if ra and ra.isdigit() else wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            HTTP_STATS[type(e).__name__] += 1
            if attempt == retries:
                raise FetchError(f"{type(e).__name__} for {url}: {e}")
            time.sleep(wait)
        wait *= 2


def _existing(rel_kind, rel_path):
    """Bytes of the copy the loader would currently use (fetch folder first, then the archive)."""
    dirs = config.MEETING_DIRS if rel_kind == "meeting" else config.DATE_DIRS
    for root in reversed(dirs):
        p = root / rel_path
        if p.is_file():
            return p.read_bytes()
    return None


def _keep_previous(sub, rel_path, target):
    """Move the copy about to be replaced to FETCH_DIR/Revisions/<sub>/<day>/<name>.<stamp>.json.

    GBGB rewrites old results with current trainer/owner/name (DATA_NOTES S6), so earlier
    copies are kept on disk as well as in the raw layer. <stamp> is the replaced file's
    modification time (when it was fetched). The loader does not read this folder."""
    stamp = dt.datetime.fromtimestamp(target.stat().st_mtime).strftime("%Y%m%dT%H%M%S")
    rel = Path(rel_path)
    dest = config.FETCH_DIR / "Revisions" / sub / rel.parent / f"{rel.stem}.{stamp}{rel.suffix}"
    _check_target(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        os.replace(target, dest)


def _save(rel_kind, rel_path, body, dry_run):
    """Write body (+CRLF) under the fetch folder if it differs from what is held. Returns status."""
    data = body.rstrip(b"\r\n") + b"\r\n"
    old = _existing(rel_kind, rel_path)
    if old is not None and old == data:
        return "unchanged"
    status = "new" if old is None else "changed"
    if dry_run:
        return status
    sub = "MeetingPages" if rel_kind == "meeting" else "DatePages"
    target = config.FETCH_DIR / sub / rel_path
    _check_target(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        _keep_previous(sub, rel_path, target)
    fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".part")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, target)
    return status


def meeting_file_name(meeting):
    """Folder and file name for a meeting: '<yyyy-mm-dd>', '<yyyy-mm-dd>.<TRACK>.<meetingId>.json'.

    If a file for this meetingId already exists in that day folder (source archive or fetch
    folder), its exact name is reused, so a corrected copy is a revision of the same file.
    Otherwise TRACK is the JSON trackName in upper case, with config.FILE_TRACK_LABELS applied
    (the archive files Star Pelaw meetings as PELAW GRANGE)."""
    d = dt.datetime.strptime(meeting["meetingDate"], "%d/%m/%Y").date().isoformat()
    mid = meeting["meetingId"]
    for root in reversed(config.MEETING_DIRS):
        day_dir = root / d
        if day_dir.is_dir():
            for name in os.listdir(day_dir):
                if name.endswith(f".{mid}.json") and name.startswith(f"{d}."):
                    return d, name
    track = (meeting.get("trackName") or "UNKNOWN").strip().upper()
    track = _BAD_CHARS.sub("_", config.FILE_TRACK_LABELS.get(track, track))
    return d, f"{d}.{track}.{mid}.json"


def fetch(days=7, end=None, delay=0.5, dry_run=False, allow_today=False, log=print):
    """Fetch the `days` days up to and including `end`. Returns a summary.

    Only complete days are fetched: `end` defaults to yesterday, and today is refused unless
    allow_today is set (today's later meetings have not been run yet)."""
    if days < 1:
        raise ValueError("days must be at least 1")
    yesterday = dt.date.today() - dt.timedelta(days=1)
    end = end or yesterday
    if end > yesterday and not allow_today:
        raise ValueError(f"{end} is not a complete day yet; the latest complete day is {yesterday} "
                         "(use --allow-today to fetch it anyway)")
    HTTP_STATS.clear()
    dates = [end - dt.timedelta(days=i) for i in range(days - 1, -1, -1)]
    summary = {"days": 0, "meetings": 0, "new": 0, "changed": 0, "unchanged": 0, "errors": 0}
    log_rows = []
    run_at = dt.datetime.now().isoformat(timespec="seconds")

    def record(kind, key, status, rel, n=None):
        summary[status if status in summary else "errors"] += 1
        log_rows.append([run_at, kind, key, status, rel, n or ""])

    for day in dates:
        ds = day.isoformat()
        try:
            body = _get(f"{config.API_BASE}/results?page=1&itemsPerPage=1000&date={ds}")
            doc = json.loads(body)
            items = doc.get("items")
            meta = doc.get("meta") or {}
            if not isinstance(items, list):
                raise FetchError("date page has no items list")
            if (meta.get("pageCount") or 1) > 1:
                raise FetchError(f"date page has {meta.get('pageCount')} pages; raise itemsPerPage")
        except (FetchError, ValueError) as e:
            log(f"{ds}: date page failed: {e}")
            record("date", ds, "error", "", str(e))
            continue
        st = _save("date", f"{ds}.json", body, dry_run)
        record("date", ds, st, f"DatePages/{ds}.json", len(items))
        summary["days"] += 1
        meetings = sorted({i["meetingId"] for i in items if i.get("meetingId") is not None})
        counts = {"new": 0, "changed": 0, "unchanged": 0, "error": 0}
        for mid in meetings:
            time.sleep(delay)
            try:
                mbody = _get(f"{config.API_BASE}/results/meeting/{mid}")
                mdoc = json.loads(mbody)
                if not (isinstance(mdoc, list) and mdoc and mdoc[0].get("meetingId") == mid):
                    raise FetchError("unexpected meeting response")
                folder, name = meeting_file_name(mdoc[0])
                rel = f"{folder}/{name}"
                st = _save("meeting", rel, mbody, dry_run)
                record("meeting", mid, st, f"MeetingPages/{rel}", len(mdoc[0].get("races") or []))
                counts[st] += 1
            except (FetchError, ValueError, KeyError) as e:
                log(f"{ds}: meeting {mid} failed: {e}")
                record("meeting", mid, "error", "", str(e))
                counts["error"] += 1
        summary["meetings"] += len(meetings)
        log(f"{ds}: {len(items)} winners, {len(meetings)} meetings -> "
            f"new {counts['new']}, changed {counts['changed']}, unchanged {counts['unchanged']}"
            + (f", errors {counts['error']}" if counts["error"] else "") + (" (dry run)" if dry_run else ""))
        time.sleep(delay)

    if not dry_run:
        _check_target(config.FETCH_DIR / "fetch_log.csv")
        config.FETCH_DIR.mkdir(parents=True, exist_ok=True)
        path = config.FETCH_DIR / "fetch_log.csv"
        first = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if first:
                w.writerow(["run_at", "kind", "key", "status", "path", "detail"])
            w.writerows(log_rows)
            w.writerow([run_at, "http", "summary", "blocked" if any(k in BLOCK_CODES for k in HTTP_STATS) else "ok",
                        "", json.dumps({str(k): v for k, v in HTTP_STATS.items()})])
    summary["http"] = dict(HTTP_STATS)
    blocks = {k: v for k, v in HTTP_STATS.items() if k in BLOCK_CODES}
    summary["blocked"] = blocks
    log(f"fetch {dates[0]}..{dates[-1]}: {summary['days']} days, {summary['meetings']} meetings; "
        f"new {summary['new']}, changed {summary['changed']}, unchanged {summary['unchanged']}, "
        f"errors {summary['errors']}")
    log(f"fetch: HTTP responses {dict(HTTP_STATS)}"
        + (f"  ** GBGB refused/throttled requests: {blocks} **" if blocks else "  (no blocks or throttling)"))
    return summary
