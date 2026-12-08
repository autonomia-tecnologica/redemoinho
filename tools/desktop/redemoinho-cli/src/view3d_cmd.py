"""`redemoinho 3d <file.glb>`: a local, read-only viewer for one GLB.

It starts an HTTP server on 127.0.0.1 only, serves the static viewer from `tools/desktop/redemoinho-cli/3d/viewer/`, the
brand tokens (`brand/dist/web/tokens.css`, read as data) and the one GLB the person named, then opens the
default browser. The page polls `/api/state` and reloads when the file changes, so an AI session can
regenerate the GLB and the person sees it at once. Nothing else is served: no directory listing, no
other file, no write; a request whose Host header is not the loopback address is refused (DNS rebinding).
This is the declared exception to "the CLI starts no server": see `docs/tools/redemoinho-cli/redemoinho-cli.md`.
"""
import argparse
import http.server
import json
import sys
import webbrowser
from pathlib import Path

from i18n import t

HOST = "127.0.0.1"
CLI_ROOT = Path(__file__).resolve().parent.parent
REPO = CLI_ROOT.parent.parent.parent
VIEWER = CLI_ROOT / "3d" / "viewer"
TOKENS = REPO / "brand" / "dist" / "web" / "tokens.css"
SUFFIX = ".glb"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".glb": "model/gltf-binary"}


def _static(path):
    """A file inside the viewer folder for a URL path, or None (traversal and symlinks resolve first)."""
    rel = path.lstrip("/") or "index.html"
    try:
        target = (VIEWER / rel).resolve()
        target.relative_to(VIEWER.resolve())
    except (ValueError, OSError):
        return None
    return target if target.is_file() else None


def make_handler(glb):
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
                return self._file(TOKENS) if TOKENS.is_file() else self._send(200, b"", TYPES[".css"])
            target = _static(route)
            return self._file(target) if target else self._send(404, b"not found")

        do_HEAD = do_GET

    return Handler


def make_server(glb, port=0):
    """The server and its URL; the caller runs and closes it."""
    server = http.server.ThreadingHTTPServer((HOST, port), make_handler(Path(glb).resolve()))
    return server, f"http://{HOST}:{server.server_address[1]}/"


def main(rest, opener=webbrowser.open):
    parser = argparse.ArgumentParser(prog="redemoinho 3d", description=t("view3d.description"))
    parser.add_argument("file", help=t("view3d.arg_file"))
    parser.add_argument("--port", type=int, default=0, help=t("view3d.arg_port"))
    parser.add_argument("--no-open", action="store_true", help=t("view3d.arg_no_open"))
    args = parser.parse_args(rest)
    glb = Path(args.file).expanduser()
    if glb.suffix.lower() != SUFFIX:
        print(t("view3d.not_glb", file=args.file), file=sys.stderr)
        return 2
    if not glb.is_file():
        print(t("view3d.missing", file=args.file), file=sys.stderr)
        return 1
    if not (VIEWER / "index.html").is_file():
        print(t("view3d.no_viewer", path=str(VIEWER)), file=sys.stderr)
        return 1
    try:
        server, url = make_server(glb, args.port)
    except OSError as error:
        print(t("view3d.port", reason=str(error)), file=sys.stderr)
        return 1
    print(t("view3d.serving", file=glb.name, url=url))
    if not args.no_open:
        opener(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(t("view3d.stopped"))
    finally:
        server.server_close()
    return 0
