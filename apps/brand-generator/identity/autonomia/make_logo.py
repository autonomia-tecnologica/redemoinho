#!/usr/bin/env python3
"""Write the Autonomia Tecnologica logo files from the official vector.

The source is the official ``AT_LogoPrincipal_2.svg`` (the horizontal lockup on
a light background). The script keeps the official contours and removes the
one thing the new identity does not use in the primary mark: the vertical
gradient inside the disc. The disc becomes one flat purple, and the wordmark
takes the same purple (or a light tint on dark backgrounds).

The official art is not redrawn. The ``source/`` file is the reference and the
``svg/`` files are the flat variants of the same paths.

Usage:
    python3 apps/brand-generator/identity/autonomia/make_logo.py
    python3 apps/brand-generator/identity/autonomia/make_logo.py --check
    python3 apps/brand-generator/identity/autonomia/make_logo.py --out /tmp/autonomia
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from paths import BRAND_ROOT  # noqa: E402

IDENTITY = BRAND_ROOT / "identity" / "autonomia"
SOURCE = IDENTITY / "source" / "logo-official.svg"
SVG = "{http://www.w3.org/2000/svg}"

PURPLE = "#7C3AED"
PURPLE_DARK = "#C4B5FD"
WHITE = "#FFFFFF"

# Measured from the official art (viewBox 0 0 1041.46 294.696).
DISC_CENTER = (147.462, 147.195)
DISC_RADIUS = 147.195
VIEWBOX = "0 0 1041.46 294.696"
SYMBOL_VIEWBOX = "0 0 294.66 294.39"


def _paths() -> tuple[list[str], list[str]]:
    root = ET.parse(SOURCE).getroot()
    white: list[str] = []
    ink: list[str] = []
    for path in root.iter(SVG + "path"):
        fill = path.get("fill", "")
        data = path.get("d")
        if not data:
            continue
        if fill == "rgb(100%, 100%, 100%)":
            white.append(data)
        elif fill == "rgb(0%, 0%, 0%)":
            ink.append(data)
    if len(white) != 3:
        raise ValueError(f"expected 3 white ribbon paths, found {len(white)}")
    if len(ink) != 23:
        raise ValueError(f"expected 23 wordmark paths, found {len(ink)}")
    return white, ink


def _circle(color: str) -> str:
    return (
        f'  <circle cx="{DISC_CENTER[0]}" cy="{DISC_CENTER[1]}" '
        f'r="{DISC_RADIUS}" fill="{color}"/>'
    )


def _fill(paths: list[str], color: str) -> list[str]:
    return [
        f'  <path fill="{color}" fill-rule="nonzero" d="{data}"/>'
        for data in paths
    ]


def symbol_svg(color: str = PURPLE, on_color: str = WHITE) -> str:
    white, _ = _paths()
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{SYMBOL_VIEWBOX}" '
        'width="294.66" height="294.39" role="img" '
        'aria-label="Autonomia Tecnológica">',
        "  <title>Autonomia Tecnológica</title>",
        _circle(color),
        *_fill(white, on_color),
        "</svg>",
        "",
    ]
    return "\n".join(lines)


def paths() -> tuple[list[str], list[str]]:
    """The official ribbon and wordmark paths, for the application art."""
    return _paths()


def disc(color: str) -> str:
    """The official disc as one flat circle."""
    return _circle(color)


def fill(path_data: list[str], color: str) -> list[str]:
    """Paint a set of official paths in one flat colour."""
    return _fill(path_data, color)


def logo_svg(color: str = PURPLE, word_color: str | None = None,
             on_color: str = WHITE) -> str:
    word_color = word_color or color
    white, ink = _paths()
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VIEWBOX}" '
        'width="1041.46" height="294.696" role="img" '
        'aria-label="Autonomia Tecnológica">',
        "  <title>Autonomia Tecnológica</title>",
        _circle(color),
        *_fill(white, on_color),
        *_fill(ink, word_color),
        "</svg>",
        "",
    ]
    return "\n".join(lines)


FILES = {
    "symbol.svg": lambda: symbol_svg(PURPLE),
    "favicon.svg": lambda: symbol_svg(PURPLE),
    "logo-horizontal.svg": lambda: logo_svg(PURPLE, word_color=PURPLE),
    "logo-horizontal-dark.svg": lambda: logo_svg(
        PURPLE, word_color=PURPLE_DARK, on_color=WHITE
    ),
}


def write(out: pathlib.Path) -> list[pathlib.Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, render in FILES.items():
        path = out / name
        path.write_text(render(), encoding="utf-8")
        written.append(path)
    return written


def check(out: pathlib.Path) -> int:
    problems = []
    for name, render in FILES.items():
        path = out / name
        if not path.is_file():
            problems.append(f"falta: {name}")
        elif path.read_text(encoding="utf-8") != render():
            problems.append(f"difere: {name}")
    if problems:
        print("logo da Autonomia Tecnológica desatualizado:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("rode: python3 apps/brand-generator/identity/autonomia/make_logo.py", file=sys.stderr)
        return 1
    print(f"{len(FILES)} arquivos conferem em {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=IDENTITY / "svg")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out)
    for path in write(args.out):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
