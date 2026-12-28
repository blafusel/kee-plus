#!/usr/bin/env python3
"""Kee+ server: serves the static app and a small JSON sync API.

Notes live in one SQLite table. Every write gets a new, increasing
revision number (rev), so a client asks "what changed since rev N?"
and gets only the delta. Conflicts are resolved last-write-wins on the
client's updatedAt timestamp. Deleted notes stay as tombstones
(deleted: true) so the deletion reaches every device.

Standard library only.
"""

import email.utils
import gzip
import hashlib
import io
import ipaddress
import json
import os
import re
import sqlite3
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import files
import push
import shorten

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")
DB_PATH = os.environ.get("MYNOTES_DB", "/data/notes.db")
PORT = int(os.environ.get("PORT", "8080"))
MAX_BODY = 10 * 1024 * 1024
# Gzip: text files in public/ and JSON bodies above GZIP_MIN bytes, when the
# client accepts it. A first sync of 1,600 notes is ~740 KB of JSON, about
# a fifth of that gzipped. Files under /api/files (images, PDFs, text):
# never compressed.
GZIP_TYPES = (".html", ".js", ".css", ".svg", ".webmanifest", ".json")
GZIP_MIN = 1024
_gz_cache = {}  # file path -> (mtime_ns, gzipped bytes)
_gz_lock = threading.Lock()
# Host names the server answers to, besides IP addresses and localhost
# (comma-separated, lower case, no port), e.g. "nas.tail1234.ts.net".
EXTRA_HOSTS = {h.strip().lower().rstrip(".")
               for h in os.environ.get("MYNOTES_HOSTS", "").split(",") if h.strip()}


def host_name(value):
    """The host part of a Host header or an Origin's netloc, lower case."""
    value = (value or "").strip().lower()
    if value.startswith("["):  # [::1]:8090
        return value[1:value.find("]")] if "]" in value else ""
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def host_allowed(host):
    """DNS rebinding guard: a page on an attacker's domain that re-resolves
    to this server still sends its own name as Host. IP literals can't be
    rebound, so they and localhost are always allowed; other names only if
    listed in MYNOTES_HOSTS."""
    name = host_name(host).rstrip(".")
    if not name:
        return False
    if name == "localhost" or name in EXTRA_HOSTS:
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


def origin_allowed(origin, host):
    """CSRF guard for writes: a browser sends Origin on every POST and PUT,
    same-origin ones included (sendBeacon too). It must name this server.
    No Origin at all means a non-browser client (curl, tools/)."""
    if origin is None:
        return True
    u = urlparse(origin)
    return u.scheme in ("http", "https") and u.netloc.lower() == (host or "").strip().lower()


def app_version():
    """Hash of the client files. Sent with every sync; a client that sees
    it change reloads, so no device keeps running old code after a deploy."""
    h = hashlib.sha256()
    for name in sorted(os.listdir(ROOT)):
        if name.endswith((".html", ".js", ".css", ".webmanifest")):
            with open(os.path.join(ROOT, name), "rb") as f:
                h.update(f.read())
    return h.hexdigest()[:12]


APP_V = app_version()
# index.html carries the version it belongs to (<meta name="app-v">, filled in
# when served). A page served from the service worker's cache knows which
# code it runs, so its first sync after a deploy already sees the mismatch.
INDEX_PATH = os.path.join(ROOT, "index.html")
APP_V_META = b'<meta name="app-v" content="">'

os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("PRAGMA journal_mode=WAL")
db.execute(
    "CREATE TABLE IF NOT EXISTS notes ("
    " id TEXT PRIMARY KEY, rev INTEGER NOT NULL,"
    " updated_at INTEGER NOT NULL, data TEXT NOT NULL)"
)
db.execute("CREATE INDEX IF NOT EXISTS notes_rev ON notes(rev)")
db.commit()
lock = threading.Lock()
files.init(db, lock, DB_PATH)
push.init(db, lock)
shorten.init(db, lock, EXTRA_HOSTS)
FILE_ROUTE = re.compile(r"^/api/files/([^/]+)(/thumb)?$")


def sync(changes, since):
    """Apply the client's changes, then return everything newer than `since`."""
    with lock:
        rev = db.execute("SELECT COALESCE(MAX(rev), 0) FROM notes").fetchone()[0]
        rejected = []
        purged = []  # file ids of notes deleted forever in this request
        for note in changes:
            if not isinstance(note, dict):
                continue
            nid, upd = note.get("id"), note.get("updatedAt")
            if not isinstance(nid, str) or not 0 < len(nid) <= 64:
                continue
            if not isinstance(upd, (int, float)):
                continue
            row = db.execute(
                "SELECT updated_at, data FROM notes WHERE id = ?", (nid,)
            ).fetchone()
            if row and row[0] > upd:
                # The server copy is newer; send it back so the client adopts it.
                rejected.append(nid)
                continue
            if note.get("deleted") and row:
                # The tombstone has no files; the copy it replaces may.
                prev = json.loads(row[1])
                if not prev.get("deleted"):
                    purged.extend(files.file_ids(prev))
            rev += 1
            db.execute(
                "INSERT INTO notes (id, rev, updated_at, data) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET rev = excluded.rev,"
                " updated_at = excluded.updated_at, data = excluded.data",
                (nid, rev, int(upd), json.dumps(note, separators=(",", ":"))),
            )
            push.note_written(note)  # reminder index; wakes the scheduler
        files.mark_purged(purged)
        db.commit()
        rows = db.execute(
            "SELECT data FROM notes WHERE rev > ? ORDER BY rev", (since,)
        ).fetchall()
        out = [json.loads(r[0]) for r in rows]
        seen = {n["id"] for n in out}
        for nid in rejected:
            if nid not in seen:
                r = db.execute("SELECT data FROM notes WHERE id = ?", (nid,)).fetchone()
                out.append(json.loads(r[0]))
        return {"rev": rev, "v": APP_V, "notes": out}


# Quick add (POST /api/notes) and the category list (GET /api/categories),
# for launchers and scripts that add a note without running the app. The
# note is built here like the client's createNote() and stored through
# sync(), so it reaches every device on its next sync.
MAX_TITLE, MAX_TEXT, MAX_ITEMS = 1000, 100_000, 500


def categories():
    """The settings record's categories as [{term, name, parent}], valid
    parents only (as catParent() in app.js), in the app's category order."""
    with lock:
        row = db.execute("SELECT data FROM notes WHERE id = 'settings'").fetchone()
    s = json.loads(row[0]) if row else {}
    if s.get("deleted"):
        s = {}
    cats = []
    for c in s.get("categories") or []:
        if isinstance(c, str):
            c = {"term": c}
        if isinstance(c, dict) and isinstance(c.get("term"), str) and c["term"]:
            cats.append({"term": c["term"], "name": c.get("name") or c["term"],
                         "parent": c.get("parent")})
    by_term = {c["term"]: c for c in cats}
    for c in cats:
        p = by_term.get(c["parent"])
        if not p or p is c or p["parent"] in by_term:
            c["parent"] = None
    order, custom = s.get("catOrder") or "alpha", s.get("catCustom") or []
    created = {c["term"]: i for i, c in enumerate(cats)}
    if order == "custom":
        pos = {t: i for i, t in enumerate(custom) if isinstance(t, str)}
        key = lambda c: (pos.get(c["term"], len(pos)), created[c["term"]])
    elif order == "created":
        key = lambda c: created[c["term"]]
    else:
        key = lambda c: c["name"].lower()
    out = []
    for m in sorted((c for c in cats if not c["parent"]), key=key):
        out.append(m)
        out.extend(sorted((c for c in cats if c["parent"] == m["term"]), key=key))
    return out


def find_category(value, cats):
    """A category by term, by name, or as "Main/Sub" ("Main › Sub")."""
    for c in cats:
        if c["term"] == value:
            return c
    low = lambda s: s.strip().lower()
    parts = [p for p in re.split(r"\s*[/›]\s*", value.strip()) if p]
    mains = [c for c in cats if not c["parent"]]
    if len(parts) == 2:
        main = next((c for c in mains if low(c["name"]) == low(parts[0])), None)
        return main and next((c for c in cats if c["parent"] == main["term"]
                              and low(c["name"]) == low(parts[1])), None)
    if len(parts) != 1:
        return None
    hit = [c for c in mains if low(c["name"]) == low(parts[0])]
    hit = hit or [c for c in cats if c["parent"] and low(c["name"]) == low(parts[0])]
    return hit[0] if len(hit) == 1 else None  # a sub name under two mains is ambiguous


def add_note(payload):
    """Build and store a note from {title?, body?, items?, category?, pinned?}.
    Returns (status, response)."""
    title, body, items = payload.get("title", ""), payload.get("body", ""), payload.get("items")
    if not isinstance(title, str) or not isinstance(body, str):
        return 400, {"error": "title and body must be strings"}
    if len(title) > MAX_TITLE or len(body) > MAX_TEXT:
        return 413, {"error": "too long"}
    note = {"kind": "text", "title": title.strip(), "body": body.rstrip(), "items": []}
    if items is not None:
        if (not isinstance(items, list) or len(items) > MAX_ITEMS
                or not all(isinstance(i, str) and len(i) <= MAX_TITLE for i in items)):
            return 400, {"error": "items must be a list of strings"}
        lines = [i.strip() for i in items if i.strip()]
        note.update(kind="list", body="",
                    items=[{"id": os.urandom(6).hex(), "text": t, "done": False} for t in lines])
    if not (note["title"] or note["body"].strip() or note["items"]):
        return 400, {"error": "empty note"}
    theme, label = None, None
    if payload.get("category"):
        if not isinstance(payload["category"], str):
            return 400, {"error": "category must be a string"}
        cats = categories()
        c = find_category(payload["category"], cats)
        if not c:
            return 400, {"error": "unknown category"}
        theme = {"term": c["term"], "seed": int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF}
        label = category_label(c, cats)
    now = int(time.time() * 1000)
    note.update(id=os.urandom(12).hex(), files=[], color="default", theme=theme,
                pinned=payload.get("pinned") is True, archived=False, trashed=False,
                trashedAt=0, deleted=False, createdAt=now, updatedAt=now, editedAt=now)
    res = sync([note], 2**62)  # since far ahead: store only, return nothing else
    return 201, {"id": note["id"], "rev": res["rev"], "category": label}


def category_label(c, cats):
    main = next((m for m in cats if m["term"] == c["parent"]), None)
    return f'{main["name"]} › {c["name"]}' if main else c["name"]


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".css": "text/css",
        ".svg": "image/svg+xml",
        ".webmanifest": "application/manifest+json",
    }

    timeout = 60  # a stalled client can't hold a thread forever

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        if not self.path.startswith("/api/"):
            # Small files on a private network: always revalidate (304s are cheap).
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def parse_request(self):
        """Reject a foreign Host (every method) and a foreign Origin (writes)
        before any handler runs."""
        if not super().parse_request():
            return False
        host = self.headers.get("Host")
        if not host_allowed(host):
            self.log_message("reject host %r", host)
            self.send_json({"error": "unknown host"}, 421)
            return False
        if self.command not in ("GET", "HEAD") and not origin_allowed(self.headers.get("Origin"), host):
            self.log_message("reject origin %r for host %r", self.headers.get("Origin"), host)
            self.send_json({"error": "forbidden"}, 403)
            return False
        return True

    def list_directory(self, path):
        self.send_error(404)
        return None

    def accepts_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def send_head(self):
        """Static files: as SimpleHTTPRequestHandler, but text files go out
        gzipped when the client accepts it. The gzipped bytes are kept per
        file and redone when its mtime changes."""
        path = self.translate_path(self.path)
        if os.path.isdir(path) and urlparse(self.path).path.endswith("/"):
            path = os.path.join(path, "index.html")
        if path == INDEX_PATH:
            return self.send_index()
        if not (path.endswith(GZIP_TYPES) and os.path.isfile(path) and self.accepts_gzip()):
            return super().send_head()
        st = os.stat(path)
        ims = self.headers.get("If-Modified-Since")
        if ims and "If-None-Match" not in self.headers:
            try:
                if int(st.st_mtime) <= email.utils.parsedate_to_datetime(ims).timestamp():
                    self.send_response(304)
                    self.send_header("Vary", "Accept-Encoding")
                    self.end_headers()
                    return None
            except (TypeError, ValueError, OverflowError, IndexError):
                pass
        with _gz_lock:
            hit = _gz_cache.get(path)
            if not hit or hit[0] != st.st_mtime_ns:
                with open(path, "rb") as f:
                    hit = (st.st_mtime_ns, gzip.compress(f.read(), 9, mtime=0))
                _gz_cache[path] = hit
        body = hit[1]
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
        self.end_headers()
        return io.BytesIO(body)

    def send_index(self):
        """index.html with APP_V filled into its app-v meta. Its validator is
        the version (ETag), not the file's mtime: a deploy that changes only
        app.js must still change the page."""
        gz = self.accepts_gzip()
        etag = f'"{APP_V}{"-gz" if gz else ""}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Vary", "Accept-Encoding")
            self.end_headers()
            return None
        with open(INDEX_PATH, "rb") as f:
            body = f.read().replace(APP_V_META, f'<meta name="app-v" content="{APP_V}">'.encode(), 1)
        if gz:
            body = gzip.compress(body, 9, mtime=0)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("ETag", etag)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return io.BytesIO(body)

    def send_json(self, obj, code=200):
        body = json.dumps(obj, separators=(",", ":")).encode()
        gz = len(body) > GZIP_MIN and self.accepts_gzip()
        if gz:
            body = gzip.compress(body, 6, mtime=0)
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/notes":
            # Full export / debugging: GET /api/notes?since=0
            try:
                since = int(parse_qs(url.query).get("since", ["0"])[0])
            except ValueError:
                since = 0
            return self.send_json(sync([], since))
        if url.path == "/api/categories":
            cats = categories()
            return self.send_json({"categories": [
                {"term": c["term"], "label": category_label(c, cats), "sub": bool(c["parent"])}
                for c in cats]})
        if url.path == "/api/files":
            return files.handle_list(self)
        if url.path in ("/api/push/key", "/api/reminders/due"):
            return push.handle_get(self, url.path, url.query)
        m = FILE_ROUTE.match(url.path)
        if m:
            return files.handle_get(self, m[1], "thumb" if m[2] else "main")
        if url.path.startswith("/api/"):
            return self.send_json({"error": "not found"}, 404)
        return super().do_GET()

    def do_PUT(self):
        m = FILE_ROUTE.match(urlparse(self.path).path)
        if not m:
            return self.send_json({"error": "not found"}, 404)
        files.handle_put(self, m[1], "thumb" if m[2] else "main")

    def do_POST(self):
        if urlparse(self.path).path in ("/api/push/sub", "/api/push/unsub", "/api/push/test"):
            return push.handle_post(self, urlparse(self.path).path)
        if urlparse(self.path).path == "/api/shorten":
            return shorten.handle_post(self)
        if urlparse(self.path).path == "/api/notes":
            return self.post_note()
        if urlparse(self.path).path != "/api/sync":
            return self.send_json({"error": "not found"}, 404)
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self.send_json({"error": "too large"}, 413)
        try:
            # Content type is not checked: navigator.sendBeacon posts text/plain.
            payload = json.loads(self.rfile.read(length) or b"{}")
            changes = payload.get("changes") or []
            since = int(payload.get("since") or 0)
            client_v = payload.get("v")
            if not isinstance(changes, list):
                raise ValueError
        except (ValueError, AttributeError, TypeError):
            return self.send_json({"error": "bad request"}, 400)
        if client_v and client_v != APP_V:
            # Old code after a deploy (e.g. a page from the service worker's
            # cache): store nothing. The client keeps its edits dirty and
            # sends them again after it reloads into the new code.
            return self.send_json({"rev": since, "v": APP_V, "notes": [], "refused": True})
        self.send_json(sync(changes, since))

    def post_note(self):
        # Like the other write routes: a custom header a page on another
        # site can't send without a preflight the server never approves.
        if self.headers.get("X-Mynotes") != "1":
            return self.send_json({"error": "X-Mynotes header required"}, 403)
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1024 * 1024:
            return self.send_json({"error": "too large"}, 413)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                raise ValueError
        except ValueError:
            return self.send_json({"error": "bad request"}, 400)
        code, out = add_note(payload)
        self.send_json(out, code)

    def log_request(self, code="-", size="-"):
        # Quiet: log only failed requests (errors still go through log_error).
        try:
            failed = int(code) >= 400
        except (TypeError, ValueError):
            failed = True
        if failed:
            super().log_request(code, size)


if __name__ == "__main__":
    print(f"Kee+ on :{PORT}, db {DB_PATH}, files {files.FILES_DIR}", flush=True)
    files.start_cleanup()
    push.start()
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
