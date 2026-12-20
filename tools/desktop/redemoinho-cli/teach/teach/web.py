"""HTTP handler for the local teach-helper server."""

from __future__ import annotations

import json
import mimetypes
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from teach import config
from teach import lesson
from teach.log import log as _log
from teach.obs_client import ObsError

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "board"
ASSETS = ROOT / "assets"
ANIM = BOARD / "anim"


class Handler(BaseHTTPRequestHandler):
    shared: Shared
    server_version = "teach-helper/0.1"

    def log_message(self, fmt: str, *args) -> None:
        _log(fmt % args)

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the board or the curtain aborted the long poll

    def _json(self, code: int, data: dict) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("JSON inválido") from exc

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        if path in {"/", "/index.html"}:
            self._file(BOARD / "index.html")
        elif path == "/board.css":
            self._file(BOARD / "board.css")
        elif path == "/board.js":
            self._file(BOARD / "board.js")
        elif path == "/queue.js":
            self._file(BOARD / "queue.js")
        elif path in {"/draw.js", "/curtain.js", "/curtain-core.js"}:
            self._file(BOARD / path.lstrip("/"))
        elif path in {"/curtain.css"}:
            self._file(BOARD / path.lstrip("/"))
        elif path == "/curtain":
            self._file(BOARD / "curtain.html")
        elif path == "/api/wait":
            query = urllib.parse.parse_qs(parsed.query)

            def number(name: str) -> int | None:
                try:
                    return int(query[name][0])
                except (KeyError, IndexError, ValueError):
                    return None

            self._json(200, self.shared.wait_state(number("since"), number("seq")))
        elif path.startswith("/anim/"):
            self._anim(path[len("/anim/") :])
        elif path.startswith("/assets/"):
            self._static(ASSETS, path[len("/assets/") :])
        elif path == "/api/health":
            self._json(200, {"ok": True, "started": self.shared.started})
        elif path == "/api/lesson":
            script = lesson.script_path()
            self._json(
                200,
                {
                    "lesson": self.shared.lesson_data(),
                    "script": str(script) if script else "",
                },
            )
        elif path == "/api/state":
            self._json(200, self.shared.state())
        elif path == "/api/pool":
            self._json(200, {"items": self.shared.pool_items()})
        elif path.startswith("/media/"):
            self._media(path[len("/media/") :])
        else:
            self._json(404, {"error": "não encontrado"})

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            data = self._body()
            if path == "/api/start":
                self._json(200, self.shared.start_runtime(data.get("lesson") or None))
            elif path == "/api/stop":
                self.shared.stop_runtime()
                self._json(200, {"ok": True})
            elif path == "/api/scene":
                self._json(200, self.shared.switch_scene(str(data.get("n", ""))))
            elif path == "/api/ack":
                self._json(200, self.shared.ack(data))
            elif path == "/api/record":
                self._json(200, self.shared.record(str(data.get("action", "status"))))
            elif path == "/api/select":
                self._json(200, self.shared.select_media(str(data.get("name", ""))))
            elif path == "/api/media/step":
                self._json(200, self.shared.step_media(int(data.get("delta", 1))))
            elif path == "/api/mode":
                self._json(200, self.shared.board_mode(str(data.get("mode", "draw"))))
            else:
                self._json(404, {"error": "não encontrado"})
        except (ObsError, ValueError, RuntimeError) as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:  # keep the board alive; report the reason
            self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

    def _file(self, path: Path) -> None:
        try:
            body = path.read_bytes()
        except OSError:
            self._json(404, {"error": "arquivo não encontrado"})
            return
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(200, body, ctype)

    @staticmethod
    def _confined(base: Path, relative: str) -> Path | None:
        resolved = base.resolve()
        target = (resolved / relative).resolve()
        try:
            target.relative_to(resolved)
        except ValueError:
            return None
        return target

    def _static(self, base: Path, relative: str) -> None:
        target = self._confined(base, relative)
        if target is None:
            self._json(403, {"error": "fora da pasta"})
            return
        if not target.is_file():
            self._json(404, {"error": "arquivo não encontrado"})
            return
        self._file(target)

    def _anim(self, relative: str) -> None:
        """Built-in stage files first; a missing one falls back to the active lesson's `anim/`."""
        target = self._confined(ANIM, relative)
        if target is None:
            self._json(403, {"error": "fora da pasta"})
            return
        if target.is_file():
            self._file(target)
            return
        folder = self.shared.lesson_folder()
        if folder is not None:
            target = self._confined(folder / "anim", relative)
            if target is not None and target.is_file():
                self._file(target)
                return
        self._json(404, {"error": "arquivo não encontrado"})

    def _media(self, relative: str) -> None:
        base = config.pool_dir(self.shared.cfg).resolve()
        target = (base / relative).resolve()
        try:
            target.relative_to(base)
        except ValueError:
            self._json(403, {"error": "fora do pool"})
            return
        if not target.is_file():
            self._json(404, {"error": "mídia não encontrada"})
            return
        size = target.stat().st_size
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        start, end = 0, size - 1
        header = self.headers.get("Range")
        if header and header.startswith("bytes="):
            part = header[6:].split("-", 1)
            try:
                if part[0]:
                    start = int(part[0])
                if len(part) > 1 and part[1]:
                    end = int(part[1])
            except ValueError:
                self._json(416, {"error": "range inválido"})
                return
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        length = end - start + 1
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with target.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


