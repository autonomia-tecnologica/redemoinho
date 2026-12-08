#!/usr/bin/env python3
"""Gera a grade dos ícones de serviço, as máscaras e os PNG de inspeção; confere a grade.

Só depende do rsvg-convert (librsvg). Uso: python3 apps/brand-generator/services/make_services.py [--out DIR] [--check].

A fonte mora em `brand/services/`: `own/` são os ícones nossos (grade 108, traço 7, zona segura de
raio 33, só navy/moon) e `upstream/` são os logos oficiais de terceiro, verbatim, sem recoloração.
Cada item é classificado em `brand/manifest.json` (own, upstream ou pending). O logo de terceiro é
composto na placa navy com o desenho dentro da caixa de 72 no centro (54, 54); o `--check` cobra o
sha256 do arquivo, a licença/origem, a caixa e a cópia servida pelo portal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import xml.sax.saxutils as sax

CODE_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE_ROOT))

from paths import BRAND_ROOT, REPO_ROOT  # noqa: E402

from lib.svg_raster import (
    foreground_svg,
    png_decode,
    png_encode,
    png_nearest_up,
    png_rgba,
    png_size,
    rasterize,
    require_rsvg,
)
from service_preview import THUMBS, grid_layout, grid_svg, masks_svg

SERVICES = BRAND_ROOT / "services"
OWN = SERVICES / "own"
UPSTREAM = SERVICES / "upstream"
MANIFEST = BRAND_ROOT / "manifest.json"
SYMBOL = BRAND_ROOT / "redemoinho.svg"
PORTAL = REPO_ROOT / "ansible" / "files" / "vps" / "host" / "apps" / "static" / "icons"
DEFAULT_OUT = BRAND_ROOT / "dist" / "services"

NAVY = "#10304b"
MOON = "#e6f3fa"
SAFE_RADIUS = 33.0
STROKE = 7
BACKGROUND = 108
BOX = 72
BOX_EDGE = BOX / 2
BOX_TOLERANCE = 0.8
KINDS = ("own", "upstream", "pending")

ALLOWED_TAGS = {"svg", "title", "g", "path", "rect", "circle"}
ALLOWED_COLORS = {NAVY, MOON, "none"}
ALLOWED_ATTRIBUTES = {
    "xmlns", "viewBox", "width", "height", "fill", "stroke", "stroke-width",
    "stroke-linecap", "stroke-linejoin", "fill-rule", "clip-rule", "transform", "d",
    "x", "y", "rx", "ry", "cx", "cy", "r", "id",
}
FORBIDDEN = ("<text", "<filter", "<image", "<script", "<foreignObject", "<defs", "<use")
UPSTREAM_FORBIDDEN = ("<image", "<script", "<foreignObject", "<iframe", "<canvas")
UPSTREAM_REF = re.compile(r"""(?:xlink:)?href\s*=\s*["']\s*(?:https?:|//|file:|ftp:|data:)""", re.I)
DRAWING_TAGS = ("path", "circle", "ellipse", "polygon", "polyline", "line", "rect", "use")
SVG_OPEN = re.compile(r"<svg\b([^>]*)>", re.S | re.I)
SVG_CLOSE = re.compile(r"</svg\s*>\s*$", re.S | re.I)
ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _fmt(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


# --------------------------------------------------------------------------- #
# Manifesto e fontes
# --------------------------------------------------------------------------- #

def load_manifest(path: pathlib.Path = MANIFEST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_manifest(data: dict, own_dir: pathlib.Path = OWN,
                      upstream_dir: pathlib.Path = UPSTREAM) -> None:
    """Confere a classificação dos 8, a licença/origem e o arquivo de cada item."""
    services = data.get("services")
    if not isinstance(services, dict):
        raise ValueError("manifesto: falta o bloco services")
    if services.get("canvas") != BACKGROUND or services.get("box") != BOX:
        raise ValueError("manifesto: canvas/box fora da grade 108/72")
    if (services.get("plate") or "").lower() != NAVY:
        raise ValueError(f"manifesto: placa diferente de {NAVY}")
    items = services.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("manifesto: services.items vazio")
    seen: set[str] = set()
    for item in items:
        ident = item.get("id")
        if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", ident):
            raise ValueError(f"manifesto: id inválido {ident!r}")
        if ident in seen:
            raise ValueError(f"manifesto: id repetido {ident}")
        seen.add(ident)
        kind = item.get("kind")
        if kind not in KINDS:
            raise ValueError(f"manifesto: {ident} com kind inválido {kind!r}")
        for key in ("label", "license", "origin"):
            if not isinstance(item.get(key), str) or not item[key]:
                raise ValueError(f"manifesto: {ident} sem {key}")
        if kind == "upstream":
            digest = item.get("sha256")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"manifesto: {ident} upstream sem sha256")
            path = upstream_dir / f"{ident}.svg"
            if not path.is_file():
                raise ValueError(f"manifesto: falta {path.relative_to(BRAND_ROOT)}")
            if sha256(path) != digest:
                raise ValueError(f"{ident}: sha256 diferente do manifesto")
        else:
            if not (own_dir / f"{ident}.svg").is_file():
                raise ValueError(f"manifesto: falta {ident} em own/")
            if kind == "pending" and not item.get("reason"):
                raise ValueError(f"manifesto: {ident} pendente sem motivo")
    expected = {item["id"] for item in items}
    for directory in (own_dir, upstream_dir):
        for path in sorted(directory.glob("*.svg")):
            if path.stem not in expected:
                raise ValueError(f"sobra em {directory.name}/: {path.name}")
    for path in sorted(own_dir.parent.glob("*.svg")):
        raise ValueError(f"SVG solto em services/: {path.name}; use own/ ou upstream/")


def service_items(data: dict | None = None) -> list[dict]:
    data = data or load_manifest()
    validate_manifest(data)
    return sorted(data["services"]["items"], key=lambda item: item["id"])


def title_of(text: str) -> str:
    match = re.search(r"<title>([^<]+)</title>", text)
    return match.group(1).strip() if match else ""


# --------------------------------------------------------------------------- #
# Validação do ícone próprio
# --------------------------------------------------------------------------- #

def validate_text(text: str, name: str = "<svg>") -> None:
    """Recusa o SVG próprio que sai da grade. Levanta ValueError com o motivo."""
    for token in FORBIDDEN:
        if token in text:
            raise ValueError(f"{name}: usa {token}; o ícone é só path, rect, g, title e circle")
    for color in re.findall(r"#[0-9a-fA-F]{3,6}", text):
        if color.lower() not in ALLOWED_COLORS:
            raise ValueError(f"{name}: cor {color} fora da paleta (só navy e moon)")

    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: XML inválido ({exc})") from exc

    if tag(root) != "svg":
        raise ValueError(f"{name}: raiz não é <svg>")
    if root.get("viewBox") != "0 0 108 108":
        raise ValueError(f'{name}: viewBox diferente de "0 0 108 108"')
    if root.get("width") != "108" or root.get("height") != "108":
        raise ValueError(f"{name}: width/height diferentes de 108")

    for element in root.iter():
        if tag(element) not in ALLOWED_TAGS:
            raise ValueError(f"{name}: elemento <{tag(element)}> não permitido")
        for attribute, value in element.attrib.items():
            if attribute not in ALLOWED_ATTRIBUTES:
                raise ValueError(f"{name}: atributo {attribute} não permitido")
            if attribute in ("fill", "stroke", "color", "stop-color"):
                if value.lower() not in ALLOWED_COLORS:
                    raise ValueError(f"{name}: {attribute}={value} fora da paleta")

    rects = [element for element in root.iter() if tag(element) == "rect"]
    if len(rects) != 1:
        raise ValueError(f"{name}: precisa de exatamente um rect de fundo")
    rect = rects[0]
    if rect.get("width") != "108" or rect.get("height") != "108":
        raise ValueError(f"{name}: o rect de fundo não cobre 108 x 108")
    if (rect.get("fill") or "").lower() != NAVY:
        raise ValueError(f"{name}: o rect de fundo não é {NAVY}")
    if rect.get("rx") or rect.get("ry"):
        raise ValueError(f"{name}: o fundo é quadrado, sem cantos arredondados")

    drawings = [element for element in root.iter() if tag(element) in ("path", "circle")]
    if not drawings:
        raise ValueError(f"{name}: não há desenho (path/circle)")

    radius = safe_zone_radius(text)
    if radius > SAFE_RADIUS:
        raise ValueError(
            f"{name}: desenho chega a {radius:.2f} do centro; a zona segura é {SAFE_RADIUS:.0f}"
        )


def validate_file(path: pathlib.Path) -> None:
    validate_text(path.read_text(encoding="utf-8"), path.name)


# --------------------------------------------------------------------------- #
# Logo oficial: checagem, composição na placa e caixa de 72
# --------------------------------------------------------------------------- #

def root_attrs_of(text: str) -> dict[str, str]:
    match = SVG_OPEN.search(text)
    if not match:
        raise ValueError("SVG sem <svg>")
    return {name: double if double != "" else single
            for name, double, single in ATTR.findall(match.group(1))}


def viewbox_of(text: str) -> tuple[float, float, float, float]:
    attrs = root_attrs_of(text)
    raw = attrs.get("viewBox") or attrs.get("viewbox")
    if raw:
        parts = [part for part in re.split(r"[\s,]+", raw.strip()) if part]
        if len(parts) != 4:
            raise ValueError(f"viewBox inválido: {raw!r}")
        vx, vy, vw, vh = (float(part) for part in parts)
    else:
        match_w = re.match(r"^\s*([0-9.]+)", attrs.get("width", ""))
        match_h = re.match(r"^\s*([0-9.]+)", attrs.get("height", ""))
        if not match_w or not match_h:
            raise ValueError("SVG sem viewBox e sem width/height em px")
        vx = vy = 0.0
        vw, vh = float(match_w.group(1)), float(match_h.group(1))
    if vw <= 0 or vh <= 0:
        raise ValueError(f"viewBox sem área: {vw}x{vh}")
    return vx, vy, vw, vh


def body_of(text: str) -> str:
    match = SVG_OPEN.search(text)
    close = SVG_CLOSE.search(text)
    if not match or not close:
        raise ValueError("SVG sem <svg> fechado")
    body = text[match.end():close.start()]
    body = re.sub(r"<(title|desc|metadata)\b[^>]*>.*?</\1>", "", body, flags=re.S | re.I)
    body = re.sub(r"<\?xml\b[^>]*\?>", "", body, flags=re.I)
    body = re.sub(r"<(sodipodi:namedview|inkscape:page)\b[^>]*(?:/>|>.*?</\1>)", "",
                  body, flags=re.S | re.I)
    body = body.strip()
    if not body:
        raise ValueError("SVG sem desenho")
    return body


def validate_upstream_text(text: str, name: str = "<svg>") -> None:
    """Recusa o logo oficial que não é vetor autônomo (raster, script, link externo)."""
    lower = text.lower()
    for token in UPSTREAM_FORBIDDEN:
        if token in lower:
            raise ValueError(f"{name}: usa {token}; logo oficial tem de ser vetor")
    if UPSTREAM_REF.search(text):
        raise ValueError(f"{name}: referencia arquivo, rede ou dado externo")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: XML inválido ({exc})") from exc
    if tag(root) != "svg":
        raise ValueError(f"{name}: raiz não é <svg>")
    viewbox_of(text)
    if not any(tag(element) in DRAWING_TAGS for element in root.iter()):
        raise ValueError(f"{name}: não há desenho vetorial")


def compose_upstream(text: str, label: str, name: str = "<svg>") -> str:
    """Logo oficial na tela 108: placa navy + logo centralizado na caixa de 72, cor original."""
    validate_upstream_text(text, name)
    attrs = root_attrs_of(text)
    vx, vy, vw, vh = viewbox_of(text)
    body = body_of(text)
    scale = BOX / max(vw, vh)
    tx = BACKGROUND / 2 - (vx + vw / 2) * scale
    ty = BACKGROUND / 2 - (vy + vh / 2) * scale
    indented = "\n".join("    " + line if line.strip() else line for line in body.splitlines())
    namespaces = [
        f'{key}="{value}"'
        for key, value in attrs.items()
        if key.startswith("xmlns:") and key != "xmlns:xlink"
    ]
    extra = (" " + " ".join(namespaces)) if namespaces else ""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        f"{extra} "
        f'width="{BACKGROUND}" height="{BACKGROUND}" viewBox="0 0 {BACKGROUND} {BACKGROUND}">\n'
        f"  <title>{sax.escape(label)}</title>\n"
        f'  <rect width="{BACKGROUND}" height="{BACKGROUND}" fill="{NAVY}"/>\n'
        f'  <g transform="translate({_fmt(tx)} {_fmt(ty)}) scale({_fmt(scale)})">\n'
        f"{indented}\n"
        "  </g>\n"
        "</svg>\n"
    )


def validate_plate(text: str, name: str = "<svg>") -> None:
    """Cobra a placa navy e o desenho dentro da caixa de 72 no centro."""
    validate_upstream_text(text, name)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: XML inválido ({exc})") from exc
    if root.get("viewBox") != "0 0 108 108":
        raise ValueError(f'{name}: viewBox diferente de "0 0 108 108"')
    if root.get("width") != "108" or root.get("height") != "108":
        raise ValueError(f"{name}: width/height diferentes de 108")
    rects = [element for element in root.iter() if tag(element) == "rect"
             and element.get("width") == "108" and element.get("height") == "108"]
    backgrounds = [element for element in rects if (element.get("fill") or "").lower() == NAVY]
    if len(backgrounds) != 1:
        raise ValueError(f"{name}: precisa de uma placa navy de 108 x 108")
    xmin, ymin, xmax, ymax = alpha_bounds(text, name)
    if (xmin < 54 - BOX_EDGE - BOX_TOLERANCE or ymin < 54 - BOX_EDGE - BOX_TOLERANCE
            or xmax > 54 + BOX_EDGE + BOX_TOLERANCE or ymax > 54 + BOX_EDGE + BOX_TOLERANCE):
        raise ValueError(
            f"{name}: desenho fora da caixa de {BOX} "
            f"(x {xmin:.1f}..{xmax:.1f}, y {ymin:.1f}..{ymax:.1f})"
        )


# --------------------------------------------------------------------------- #
# Ícones de serviço
# --------------------------------------------------------------------------- #

def service_icons(data: dict | None = None) -> list[dict]:
    """Os 8 serviços prontos para a grade e o portal, na ordem do id."""
    icons: list[dict] = []
    for item in service_items(data):
        ident, kind = item["id"], item["kind"]
        if kind == "upstream":
            source = UPSTREAM / f"{ident}.svg"
            text = compose_upstream(source.read_text(encoding="utf-8"), item["label"], source.name)
            validate_plate(text, source.name)
        else:
            source = OWN / f"{ident}.svg"
            text = source.read_text(encoding="utf-8")
            validate_file(source)
        icons.append({
            "id": ident,
            "label": item["label"],
            "kind": kind,
            "source": source.relative_to(BRAND_ROOT).as_posix(),
            "text": text,
        })
    return icons


def check_portal(portal: pathlib.Path = PORTAL, icons: list[dict] | None = None) -> list[str]:
    icons = icons if icons is not None else service_icons()
    problems: list[str] = []
    for icon in icons:
        target = portal / f"{icon['id']}.svg"
        if not target.is_file():
            problems.append(f"falta no portal: {icon['id']}.svg")
        elif target.read_text(encoding="utf-8") != icon["text"]:
            problems.append(f"diferente no portal: {icon['id']}.svg")
    return problems


# --------------------------------------------------------------------------- #
# PNG e medição
# --------------------------------------------------------------------------- #

def alpha_bounds(text: str, name: str = "<svg>", size: int = 432) -> tuple[float, float, float, float]:
    """Retângulo (xmin, ymin, xmax, ymax) do desenho visível, em unidades de 108."""
    data = rasterize(foreground_svg(text), size)
    width, height, channels, rows = png_decode(data)
    if channels not in (2, 4):
        raise RuntimeError(f"{name}: PNG do desenho sem canal alfa")
    alpha_index = 3 if channels == 4 else 1
    xmin = ymin = 10**9
    xmax = ymax = -1
    for y, row in enumerate(rows):
        for x in range(width):
            if row[x * channels + alpha_index] > 31:
                xmin, xmax = min(xmin, x), max(xmax, x)
                ymin, ymax = min(ymin, y), max(ymax, y)
    if xmax < 0:
        raise ValueError(f"{name}: desenho vazio")
    scale = BACKGROUND / width
    return (xmin * scale, ymin * scale, (xmax + 1) * scale, (ymax + 1) * scale)


def safe_zone_radius(text: str) -> float:
    """Maior distância ao centro (54, 54) de um pixel visível do desenho, em unidades de 108."""
    data = rasterize(foreground_svg(text), 432)
    width, height, channels, rows = png_decode(data)
    if channels not in (2, 4):
        raise RuntimeError("PNG do desenho sem canal alfa: não dá para medir a zona segura")
    alpha_index = 3 if channels == 4 else 1
    worst = 0.0
    for y, row in enumerate(rows):
        for x in range(width):
            if row[x * channels + alpha_index] > 31:
                radius = math.hypot((x + 0.5) * 108 / width - 54, (y + 0.5) * 108 / height - 54)
                if radius > worst:
                    worst = radius
    return worst


# --------------------------------------------------------------------------- #
# Geração
# --------------------------------------------------------------------------- #

def build(out: pathlib.Path = DEFAULT_OUT, portal: pathlib.Path | None = PORTAL) -> list[pathlib.Path]:
    """Valida os 8 serviços e gera a grade, as máscaras, os PNG e a cópia do portal."""
    require_rsvg()
    symbol_text = SYMBOL.read_text(encoding="utf-8")
    validate_text(symbol_text, SYMBOL.name)
    services = service_icons()
    icons = [{"id": "redemoinho", "label": "Redemoinho", "text": symbol_text}]
    icons += services
    for icon in icons:
        icon["thumbs"] = {size: rasterize(icon["text"], size) for size in THUMBS}

    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []

    def save(path: pathlib.Path, data: bytes | str) -> pathlib.Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_bytes(data)
        written.append(path)
        return path

    for icon in services:
        save(out / "svg" / f"{icon['id']}.svg", icon["text"])
        if portal is not None:
            save(portal / f"{icon['id']}.svg", icon["text"])
    save(out / "grid.png", rasterize(grid_svg(icons), grid_layout(len(icons))[0]))
    save(out / "redemoinho-512.png", rasterize(symbol_text, 512))
    for icon in services:
        save(out / f"{icon['id']}-512.png", rasterize(icon["text"], 512))
        save(out / f"masks-{icon['id']}.png", rasterize(masks_svg(icon), 1200))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--portal", type=pathlib.Path, default=PORTAL)
    parser.add_argument(
        "--check", action="store_true", help="confere os SVG contra a grade e o portal, sem gerar"
    )
    args = parser.parse_args(argv)
    try:
        if args.check:
            validate_file(SYMBOL)
            icons = service_icons()
            problems = check_portal(args.portal, icons)
            if problems:
                for problem in problems:
                    print(f"erro: {problem}", file=sys.stderr)
                return 1
            counts = {kind: sum(1 for icon in icons if icon["kind"] == kind) for kind in KINDS}
            print(
                f"ok: {len(icons)} serviços ({counts['own']} próprios, "
                f"{counts['pending']} pendentes, {counts['upstream']} oficiais), "
                "o símbolo e o portal dentro da grade"
            )
            return 0
        files = build(args.out, args.portal)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
