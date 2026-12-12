"""A headless Studio page, standard library only (added 2026-12-08 per Dhruv: AI tools that see what the page sees).

Talks to Our Duck Studio exactly like the web page does: HTTP for login / logs / level check, and the /ws
WebSocket for live state and commands. So an AI agent gets Studio's own view (setup checklist, warnings,
servo temperatures, IMU state ...) and Studio's own E-stop path, with every Studio safety rule still in force.

    c = Studio("http://duck-7c42.local:8000", password=None)
    st = c.state()                 # one live state message, as the page receives it
    c.command("relax")             # Studio's go-limp, the same path as the red button
"""
from __future__ import annotations

import base64
import http.cookiejar
import json
import os
import socket
import struct
import time
import urllib.error
import urllib.parse
import urllib.request


class StudioError(RuntimeError):
    pass


class Studio:
    def __init__(self, url: str, password: str | None = None, timeout: float = 8.0):
        u = urllib.parse.urlsplit(url if "://" in url else f"http://{url}")
        if u.scheme != "http":
            raise StudioError("Use the duck's http:// address (the https one is only for the phone microphone)")
        self.base = f"{u.scheme}://{u.netloc}"
        self.host, self.port = u.hostname, u.port or 80
        self.netloc = u.netloc
        self.password = password
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = None

    # ---------------------------------------------------------------- HTTP
    def _req(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        h = {"Origin": self.base, "Accept": "application/json"}
        if data is not None:
            h["Content-Type"] = "application/json"
        if self.csrf and method == "POST":
            h["X-CSRF"] = self.csrf
        h.update(headers or {})
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with self.opener.open(r, timeout=self.timeout) as resp:
                raw = resp.read()
                ctype = resp.headers.get("content-type", "")
        except urllib.error.HTTPError as e:
            raw, ctype = e.read(), e.headers.get("content-type", "")
            if "json" in ctype:
                return e.code, json.loads(raw or b"{}")
            return e.code, {"ok": False, "error": raw.decode("utf-8", "replace")[:300]}
        except (urllib.error.URLError, OSError) as e:
            raise StudioError(f"Can't reach Studio at {self.base}: {e}") from e
        return 200, (json.loads(raw or b"{}") if "json" in ctype else {"ok": True, "text": raw.decode("utf-8", "replace")})

    def login(self):
        code, s = self._req("GET", "/api/session")
        if code == 200 and s.get("ok"):
            self.csrf = s.get("csrf")
            return s
        if not self.password:
            raise StudioError("Studio has a login password: set DUCK_PASSWORD for the AI tools")
        code, r = self._req("POST", "/api/login", {"password": self.password})
        if code != 200 or not r.get("ok"):
            raise StudioError(f"Login refused: {r.get('error')}")
        code, s = self._req("GET", "/api/session")
        if code != 200 or not s.get("ok"):
            raise StudioError("Logged in but no session")
        self.csrf = s.get("csrf")
        return s

    def get(self, path):
        if self.csrf is None:
            self.login()
        code, r = self._req("GET", path)
        if code == 401:
            self.login()
            code, r = self._req("GET", path)
        return r

    def post(self, path, body=None):
        if self.csrf is None:
            self.login()
        code, r = self._req("POST", path, body or {})
        if code in (401, 403):
            self.login()
            code, r = self._req("POST", path, body or {})
        return r

    # ---------------------------------------------------------------- WebSocket
    def _ws_open(self):
        if self.csrf is None:
            self.login()
        s = socket.create_connection((self.host, self.port), timeout=self.timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        cookie = "; ".join(f"{c.name}={c.value}" for c in self.jar)
        lines = [f"GET /ws HTTP/1.1", f"Host: {self.netloc}", f"Origin: {self.base}", "Upgrade: websocket",
                 "Connection: Upgrade", f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13"]
        if cookie:
            lines.append(f"Cookie: {cookie}")
        s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = s.recv(4096)
            if not chunk:
                raise StudioError("Studio closed the WebSocket handshake")
            head += chunk
        status = head.split(b"\r\n", 1)[0]
        if b" 101 " not in status:
            raise StudioError(f"WebSocket refused: {status.decode(errors='replace')}")
        self._buf = head.split(b"\r\n\r\n", 1)[1]
        return s

    def _send(self, s, obj):
        payload = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytes([0x81])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _read_exact(self, s, n):
        while len(self._buf) < n:
            chunk = s.recv(65536)
            if not chunk:
                raise StudioError("Studio closed the WebSocket")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _recv(self, s):
        """One whole text message (or None on close)."""
        parts = []
        while True:
            b0, b1 = self._read_exact(s, 2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read_exact(s, 2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read_exact(s, 8))[0]
            mask = self._read_exact(s, 4) if b1 & 0x80 else None
            data = self._read_exact(s, n)
            if mask:
                data = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
            if op == 0x8:
                code = struct.unpack(">H", data[:2])[0] if len(data) >= 2 else None
                if code == 4401:
                    raise StudioError("Studio wants a login (close 4401)")
                return None
            if op == 0x9:                       # ping -> pong
                s.sendall(bytes([0x8A, 0x80 | len(data)]) + b"\0\0\0\0" + data)
                continue
            if op in (0x1, 0x0, 0x2):
                parts.append(data)
                if b0 & 0x80:
                    return json.loads(b"".join(parts).decode("utf-8"))

    def _session(self, wanted, send=None, wait=6.0):
        s = self._ws_open()
        try:
            s.settimeout(1.0)
            self._send(s, {"t": "hb", "seq": 1, "visible": True, "route": "/", "pad_visible": False})
            if send is not None:
                self._send(s, send)
            end, got, seen = time.time() + wait, None, {}
            while time.time() < end:
                try:
                    m = self._recv(s)
                except socket.timeout:
                    continue
                if m is None:
                    break
                seen[m.get("t")] = m
                if wanted(m):
                    got = m
                    break
            return got, seen
        finally:
            try:
                s.close()
            except OSError:
                pass

    def state(self, wait=6.0):
        got, seen = self._session(lambda m: m.get("t") == "state", wait=wait)
        if got is None:
            raise StudioError(f"No live state from Studio in {wait:.0f} s (saw: {sorted(k for k in seen if k)})")
        return got

    def command(self, name, args=None, wait=10.0):
        cid = f"mcp{int(time.time() * 1000) % 10_000_000}"
        msg = {"t": "cmd", "id": cid, "name": name}
        if args:
            msg["args"] = args
        got, _ = self._session(lambda m: m.get("t") == "result" and m.get("id") == cid, send=msg, wait=wait)
        if got is None:
            raise StudioError(f"No answer to {name} in {wait:.0f} s")
        return got
