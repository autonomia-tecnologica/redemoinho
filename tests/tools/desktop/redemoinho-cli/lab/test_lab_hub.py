"""The real L2 hub with fake clients: framing, MAC and ethertype filter, flood, socket mode.

Most tests plug socketpairs straight into the hub (`add_client`), so they run even where
`socket(AF_UNIX)` is forbidden; the tests of the listening socket skip there.
"""
import os
import shutil
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path

import lab_fakes  # noqa: F401
import lab_hub
import lab_state

NAS = "52:54:00:4c:01:02"
DESKTOP = "52:54:00:4c:01:03"
BROADCAST = b"\xff" * 6


def frame(src, ethertype=0x0806, payload=b"x" * 28):
    return BROADCAST + lab_hub.mac_bytes(src) + struct.pack("!H", ethertype) + payload


def framed(data):
    return struct.pack("!I", len(data)) + data


def recv_frame(sock, timeout=2.0):
    sock.settimeout(timeout)
    head = b""
    while len(head) < 4:
        chunk = sock.recv(4 - len(head))
        if not chunk:
            return None
        head += chunk
    (size,) = struct.unpack("!I", head)
    body = b""
    while len(body) < size:
        body += sock.recv(size - len(body))
    return body


class HubFrameTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.log = open(self.tmp / "hub.log", "w+", encoding="utf-8")
        self.addCleanup(self.log.close)
        self.hub = lab_hub.Hub(self.tmp / "hub.sock", [NAS, DESKTOP], log=self.log)
        self.ports = []
        for _ in range(3):
            ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            self.hub.add_client(ours)
            self.ports.append(theirs)
            self.addCleanup(theirs.close)

    def pump(self, rounds=3):
        for _ in range(rounds):
            self.hub.serve_once(0.05)

    def test_arp_and_ipv4_from_lab_mac_flood_to_the_others(self):
        for ethertype in (0x0806, 0x0800):
            sent = frame(NAS, ethertype)
            self.ports[0].sendall(framed(sent))
            self.pump()
            self.assertEqual(recv_frame(self.ports[1]), sent)
            self.assertEqual(recv_frame(self.ports[2]), sent)
            self.ports[0].settimeout(0.2)
            with self.assertRaises(socket.timeout):
                self.ports[0].recv(1)
        self.assertEqual(self.hub.stats["encaminhados"], 2)

    def test_unknown_mac_ipv6_and_runt_are_dropped(self):
        self.ports[0].sendall(framed(frame("52:54:00:99:99:99")))
        self.ports[0].sendall(framed(frame(NAS, 0x86DD)))
        self.ports[0].sendall(framed(b"\x00" * 10))
        self.pump()
        self.ports[1].settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.ports[1].recv(1)
        self.assertEqual(self.hub.stats.get("mac-desconhecido"), 1)
        self.assertEqual(self.hub.stats.get("ethertype"), 1)
        self.assertEqual(self.hub.stats.get("curto"), 1)

    def test_frames_split_across_reads_are_reassembled(self):
        sent = frame(DESKTOP)
        data = framed(sent) * 2
        self.ports[2].sendall(data[:7])
        self.pump(1)
        self.ports[2].sendall(data[7:])
        self.pump()
        self.assertEqual(recv_frame(self.ports[0]), sent)
        self.assertEqual(recv_frame(self.ports[0]), sent)

    def test_bad_length_disconnects_only_that_client(self):
        self.ports[0].sendall(struct.pack("!I", lab_hub.MAX_FRAME + 1))
        self.pump()
        self.assertEqual(len(self.hub.clients), 2)
        sent = frame(NAS)
        self.ports[1].sendall(framed(sent))
        self.pump()
        self.assertEqual(recv_frame(self.ports[2]), sent)

    def test_closed_client_leaves_the_hub(self):
        self.ports[2].close()
        self.pump()
        self.assertEqual(len(self.hub.clients), 2)


@unittest.skipUnless(lab_state.unix_sockets_allowed(), "o sistema recusa socket(AF_UNIX)")
class HubSocketTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        os.chmod(self.tmp, 0o700)
        self.sock = self.tmp / "hub.sock"
        self.log = open(self.tmp / "hub.log", "w+", encoding="utf-8")
        self.addCleanup(self.log.close)
        self.hub = lab_hub.Hub(self.sock, [NAS, DESKTOP], log=self.log)
        self.hub.bind()
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def loop(self):
        while not self.done.is_set():
            self.hub.serve_once(0.05)

    def stop(self):
        self.done.set()
        self.thread.join(2)
        self.hub.server.close()

    def connect(self):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.connect(str(self.sock))
        self.addCleanup(client.close)
        return client

    def test_socket_is_private(self):
        self.assertEqual(oct(self.sock.stat().st_mode & 0o777), "0o600")

    def test_two_clients_exchange_frames(self):
        a, b = self.connect(), self.connect()
        for _ in range(40):
            if len(self.hub.clients) == 2:
                break
            threading.Event().wait(0.05)
        sent = frame(NAS, 0x0800)
        a.sendall(framed(sent))
        self.assertEqual(recv_frame(b), sent)


if __name__ == "__main__":
    unittest.main()
