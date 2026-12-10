"""Local review UI for review/candidates_*.csv.

`python -m gbgb.cli review-ui` starts a small web server on 127.0.0.1 and opens the
viewer. Marks are written straight into the candidate CSV (decision / notes columns).
'Record decisions' runs resolve-apply; merges take effect after `build-core --mode full`.
The server never opens the database, so it can run while `update` runs.
"""
import csv
import io
import json
import os
import re
import tempfile
import threading
import webbrowser
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import config, resolve

_FILE_RE = re.compile(r"^candidates_[a-z_]+\.csv$")
_UI = Path(__file__).with_name("review_ui.html")
_LOCK = threading.Lock()


def _path(name):
    if not name or not _FILE_RE.match(name):
        raise ValueError("bad file name")
    p = config.REVIEW_DIR / name
    if not p.exists():
        raise ValueError("no such file")
    return p


def _read(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


def _write(p, fields, rows):
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, p)


def _recorded():
    path = config.REF_DIR / "alias_decisions.csv"
    out = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[(r["entity_type"], *sorted((r["from_name_key"], r["to_name_key"])))] = (
                    r["decision"], (r.get("decided_by") or "").strip() or "human")
    return out


def files():
    rec = _recorded()
    out = []
    for p in sorted(config.REVIEW_DIR.glob("candidates_*.csv")):
        _, rows = _read(p)
        out.append({"file": p.name, "rows": len(rows),
                    "marked": sum(1 for r in rows if r.get("decision")),
                    "recorded": sum(1 for r in rows if (r["entity_type"], *sorted((r["a_key"], r["b_key"]))) in rec),
                    "auto": sum(1 for r in rows if rec.get((r["entity_type"], *sorted((r["a_key"], r["b_key"]))),
                                                           ("", ""))[1] == "auto")})
    return out


def rows(name):
    rec = _recorded()
    _, rs = _read(_path(name))
    for i, r in enumerate(rs):
        r["_i"] = i
        r["_recorded"], r["_recorded_by"] = rec.get((r["entity_type"], *sorted((r["a_key"], r["b_key"]))), ("", ""))
    return rs


def mark(name, items):
    """items: [{entity_type?, a_key, b_key, decision ('same'|'different'|''), notes?}]"""
    p = _path(name)
    with _LOCK:
        fields, rs = _read(p)
        # candidates_new.csv mixes entity types, so key on the type as well
        idx = {(r["entity_type"], r["a_key"], r["b_key"]): r for r in rs}
        types = {r["entity_type"] for r in rs}
        n = 0
        for it in items:
            d = (it.get("decision") or "").strip().lower()
            if d not in ("same", "different", ""):
                raise ValueError(f"bad decision {d!r}")
            et = it.get("entity_type") or (next(iter(types)) if len(types) == 1 else None)
            r = idx.get((et, it["a_key"], it["b_key"]))
            if r is None:
                continue
            r["decision"] = d
            if "notes" in it:
                r["notes"] = it["notes"] or ""
            n += 1
        _write(p, fields, rs)
    return n


def apply():
    buf = io.StringIO()
    with _LOCK, redirect_stdout(buf):
        resolve.apply_decisions()
    return buf.getvalue()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        try:
            if u.path == "/":
                self._send(200, _UI.read_bytes(), "text/html; charset=utf-8")
            elif u.path == "/api/files":
                self._send(200, files())
            elif u.path == "/api/rows":
                self._send(200, rows(parse_qs(u.query).get("file", [""])[0]))
            else:
                self._send(404, {"error": "not found"})
        except ValueError as e:
            self._send(400, {"error": str(e)})

    def do_POST(self):
        u = urlparse(self.path)
        # only accept requests from this page (blocks other sites posting to localhost)
        if self.headers.get("X-Review-UI") != "1":
            return self._send(403, {"error": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if u.path == "/api/mark":
                self._send(200, {"updated": mark(body.get("file"), body.get("items") or [])})
            elif u.path == "/api/apply":
                self._send(200, {"log": apply()})
            else:
                self._send(404, {"error": "not found"})
        except (ValueError, KeyError) as e:
            self._send(400, {"error": str(e)})


def serve(port=8765, open_browser=True, log=print):
    srv = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    url = f"http://127.0.0.1:{port}/"
    log(f"review UI at {url}  (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
