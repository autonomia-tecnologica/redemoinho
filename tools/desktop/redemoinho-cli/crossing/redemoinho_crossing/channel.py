"""Local socket between the settings page and the running crossing service.

The service owns the serial line; the settings process hands the text to it over a private unix
socket in the runtime folder, and the text is kept only in memory.
"""

import json
import os
import socket
from pathlib import Path

MAX_MESSAGE = 262144
SOCKET_NAME = "redemoinho-crossing.sock"


def socket_path():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    return Path(runtime) / SOCKET_NAME if runtime else None


def _read(conn):
    data = b""
    try:
        while b"\n" not in data and len(data) <= MAX_MESSAGE:
            chunk = conn.recv(65536)
            if not chunk:
                break
            data += chunk
    except OSError:
        return None
    if len(data) > MAX_MESSAGE:
        return None
    return data.split(b"\n", 1)[0]


class Inbox:
    """The service side of the socket: accepts one text request at a time."""

    def __init__(self, path):
        self.path = Path(path)
        self.handler = None
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.bind(str(self.path))
        os.chmod(self.path, 0o600)
        self.socket.listen(4)

    def fileno(self):
        return self.socket.fileno()

    def serve_one(self):
        conn, _ = self.socket.accept()
        with conn:
            conn.settimeout(0.5)
            raw = _read(conn)
            request = None
            if raw:
                try:
                    request = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    request = None
            try:
                started, message = self.handler(request) if self.handler else (False, "")
                reply = json.dumps({"started": bool(started), "message": message},
                                   ensure_ascii=False)
                conn.sendall(reply.encode("utf-8") + b"\n")
            except OSError:
                pass

    def close(self):
        try:
            self.socket.close()
        finally:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass


def request(path, payload, timeout=2.0):
    """Sends one request to the service; None when it did not answer."""
    if path is None:
        return None
    try:
        data = json.dumps(payload, ensure_ascii=True).encode("utf-8") + b"\n"
        if len(data) > MAX_MESSAGE:
            return None
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(path))
            client.sendall(data)
            client.shutdown(socket.SHUT_WR)
            raw = _read(client)
    except OSError:
        return None
    if not raw:
        return None
    try:
        answer = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(answer, dict):
        return None
    message = answer.get("message")
    return answer.get("started") is True, message if isinstance(message, str) else ""
