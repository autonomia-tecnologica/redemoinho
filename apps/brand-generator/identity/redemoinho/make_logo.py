#!/usr/bin/env python3
"""Write the Redemoinho logo files from the symbol formula.

The files in ``svg/`` are the brand source: commit them, and use ``--check`` to
prove that the formula still produces exactly those bytes. ``--out`` points the
writer somewhere else (a release folder, for example).

Usage:
    python3 apps/brand-generator/identity/redemoinho/make_logo.py
    python3 apps/brand-generator/identity/redemoinho/make_logo.py --check
    python3 apps/brand-generator/identity/redemoinho/make_logo.py --out /tmp/redemoinho
"""
from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))

import symbol  # noqa: E402
from paths import BRAND_ROOT  # noqa: E402

IDENTITY = BRAND_ROOT / "identity" / "redemoinho"

BLUE = "#2563EB"
BLUE_DARK = "#93C5FD"
WHITE = "#FFFFFF"

FILES = {
    "symbol.svg": lambda: symbol.disc_svg(BLUE),
    "symbol-mono.svg": lambda: symbol.mono_svg(BLUE),
    "logo-horizontal.svg": lambda: symbol.logo_svg(BLUE, word_color=BLUE),
    "logo-horizontal-dark.svg": lambda: symbol.logo_svg(
        BLUE, word_color=BLUE_DARK, on_color=WHITE
    ),
    "favicon.svg": lambda: symbol.disc_svg(BLUE),
    "icon-square.svg": lambda: symbol.icon_svg(),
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
        print("logo do Redemoinho desatualizado:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("rode: python3 apps/brand-generator/identity/redemoinho/make_logo.py", file=sys.stderr)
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
