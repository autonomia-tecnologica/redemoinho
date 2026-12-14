"""The local page of a command: loopback only, one token per run, only declared actions."""

import http.server
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from redemoinho_cli.ui.web import declaration

HOST = "127.0.0.1"
STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8"}
JSON = "application/json; charset=utf-8"
MAX_BODY = 65536
IDLE_SECONDS = 600
TOKEN_HEADER = "X-Redemoinho-Token"
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
          "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


@dataclass
class Page:
    """What an app gives the base page."""

    declaration: Path
    text: Callable[..., str]
    values: Callable[[], Any]
    save: Callable[[Any], str | None]  # None, or the message that refuses the data
    revision: Callable[[], str]
    state: Callable[[], dict]
    actions: dict = field(default_factory=dict)  # id -> (body) -> (started, message)


def make_server(page, tokens, token):
    declared = declaration.load(page.declaration)
    static = {path.name: path for path in STATIC.iterdir() if path.suffix in TYPES}

    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "redemoinho-page"

        def log_message(self, *_):
            pass

        def _send(self, status, body=b"", kind="text/plain; charset=utf-8"):
            self.send_response(status)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                                ("Cache-Control", "no-store"), ("Content-Security-Policy", POLICY),
                                ("Referrer-Policy", "no-referrer"),
                                ("X-Content-Type-Options", "nosniff")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status, data):
            self._send(status, json.dumps(data).encode(), JSON)

        def _origin(self):
            return f"{HOST}:{self.server.server_address[1]}"

        def _allowed(self, api, writing=False):
            if self.headers.get("Host") != self._origin():
                return False
            if not api:
                return True
            given = self.headers.get(TOKEN_HEADER, "")
            if not secrets.compare_digest(given.encode(), token.encode()):
                return False
            if writing and (self.headers.get("Origin") != f"http://{self._origin()}"
                            or self.headers.get("Content-Type") != "application/json"):
                return False
            self.server.seen = time.monotonic()
            self.server.opened()
            return True

        def do_GET(self):
            route = self.path.split("?", 1)[0]
            if not self._allowed(route.startswith("/api/")):
                return self._send(403, b"forbidden")
            if route == "/":
                return self._file(static["index.html"])
            if route.startswith("/static/") and route[8:] in static:
                return self._file(static[route[8:]])
            if route == "/tokens.css":
                return self._file(tokens) if tokens.is_file() else self._send(200, b"", TYPES[".css"])
            if route == "/api/page":
                return self._json(200, {"page": declaration.translate(declared, page.text),
                                        "values": page.values(), "revision": page.revision()})
            if route == "/api/state":
                return self._json(200, page.state())
            return self._send(404, b"not found")

        def _file(self, path):
            self._send(200, path.read_bytes(), TYPES[path.suffix])

        def _body(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= MAX_BODY:
                    return None
                return json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, UnicodeDecodeError):
                return None

        def do_PUT(self):
            if self.path != "/api/config" or not self._allowed(True, writing=True):
                return self._send(403, b"forbidden")
            body = self._body()
            if not isinstance(body, dict) or set(body) != {"revision", "values"}:
                return self._json(422, {"error": None})
            if body["revision"] != page.revision():
                return self._json(409, {"error": None})
            error = page.save(body["values"])
            if error:
                return self._json(422, {"error": error})
            return self._json(200, {"revision": page.revision()})

        def do_POST(self):
            name = self.path.removeprefix("/api/actions/")
            if not self._allowed(True, writing=True) or name not in page.actions:
                return self._send(403, b"forbidden")
            body = self._body()
            if not isinstance(body, dict):
                return self._send(422, b"invalid")
            started, message = page.actions[name](body)
            return self._json(202 if started else 409, {"message": message})

    server = http.server.ThreadingHTTPServer((HOST, 0), Handler)
    server.daemon_threads = True
    server.seen = time.monotonic()
    server.opened = lambda: None
    return server


def launch_file(url):
    """Keeps the token out of the browser command line. None without a private runtime folder."""
    folder = os.environ.get("XDG_RUNTIME_DIR")
    if not folder:
        return None
    path = Path(folder) / f"redemoinho-page-{os.getpid()}.html"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(f'<!doctype html><meta http-equiv="refresh" content="0;url={url}">\n')
    return path


def serve(page, tokens, announce, opener):
    """Runs until Ctrl+C or ten minutes without the page."""
    token = secrets.token_urlsafe(32)
    server = make_server(page, tokens, token)
    url = f"http://{HOST}:{server.server_address[1]}/#t={token}"
    launcher = launch_file(url)

    def opened():
        if launcher:
            launcher.unlink(missing_ok=True)

    def watch():
        while time.monotonic() - server.seen < IDLE_SECONDS:
            time.sleep(5)
        server.shutdown()

    server.opened = opened
    threading.Thread(target=watch, daemon=True).start()
    announce(url)
    try:
        opener(launcher.as_uri() if launcher else url)
        server.serve_forever()
    finally:
        opened()
        server.server_close()
