"""Load MeetingPages JSON files verbatim into the raw layer.

- A file is identified by its path under MeetingPages.
- Unchanged files (same size and mtime, or same sha256) are skipped.
- A file whose content changed is loaded as a new revision; the old revision's rows are
  kept and marked not current, and field-level differences go to raw.revision_log.
"""
import datetime as dt
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow as pa

from . import config, db

RAW_RACE_COLS = ["file_id", "meeting_idx", "race_idx", "meetingId"] + config.RACE_KEYS + ["extra_json"]
RAW_RUN_COLS = ["file_id", "meeting_idx", "race_idx", "trap_idx", "raceId"] + config.RUN_KEYS + ["extra_json"]
RAW_MEETING_COLS = ["file_id", "meeting_idx"] + config.MEETING_KEYS + ["extra_json"]


def verbatim(v):
    """Store a JSON value as text without changing it."""
    if v is None:
        return None
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)


def _extra(obj, known):
    extra = {k: v for k, v in obj.items() if k not in known}
    return json.dumps(extra, ensure_ascii=False, sort_keys=True) if extra else None


def parse_file(abs_path):
    """Read, hash and flatten one meeting file. Runs in worker processes."""
    data = Path(abs_path).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    out = {"sha256": sha, "size": len(data), "meetings": [], "races": [], "runs": [], "error": None}
    try:
        doc = json.loads(data.decode("utf-8"))
    except Exception as e:  # keep going, record the problem
        out["error"] = f"{type(e).__name__}: {e}"[:500]
        return out
    if isinstance(doc, dict):
        doc = [doc]
    m_known = set(config.MEETING_KEYS) | {"races"}
    r_known = set(config.RACE_KEYS) | {"traps"}
    t_known = set(config.RUN_KEYS)
    for mi, m in enumerate(doc):
        out["meetings"].append([mi] + [verbatim(m.get(k)) for k in config.MEETING_KEYS] + [_extra(m, m_known)])
        mid = verbatim(m.get("meetingId"))
        for ri, r in enumerate(m.get("races") or []):
            out["races"].append([mi, ri, mid] + [verbatim(r.get(k)) for k in config.RACE_KEYS] + [_extra(r, r_known)])
            rid = verbatim(r.get("raceId"))
            for ti, t in enumerate(r.get("traps") or []):
                out["runs"].append([mi, ri, ti, rid] + [verbatim(t.get(k)) for k in config.RUN_KEYS] + [_extra(t, t_known)])
    return out


def scan_files(since=None, until=None):
    """Yield (rel_path, abs_path, size, mtime) for meeting files, optionally limited by day folder.

    Reads every folder in config.MEETING_DIRS. When the same relative path exists in more
    than one, the later folder wins (the fetcher's copy is newer than the source archive's).
    """
    found = {}
    for root in config.MEETING_DIRS:
        if not root.is_dir():
            continue
        for day in sorted(os.listdir(root)):
            if since and day < since:
                continue
            if until and day > until:
                continue
            day_dir = root / day
            if not day_dir.is_dir():
                continue
            with os.scandir(day_dir) as it:
                for e in it:
                    if e.is_file() and e.name.endswith(".json"):
                        st = e.stat()
                        found[f"{day}/{e.name}"] = (e.path, st.st_size, dt.datetime.fromtimestamp(st.st_mtime))
    for rel in sorted(found):
        absp, size, mtime = found[rel]
        yield rel, absp, size, mtime


def _name_parts(rel_path):
    day, name = rel_path.split("/", 1)
    parts = name[:-5].split(".")  # <date>.<TRACK>.<meetingId>
    track = ".".join(parts[1:-1]) if len(parts) >= 3 else None
    try:
        mid = int(parts[-1])
    except ValueError:
        mid = None
    try:
        folder_day = dt.date.fromisoformat(day)
    except ValueError:
        folder_day = None
    return folder_day, track, mid


def _table(rows, cols, file_id_first=True):
    columns = list(zip(*rows)) if rows else [[] for _ in cols]
    arrays = {}
    for c, vals in zip(cols, columns):
        if c in ("file_id",):
            arrays[c] = pa.array(vals, pa.int64())
        elif c.endswith("_idx"):
            arrays[c] = pa.array(vals, pa.int32())
        else:
            arrays[c] = pa.array(vals, pa.string())
    return pa.table(arrays)


def _diff_revision(con, rel_path, old_file_id, new_file_id, now):
    """Write field-level differences between two revisions of a file to raw.revision_log."""
    logs = []
    specs = [
        ("meeting", "raw.meeting", "meetingId", config.MEETING_KEYS),
        ("race", "raw.race", "raceId", config.RACE_KEYS + ["extra_json"]),
        ("run", "raw.run", "raceId || '|' || coalesce(trapNumber,'') || '|' || coalesce(dogId,'')",
         config.RUN_KEYS + ["extra_json"]),
    ]
    for level, tbl, key_expr, fields in specs:
        cols = ", ".join(f'"{f}"' for f in fields)
        old = {r[0]: r[1:] for r in con.execute(
            f"SELECT {key_expr} AS k, {cols} FROM {tbl} WHERE file_id = ?", [old_file_id]).fetchall()}
        new = {r[0]: r[1:] for r in con.execute(
            f"SELECT {key_expr} AS k, {cols} FROM {tbl} WHERE file_id = ?", [new_file_id]).fetchall()}
        for k in sorted(set(old) | set(new), key=str):
            if k not in old:
                logs.append((now, rel_path, old_file_id, new_file_id, level, str(k), "(row added)", None, None))
            elif k not in new:
                logs.append((now, rel_path, old_file_id, new_file_id, level, str(k), "(row removed)", None, None))
            else:
                for f, a, b in zip(fields, old[k], new[k]):
                    if a != b:
                        logs.append((now, rel_path, old_file_id, new_file_id, level, str(k), f, a, b))
    if logs:
        con.executemany("INSERT INTO raw.revision_log VALUES (?,?,?,?,?,?,?,?,?)", logs)
    return len(logs)


def load(since=None, until=None, rehash=False, workers=None, chunk=2000, con=None, log=print):
    """Load new and changed files. Returns a summary dict."""
    own = con is None
    con = con or db.connect()
    db.ensure_schema(con)
    current = {r[0]: r[1:] for r in con.execute(
        "SELECT rel_path, file_id, sha256, size_bytes, mtime, revision_no FROM raw.source_file WHERE is_current").fetchall()}

    todo = []
    skipped = 0
    for rel, absp, size, mtime in scan_files(since, until):
        cur = current.get(rel)
        if cur and not rehash and cur[2] == size and cur[3] == mtime:
            skipped += 1
            continue
        todo.append((rel, absp, size, mtime))
    log(f"files to check: {len(todo):,} (skipped unchanged by size/mtime: {skipped:,})")

    summary = {"new": 0, "revised": 0, "same_content": 0, "errors": 0, "revision_log_rows": 0, "skipped": skipped}
    workers = workers or max(1, min(16, (os.cpu_count() or 2) - 1))  # Windows caps pools at 61
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for start in range(0, len(todo), chunk):
            batch = todo[start:start + chunk]
            results = list(ex.map(parse_file, [b[1] for b in batch], chunksize=32))
            now = dt.datetime.now()
            meet_rows, race_rows, run_rows, revised = [], [], [], []
            con.execute("BEGIN TRANSACTION")
            try:
                for (rel, absp, size, mtime), res in zip(batch, results):
                    cur = current.get(rel)
                    if cur and cur[1] == res["sha256"]:
                        # content identical: just record the new mtime so the next scan skips it
                        con.execute("UPDATE raw.source_file SET mtime = ?, size_bytes = ? WHERE file_id = ?",
                                    [mtime, size, cur[0]])
                        summary["same_content"] += 1
                        continue
                    file_id = con.execute("SELECT nextval('raw.file_id_seq')").fetchone()[0]
                    folder_day, ftrack, fmid = _name_parts(rel)
                    rev = (cur[4] + 1) if cur else 1
                    if cur:
                        con.execute("UPDATE raw.source_file SET is_current = false WHERE file_id = ?", [cur[0]])
                        revised.append((rel, cur[0], file_id))
                    con.execute(
                        "INSERT INTO raw.source_file VALUES (?,?,?,?,?,?,?,?,?,true,?,?,?,?,?)",
                        [file_id, rel, folder_day, ftrack, fmid, res["sha256"], size, mtime, rev, now,
                         len(res["meetings"]), len(res["races"]), len(res["runs"]), res["error"]])
                    current[rel] = (file_id, res["sha256"], size, mtime, rev)
                    meet_rows += [[file_id] + r for r in res["meetings"]]
                    race_rows += [[file_id] + r for r in res["races"]]
                    run_rows += [[file_id] + r for r in res["runs"]]
                    summary["revised" if cur else "new"] += 1
                    summary["errors"] += res["error"] is not None
                if meet_rows:
                    t = _table(meet_rows, RAW_MEETING_COLS)
                    con.execute("INSERT INTO raw.meeting SELECT * FROM t")
                if race_rows:
                    t = _table(race_rows, RAW_RACE_COLS)
                    con.execute("INSERT INTO raw.race SELECT * FROM t")
                if run_rows:
                    t = _table(run_rows, RAW_RUN_COLS)
                    con.execute("INSERT INTO raw.run SELECT * FROM t")
                for rel, old_id, new_id in revised:
                    summary["revision_log_rows"] += _diff_revision(con, rel, old_id, new_id, now)
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise
            log(f"  {min(start + chunk, len(todo)):,}/{len(todo):,} files processed")
    if own:
        con.close()
    log(f"raw load summary: {summary}")
    return summary
