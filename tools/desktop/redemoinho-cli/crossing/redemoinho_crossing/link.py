"""The serial line to the board: the only place that writes to it."""

import glob
import os
import termios

PORT_PATTERN = "/dev/serial/by-id/*1a86_USB_Single_Serial*"  # the COM port of the DevKitC-1


class LinkError(Exception):
    """Carries the key of the message for the person."""

    def __init__(self, key, **details):
        super().__init__(key)
        self.details = details


def mouse_frame(x, y, buttons, wheel):
    return f"M {x} {y} {buttons} {wheel}\n".encode("ascii")


def keyboard_frame(report):
    return f"K {' '.join(str(value) for value in report)}\n".encode("ascii")


def find_ports():
    return sorted(glob.glob(PORT_PATTERN))


def pinned_port(path):
    """The board this machine writes to, by its by-id name (it carries the serial number)."""
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


def pin_port(path, port):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(f"{port}\n", encoding="utf-8")


class Link:
    def __init__(self, path):
        self.path = path
        try:
            self._fd = os.open(path, os.O_WRONLY | os.O_NOCTTY)
            attributes = termios.tcgetattr(self._fd)
            attributes[0] = attributes[1] = attributes[3] = 0  # raw input, output and local modes
            attributes[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            attributes[4] = attributes[5] = termios.B115200
            termios.tcsetattr(self._fd, termios.TCSANOW, attributes)
        except PermissionError:
            raise LinkError("crossing.no_permission", port=path) from None
        except (OSError, termios.error):
            raise LinkError("crossing.board_gone") from None

    def _send(self, data):
        try:
            os.write(self._fd, data)
        except OSError:
            raise LinkError("crossing.board_gone") from None

    def mouse(self, x, y, buttons, wheel=0):
        self._send(mouse_frame(x, y, buttons, wheel))

    def keyboard(self, report):
        self._send(keyboard_frame(report))
