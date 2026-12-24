"""Where the target screen is, relative to one edge of a host monitor. Pure, no input or output."""

ABSOLUTE_MAX = 32767
BUTTON_BITS = {272: 1, 273: 2, 274: 4, 275: 8, 276: 16}  # Linux BTN_* to HID
PUSH = {"bottom": (0, 1), "top": (0, -1), "right": (1, 0), "left": (-1, 0)}  # out of the host
ANCHORS = {"bottom": 2 | 4, "top": 1 | 4, "right": 8 | 1, "left": 4 | 1}  # layer-shell bits
RETURN_PIXELS = 20


class Layout:
    """The stretch of the edge that leads to the target."""

    def __init__(self, config, mm_per_pixel, host=None):
        self.edge = config["crossing"]["edge"]
        self.horizontal = self.edge in ("top", "bottom")
        self.mm_per_pixel = mm_per_pixel
        self.host = host
        self.mode = config.get("mode", "absolute")
        self.width_mm = config["target"]["width_mm"]
        self.height_mm = config["target"]["height_mm"]
        self.offset_mm = config["target"]["offset_mm"]
        self.screens = [(0.0, 0.0, self.width_mm, self.height_mm)]
        for screen in config["target"].get("screens", []):
            self.screens.append((screen["x_mm"], screen["y_mm"],
                                 screen["width_mm"], screen["height_mm"]))
        self.min_x = min(x for x, y, width, height in self.screens)
        self.min_y = min(y for x, y, width, height in self.screens)
        self.max_x = max(x + width for x, y, width, height in self.screens)
        self.max_y = max(y + height for x, y, width, height in self.screens)
        self.from_mm = config["crossing"]["from_mm"]
        self.to_mm = config["crossing"]["to_mm"]
        self.start = round(self.from_mm / mm_per_pixel)
        self.length = max(1, round((self.to_mm - self.from_mm) / mm_per_pixel))

    def surface(self):
        """(anchor, (top, right, bottom, left) margins, width, height) of the strip."""
        if self.horizontal:
            return ANCHORS[self.edge], (0, 0, 0, self.start), self.length, 1
        return ANCHORS[self.edge], (self.start, 0, 0, 0), 1, self.length

    def push(self, dx, dy):
        x, y = PUSH[self.edge]
        return dx * x + dy * y

    def return_point(self, pointer):
        """Surface coordinates where the host pointer should reappear, just inside the edge."""
        along = (pointer.along_mm() - self.from_mm) / self.mm_per_pixel
        x, y = PUSH[self.edge]
        if self.horizontal:
            return along, -y * RETURN_PIXELS
        return -x * RETURN_PIXELS, along


class Pointer:
    """The pointer while it is on the target."""

    def __init__(self, layout, entry, speed=1.0):
        """`entry` is the pixel along the strip where it crossed."""
        self.layout = layout
        self.scale_x, self.scale_y = self.scales(speed)
        along = layout.from_mm + entry * layout.mm_per_pixel - layout.offset_mm
        x = layout.width_mm if layout.edge == "left" else 0.0
        y = layout.height_mm if layout.edge == "top" else 0.0
        if layout.horizontal:
            x = min(max(along, 0.0), layout.width_mm)
        else:
            y = min(max(along, 0.0), layout.height_mm)
        self.x, self.y = x, y

    def along_mm(self):
        return self.layout.offset_mm + (self.x if self.layout.horizontal else self.y)

    def scales(self, speed):
        """Millimetres on the target per host pixel, for x and y.

        Along the crossing edge both modes use the scale of the entry and of the return, so the
        pointer comes back where the hand took it. The mode only changes the other axis.
        """
        layout = self.layout
        if layout.host is None:
            return layout.mm_per_pixel * speed, layout.mm_per_pixel * speed
        width, height = layout.host["width"], layout.host["height"]
        if layout.mode == "relative":
            x, y = layout.width_mm / width, layout.height_mm / height
        else:
            x, y = layout.host["width_mm"] / width, layout.host["height_mm"] / height
        if layout.horizontal:
            x = layout.mm_per_pixel
        else:
            y = layout.mm_per_pixel
        return x * speed, y * speed

    def move(self, dx, dy, dragging=False):
        """Applies a movement in host pixels. False means it went back to the host."""
        layout = self.layout
        x = self.x + dx * self.scale_x
        y = self.y + dy * self.scale_y
        outward = {"bottom": y < layout.min_y, "top": y > layout.max_y,
                   "right": x < layout.min_x, "left": x > layout.max_x}[layout.edge]
        self.x = min(max(x, layout.min_x), layout.max_x)
        self.y = min(max(y, layout.min_y), layout.max_y)
        return not (outward and not dragging and layout.from_mm <= self.along_mm() <= layout.to_mm)

    def absolute(self):
        layout = self.layout
        width = layout.max_x - layout.min_x
        height = layout.max_y - layout.min_y
        return (round((self.x - layout.min_x) / width * ABSOLUTE_MAX),
                round((self.y - layout.min_y) / height * ABSOLUTE_MAX))
