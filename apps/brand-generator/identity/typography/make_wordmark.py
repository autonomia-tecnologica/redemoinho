#!/usr/bin/env python3
"""Generate the outlined wordmark used by the Redemoinho logo.

The brand family is Quicksand (SIL Open Font License 1.1). The logo does not
depend on the font at render time: this script turns the letters into SVG path
data and writes a Python module with the paths and the ink bounding box. Run it
only when the font or the word changes; the generated module is committed.

Usage:
    python3 apps/brand-generator/identity/typography/make_wordmark.py [--check]

The optional dependency is fontTools (Arch package python-fonttools, used here
only to read the font and draw the glyphs). The rest of brand/ uses only the
standard library.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
CODE_ROOT = HERE.parents[1]
sys.path.insert(0, str(CODE_ROOT))

from paths import BRAND_ROOT  # noqa: E402

FONT = BRAND_ROOT / "identity" / "typography" / "quicksand-variable.woff2"
TARGET = CODE_ROOT / "identity" / "redemoinho" / "wordmark.py"

TEXT = "redemoinho"
WEIGHT = 600
TRACKING = -10


def build() -> str:
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    font = instantiateVariableFont(TTFont(FONT), {"wght": WEIGHT}, inplace=False)
    upem = font["head"].unitsPerEm
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    hmtx = font["hmtx"]

    x = 0
    min_x = min_y = 10**9
    max_x = max_y = -10**9
    paths: list[tuple[float, str]] = []
    for character in TEXT:
        name = cmap[ord(character)]
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(pen)
        commands = pen.getCommands()
        if commands:
            paths.append((x, commands))
        bounds = BoundsPen(glyphs)
        glyphs[name].draw(bounds)
        if bounds.bounds:
            x0, y0, x1, y1 = bounds.bounds
            min_x = min(min_x, x + x0)
            max_x = max(max_x, x + x1)
            min_y = min(min_y, y0)
            max_y = max(max_y, y1)
        x += hmtx[name][0] + TRACKING

    lines = [
        '"""Outlined wordmark "redemoinho" (generated; do not edit by hand).',
        "",
        "Source: brand/identity/typography/quicksand-variable.woff2, weight 600,",
        f"tracking {TRACKING} font units. Regenerate with",
        "`python3 apps/brand-generator/identity/typography/make_wordmark.py`.",
        '"""',
        "from __future__ import annotations",
        "",
        f"TEXT = {TEXT!r}",
        f"WEIGHT = {WEIGHT}",
        f"TRACKING = {TRACKING}",
        f"UPEM = {upem}",
        f"INK = ({min_x}, {min_y}, {max_x}, {max_y})",
        "",
        "# (x offset in font units, SVG path data). Y grows up; the logo scales it down.",
        "PATHS = [",
    ]
    for offset, commands in paths:
        lines.append(f"    ({offset!r}, {commands!r}),")
    lines.extend(["]", ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compare with the committed module instead of writing")
    args = parser.parse_args(argv)
    rendered = build()
    if args.check:
        current = TARGET.read_text(encoding="utf-8")
        if current != rendered:
            print(f"wordmark desatualizado: {TARGET}", file=sys.stderr)
            return 1
        print(f"wordmark confere: {TARGET}")
        return 0
    TARGET.write_text(rendered, encoding="utf-8")
    print(TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
