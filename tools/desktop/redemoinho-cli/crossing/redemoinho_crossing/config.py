"""The arrangement file of this machine: where the target screen is and how the pointer crosses.

One validator for the page and for the service. Lengths are millimetres along the host edge,
measured from the start of the host monitor.
"""

import json
import os

from .text import LAYOUTS

SCHEMA = 1
EDGES = ("top", "bottom", "left", "right")
MODES = ("absolute", "relative")
TARGET_MM = (301.6, 188.5)  # default: a 14 inch 16:10 panel
MIN_CROSSING_MM = 10
KEYS = {"schema", "target", "crossing", "mode", "speed", "push_px", "layout"}
TARGET_KEYS = {"width_mm", "height_mm", "offset_mm", "screens"}
SCREEN_KEYS = {"width_mm", "height_mm", "x_mm", "y_mm"}
CROSSING_KEYS = {"output", "edge", "from_mm", "to_mm", "monitor_width_mm"}


class ConfigError(Exception):
    """Carries the key of the message for the person."""

    def __init__(self, key, **details):
        super().__init__(key)
        self.details = details


def _number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ConfigError("config.number", low=low, high=high)
    return value


def along(edge, output):
    """(logical pixels, millimetres) of the monitor side that holds the edge."""
    if edge in ("top", "bottom"):
        return output["width"], output["width_mm"]
    return output["height"], output["height_mm"]


def outer(edge, output, outputs):
    """True when no other monitor touches this side over its whole length."""
    x, y, w, h = (output[key] for key in ("x", "y", "width", "height"))
    for other in outputs:
        ox, oy, ow, oh = (other[key] for key in ("x", "y", "width", "height"))
        touching = {"bottom": oy == y + h, "top": oy + oh == y,
                    "right": ox == x + w, "left": ox + ow == x}[edge]
        overlap = (ox < x + w and x < ox + ow) if edge in ("top", "bottom") else (oy < y + h and y < oy + oh)
        if other is not output and touching and overlap:
            return False
    return True


def validate(data, outputs=None):
    """Raises ConfigError; with the monitors at hand also checks them."""
    if not isinstance(data, dict) or set(data) != KEYS or data["schema"] != SCHEMA:
        raise ConfigError("config.shape")
    target, crossing = data["target"], data["crossing"]
    if not isinstance(target, dict) or set(target) != TARGET_KEYS:
        raise ConfigError("config.shape")
    if not isinstance(crossing, dict) or set(crossing) != CROSSING_KEYS:
        raise ConfigError("config.shape")
    if data["mode"] not in MODES:
        raise ConfigError("config.mode")
    if data["layout"] not in LAYOUTS:
        raise ConfigError("config.layout")
    _number(data["speed"], 0.1, 5)
    _number(data["push_px"], 0, 500)
    width = _number(target["width_mm"], 50, 2000)
    height = _number(target["height_mm"], 50, 2000)
    offset = _number(target["offset_mm"], -5000, 20000)
    if not isinstance(target["screens"], list):
        raise ConfigError("config.shape")
    for screen in target["screens"]:
        if not isinstance(screen, dict) or set(screen) != SCREEN_KEYS:
            raise ConfigError("config.shape")
        _number(screen["width_mm"], 50, 2000)
        _number(screen["height_mm"], 50, 2000)
        _number(screen["x_mm"], -20000, 20000)
        _number(screen["y_mm"], -20000, 20000)
    start = _number(crossing["from_mm"], 0, 20000)
    end = _number(crossing["to_mm"], 0, 20000)
    edge = crossing["edge"]
    if edge not in EDGES or not isinstance(crossing["output"], str):
        raise ConfigError("config.shape")
    if crossing["monitor_width_mm"] is not None:
        _number(crossing["monitor_width_mm"], 50, 5000)
    length = width if edge in ("top", "bottom") else height
    if end - start < MIN_CROSSING_MM or start < offset - 0.5 or end > offset + length + 0.5:
        raise ConfigError("config.crossing")
    if outputs is not None:
        output = next((item for item in outputs if item["name"] == crossing["output"]), None)
        if output is None:
            raise ConfigError("config.no_monitor", name=crossing["output"])
        monitor_mm = along(edge, output)[1]
        if monitor_mm and end > monitor_mm + 0.5:
            raise ConfigError("config.crossing")
        if not outer(edge, output, outputs):
            raise ConfigError("config.inner_edge")
    return data


def default(outputs):
    """Bottom edge of the rightmost monitor, at its right end."""
    output = max(outputs, key=lambda item: item["x"])
    monitor_mm = output["width_mm"] or 597.0
    width, height = TARGET_MM
    start = max(0.0, round(monitor_mm - width, 1))
    return {"schema": SCHEMA,
            "target": {"width_mm": width, "height_mm": height, "offset_mm": start, "screens": []},
            "crossing": {"output": output["name"], "edge": "bottom", "from_mm": start,
                         "to_mm": round(min(monitor_mm, start + width), 1),
                         "monitor_width_mm": None if output["width_mm"] else monitor_mm},
            "mode": "absolute", "speed": 1.0, "push_px": 40, "layout": "br"}


def with_physical(output, crossing):
    """The output with a physical size, from the file when the compositor does not know it."""
    if output["width_mm"] and output["height_mm"]:
        return output
    width = crossing.get("monitor_width_mm") or 597.0
    return {**output, "width_mm": width, "height_mm": width * output["height"] / output["width"]}


def revision(path):
    try:
        return str(path.stat().st_mtime_ns)
    except OSError:
        return ""


def load(path):
    """The stored data, or None when there is no file."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        raise ConfigError("config.unreadable") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise ConfigError("config.unreadable") from None
    if isinstance(data, dict) and "layout" not in data and set(data) == KEYS - {"layout"}:
        data["layout"] = "br"
    return data


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + ".new")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    os.replace(temporary, path)
