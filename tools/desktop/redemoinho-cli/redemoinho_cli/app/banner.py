"""Banner da CLI: a espiral da marca (`logo.txt`, derivada de brand/redemoinho.svg), o nome e a versão.

A espiral é colorida pela distância ao centro, do azul da borda ao luar do miolo, e uma faixa de luz
a atravessa quando a saída é um terminal que comporta a animação. Sem cor ou sem UTF-8, o banner
vira só o nome e a versão. Quem pinta é o `Theme` de `base/colors.py`; aqui não há escape de cor.
"""

from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

from redemoinho_cli.base.colors import PALETTES, R, Theme, hex_rgb, rgb_fg

LOGO = Path(__file__).with_name("logo.txt")
TAGLINE = "uma rede numa pasta"
GAP = "   "
FRAMES, FRAME_DELAY = 14, 0.035

# Three-row wordmark in half blocks.
FONT = {
    "R": ("█▀▄", "█▀▄", "▀ ▀"),
    "E": ("█▀▀", "█▀▀", "▀▀▀"),
    "D": ("█▀▄", "█ █", "▀▀ "),
    "M": ("█▄ ▄█", "█ ▀ █", "▀   ▀"),
    "O": ("█▀█", "█ █", "▀▀▀"),
    "I": ("▀█▀", " █ ", "▀▀▀"),
    "N": ("█▄ █", "█ ▀█", "▀  ▀"),
    "H": ("█ █", "███", "▀ ▀"),
}


def wordmark(name: str = "REDEMOINHO") -> list[str]:
    return [" ".join(FONT[letter][row] for letter in name) for row in range(3)]


def logo_lines() -> list[str]:
    return LOGO.read_text(encoding="utf-8").splitlines()


def utf8(stream) -> bool:
    return (getattr(stream, "encoding", None) or "").lower().replace("-", "") == "utf8"


def _mix(a, b, amount):
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def _cell_rgb(theme: Theme, row: int, column: int, rows: int, columns: int, light: float = 0.0):
    """Edge blue to core moon by distance to the center; `light` (0..1) is the sweeping band."""
    palette = PALETTES[theme.name]
    edge, core = hex_rgb(palette["logo_edge"]), hex_rgb(palette["logo_core"])
    dx = (column - (columns - 1) / 2) / (columns / 2)
    dy = (row - (rows - 1) / 2) / (rows / 2)
    rgb = _mix(edge, core, min(1.0, 1.5 * max(0.0, 1 - math.hypot(dx, dy))))
    return _mix(rgb, hex_rgb(palette["brand"]), light) if light else rgb


def render_logo(theme: Theme, light_at: float | None = None) -> list[str]:
    lines = logo_lines()
    rows, columns = len(lines), max(len(line) for line in lines)
    out = []
    for row, line in enumerate(lines):
        cells = []
        for column, char in enumerate(line):
            if char == " " or not theme.depth:
                cells.append(char)
                continue
            light = 0.0
            if light_at is not None:
                light = max(0.0, 1 - abs((column + row * 2) - light_at) / 7)
            cells.append(rgb_fg(_cell_rgb(theme, row, column, rows, columns, light), theme.depth) + char)
        out.append("".join(cells) + (R if theme.depth else ""))
    return out


def side_text(theme: Theme, version: str) -> list[str]:
    """The wordmark with tagline and version, as the right column of the banner."""
    mark = [theme.paint("brand", line) for line in wordmark()]
    return ["", *mark, "", theme.paint("muted", f"{TAGLINE}  ·  {version}")]


def render(theme: Theme, version: str, light_at: float | None = None) -> str:
    logo = render_logo(theme, light_at)
    side = side_text(theme, version)
    top = max(0, (len(logo) - len(side)) // 2)
    width = max(len(line) for line in logo_lines())
    lines = []
    for index, art in enumerate(logo):
        text = side[index - top] if 0 <= index - top < len(side) else ""
        pad = " " * (width - len(logo_lines()[index]))
        lines.append(f"{art}{pad}{GAP}{text}".rstrip())
    return "\n".join(lines)


def can_animate(stream, theme: Theme, environ=None) -> bool:
    env = os.environ if environ is None else environ
    if not theme.depth or env.get("REDEMOINHO_NO_ANIMATION") or not stream.isatty():
        return False
    try:
        size = os.get_terminal_size(stream.fileno())
    except (OSError, ValueError):
        return False
    rows = len(logo_lines())
    return size.lines > rows + 2 and size.columns > max(len(line) for line in logo_lines()) + 40


def show(stream, version: str, environ=None) -> bool:
    """Print the banner to `stream` (animated when it fits); False when there is nothing to show."""
    theme = Theme(stream, environ)
    if not utf8(stream):
        return False
    if not can_animate(stream, theme, environ):
        print(render(theme, version), file=stream)
        return True
    rows = len(logo_lines())
    span = max(len(line) for line in logo_lines()) + rows * 2 + 14
    stream.write("\x1b[?25l")
    try:
        for frame in range(FRAMES):
            stream.write(render(theme, version, -7 + span * (frame + 1) / FRAMES) + f"\x1b[{rows - 1}A\r")
            stream.flush()
            time.sleep(FRAME_DELAY)
        print(render(theme, version), file=stream)
    finally:
        stream.write("\x1b[?25h")
        stream.flush()
    return True


if __name__ == "__main__":
    show(sys.stdout, "dev")
