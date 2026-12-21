"""Flat L2 hub of the lab LAN, over a unix socket, for QEMU `-netdev stream`.

QEMU's stream netdev frames each Ethernet packet with a 4-byte big-endian length. The hub accepts
clients only from the same uid (`SO_PEERCRED`) on a socket inside the `0700` run directory, keeps
only ARP and IPv4 frames whose source MAC is a lab LAN MAC, and floods each kept frame to the other
clients. It is a test shim: no learning table, no VLAN, no IPv6, never used outside the lab.
"""
from __future__ import annotations

import os
import selectors
import signal
import socket
import struct
import sys
import time
from pathlib import Path

ETH_HEADER = 14
MAX_FRAME = 65536
ETHERTYPES = {0x0800: "ipv4", 0x0806: "arp"}
LENGTH = struct.Struct("!I")


def mac_bytes(mac: str) -> bytes:
    return bytes(int(part, 16) for part in mac.split(":"))


def frame_verdict(frame: bytes, allowed: frozenset[bytes]) -> str:
    """"ok", or the reason the frame is dropped."""
    if len(frame) < ETH_HEADER:
        return "curto"
    if frame[6:12] not in allowed:
        return "mac-desconhecido"
    if struct.unpack("!H", frame[12:14])[0] not in ETHERTYPES:
        return "ethertype"
    return "ok"


class Client:
    def __init__(self, conn: socket.socket, ident: int):
        self.conn = conn
        self.ident = ident
        self.buffer = b""

    def frames(self, data: bytes) -> list[bytes]:
        """Split the stream into frames; a bad length closes the client (ValueError)."""
        self.buffer += data
        out = []
        while len(self.buffer) >= LENGTH.size:
            (size,) = LENGTH.unpack_from(self.buffer)
            if size == 0 or size > MAX_FRAME:
                raise ValueError(f"tamanho de quadro inválido: {size}")
            if len(self.buffer) < LENGTH.size + size:
                break
            out.append(self.buffer[LENGTH.size:LENGTH.size + size])
            self.buffer = self.buffer[LENGTH.size + size:]
        return out


class Hub:
    def __init__(self, sock_path: Path, allowed_macs: list[str], log=None):
        self.sock_path = sock_path
        self.allowed = frozenset(mac_bytes(mac) for mac in allowed_macs)
        self.log = log or sys.stderr
        self.clients: dict[int, Client] = {}
        self.selector = selectors.DefaultSelector()
        self.server: socket.socket | None = None
        self.counter = 0
        self.stats = {"encaminhados": 0}
        self.reported: set[tuple[str, bytes]] = set()
        self.stopping = False

    def say(self, text: str) -> None:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
        print(f"{stamp} hub: {text}", file=self.log, flush=True)

    def bind(self) -> None:
        if self.sock_path.exists() or self.sock_path.is_symlink():
            self.sock_path.unlink()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)
        try:
            server.bind(str(self.sock_path))
        finally:
            os.umask(old)
        os.chmod(self.sock_path, 0o600)
        server.listen(16)
        server.setblocking(False)
        self.server = server
        self.selector.register(server, selectors.EVENT_READ, None)
        self.say(f"escutando em {self.sock_path} ({len(self.allowed)} MACs de LAN)")

    def accept(self) -> None:
        assert self.server is not None
        conn, _ = self.server.accept()
        creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", creds)
        if uid != os.getuid():
            self.say(f"recusei cliente de outro uid ({uid})")
            conn.close()
            return
        self.add_client(conn)

    def add_client(self, conn: socket.socket) -> Client:
        """Register a connected stream socket as a hub port."""
        self.counter += 1
        client = Client(conn, self.counter)
        conn.setblocking(True)
        conn.settimeout(2.0)
        self.clients[conn.fileno()] = client
        self.selector.register(conn, selectors.EVENT_READ, client)
        self.say(f"cliente {client.ident} conectou ({len(self.clients)} no hub)")
        return client

    def drop(self, client: Client, why: str) -> None:
        fileno = client.conn.fileno()
        if fileno in self.clients:
            self.selector.unregister(client.conn)
            del self.clients[fileno]
        client.conn.close()
        self.say(f"cliente {client.ident} saiu ({why}; {len(self.clients)} no hub)")

    def forward(self, source: Client, frame: bytes) -> None:
        verdict = frame_verdict(frame, self.allowed)
        if verdict != "ok":
            self.stats[verdict] = self.stats.get(verdict, 0) + 1
            key = (verdict, frame[6:12])
            if key not in self.reported:
                self.reported.add(key)
                self.say(f"descartei quadro do cliente {source.ident}: {verdict} "
                         f"(src {frame[6:12].hex(':')})")
            return
        packet = LENGTH.pack(len(frame)) + frame
        for other in list(self.clients.values()):
            if other is source:
                continue
            try:
                other.conn.sendall(packet)
            except OSError as exc:
                self.drop(other, f"erro de envio: {exc}")
        self.stats["encaminhados"] += 1

    def serve_once(self, timeout: float = 0.5) -> None:
        for key, _ in self.selector.select(timeout):
            if key.data is None:
                self.accept()
                continue
            client: Client = key.data
            if client.conn.fileno() == -1:
                continue
            try:
                data = client.conn.recv(65536)
            except OSError as exc:
                self.drop(client, f"erro de leitura: {exc}")
                continue
            if not data:
                self.drop(client, "fechou")
                continue
            try:
                frames = client.frames(data)
            except ValueError as exc:
                self.drop(client, str(exc))
                continue
            for frame in frames:
                self.forward(client, frame)

    def stop(self, *_args) -> None:
        self.stopping = True

    def serve(self) -> int:
        self.bind()
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        try:
            while not self.stopping:
                self.serve_once()
        finally:
            for client in list(self.clients.values()):
                self.drop(client, "hub parando")
            if self.server is not None:
                self.server.close()
            if self.sock_path.exists():
                self.sock_path.unlink()
            self.say(f"parado; contadores {self.stats}")
        return 0
