#!/usr/bin/env python3
"""Write the Autonomia Tecnologica application art from the official vector.

The SVG is built in ``applications.py`` and rasterized by ``brand/lib``, the
single owner of the rsvg call. The PNGs go to ``brand/dist/`` and are never
committed; ``--check`` fails when an output is missing or stale.

Usage:
    python3 apps/brand-generator/identity/autonomia/make_applications.py
    python3 apps/brand-generator/identity/autonomia/make_applications.py --check
    python3 apps/brand-generator/identity/autonomia/make_applications.py --out /tmp/autonomia
"""
from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
CODE_ROOT = HERE.parents[1]
sys.path.insert(0, str(CODE_ROOT))
sys.path.insert(0, str(HERE))

from applications import files  # noqa: E402
from lib.svg_raster import png_size, rasterize  # noqa: E402
from paths import BRAND_ROOT  # noqa: E402

DEFAULT_OUT = BRAND_ROOT / "dist" / "identity" / "autonomia"


def render(width: int, height: int, svg: str) -> bytes:
    data = rasterize(svg, width)
    if png_size(data) != (width, height):
        raise ValueError(
            f"PNG com {png_size(data)} em vez de {(width, height)}"
        )
    return data


def build(out: pathlib.Path) -> list[pathlib.Path]:
    written: list[pathlib.Path] = []
    for name, (width, height, svg) in files().items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render(width, height, svg))
        written.append(path)
    return written


def check(out: pathlib.Path) -> int:
    problems: list[str] = []
    for name, (width, height, svg) in files().items():
        path = out / name
        if not path.is_file():
            problems.append(f"falta: {name}")
        elif path.read_bytes() != render(width, height, svg):
            problems.append(f"difere: {name}")
    if problems:
        print("aplicações da Autonomia Tecnológica desatualizadas:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print(
            "rode: python3 apps/brand-generator/identity/autonomia/make_applications.py",
            file=sys.stderr,
        )
        return 1
    print(f"{len(files())} arquivos conferem em {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out)
    for path in build(args.out):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
