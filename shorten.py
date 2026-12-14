"""Short links for long links in notes (client setting "Shorten long links").

The client sends the long links it shows to POST /api/shorten; this server
asks is.gd for each one and keeps the answer in the table short_links, so
every device shares one cache and a link goes to is.gd at most once. The
note text keeps the original link: cards show the short link as the text
and still open the original.

Only public links are ever sent. Never: IP addresses, localhost, single-label
names (http://nas:5000), local suffixes (.local, .lan, .ts.net, ...), this
server's own names (MYNOTES_HOSTS) or links with a user name or password.

MYNOTES_SHORTEN_API overrides the is.gd endpoint (tests use a local fake).
"""

import ipaddress
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("MYNOTES_SHORTEN_API", "https://is.gd/create.php")
API_HOST = (urllib.parse.urlsplit(API).hostname or "").lower()
MIN_LEN = 40          # shorter links are left alone (the client uses the same)
MAX_LEN = 4000
MAX_BATCH = 20        # links per request
RETRY_MS = 3600_000   # a link is.gd refused or that failed is retried after an hour
LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".localdomain", ".localhost",
                  ".arpa", ".ts.net", ".test", ".example", ".invalid", ".corp", ".intranet")
SHORT_RE = re.compile(r"^https?://[^/\s]+/[A-Za-z0-9_-]{1,40}$")

db = lock = None
own_hosts = set()
_net = threading.Lock()   # one is.gd request at a time
_failed = {}              # url -> ms of the last failure


def now_ms():
    return int(time.time() * 1000)


def init(conn, db_lock, hosts=()):
    global db, lock, own_hosts
    db, lock, own_hosts = conn, db_lock, {h.lower() for h in hosts}
    with lock:
        db.execute("CREATE TABLE IF NOT EXISTS short_links ("
                   " url TEXT PRIMARY KEY, short TEXT NOT NULL, created INTEGER NOT NULL)")
        db.commit()


def public_url(url):
    """True only for a long http(s) link to a public host name."""
    if not isinstance(url, str) or not MIN_LEN <= len(url) <= MAX_LEN:
        return False
    try:
        p = urllib.parse.urlsplit(url)
        host = (p.hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or p.username or p.password:
        return False
    if not host or "." not in host or host in own_hosts or host == API_HOST:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not host.endswith(LOCAL_SUFFIXES)


def cached(url):
    with lock:
        row = db.execute("SELECT short FROM short_links WHERE url = ?", (url,)).fetchone()
    return row[0] if row else None


def ask(url):
    """is.gd's short link for url, or None."""
    q = urllib.parse.urlencode({"format": "json", "url": url})
    req = urllib.request.Request(API + "?" + q, headers={"User-Agent": "Kee+ self-hosted notes"})
    try:
        with urllib.request.urlopen(req, timeout=8) as res:
            data = json.loads(res.read(4096))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    short = data.get("shorturl") if isinstance(data, dict) else None
    if not isinstance(short, str) or not SHORT_RE.match(short):
        return None
    if (urllib.parse.urlsplit(short).hostname or "").lower() != API_HOST:
        return None
    return short


def shorten(url):
    if not public_url(url):
        return None
    short = cached(url)
    if short:
        return short
    with _net:
        short = cached(url)  # another request may have just made it
        if short:
            return short
        if now_ms() - _failed.get(url, 0) < RETRY_MS:
            return None
        short = ask(url)
        if not short:
            _failed[url] = now_ms()
            return None
    with lock:
        db.execute("INSERT OR REPLACE INTO short_links (url, short, created) VALUES (?, ?, ?)",
                   (url, short, now_ms()))
        db.commit()
    return short


def handle_post(handler):
    """POST /api/shorten {urls: [...]} -> {links: {url: short or null}}."""
    if handler.headers.get("X-Mynotes") != "1":
        return handler.send_json({"error": "forbidden"}, 403)
    try:
        n = int(handler.headers.get("Content-Length") or 0)
        if not 0 <= n <= 128 * 1024:
            raise ValueError
        body = json.loads(handler.rfile.read(n) or b"{}")
        urls = body.get("urls")
        if not isinstance(urls, list):
            raise ValueError
    except (ValueError, AttributeError):
        return handler.send_json({"error": "bad request"}, 400)
    out = {}
    for u in urls[:MAX_BATCH]:
        if isinstance(u, str) and u not in out:
            out[u] = shorten(u)
    return handler.send_json({"links": out})
