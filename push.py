#!/usr/bin/env python3
"""Kee+ reminders: Web Push from the server, standard library only.

A note's reminder ({"at": epoch ms, "done": bool}) syncs like any field.
This module keeps an index of them (table `reminders`, rebuilt from the
notes on start and updated by every sync write), wakes at the next one
and sends a Web Push to every device that turned alerts on
(`push_subs`). Each (note, at) fires once (`reminders_sent`); snoozing
changes `at`, so it fires again.

Pushes carry no payload, so no RFC 8291 encryption is needed: the service
worker (public/sw.js) asks GET /api/reminders/due what to show. Only the
VAPID token (RFC 8292, an ES256 JWT) needs elliptic-curve crypto, done here
in pure Python (P-256 ECDSA with RFC 6979 nonces). It is not constant-time;
that is fine for a server that signs on its own schedule.

Self-test: python3 push.py --selftest
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlparse

# ---------------------------------------------------------------- P-256

P = 2**256 - 2**224 + 2**192 + 2**96 - 1
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
A = P - 3
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
     0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0]:
        if (p[1] + q[1]) % P == 0:
            return None
        lam = (3 * p[0] * p[0] + A) * pow(2 * p[1], -1, P) % P
    else:
        lam = (q[1] - p[1]) * pow(q[0] - p[0], -1, P) % P
    x = (lam * lam - p[0] - q[0]) % P
    return (x, (lam * (p[0] - x) - p[1]) % P)


def _mul(k, pt):
    out = None
    while k:
        if k & 1:
            out = _add(out, pt)
        pt = _add(pt, pt)
        k >>= 1
    return out


def _on_curve(pt):
    x, y = pt
    return (y * y - (x * x * x + A * x + B)) % P == 0


def _hmac(key, data):
    return hmac.new(key, data, hashlib.sha256).digest()


def _nonce(d, h1):
    """RFC 6979 section 3.2 deterministic k for P-256 / SHA-256."""
    x = d.to_bytes(32, "big")
    hm = (int.from_bytes(h1, "big") % N).to_bytes(32, "big")
    v, k = b"\x01" * 32, b"\x00" * 32
    k = _hmac(k, v + b"\x00" + x + hm)
    v = _hmac(k, v)
    k = _hmac(k, v + b"\x01" + x + hm)
    v = _hmac(k, v)
    while True:
        v = _hmac(k, v)
        cand = int.from_bytes(v, "big")
        if 1 <= cand < N:
            return cand
        k = _hmac(k, v + b"\x00")
        v = _hmac(k, v)


def sign(d, msg):
    """ECDSA P-256 / SHA-256 signature of msg as raw r||s (64 bytes, JWS form)."""
    h1 = hashlib.sha256(msg).digest()
    e = int.from_bytes(h1, "big")
    k = _nonce(d, h1)
    r = _mul(k, G)[0] % N
    s = pow(k, -1, N) * (e + r * d) % N
    if not r or not s:  # probability ~2^-256; RFC 6979 would continue the loop
        raise ValueError("bad nonce")
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def verify(pub, msg, sig):
    """Check a raw r||s signature against an uncompressed public point (65 bytes)."""
    q = (int.from_bytes(pub[1:33], "big"), int.from_bytes(pub[33:65], "big"))
    r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
    if pub[:1] != b"\x04" or not _on_curve(q) or not (0 < r < N and 0 < s < N):
        return False
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    w = pow(s, -1, N)
    pt = _add(_mul(e * w % N, G), _mul(r * w % N, q))
    return pt is not None and pt[0] % N == r


def public_key(d):
    x, y = _mul(d, G)
    return b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def vapid_token(d, pub, endpoint, sub, now=None):
    """The Authorization header value for one push service (RFC 8292)."""
    u = urlparse(endpoint)
    claims = {"aud": f"{u.scheme}://{u.netloc}", "exp": int(now or time.time()) + 12 * 3600, "sub": sub}
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    body = b64u(json.dumps(claims, separators=(",", ":")).encode())
    signing = f"{head}.{body}".encode()
    return f"vapid t={head}.{body}.{b64u(sign(d, signing))}, k={b64u(pub)}"


# ---------------------------------------------------------------- state

db = None
lock = None
SUB = None          # VAPID contact (MYNOTES_PUSH_SUB); never the owner's email in code
TEST_MODE = False   # MYNOTES_PUSH_TEST=1: also allow http://localhost endpoints
_key = None         # (private scalar, public point bytes)
_wake = threading.Event()
_tests = {}         # endpoint -> time of the last "Send a test" (ms)
SHOW_FOR_MS = 10 * 60_000   # the worker shows reminders fired this recently
STALE_MS = 24 * 3600_000    # after a long outage, don't push day-old reminders
# Push services a subscription may point at. Anything else is refused, so the
# server never POSTs to an arbitrary URL.
PUSH_HOSTS = re.compile(r"(^|\.)(fcm\.googleapis\.com|push\.services\.mozilla\.com|push\.apple\.com"
                        r"|notify\.windows\.com|android\.googleapis\.com)$")


def log(msg):
    print(msg, flush=True)


def now_ms():
    return int(time.time() * 1000)


def init(conn, db_lock):
    """Store the shared connection and lock, create tables, load or make the key."""
    global db, lock, SUB, TEST_MODE, _key
    db, lock = conn, db_lock
    SUB = os.environ.get("MYNOTES_PUSH_SUB") or "https://github.com/blafusel/kee-plus"
    TEST_MODE = os.environ.get("MYNOTES_PUSH_TEST") == "1"
    with lock:
        db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS push_subs ("
            " id TEXT PRIMARY KEY, endpoint TEXT UNIQUE NOT NULL, label TEXT NOT NULL DEFAULT '',"
            " created INTEGER NOT NULL, last_ok INTEGER)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS reminders ("
            " note_id TEXT PRIMARY KEY, at INTEGER NOT NULL)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS reminders_sent ("
            " note_id TEXT NOT NULL, at INTEGER NOT NULL, sent_at INTEGER NOT NULL,"
            " PRIMARY KEY (note_id, at))")
        row = db.execute("SELECT v FROM kv WHERE k = 'vapid'").fetchone()
        if row:
            d = int(row[0], 16)
        else:
            d = secrets.randbelow(N - 1) + 1
            db.execute("INSERT INTO kv (k, v) VALUES ('vapid', ?)", (format(d, "x"),))
        _key = (d, public_key(d))
        # Rebuild the index from the notes (cheap; also covers notes written
        # by an older server that had no index).
        db.execute("DELETE FROM reminders")
        for (data,) in db.execute("SELECT data FROM notes").fetchall():
            _index(json.loads(data))
        db.commit()


def reminder_at(note):
    """The time a note's reminder is due, or None (none, done, trashed, deleted)."""
    r = note.get("reminder")
    if note.get("deleted") or note.get("trashed") or not isinstance(r, dict) or r.get("done"):
        return None
    at = r.get("at")
    return int(at) if isinstance(at, (int, float)) and at > 0 else None


def _index(note):
    nid, at = note.get("id"), reminder_at(note)
    if not isinstance(nid, str):
        return False
    old = db.execute("SELECT at FROM reminders WHERE note_id = ?", (nid,)).fetchone()
    if at is None:
        if old:
            db.execute("DELETE FROM reminders WHERE note_id = ?", (nid,))
        return bool(old)
    if old and old[0] == at:
        return False
    db.execute("INSERT INTO reminders (note_id, at) VALUES (?, ?)"
               " ON CONFLICT(note_id) DO UPDATE SET at = excluded.at", (nid, at))
    return True


def note_written(note):
    """Called by server.sync() for every stored note, inside its lock."""
    if _index(note):
        _wake.set()


# ---------------------------------------------------------------- sending

def send(endpoint):
    """POST an empty push. Returns the HTTP status (0 on a network error)."""
    req = urllib.request.Request(endpoint, data=b"", method="POST", headers={
        "TTL": "86400", "Urgency": "high", "Content-Length": "0",
        "Authorization": vapid_token(_key[0], _key[1], endpoint, SUB)})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, ValueError):
        return 0


def push_all(sub_ids=None):
    with lock:
        rows = db.execute("SELECT id, endpoint FROM push_subs").fetchall()
    for sid, endpoint in rows:
        if sub_ids is not None and sid not in sub_ids:
            continue
        code = send(endpoint)
        with lock:
            if code in (404, 410):  # the browser dropped the subscription
                db.execute("DELETE FROM push_subs WHERE id = ?", (sid,))
                log(f"push sub {sid[:8]} gone ({code}), removed")
            elif 200 <= code < 300:
                db.execute("UPDATE push_subs SET last_ok = ? WHERE id = ?", (now_ms(), sid))
            else:
                log(f"push sub {sid[:8]} failed: {code or 'network error'}")
            db.commit()


def tick():
    """Fire what is due. Returns ms until the next reminder (or None)."""
    now = now_ms()
    with lock:
        due = db.execute(
            "SELECT r.note_id, r.at FROM reminders r LEFT JOIN reminders_sent s"
            " ON s.note_id = r.note_id AND s.at = r.at"
            " WHERE r.at <= ? AND s.note_id IS NULL", (now,)).fetchall()
        fire = [(nid, at) for nid, at in due if now - at <= STALE_MS]
        for nid, at in due:  # stale ones count as sent too, so they never fire late
            db.execute("INSERT OR IGNORE INTO reminders_sent (note_id, at, sent_at) VALUES (?, ?, ?)",
                       (nid, at, now))
        db.execute("DELETE FROM reminders_sent WHERE sent_at < ?", (now - 30 * 86_400_000,))
        db.commit()
        nxt = db.execute("SELECT MIN(at) FROM reminders WHERE at > ?", (now,)).fetchone()[0]
    if fire:
        log(f"reminders due: {len(fire)}")
        push_all()
    return None if nxt is None else nxt - now


def start():
    def loop():
        while True:
            try:
                wait = tick()
            except Exception as e:  # never let the loop die
                log(f"reminder tick failed: {e!r}")
                wait = None
            _wake.wait(60 if wait is None else min(max(wait / 1000, 0.05), 60))
            _wake.clear()

    threading.Thread(target=loop, daemon=True, name="reminders").start()


# ---------------------------------------------------------------- routes

def endpoint_ok(endpoint):
    try:
        u = urlparse(endpoint)
    except ValueError:
        return False
    if u.scheme == "https" and u.hostname and PUSH_HOSTS.search(u.hostname):
        return True
    return TEST_MODE and u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")


def _body(handler, limit=8192):
    n = int(handler.headers.get("Content-Length") or 0)
    if n > limit:
        raise ValueError("too large")
    return json.loads(handler.rfile.read(n) or b"{}")


def handle_get(handler, path, query):
    if path == "/api/push/key":
        return handler.send_json({"key": b64u(_key[1])})
    if path == "/api/reminders/due":
        # What the service worker shows for a push: reminders fired in the
        # last few minutes, with the note's title and first text.
        now = now_ms()
        with lock:
            rows = db.execute(
                "SELECT s.note_id, s.at, n.data FROM reminders_sent s JOIN notes n ON n.id = s.note_id"
                " WHERE s.sent_at >= ? AND ? - s.at <= ? ORDER BY s.at",
                (now - SHOW_FOR_MS, now, STALE_MS)).fetchall()
        items = []
        for nid, at, data in rows:
            note = json.loads(data)
            if reminder_at(note) != at:  # done, snoozed or deleted since
                continue
            text = (note.get("body") or "").strip()
            if note.get("kind") == "list":
                text = ", ".join(i.get("text", "") for i in note.get("items", [])
                                 if not i.get("done") and not i.get("head") and i.get("text"))
            items.append({"id": nid, "at": at, "title": (note.get("title") or "").strip(), "text": text[:200]})
        ep = (parse_qs(query).get("ep") or [""])[0]  # the worker knows its endpoint
        test = now - _tests.get(ep, 0) < 60_000
        return handler.send_json({"items": items, "test": test})
    return handler.send_json({"error": "not found"}, 404)


def handle_post(handler, path):
    if handler.headers.get("X-Mynotes") != "1":
        return handler.send_json({"error": "forbidden"}, 403)
    try:
        body = _body(handler)
        if not isinstance(body, dict):
            raise ValueError
    except (ValueError, json.JSONDecodeError):
        return handler.send_json({"error": "bad request"}, 400)
    if path == "/api/push/sub":
        endpoint, label = body.get("endpoint"), str(body.get("label") or "")[:80]
        if not isinstance(endpoint, str) or len(endpoint) > 2048 or not endpoint_ok(endpoint):
            return handler.send_json({"error": "unsupported push service"}, 400)
        with lock:
            row = db.execute("SELECT id FROM push_subs WHERE endpoint = ?", (endpoint,)).fetchone()
            sid = row[0] if row else secrets.token_hex(12)
            db.execute("INSERT INTO push_subs (id, endpoint, label, created) VALUES (?, ?, ?, ?)"
                       " ON CONFLICT(endpoint) DO UPDATE SET label = excluded.label",
                       (sid, endpoint, label, now_ms()))
            db.commit()
        return handler.send_json({"id": sid})
    sid = body.get("id")
    if not isinstance(sid, str):
        return handler.send_json({"error": "bad request"}, 400)
    if path == "/api/push/unsub":
        with lock:
            db.execute("DELETE FROM push_subs WHERE id = ?", (sid,))
            db.commit()
        return handler.send_json({"ok": True})
    if path == "/api/push/test":
        with lock:
            found = db.execute("SELECT endpoint FROM push_subs WHERE id = ?", (sid,)).fetchone()
        if not found:
            return handler.send_json({"error": "unknown subscription"}, 404)
        _tests[found[0]] = now_ms()
        threading.Thread(target=push_all, args=({sid},), daemon=True).start()
        return handler.send_json({"ok": True})
    return handler.send_json({"error": "not found"}, 404)


# ---------------------------------------------------------------- self-test

def _selftest():
    # RFC 6979 A.2.5: P-256, SHA-256.
    d = 0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721
    pub = public_key(d)
    assert pub.hex().upper() == ("04" "60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6"
                                 "7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299"), "public key"
    vectors = {
        b"sample": ("EFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716",
                    "F7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8"),
        b"test": ("F1ABB023518351CD71D881567B1EA663ED3EFCF6C5132B354F28D3B0B7D38367",
                  "019F4113742A2B14BD25926B49C649155F267E60D3814B4C0CC84250E46F0083"),
    }
    for msg, (r, s) in vectors.items():
        sig = sign(d, msg)
        assert sig.hex().upper() == r + s, f"signature for {msg!r}"
        assert verify(pub, msg, sig), f"verify {msg!r}"
        assert not verify(pub, msg + b"x", sig), f"verify rejects a changed {msg!r}"
    k = secrets.randbelow(N - 1) + 1
    kp = public_key(k)
    tok = vapid_token(k, kp, "https://fcm.googleapis.com/fcm/send/abc", "https://example.org", now=1_700_000_000)
    jwt = tok.split("t=")[1].split(",")[0]
    h, b, s = jwt.split(".")
    pad = lambda x: x + "=" * (-len(x) % 4)  # noqa: E731
    assert verify(kp, f"{h}.{b}".encode(), base64.urlsafe_b64decode(pad(s))), "VAPID token signature"
    assert json.loads(base64.urlsafe_b64decode(pad(b)))["aud"] == "https://fcm.googleapis.com", "aud"
    assert endpoint_ok("https://web.push.apple.com/abc") and endpoint_ok("https://fcm.googleapis.com/x")
    assert not endpoint_ok("https://evil.example/x") and not endpoint_ok("http://fcm.googleapis.com/x")
    print("push self-test: ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        _selftest()
    else:
        sys.exit("usage: python3 push.py --selftest")
