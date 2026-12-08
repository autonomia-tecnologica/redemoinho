"""Application art for Autonomia Tecnologica, derived from the official vector.

The SVG here is source: it reuses the official ribbon and wordmark paths through
``make_logo`` and only changes the canvas, the flat colour and the optical
position. The PNG files are produced by ``make_applications.py`` in
``brand/dist/`` and are never committed.

The square avatar is the symbol on a full purple square, so the platform's
circular crop never shows a white or transparent corner. The ribbon is scaled
to 450/512 of the canvas and moved down by 16/512: the bounding box is centred,
but the white mass of the A/T sits high, so the small optical offset is what
makes the purple above and below read as equal.
"""
from __future__ import annotations

import importlib.util
import pathlib

HERE = pathlib.Path(__file__).resolve().parent


def _load_logo():
    spec = importlib.util.spec_from_file_location(
        "autonomia_make_logo", HERE / "make_logo.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


make_logo = _load_logo()

PURPLE = make_logo.PURPLE
WHITE = make_logo.WHITE

# Measured from the official ribbon paths in source/logo-official.svg.
RIBBON_BBOX = (23.703125, 87.089844, 291.765625, 255.125)
RIBBON_CENTER = (
    (RIBBON_BBOX[0] + RIBBON_BBOX[2]) / 2,
    (RIBBON_BBOX[1] + RIBBON_BBOX[3]) / 2,
)

AVATAR_SYMBOL_RATIO = 450 / 512
AVATAR_SHIFT_RATIO = 16 / 512
SUBSTACK_SIZE = (1344, 256)


def square_avatar_svg(size: int) -> str:
    """Full purple square with the white ribbon, safe inside a circular crop."""
    ribbon, _ = make_logo.paths()
    scale = AVATAR_SYMBOL_RATIO * size / (2 * make_logo.DISC_RADIUS)
    shift = AVATAR_SHIFT_RATIO * size
    tx = size / 2 - RIBBON_CENTER[0] * scale
    ty = size / 2 + shift - RIBBON_CENTER[1] * scale
    body = "\n".join(
        f'    <path fill="{WHITE}" fill-rule="nonzero" d="{data}"/>'
        for data in ribbon
    )
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
            f'width="{size}" height="{size}" role="img" '
            'aria-label="Autonomia Tecnológica">',
            "  <title>Autonomia Tecnológica</title>",
            f'  <rect width="{size}" height="{size}" fill="{PURPLE}"/>',
            f'  <g transform="translate({tx:.3f} {ty:.3f}) scale({scale:.6f})">',
            body,
            "  </g>",
            "</svg>",
            "",
        ]
    )


def substack_wordmark_svg() -> str:
    """Horizontal lockup on transparent, disc in flat purple, wordmark in white."""
    width, height = SUBSTACK_SIZE
    ribbon, ink = make_logo.paths()
    scale = height / (2 * make_logo.DISC_RADIUS)
    logo_width = float(make_logo.VIEWBOX.split()[2]) * scale
    tx = (width - logo_width) / 2
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        'aria-label="Autonomia Tecnológica">',
        "  <title>Autonomia Tecnológica</title>",
        f'  <g transform="translate({tx:.3f} 0) scale({scale:.6f})">',
        make_logo.disc(PURPLE),
        *make_logo.fill(ribbon, WHITE),
        *make_logo.fill(ink, WHITE),
        "  </g>",
        "</svg>",
        "",
    ]
    return "\n".join(lines)


def files() -> dict[str, tuple[int, int, str]]:
    """Output name, width, height and the SVG that produces it."""
    return {
        "github/avatar-512.png": (512, 512, square_avatar_svg(512)),
        "github/avatar-1024.png": (1024, 1024, square_avatar_svg(1024)),
        "youtube/avatar-800.png": (800, 800, square_avatar_svg(800)),
        "substack/wordmark-1344x256.png": (
            *SUBSTACK_SIZE,
            substack_wordmark_svg(),
        ),
    }
