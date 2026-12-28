"""Hands the window its page (the `window` folder), and passes on what it asks for to desk.py (1.7).

Only this computer can reach it, and only with the secret in the address, which is a new one every time. The page never
sends or gets to choose a path: it knows files by their number.
"""
import http.server
import json
import os
import secrets
import socket
import threading
import urllib.parse

import paths
from desk import NotNow

PAGE = os.path.join(paths.APP_DIR, "window")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml"}
RULES = {"Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                                    "frame-ancestors 'none'",
         "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
         "Cross-Origin-Resource-Policy": "same-origin"}
MOST = 5_000_000                                         # bytes in one question


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, desk, port=0):
        self.desk, self.secret = desk, secrets.token_urlsafe(24)
        super().__init__(("127.0.0.1", port), _Answer)
        self.host = "127.0.0.1:%d" % self.server_address[1]
        self.address = "http://%s/%s/" % (self.host, self.secret)

    def start(self):
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
        return self.address

    def handle_error(self, request, client_address):
        """A page that closed in the middle of an answer is nothing to report."""


class _Answer(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "360", ""

    def setup(self):
        super().setup()
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def log_message(self, *a):
        pass

    def _allowed(self):
        """-> what comes after the secret in the address, or None."""
        own, url = "http://" + self.server.host, urllib.parse.urlsplit(self.path)
        bits = url.path.split("/", 2)
        if len(bits) < 3 or self.headers.get("Host") != self.server.host or self.headers.get("Origin", own) != own or \
                self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin") or \
                not secrets.compare_digest(bits[1].encode(), self.server.secret.encode()):
            return None
        self.words = dict(urllib.parse.parse_qsl(url.query))
        return bits[2]

    def _send(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for k, v in RULES.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, answer):
        self._send(200, json.dumps(answer, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace"))

    def do_GET(self):
        what = self._allowed()
        if what is None:
            return self._send(403, b"")
        try:
            if what == "news":
                return self._json(self.server.desk.news(int(self.words["since"])))
            name = what or "index.html"
            if name not in os.listdir(PAGE):
                return self._send(404, b"")
            with open(os.path.join(PAGE, name), "rb") as f:
                self._send(200, f.read(), TYPES.get(os.path.splitext(name)[1], "application/octet-stream"))
        except (KeyError, ValueError):
            self._send(400, b"")

    def do_POST(self):
        what, size = self._allowed(), int(self.headers.get("Content-Length") or 0)
        if what is None or not what.startswith("ask/") or size > MOST:
            self.close_connection = True
            return self._send(403, b"")
        body = self.rfile.read(size)
        try:
            self._json(self.server.desk.ask(what[4:], json.loads(body or b"{}")))
        except NotNow:
            self._send(400, b"{}")
        except Exception as e:                           # noqa: BLE001 - said in the window
            self.server.desk.log(e)
            self._send(500, json.dumps({"said": "That didn’t work. Something went wrong in the program itself."},
                                       ensure_ascii=False).encode("utf-8"))
