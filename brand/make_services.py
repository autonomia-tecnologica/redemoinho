#!/usr/bin/env python3
"""Gera a grade dos ícones de serviço, as máscaras e os PNG de inspeção; confere a grade.

Só depende do rsvg-convert (librsvg). Uso: python3 brand/make_services.py [--out DIR] [--check].

A validação lê os SVG de brand/services/ e cobra o que o README fixa: viewBox 108, um único
rect de fundo navy, só path/rect/g/title/circle, só as cores navy e moon, e todo o desenho
(inclusive a espessura do traço) dentro do círculo de raio 33 no centro (54, 54). A zona segura
é medida pelo alfa do PNG rasterizado; a franja de antisserrilhado abaixo de 32/255 é ignorada.
"""
from __future__ import annotations

import argparse
import base64
import math
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib

HERE = pathlib.Path(__file__).resolve().parent
SERVICES = HERE / "services"
SYMBOL = HERE / "redemoinho.svg"
DEFAULT_OUT = HERE / "dist" / "services"

NAVY = "#10304b"
MOON = "#e6f3fa"
SAFE_RADIUS = 33.0
STROKE = 7
BACKGROUND = 108

ALLOWED_TAGS = {"svg", "title", "g", "path", "rect", "circle"}
ALLOWED_COLORS = {NAVY, MOON, "none"}
ALLOWED_ATTRIBUTES = {
    "xmlns", "viewBox", "width", "height", "fill", "stroke", "stroke-width",
    "stroke-linecap", "stroke-linejoin", "fill-rule", "clip-rule", "transform", "d",
    "x", "y", "rx", "ry", "cx", "cy", "r", "id",
}
FORBIDDEN = ("<text", "<filter", "<image", "<script", "<foreignObject", "<defs", "<use")
REFINED = ("subtitles", "photos", "streaming")

GRID_SIZE = 96
GRID_COLS = 6
GRID_TILE_W = 210
GRID_TILE_H = 250
GRID_MARGIN = 36
GRID_GAP = 18
THUMBS = (16, 32, 48)
PREVIEW_MASKS = ("círculo", "squircle", "quadrado arredondado")


def require_rsvg() -> None:
    if shutil.which("rsvg-convert") is None:
        raise SystemExit("rsvg-convert não encontrado (pacote librsvg)")


def service_paths(directory: pathlib.Path = SERVICES) -> list[pathlib.Path]:
    return sorted(directory.glob("*.svg"))


def tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def title_of(text: str) -> str:
    match = re.search(r"<title>([^<]+)</title>", text)
    if not match:
        raise ValueError("SVG sem <title>")
    return match.group(1).strip()


def validate_text(text: str, name: str = "<svg>") -> None:
    """Recusa o SVG que sai da grade. Levanta ValueError com o motivo."""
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


def validate_all(directory: pathlib.Path = SERVICES) -> list[pathlib.Path]:
    paths = service_paths(directory)
    if not paths:
        raise ValueError(f"nenhum SVG em {directory}")
    for path in paths:
        validate_file(path)
    return paths


def foreground_svg(text: str) -> str:
    """O SVG sem o rect de fundo (fundo transparente), para medir o alfa do desenho."""
    return re.sub(r"<rect\b[^>]*/>", "", text, count=1)


def inner_svg(text: str) -> str:
    """Conteúdo do <svg> sem a casca, para embutir na prévia."""
    body = re.sub(r"^[\s\S]*?<svg\b[^>]*>", "", text, count=1)
    return re.sub(r"</svg>\s*$", "", body)


def rasterize(svg_text: str, width: int) -> bytes:
    """PNG do SVG com a largura pedida (altura proporcional)."""
    require_rsvg()
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp, "in.svg")
        src.write_text(svg_text, encoding="utf-8")
        proc = subprocess.run(
            ["rsvg-convert", "-w", str(width), str(src)], capture_output=True, check=False
        )
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert falhou: {proc.stderr.decode(errors='replace')}")
    return proc.stdout


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    return struct.unpack(">II", data[16:24])


def png_decode(data: bytes) -> tuple[int, int, int, list[bytearray]]:
    """Lê PNG 8 bits sem interlace (0, 2, 4 ou 6 canais) e devolve linhas já desfiltradas."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("não é PNG")
    pos = 8
    header = None
    payload = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            payload += chunk
        elif kind == b"IEND":
            break
    if header is None:
        raise ValueError("PNG sem IHDR")
    width, height, depth, color, compression, filter_method, interlace = header
    if depth != 8 or compression != 0 or filter_method != 0 or interlace != 0:
        raise ValueError("PNG fora do formato esperado (8 bits, sem interlace)")
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
    if channels is None:
        raise ValueError(f"PNG com tipo de cor {color} não suportado")

    raw = zlib.decompress(bytes(payload))
    stride = width * channels
    rows: list[bytearray] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        if offset + 1 + stride > len(raw):
            raise ValueError("PNG truncado")
        filter_type = raw[offset]
        line = bytearray(raw[offset + 1 : offset + 1 + stride])
        offset += 1 + stride
        if filter_type == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif filter_type == 2:
            for x in range(stride):
                line[x] = (line[x] + previous[x]) & 0xFF
        elif filter_type == 3:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + previous[x]) >> 1)) & 0xFF
        elif filter_type == 4:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                upper = previous[x]
                upper_left = previous[x - channels] if x >= channels else 0
                estimate = left + upper - upper_left
                pa = abs(estimate - left)
                pb = abs(estimate - upper)
                pc = abs(estimate - upper_left)
                predictor = left if (pa <= pb and pa <= pc) else (upper if pb <= pc else upper_left)
                line[x] = (line[x] + predictor) & 0xFF
        elif filter_type != 0:
            raise ValueError(f"filtro PNG {filter_type} não suportado")
        rows.append(line)
        previous = line
    return width, height, channels, rows


def png_encode(width: int, height: int, rgba: bytes) -> bytes:
    stride = width * 4
    raw = b"".join(b"\x00" + rgba[y * stride : (y + 1) * stride] for y in range(height))

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def png_rgba(data: bytes) -> tuple[int, int, bytearray]:
    width, height, channels, rows = png_decode(data)
    rgba = bytearray(width * height * 4)
    for y, row in enumerate(rows):
        for x in range(width):
            source = row[x * channels : (x + 1) * channels]
            if channels == 4:
                alpha = source[3]
            elif channels == 3:
                alpha = 255
            elif channels == 2:
                alpha = source[1]
            else:
                alpha = 255
            target = (y * width + x) * 4
            if channels >= 3:
                rgba[target : target + 3] = source[:3]
            else:
                gray = source[0]
                rgba[target : target + 3] = bytes((gray, gray, gray))
            rgba[target + 3] = alpha
    return width, height, rgba


def png_nearest_up(data: bytes, factor: int) -> bytes:
    """Amplia com vizinho mais próximo (para inspecionar a miniatura de 16 px)."""
    width, height, rgba = png_rgba(data)
    new_width = width * factor
    new_height = height * factor
    out = bytearray(new_width * new_height * 4)
    for y in range(new_height):
        source_y = y // factor
        for x in range(new_width):
            source_x = x // factor
            source = (source_y * width + source_x) * 4
            target = (y * new_width + x) * 4
            out[target : target + 4] = rgba[source : source + 4]
    return png_encode(new_width, new_height, bytes(out))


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
            alpha = row[x * channels + alpha_index]
            if alpha > 31:
                radius = math.hypot((x + 0.5) * 108 / width - 54, (y + 0.5) * 108 / height - 54)
                if radius > worst:
                    worst = radius
    return worst


def squircle_path(cx: float = 54, r: float = 54, n: float = 4, steps: int = 180) -> str:
    """Superelipse (expoente 4), a forma de máscara que os launchers usam."""
    points = []
    for index in range(steps):
        angle = 2 * math.pi * index / steps
        c, s = math.cos(angle), math.sin(angle)
        x = cx + r * math.copysign(abs(c) ** (2 / n), c)
        y = cx + r * math.copysign(abs(s) ** (2 / n), s)
        points.append(f"{x:.2f} {y:.2f}")
    return "M" + " L".join(points) + " Z"


MASK_SHAPES = {
    "círculo": '<circle cx="54" cy="54" r="54"/>',
    "squircle": f'<path d="{squircle_path()}"/>',
    "quadrado arredondado": '<rect width="108" height="108" rx="24"/>',
}


def svg_open(width: float, height: float) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
    )


def data_uri(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def grid_layout(count: int) -> tuple[int, int, int]:
    rows = math.ceil(count / GRID_COLS)
    width = 2 * GRID_MARGIN + GRID_COLS * GRID_TILE_W + (GRID_COLS - 1) * GRID_GAP
    height = 2 * GRID_MARGIN + rows * GRID_TILE_H + (rows - 1) * GRID_GAP
    return width, height, rows


def grid_svg(icons: list[tuple[str, str, dict[int, bytes]]]) -> str:
    """Grade com nome, o ícone em 96 px e as miniaturas reais de 16, 32 e 48 px."""
    width, height, rows = grid_layout(len(icons))
    parts = [svg_open(width, height), f'<rect width="{width}" height="{height}" fill="#061b31"/>']
    for index, (title, text, thumbs) in enumerate(icons):
        column = index % GRID_COLS
        row = index // GRID_COLS
        x = GRID_MARGIN + column * (GRID_TILE_W + GRID_GAP)
        y = GRID_MARGIN + row * (GRID_TILE_H + GRID_GAP)
        parts.append(
            f'<svg x="{x + (GRID_TILE_W - GRID_SIZE) / 2}" y="{y + 14}" '
            f'width="{GRID_SIZE}" height="{GRID_SIZE}" viewBox="0 0 108 108">{inner_svg(text)}</svg>'
        )
        parts.append(
            f'<text x="{x + GRID_TILE_W / 2}" y="{y + 141}" fill="#e6f3fa" '
            f'font-family="sans-serif" font-size="20" text-anchor="middle">{title}</text>'
        )
        cursor = x + 5
        enlarged = png_nearest_up(thumbs[16], 4)
        cells = [
            (16, thumbs[16], "16"),
            (32, thumbs[32], "32"),
            (48, thumbs[48], "48"),
            (64, enlarged, "16 · 4×"),
        ]
        gaps = (12, 12, 16, 0)
        for (size, png, label), gap in zip(cells, gaps):
            parts.append(
                f'<text x="{cursor + size / 2}" y="{y + 166}" fill="#94aebf" '
                f'font-family="sans-serif" font-size="10" text-anchor="middle">{label}</text>'
            )
            parts.append(
                f'<image x="{cursor}" y="{y + 172}" width="{size}" height="{size}" '
                f'xlink:href="{data_uri(png)}"/>'
            )
            cursor += size + gap
    parts.append("</svg>")
    return "".join(parts)


def masks_svg(text: str, thumbs: dict[int, bytes]) -> str:
    """Quadro com o ícone em cada máscara e as miniaturas reais de 16, 32 e 48 px."""
    tile = 280
    gap = 40
    width = gap + 3 * (tile + gap)
    height = 40 + tile + 40 + 80 + 40
    inner = inner_svg(text)
    parts = [svg_open(width, height), f'<rect width="{width}" height="{height}" fill="#061b31"/>']
    for index, name in enumerate(PREVIEW_MASKS):
        x = gap + index * (tile + gap)
        clip_id = f"mask{index}"
        parts.append(
            f'<svg x="{x}" y="40" width="{tile}" height="{tile}" viewBox="0 0 108 108">'
            f'<clipPath id="{clip_id}">{MASK_SHAPES[name]}</clipPath>'
            f'<g clip-path="url(#{clip_id})">{inner}</g></svg>'
        )
        parts.append(
            f'<text x="{x + tile / 2}" y="{40 + tile + 30}" fill="#a2cbdf" '
            f'font-family="sans-serif" font-size="22" text-anchor="middle">{name}</text>'
        )
    row_y = 40 + tile + 60
    x = gap
    for size in THUMBS:
        parts.append(
            f'<image x="{x}" y="{row_y}" width="{size}" height="{size}" '
            f'xlink:href="{data_uri(thumbs[size])}"/>'
        )
        x += size + gap
    parts.append("</svg>")
    return "".join(parts)


def build(out: pathlib.Path = DEFAULT_OUT) -> list[pathlib.Path]:
    """Valida os 17 serviços e gera a grade, as três máscaras e os PNG de inspeção."""
    require_rsvg()
    symbol_text = SYMBOL.read_text(encoding="utf-8")
    validate_text(symbol_text, SYMBOL.name)
    services = validate_all()
    texts: dict[str, str] = {}
    icons: list[tuple[str, str, dict[int, bytes]]] = []

    # Miniaturas reais: uma rasterização por tamanho, reaproveitada na grade e nas máscaras.
    icons.append(
        ("Redemoinho", symbol_text, {size: rasterize(symbol_text, size) for size in THUMBS})
    )
    for path in services:
        text = path.read_text(encoding="utf-8")
        texts[path.stem] = text
        icons.append((title_of(text), text, {size: rasterize(text, size) for size in THUMBS}))

    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []

    def save(name: str, data: bytes | str) -> pathlib.Path:
        path = out / name
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_bytes(data)
        written.append(path)
        return path

    save("grid.png", rasterize(grid_svg(icons), grid_layout(len(icons))[0]))
    save("redemoinho-512.png", rasterize(symbol_text, 512))
    for index, path in enumerate(services):
        stem = path.stem
        save(f"{stem}-512.png", rasterize(texts[stem], 512))
        if stem in REFINED:
            save(
                f"masks-{stem}.png",
                rasterize(masks_svg(texts[stem], icons[index + 1][2]), 1200),
            )
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--check", action="store_true", help="só confere os SVG contra a grade, sem gerar nada"
    )
    args = parser.parse_args(argv)
    try:
        if args.check:
            paths = validate_all()
            validate_file(SYMBOL)
            print(f"ok: {len(paths)} serviços e o símbolo dentro da grade")
            return 0
        files = build(args.out)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
