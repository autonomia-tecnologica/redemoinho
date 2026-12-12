"""Banner da CLI: só a espiral da marca (`logo.txt`, derivada de brand/redemoinho.svg), com o lema
e a revisão do checkout embaixo, centralizados. Sem o nome ao lado: a espiral cabe em tela estreita.

A espiral é colorida pela distância ao centro, do azul da borda ao luar do miolo, e uma faixa de luz
a atravessa quando a saída é um terminal que comporta a animação. Sem cor, só desaparece a cor.
Sem UTF-8 não há banner. Quem pinta é o `Theme` de `base/colors.py`; aqui não há escape de cor.

`show_in_help` é o único ponto que decide quando o banner aparece; o dispatcher o chama em toda
ajuda (`redemoinho`, `--help`, `-h` e a ajuda de uma extensão), e nenhum comando desenha o banner.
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
FRAMES, FRAME_DELAY = 14, 0.035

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
    """Print the banner to `stream` (animated when it fits); False when there is nothing to show."""
    theme = Theme(stream, environ)
    if not utf8(stream):
        return False
    if not can_animate(stream, theme, environ):
        print(render(theme, version), file=stream)
        return True
    rows = len(logo_lines()) + 3
    span = max(len(line) for line in logo_lines()) + len(logo_lines()) * 2 + 14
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


def show_in_help(stream, version: str, environ=None) -> bool:
    """The one rule for where the banner appears: on a terminal, before a help, and nowhere else.

    Returns True when it printed (the caller then leaves a blank line before the help text)."""
    return bool(stream.isatty()) and show(stream, version, environ)


if __name__ == "__main__":
    show(sys.stdout, "dev")
