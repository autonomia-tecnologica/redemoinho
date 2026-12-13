"""Banner da CLI: só a espiral da marca (`logo.txt`, derivada de brand/redemoinho.svg), com o lema
e a revisão do checkout embaixo, centralizados. Sem o nome ao lado: a espiral cabe em tela estreita.

A espiral é colorida pela distância ao centro, do azul da borda ao luar do miolo. Na ajuda ela é
parada; a faixa de luz que a atravessa só existe em `redemoinho logo`. Sem cor, só desaparece a cor.
Sem UTF-8 não há banner. Quem pinta é o `Theme` de `base/colors.py`; aqui não há escape de cor.

`show_in_help` é o único ponto que decide quando o banner aparece; o dispatcher o chama em toda
ajuda (`redemoinho`, `--help`, `-h` e a ajuda de uma extensão); fora disso, só `redemoinho logo`
usa a animação (`sweep`).
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

from redemoinho_cli.app import vortex
from redemoinho_cli.base.colors import PALETTES, R, Theme, hex_rgb, rgb_fg

LOGO = Path(__file__).with_name("logo.txt")
TAGLINE = "uma rede numa pasta"
FRAME_DELAY = 0.05
STILL_FRAMES, PASS_FRAMES, SWIRL_FRAMES = 100, 50, 90  # 5 s still, 2.5 s per light pass, 4.5 s swirl
BAND = 5  # half width of the light band, in cells
CORE_FALLOFF, EDGE_SHADE = 2.6, 0.35  # smaller white core, darker edge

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
    near = max(0.0, 1 - math.hypot(dx, dy) * CORE_FALLOFF)
    edge = _mix(edge, (0, 0, 0), EDGE_SHADE)
    rgb = _mix(edge, hex_rgb(palette["brand"]), max(0.0, min(1.0, 1.4 * (1 - math.hypot(dx, dy)))))
    rgb = _mix(rgb, core, near ** 0.7)
    return _mix(rgb, core, light) if light else rgb


def render_logo(theme: Theme, light_at: float | None = None, lines: list[str] | None = None,
                deep: list[list[float]] | None = None) -> list[str]:
    lines = lines or logo_lines()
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
                light = max(0.0, 1 - abs((column + row * 2) - light_at) / BAND)
            rgb = _cell_rgb(theme, row, column, rows, columns, light)
            if deep:
                rgb = _mix(rgb, (0, 0, 0), 0.7 * deep[row][column])
            cells.append(rgb_fg(rgb, theme.depth) + char)
        out.append("".join(cells) + (R if theme.depth else ""))
    return out


def footer(theme: Theme, version: str, width: int) -> list[str]:
    """The tagline and the checkout revision, each centered under the swirl."""
    lines = []
    for text in (TAGLINE, version):
        pad = " " * max(0, (width - len(text)) // 2)
        lines.append(pad + theme.paint("muted", text))
    return lines


def render(theme: Theme, version: str, light_at: float | None = None) -> str:
    source = logo_lines()
    width = max(len(line) for line in source)
    lines = [line.rstrip() for line in render_logo(theme, light_at)]
    return "\n".join([*lines, "", *footer(theme, version, width)])


def can_animate(stream, theme: Theme, environ=None) -> bool:
    env = os.environ if environ is None else environ
    if not theme.depth or env.get("REDEMOINHO_NO_ANIMATION") or not stream.isatty():
        return False
    try:
        size = os.get_terminal_size(stream.fileno())
    except (OSError, ValueError):
        return False
    rows = len(logo_lines()) + 3  # swirl, blank line, tagline, revision
    return size.lines > rows + 2 and size.columns > max(len(line) for line in logo_lines()) + 2


def show(stream, version: str, environ=None) -> bool:
    """Print the still banner to `stream`; False when there is nothing to show."""
    if not utf8(stream):
        return False
    print(render(Theme(stream, environ), version), file=stream)
    return True


def sweep(theme: Theme, version: str):
    """The frames of `redemoinho logo`, forever: the light crosses the still logo for a while, then
    the logo swirls in 3D and comes back. Each frame ends by moving the cursor back up."""
    source = logo_lines()
    width = max(len(line) for line in source)
    span = width + len(source) * 2 + 2 * BAND
    tail = ["", *footer(theme, version, width)]
    back = f"\x1b[{len(source) + len(tail) - 1}A\r"

    def frame(art: list[str]) -> str:
        # synchronized update (mode 2026): the terminal shows the whole frame at once
        return "\x1b[?2026h" + "\n".join([*art, *tail]) + back + "\x1b[?2026l"

    while True:
        for i in range(STILL_FRAMES):
            yield frame(render_logo(theme, -BAND + span * (i % PASS_FRAMES) / PASS_FRAMES))
        for i in range(1, SWIRL_FRAMES + 1):
            art, deep = vortex.warp(source, i / SWIRL_FRAMES)
            yield frame(render_logo(theme, None, art, deep))


def show_in_help(stream, version: str, environ=None) -> bool:
    """The one rule for where the banner appears: on a terminal, before a help, and nowhere else.

    Returns True when it printed (the caller then leaves a blank line before the help text)."""
    return bool(stream.isatty()) and show(stream, version, environ)


if __name__ == "__main__":
    show(sys.stdout, "dev")
