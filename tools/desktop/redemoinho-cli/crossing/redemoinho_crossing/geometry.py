"""Where the target screen is, relative to one edge of a host monitor. Pure, no input or output."""

ABSOLUTE_MAX = 32767
BUTTON_BITS = {272: 1, 273: 2, 274: 4, 275: 8, 276: 16}  # Linux BTN_* to HID
PUSH = {"bottom": (0, 1), "top": (0, -1), "right": (1, 0), "left": (-1, 0)}  # out of the host
ANCHORS = {"bottom": 2 | 4, "top": 1 | 4, "right": 8 | 1, "left": 4 | 1}  # layer-shell bits
RETURN_PIXELS = 20


class Layout:
    """The stretch of the edge that leads to the target."""

    def __init__(self, config, mm_per_pixel):
        self.edge = config["crossing"]["edge"]
        self.horizontal = self.edge in ("top", "bottom")
        self.mm_per_pixel = mm_per_pixel
        self.width_mm = config["target"]["width_mm"]
        self.height_mm = config["target"]["height_mm"]
        self.offset_mm = config["target"]["offset_mm"]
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
        self.scale = layout.mm_per_pixel * speed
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

    def move(self, dx, dy, dragging=False):
        """Applies a movement in host pixels. False means it went back to the host."""
        layout = self.layout
        x = self.x + dx * self.scale
        y = self.y + dy * self.scale
        outward = {"bottom": y < 0, "top": y > layout.height_mm,
                   "right": x < 0, "left": x > layout.width_mm}[layout.edge]
        self.x = min(max(x, 0.0), layout.width_mm)
        self.y = min(max(y, 0.0), layout.height_mm)
        return not (outward and not dragging and layout.from_mm <= self.along_mm() <= layout.to_mm)

    def absolute(self):
        return (round(self.x / self.layout.width_mm * ABSOLUTE_MAX),
                round(self.y / self.layout.height_mm * ABSOLUTE_MAX))
