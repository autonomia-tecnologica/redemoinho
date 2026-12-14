"""An invisible 1 px strip on the bottom edge that locks the pointer and takes the keyboard.

No access to input devices: the compositor only sends events while the pointer is here
or locked here, and releases the lock when this process ends.
"""

import os
import time

from .outputs import SHORTCUTS, VIRTUAL_POINTER
from .wire import WaylandError, fixed, sint, string, uint


class Edge:
    """The owner is told about enter, leave, motion, button, scroll, locked and key."""

    def __init__(self, session):
        self.session = session
        self.wl = session.wl
        self.globals = session.globals
        self.owner = None
        self.serial = 0
        self.entry = (0.0, 0.0)
        self.lock = self.inhibitor = self.virtual = None
        self.wanted = self.buffered = False
        self.origin = (0.0, 0.0)
        self.output_origin = (0.0, 0.0)
        self.layout_box = (0, 0, 0, 0)

    def show(self, owner, output, surface):
        """Creates the strip on `output`; `surface` is (anchor, margins, width, height)."""
        anchor, margins, width, height = surface
        self.owner = owner
        wl = self.wl
        top, right, bottom, left = margins
        self.origin = (
            left if anchor & 4 else output.width - width - right if anchor & 8 else 0,
            top if anchor & 1 else output.height - height - bottom if anchor & 2 else 0,
        )
        self.output_origin = (output.x, output.y)
        monitors = self.session.monitors()
        left_edge = min(item["x"] for item in monitors)
        top_edge = min(item["y"] for item in monitors)
        right_edge = max(item["x"] + item["width"] for item in monitors)
        bottom_edge = max(item["y"] + item["height"] for item in monitors)
        self.layout_box = (left_edge, top_edge, right_edge - left_edge, bottom_edge - top_edge)
        if VIRTUAL_POINTER in self.globals:
            self.virtual = wl.new()
            wl.send(self.globals[VIRTUAL_POINTER], 0, uint(self.globals["wl_seat"]), uint(self.virtual))
        self.surface = wl.new()
        wl.send(self.globals["wl_compositor"], 0, uint(self.surface))
        layer = wl.new(self._configure)
        self.layer = layer
        wl.send(
            self.globals["zwlr_layer_shell_v1"], 0, uint(layer), uint(self.surface),
            uint(output.proxy), uint(3), string("crossing"),
        )
        wl.send(layer, 0, uint(width), uint(height))
        wl.send(layer, 1, uint(anchor))
        wl.send(layer, 2, sint(-1))  # over the bar, without reserving space
        wl.send(layer, 3, *(sint(margin) for margin in margins))
        wl.send(self.surface, 6)
        self.width, self.height = width, height
        self.pointer = wl.new(self._pointer)
        wl.send(self.globals["wl_seat"], 0, uint(self.pointer))
        keyboard = wl.new(self._keyboard)
        wl.send(self.globals["wl_seat"], 1, uint(keyboard))
        relative = wl.new(self._relative)
        wl.send(self.globals["zwp_relative_pointer_manager_v1"], 1, uint(relative), uint(self.pointer))

    def _configure(self, opcode, reader):
        if opcode == 1:
            raise WaylandError("crossing.strip_closed")
        serial = reader.uint()
        self.wl.send(self.layer, 6, uint(serial))
        if self.buffered:  # later configures only need the acknowledgement above
            self.wl.send(self.surface, 6)
            return
        self.buffered = True
        size = self.width * self.height * 4
        fd = os.memfd_create("crossing")
        os.ftruncate(fd, size)  # zeroed memory is a fully transparent pixel row
        pool, buffer = self.wl.new(), self.wl.new()
        self.wl.send(self.globals["wl_shm"], 0, uint(pool), sint(size), fd=fd)
        self.wl.send(pool, 0, uint(buffer), sint(0), sint(self.width), sint(self.height), sint(self.width * 4), uint(0))
        self.wl.send(self.surface, 1, uint(buffer), sint(0), sint(0))
        self.wl.send(self.surface, 6)
        os.close(fd)

    def _pointer(self, opcode, reader):
        if opcode == 0:
            self.serial = reader.uint()
            reader.uint()
            self.entry = (reader.fixed(), reader.fixed())
            self.owner.enter()
        elif opcode == 1:
            self.owner.leave()
        elif opcode == 2:
            reader.uint()
            self.entry = (reader.fixed(), reader.fixed())
        elif opcode == 3:
            reader.uint(), reader.uint()
            self.owner.button(reader.uint(), reader.uint() == 1)
        elif opcode == 4:
            reader.uint()
            if reader.uint() == 0:  # vertical axis
                self.owner.scroll(reader.fixed())

    def _relative(self, opcode, reader):
        reader.uint(), reader.uint()
        self.owner.motion(reader.fixed(), reader.fixed())

    def _keyboard(self, opcode, reader):
        if opcode == 3:
            reader.uint(), reader.uint()
            self.owner.key(reader.uint(), reader.uint() == 1)

    def grab(self):
        """Takes the keyboard first, because Sway only honours a lock on the focused surface."""
        self.wl.send(self.layer, 4, uint(1))
        self.wl.send(self.surface, 6)
        self.wanted = True
        if SHORTCUTS in self.globals and self.inhibitor is None:
            self.inhibitor = self.wl.new()
            self.wl.send(
                self.globals[SHORTCUTS], 1, uint(self.inhibitor), uint(self.surface),
                uint(self.globals["wl_seat"]),
            )
        callback = self.wl.new(self._lock)
        self.wl.send(1, 0, uint(callback))

    def _lock(self, opcode, reader):
        if not self.wanted:
            return
        self.lock = self.wl.new(self._locked)
        self.wl.send(
            self.globals["zwp_pointer_constraints_v1"], 1, uint(self.lock), uint(self.surface),
            uint(self.pointer), uint(0), uint(2),
        )
        self.wl.send(self.pointer, 0, uint(self.serial), uint(0), sint(0), sint(0))  # hide

    def _locked(self, opcode, reader):
        if opcode == 0:
            self.owner.locked()

    def release(self, x, y):
        self.wanted = False
        if self.inhibitor is not None:
            self.wl.send(self.inhibitor, 0)
            self.inhibitor = None
        if self.lock is not None:
            self.wl.send(self.lock, 1, fixed(x), fixed(y))
            self.wl.send(self.surface, 6)
            self.wl.send(self.lock, 0)
            self.lock = None
        self.wl.send(self.layer, 4, uint(0))
        self.wl.send(self.surface, 6)
        self._warp(x, y)

    def _warp(self, x, y):
        """Sway ignores the cursor hint on layer surfaces, so move the pointer ourselves."""
        if self.virtual is None:
            return
        left, top, width, height = self.layout_box
        global_x = self.output_origin[0] + self.origin[0] + x
        global_y = self.output_origin[1] + self.origin[1] + y
        x = min(max(global_x - left, 0.0), width - 1.0)
        y = min(max(global_y - top, 0.0), height - 1.0)
        now = int(time.monotonic() * 1000) & 0xFFFFFFFF
        self.wl.send(self.virtual, 1, uint(now), uint(round(x)), uint(round(y)),
                     uint(width), uint(height))
        self.wl.send(self.virtual, 4)
