"""Minimal Wayland wire protocol over the standard library, only what the edge needs."""

import array
import os
import socket
import struct


class WaylandError(Exception):
    """Carries the key of the message for the person."""

    def __init__(self, key, **details):
        super().__init__(key)
        self.details = details


def fixed(value):
    """A 24.8 fixed point argument."""
    return struct.pack("=i", round(value * 256))


def uint(value):
    return struct.pack("=I", value)


def sint(value):
    return struct.pack("=i", value)


def string(text):
    data = text.encode() + b"\0"
    return uint(len(data)) + data + b"\0" * (-len(data) % 4)


def message(object_id, opcode, *arguments):
    body = b"".join(arguments)
    return struct.pack("=II", object_id, (8 + len(body)) << 16 | opcode) + body


class Reader:
    """Reads the arguments of one event in order."""

    def __init__(self, body):
        self._body = body
        self._at = 0

    def _take(self, form):
        value = struct.unpack_from(form, self._body, self._at)[0]
        self._at += 4
        return value

    def uint(self):
        return self._take("=I")

    def sint(self):
        return self._take("=i")

    def fixed(self):
        return self._take("=i") / 256

    def string(self):
        length = self.uint()
        text = self._body[self._at : self._at + length - 1].decode(errors="replace")
        self._at += length + (-length % 4)
        return text


def split(buffer):
    """Whole events found in the buffer and the bytes left over."""
    events = []
    while len(buffer) >= 8:
        object_id, word = struct.unpack_from("=II", buffer)
        size = word >> 16
        if size < 8 or len(buffer) < size:
            break
        events.append((object_id, word & 0xFFFF, buffer[8:size]))
        buffer = buffer[size:]
    return events, buffer


class Connection:
    def __init__(self):
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        display = os.environ.get("WAYLAND_DISPLAY")
        if not runtime or not display:
            raise WaylandError("crossing.no_session")
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.connect(os.path.join(runtime, display))
        self.handlers = {1: self._display}
        self._next = 2
        self._buffer = b""

    def new(self, handler=None):
        object_id = self._next
        self._next += 1
        if handler:
            self.handlers[object_id] = handler
        return object_id

    def send(self, object_id, opcode, *arguments, fd=None):
        data = message(object_id, opcode, *arguments)
        if fd is None:
            self.socket.sendall(data)
        else:
            rights = (socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))
            self.socket.sendmsg([data], [rights])

    def dispatch(self):
        chunk = self.socket.recv(65536)
        if not chunk:
            raise WaylandError("crossing.compositor_closed")
        events, self._buffer = split(self._buffer + chunk)
        for object_id, opcode, body in events:
            handler = self.handlers.get(object_id)
            if handler:
                handler(opcode, Reader(body))

    def roundtrip(self):
        done = []
        callback = self.new(lambda opcode, reader: done.append(True))
        self.send(1, 0, uint(callback))
        while not done:
            self.dispatch()

    def _display(self, opcode, reader):
        if opcode == 0:
            object_id, code = reader.uint(), reader.uint()
            raise WaylandError("crossing.compositor_error", detail=f"{object_id}/{code} {reader.string()}")
