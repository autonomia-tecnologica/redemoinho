"""The Redemoinho symbol, drawn from its formula.

The symbol is two Archimedean spiral arms. The radius falls linearly from
``R_OUTER`` to ``R_INNER`` over ``TURNS`` of a turn, and the second arm starts
half a turn later. The arms never touch: the inner ends are half a turn apart,
so the free gap between their strokes is ``2 * R_INNER - STROKE`` (7 units in
the 108 grid).

Everything is in the 108 x 108 grid of the app icon. The primary logo puts the
same arms in a filled disc; the app icon puts them on a square plate. Keeping
both in one module is what makes the symbol a formula instead of a copied file.

Pure standard library. The wordmark is a separate generated module
(`wordmark.py`); this module only lays it out.
"""
from __future__ import annotations

import math

import wordmark

VIEWBOX = 108.0
CENTER = 54.0
R_OUTER = 27.0
R_INNER = 7.0
TURNS = 7.0 / 8.0
STROKE = 7.0
SAMPLES = 315  # 1 degree steps over 315 degrees
DISC_SCALE = 1.2
PLATE = "#10304b"
MOON = "#e6f3fa"

# Logo layout, in the same 108 grid as the disc.
FONT_SIZE = 60.0
GAP = 18.0
RIGHT_PADDING = 8.0
LOGO_HEIGHT = 108.0


def spiral_points(arm: int, samples: int = SAMPLES):
    """Points of one arm as (x, y) in the 108 grid.

    ``arm`` is 0 or 1. The spiral runs clockwise on screen (y grows down),
    matching the source icon. The first point is on the horizontal axis at
    ``R_OUTER`` from the center; the last is ``R_INNER`` from the center.
    """
    if arm not in (0, 1):
        raise ValueError("arm must be 0 or 1")
    start = math.pi * arm
    total = TURNS * 2.0 * math.pi
    for index in range(samples + 1):
        theta = total * index / samples
        radius = R_OUTER - (R_OUTER - R_INNER) * (theta / total)
        angle = start + theta
        yield CENTER + radius * math.cos(angle), CENTER + radius * math.sin(angle)


def spiral_path(arm: int, samples: int = SAMPLES) -> str:
    points = list(spiral_points(arm, samples))
    head = f"M{points[0][0]:.2f} {points[0][1]:.2f}"
    tail = " ".join(f"L{x:.2f} {y:.2f}" for x, y in points[1:])
    return f"{head} {tail}"


def spiral_paths(samples: int = SAMPLES) -> tuple[str, str]:
    return spiral_path(0, samples), spiral_path(1, samples)


def _spiral_group(stroke: str, width: float = STROKE, scale: float = 1.0) -> str:
    paths = "\n".join(f'    <path d="{d}"/>' for d in spiral_paths())
    transform = ""
    if scale != 1.0:
        transform = (
            f' transform="translate({CENTER} {CENTER}) scale({scale}) '
            f'translate(-{CENTER} -{CENTER})"'
        )
    return (
        f'  <g{transform} fill="none" stroke="{stroke}" stroke-width="{width}" '
        f'stroke-linecap="round" stroke-linejoin="round">\n{paths}\n  </g>'
    )


def icon_svg(plate: str = PLATE, stroke: str = MOON) -> str:
    """Square app icon: the plate and the two arms, exactly the 108 grid."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108" '
        'width="108" height="108" role="img" aria-label="Redemoinho">\n'
        "  <title>Redemoinho</title>\n"
        f'  <rect width="108" height="108" fill="{plate}"/>\n'
        f"{_spiral_group(stroke)}\n"
        "</svg>\n"
    )


def disc_svg(color: str, on_color: str = "#FFFFFF", scale: float = DISC_SCALE) -> str:
    """Primary symbol: a filled disc with the two arms cut in the on color."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108" '
        'width="108" height="108" role="img" aria-label="Redemoinho">\n'
        "  <title>Redemoinho</title>\n"
        f'  <circle cx="54" cy="54" r="54" fill="{color}"/>\n'
        f"{_spiral_group(on_color, scale=scale)}\n"
        "</svg>\n"
    )


def mono_svg(color: str) -> str:
    """One-color symbol: the arms only, transparent plate."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108" '
        'width="108" height="108" role="img" aria-label="Redemoinho">\n'
        "  <title>Redemoinho</title>\n"
        f"{_spiral_group(color)}\n"
        "</svg>\n"
    )


def _wordmark_paths(scale: float, x0: float, baseline: float, color: str) -> str:
    parts = []
    for offset, commands in wordmark.PATHS:
        x = x0 + offset * scale
        parts.append(
            f'    <path transform="translate({x:.3f} {baseline:.3f}) '
            f'scale({scale:.6f} {-scale:.6f})" d="{commands}"/>'
        )
    return f'  <g fill="{color}">\n' + "\n".join(parts) + "\n  </g>"


def logo_svg(
    color: str,
    word_color: str | None = None,
    on_color: str = "#FFFFFF",
    font_size: float = FONT_SIZE,
) -> str:
    """Horizontal lockup: the disc on the left, the outlined wordmark on the right."""
    word_color = word_color or color
    scale = font_size / wordmark.UPEM
    min_x, min_y, max_x, max_y = wordmark.INK
    ink_width = (max_x - min_x) * scale
    width = VIEWBOX + GAP + ink_width + RIGHT_PADDING
    baseline = CENTER + ((max_y + min_y) / 2.0) * scale
    x0 = VIEWBOX + GAP - min_x * scale
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.3f} 108" '
        f'width="{width:.3f}" height="108" role="img" aria-label="Redemoinho">\n'
        "  <title>Redemoinho</title>\n"
        f'  <circle cx="54" cy="54" r="54" fill="{color}"/>\n'
        f"{_spiral_group(on_color, scale=DISC_SCALE)}\n"
        f"{_wordmark_paths(scale, x0, baseline, word_color)}\n"
        "</svg>\n"
    )
