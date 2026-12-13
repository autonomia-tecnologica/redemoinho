"""`redemoinho 3d`: a local, read-only viewer for one GLB.

It starts an HTTP server on 127.0.0.1 only, serves this extension's static viewer, the brand tokens
(read as data) and the one GLB the person named, then opens the default browser. The page polls
`/api/state` and reloads when the file changes, so an AI session can regenerate the GLB and the person
sees it at once. Nothing else is served: no directory listing, no other file, no write; a request whose
Host header is not the loopback address is refused (DNS rebinding). The loopback server is a declared
capability of this extension, not of the core CLI.
"""

from __future__ import annotations

import http.server
import json
from pathlib import Path

HOST = "127.0.0.1"
ROOT = Path(__file__).resolve().parent.parent        # tools/desktop/redemoinho-cli/3d
VIEWER = ROOT / "viewer"
SUFFIX = ".glb"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".glb": "model/gltf-binary",
}


def _static(path, viewer=VIEWER):
    """A file inside the viewer folder for a URL path, or None (traversal and symlinks resolve first)."""
    rel = path.lstrip("/") or "index.html"
    try:
        target = (viewer / rel).resolve()
        target.relative_to(viewer.resolve())
    except (ValueError, OSError):
        return None
    return target if target.is_file() else None


def make_handler(glb, tokens, viewer=VIEWER):
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "redemoinho-3d"

        def log_message(self, *_):
            pass

        def _send(self, status, body=b"", ctype="text/plain; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _file(self, path):
            self._send(200, path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream"))

        def do_GET(self):
            port = self.server.server_address[1]
            if self.headers.get("Host") not in (f"{HOST}:{port}", f"localhost:{port}"):
                return self._send(403, b"forbidden")
            route = self.path.split("?", 1)[0]
            if route == "/model.glb":
                return self._file(glb) if glb.is_file() else self._send(404, b"gone")
            if route == "/api/state":
                try:
                    info = glb.stat()
                except OSError:
                    return self._send(404, b"gone")
                body = json.dumps({"name": glb.name, "mtime_ns": info.st_mtime_ns, "size": info.st_size})
                return self._send(200, body.encode(), TYPES[".json"])
            if route == "/tokens.css":
                return self._file(tokens) if tokens.is_file() else self._send(200, b"", TYPES[".css"])
            target = _static(route, viewer)
            return self._file(target) if target else self._send(404, b"not found")

        do_HEAD = do_GET

    return Handler


def make_server(glb, tokens, port=0):
    """The server and its URL; the caller runs and closes it."""
    server = http.server.ThreadingHTTPServer(
        (HOST, port), make_handler(Path(glb).resolve(), Path(tokens))
    )
    return server, f"http://{HOST}:{server.server_address[1]}/"
