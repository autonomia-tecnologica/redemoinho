#!/usr/bin/env python3
"""Valida a família de ícones de interface e copia os SVG para o portal.

A família mora em `brand/ui/` (dado) e segue a grade do DESIGN.md: viewBox 24, traço 2,
`stroke="currentColor"`, `fill="none"`, pontas e juntas redondas, sem hex, texto,
filtro, imagem nem script. Os arquivos são só a fonte: o mesmo SVG serve ao portal
web e ao app Android (WebView).

Uso: python3 apps/brand-generator/ui/make_ui_icons.py [--out DIR] [--check].
`--check` compara byte a byte com a cópia servida pelo portal, sem escrever nada.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import sys
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from paths import BRAND_ROOT, REPO_ROOT  # noqa: E402

ICONS = BRAND_ROOT / "ui"
DEFAULT_OUT = (
    REPO_ROOT / "ansible" / "files" / "vps" / "host" / "apps" / "static" / "icons" / "ui"
)

VIEWBOX = "0 0 24 24"
STROKE = "2"
ALLOWED_TAGS = {"svg", "g", "path", "circle", "rect", "line", "polyline", "polygon"}
DRAWING_TAGS = {"path", "circle", "rect", "line", "polyline", "polygon"}
ALLOWED_ATTRIBUTES = {
    "xmlns", "viewBox", "width", "height", "fill", "stroke", "stroke-width",
    "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "d", "cx", "cy", "r",
    "x", "y", "x1", "y1", "x2", "y2", "points", "rx", "ry",
}
FORBIDDEN = ("<text", "<filter", "<image", "<script", "<foreignObject", "<use", "<defs", "<style")


def tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def icon_paths(directory: pathlib.Path = ICONS) -> list[pathlib.Path]:
    return sorted(directory.glob("*.svg"))


def validate_text(text: str, name: str = "<svg>") -> None:
    """Recusa o SVG que sai da grade de interface. Levanta ValueError com o motivo."""
    for token in FORBIDDEN:
        if token in text:
            raise ValueError(f"{name}: usa {token}; o ícone é só traço de interface")
    hex_color = re.search(r"#[0-9a-fA-F]{3,8}\b", text)
    if hex_color:
        raise ValueError(f"{name}: cor {hex_color.group(0)} fixa; use currentColor")

    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: XML inválido ({exc})") from exc

    if tag(root) != "svg":
        raise ValueError(f"{name}: raiz não é <svg>")
    if root.get("viewBox") != VIEWBOX:
        raise ValueError(f'{name}: viewBox diferente de "{VIEWBOX}"')
    if root.get("width") not in (None, "24") or root.get("height") not in (None, "24"):
        raise ValueError(f"{name}: width/height diferentes de 24")

    expected = {
        "fill": "none",
        "stroke": "currentColor",
        "stroke-width": STROKE,
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
    }
    for attribute, value in expected.items():
        if root.get(attribute) != value:
            raise ValueError(f'{name}: {attribute} diferente de "{value}"')

    drawing = False
    for element in root.iter():
        if tag(element) not in ALLOWED_TAGS:
            raise ValueError(f"{name}: elemento <{tag(element)}> não permitido")
        if tag(element) in DRAWING_TAGS:
            drawing = True
        for attribute, value in element.attrib.items():
            if attribute not in ALLOWED_ATTRIBUTES:
                raise ValueError(f"{name}: atributo {attribute} não permitido")
            if attribute == "fill" and value != "none":
                raise ValueError(f"{name}: fill={value}; a interface não tem preenchimento")
            if attribute == "stroke" and value != "currentColor":
                raise ValueError(f"{name}: stroke={value}; use currentColor")
            if attribute == "stroke-width" and value != STROKE:
                raise ValueError(f'{name}: stroke-width={value}; a grade usa {STROKE}')
            if attribute in ("stroke-linecap", "stroke-linejoin") and value != "round":
                raise ValueError(f"{name}: {attribute}={value}; a grade usa pontas/juntas redondas")

    if not drawing:
        raise ValueError(f"{name}: não há desenho (path/circle/line/polyline/polygon/rect)")


def validate_file(path: pathlib.Path) -> None:
    validate_text(path.read_text(encoding="utf-8"), path.name)


def validate_all(directory: pathlib.Path = ICONS) -> list[pathlib.Path]:
    paths = icon_paths(directory)
    if not paths:
        raise ValueError(f"nenhum SVG em {directory}")
    for path in paths:
        validate_file(path)
    return paths


def copy_all(out: pathlib.Path = DEFAULT_OUT, source: pathlib.Path = ICONS) -> list[pathlib.Path]:
    """Valida a família e copia cada SVG para a pasta estática do portal."""
    paths = validate_all(source)
    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []
    for path in paths:
        target = out / path.name
        shutil.copyfile(path, target)
        written.append(target)
    return written


def check(out: pathlib.Path = DEFAULT_OUT, source: pathlib.Path = ICONS) -> list[pathlib.Path]:
    """Confere a cópia do portal byte a byte; falta ou diferença vira ValueError."""
    paths = validate_all(source)
    problems: list[str] = []
    for path in paths:
        target = out / path.name
        if not target.is_file():
            problems.append(f"falta {target}")
        elif target.read_bytes() != path.read_bytes():
            problems.append(f"difere {target}")
    if problems:
        raise ValueError("; ".join(problems) + " (rode python3 apps/brand-generator/ui/make_ui_icons.py)")
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--check", action="store_true", help="confere a cópia do portal, sem escrever nada"
    )
    args = parser.parse_args(argv)
    try:
        if args.check:
            paths = check(args.out)
            print(f"ok: {len(paths)} ícones de interface em {args.out}")
            return 0
        files = copy_all(args.out)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
