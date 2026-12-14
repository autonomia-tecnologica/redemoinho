"""The Wayland session: the globals the crossing uses and the monitors the compositor knows."""

from .wire import Connection, string, uint

SHORTCUTS = "zwp_keyboard_shortcuts_inhibit_manager_v1"  # optional: sends Super to the target
VIRTUAL_POINTER = "zwlr_virtual_pointer_manager_v1"  # optional: repositions the host pointer
OPTIONAL = {SHORTCUTS: 1, VIRTUAL_POINTER: 1}
GLOBALS = {
    "wl_compositor": 4,
    "wl_shm": 1,
    "wl_seat": 5,
    "zxdg_output_manager_v1": 2,
    "zwlr_layer_shell_v1": 1,
    "zwp_pointer_constraints_v1": 1,
    "zwp_relative_pointer_manager_v1": 1,
}
ROTATED = (1, 3, 5, 7)


class Output:
    def __init__(self, proxy):
        self.proxy = proxy
        self.x = self.y = self.width = self.height = self.width_mm = self.height_mm = 0
        self.name = ""

    def physical(self, opcode, reader):
        if opcode == 0:
            reader.sint(), reader.sint()
            width, height = reader.sint(), reader.sint()
            reader.sint(), reader.string(), reader.string()
            turned = reader.sint() in ROTATED
            self.width_mm, self.height_mm = (height, width) if turned else (width, height)

    def logical(self, opcode, reader):
        if opcode == 0:
            self.x, self.y = reader.sint(), reader.sint()
        elif opcode == 1:
            self.width, self.height = reader.sint(), reader.sint()
        elif opcode == 3:
            self.name = reader.string()

    def describe(self):
        keys = ("name", "x", "y", "width", "height", "width_mm", "height_mm")
        return {key: getattr(self, key) for key in keys}


class Session:
    def __init__(self):
        self.wl = Connection()
        self.globals = {}
        self.outputs = []
        self.registry = self.wl.new(self._global)
        self.wl.send(1, 1, uint(self.registry))
        self.wl.roundtrip()
        manager = self.globals.get("zxdg_output_manager_v1")
        if manager:
            for output in self.outputs:
                xdg = self.wl.new(output.logical)
                self.wl.send(manager, 1, uint(xdg), uint(output.proxy))
            self.wl.roundtrip()

    def missing(self):
        names = sorted(set(GLOBALS) - set(self.globals))
        return names if self.outputs else [*names, "wl_output"]

    def monitors(self):
        return [output.describe() for output in self.outputs]

    def close(self):
        self.wl.socket.close()

    def _global(self, opcode, reader):
        if opcode != 0:
            return
        name, interface, version = reader.uint(), reader.string(), reader.uint()
        if interface == "wl_output":
            proxy = self.wl.new()
            output = Output(proxy)
            self.wl.handlers[proxy] = output.physical
            self.outputs.append(output)
            self._bind(name, interface, min(version, 3), proxy)
        elif (interface in GLOBALS or interface in OPTIONAL) and interface not in self.globals:
            proxy = self.globals[interface] = self.wl.new()
            self._bind(name, interface,
                       min(version, GLOBALS.get(interface, OPTIONAL.get(interface, 1))), proxy)

    def _bind(self, name, interface, version, proxy):
        self.wl.send(self.registry, 0, uint(name), string(interface), uint(version), uint(proxy))
