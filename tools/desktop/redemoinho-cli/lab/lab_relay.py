"""The two byte pipes of the lab edge: the guest relay and the controller's CONNECT proxy.

The VPS of the lab has no public address. Its port 443 is a slirp `hostfwd` on the host loopback
(`edge_port`, chosen on `up`), and every VM reaches it at the "public" address `10.0.2.100:443`
through a slirp `guestfwd` whose command is `relay`: one process per guest connection, its stdin and
stdout tied to that connection, piping bytes to `127.0.0.1:<edge_port>`. No TLS ends here; the
certificate check stays between each client and the Caddy of the VPS.

The controller (a userspace tailscaled on the host) cannot resolve the lab names nor route to
`10.0.2.100`, so it gets an HTTP CONNECT proxy on `127.0.0.1` that only opens the lab edge names
(`vpn.`, `auth.` and the public address, port 443) and refuses anything else. Both are test shims
that never leave the host loopback.
"""
from __future__ import annotations

import os
import selectors
import socket
import socketserver
import sys
import threading
import time
from pathlib import Path

BUFFER = 65536
HEADER_MAX = 8192


def pump(a: socket.socket, b: socket.socket) -> None:
    """Copy bytes both ways until either side closes."""
    sel = selectors.DefaultSelector()
    sel.register(a, selectors.EVENT_READ, b)
    sel.register(b, selectors.EVENT_READ, a)
    try:
        while True:
            for key, _ in sel.select():
                data = key.fileobj.recv(BUFFER)  # type: ignore[union-attr]
                if not data:
                    return
                key.data.sendall(data)
    except OSError:
        return
    finally:
        sel.close()


def relay(port: int) -> int:
    """stdin/stdout (the guest connection) <-> 127.0.0.1:port; returns when either side closes."""
    if not 1024 <= port <= 65535:
        print(f"porta inválida: {port}", file=sys.stderr)
        return 2
    try:
        upstream = socket.create_connection(("127.0.0.1", port), timeout=10)
    except OSError as exc:
        print(f"borda do lab fora do ar (127.0.0.1:{port}): {exc}", file=sys.stderr)
        return 1
    upstream.settimeout(None)
    sel = selectors.DefaultSelector()
    sel.register(0, selectors.EVENT_READ, "guest")
    sel.register(upstream, selectors.EVENT_READ, "edge")
    try:
        while True:
            for key, _ in sel.select():
                if key.data == "guest":
                    data = os.read(0, BUFFER)
                    if not data:
                        # The guest closed its side: half-close and drain the answer.
                        sel.unregister(0)
                        upstream.shutdown(socket.SHUT_WR)
                        continue
                    upstream.sendall(data)
                else:
                    data = upstream.recv(BUFFER)
                    if not data:
                        return 0
                    view = memoryview(data)
                    while view:
                        view = view[os.write(1, view):]
    except OSError:
        return 0
    finally:
        sel.close()
        upstream.close()


def parse_connect(head: bytes) -> str | None:
    """`host:port` of an HTTP CONNECT request head, or None when it is anything else."""
    try:
        line = head.split(b"\r\n", 1)[0].decode("ascii")
    except UnicodeDecodeError:
        return None
    parts = line.split()
    if len(parts) != 3 or parts[0] != "CONNECT" or not parts[2].startswith("HTTP/1."):
        return None
    return parts[1].lower()


class ProxyHandler(socketserver.BaseRequestHandler):
    routes: dict[str, int] = {}
    log_path: Path | None = None

    def log(self, text: str) -> None:
        if self.log_path is None:
            return
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {text}\n")

    def handle(self) -> None:
        conn: socket.socket = self.request
        conn.settimeout(10)
        head = b""
        try:
            while b"\r\n\r\n" not in head:
                chunk = conn.recv(1024)
                if not chunk or len(head) > HEADER_MAX:
                    return
                head += chunk
        except OSError:
            return
        target = parse_connect(head)
        port = self.routes.get(target or "")
        if port is None:
            self.log(f"recusado {target!r}")
            conn.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            return
        try:
            upstream = socket.create_connection(("127.0.0.1", port), timeout=10)
        except OSError as exc:
            self.log(f"borda fora do ar para {target}: {exc}")
            conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
            return
        conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        rest = head.split(b"\r\n\r\n", 1)[1]
        conn.settimeout(None)
        upstream.settimeout(None)
        if rest:
            upstream.sendall(rest)
        pump(conn, upstream)
        upstream.close()


class ProxyServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def proxy_routes(domain: str, public_ip: str, edge_port: int) -> dict[str, int]:
    """The only CONNECT targets the proxy opens: the lab edge names and address, port 443."""
    return {f"{name}:443": edge_port for name in (f"vpn.{domain}", f"auth.{domain}", public_ip)}


def serve_proxy(listen_port: int, routes: dict[str, int], log_path: Path | None = None) -> int:
    """CONNECT proxy on 127.0.0.1:listen_port; runs until killed."""
    handler = type("LabProxyHandler", (ProxyHandler,), {"routes": routes, "log_path": log_path})
    with ProxyServer(("127.0.0.1", listen_port), handler) as server:
        thread = threading.current_thread()
        thread.name = "lab-proxy"
        server.serve_forever()
    return 0
