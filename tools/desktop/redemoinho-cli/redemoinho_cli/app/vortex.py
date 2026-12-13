"""The swirl of `redemoinho logo`: the logo's braille dots tilt, sink into a funnel while turning and
come back. Pure geometry: no escapes and no I/O. At progress 0 and 1 the dots are the original ones."""

from __future__ import annotations

import math

# bit of each (column, row) dot inside a braille cell
BITS = {(0, 0): 1, (0, 1): 2, (0, 2): 4, (1, 0): 8, (1, 1): 16, (1, 2): 32, (0, 3): 64, (1, 3): 128}
TWIST, TILT, DEPTH, FOCAL = 2.6 * math.pi, 1.0, 0.9, 3.0


def dots(lines: list[str]) -> list[tuple[int, int]]:
    out = []
    for row, line in enumerate(lines):
        for column, char in enumerate(line):
            code = ord(char) - 0x2800
            if 0 < code < 256:
                out += [(column * 2 + x, row * 4 + y) for (x, y), bit in BITS.items() if code & bit]
    return out


def warp(lines: list[str], progress: float) -> tuple[list[str], list[list[float]]]:
    """The logo at `progress` (0..1) in the same grid, and the depth (0 front, 1 deepest) per cell."""
    rows, columns = len(lines), max(len(line) for line in lines)
    width, height = columns * 2, rows * 4
    cx, cy = (width - 1) / 2, (height - 1) / 2
    radius = max(width, height) / 2
    turn = 2 * math.pi * progress * progress * (3 - 2 * progress)  # one whole turn, eased
    bell = math.sin(math.pi * progress) ** 2 if 0 < progress < 1 else 0.0
    codes = [[0] * columns for _ in range(rows)]
    deep = [[0.0] * columns for _ in range(rows)]
    for x, y in dots(lines):
        dx, dy = (x - cx) / radius, (y - cy) / radius
        inner = max(0.0, 1 - math.hypot(dx, dy))
        angle = turn + bell * TWIST * inner  # the middle turns further than the edge
        u = dx * math.cos(angle) - dy * math.sin(angle)
        v = dx * math.sin(angle) + dy * math.cos(angle)
        sink = bell * DEPTH * inner
        tilt = bell * TILT
        far = v * math.sin(tilt) * -1 + sink * math.cos(tilt)
        v = v * math.cos(tilt) + sink * math.sin(tilt) * 0.5
        scale = FOCAL / (FOCAL + far)
        px, py = round(cx + u * scale * radius), round(cy + v * scale * radius)
        if 0 <= px < width and 0 <= py < height:
            codes[py // 4][px // 2] |= BITS[(px % 2, py % 4)]
            deep[py // 4][px // 2] = max(deep[py // 4][px // 2], min(1.0, max(0.0, sink)))
    return ["".join(chr(0x2800 + c) if c else " " for c in row) for row in codes], deep
