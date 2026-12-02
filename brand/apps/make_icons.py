#!/usr/bin/env python3
"""Gera os PNG, o favicon, o par do ícone adaptativo do Android e a prévia das máscaras a partir de redemoinho.svg.

Só depende do rsvg-convert (librsvg). Uso: python3 brand/apps/make_icons.py [--out DIR] [--source SVG].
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

BRAND = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = BRAND / "redemoinho.svg"
DEFAULT_OUT = BRAND / "dist"

SIZES = (16, 32, 48, 180, 192, 512)  # PNG pedidos pela grade; 180 é o apple-touch
ICO_SIZES = (16, 32, 48)
ADAPTIVE_PX = 432  # 108 dp no xxxhdpi: camadas do ícone adaptativo
WAYBAR_PX = 96  # logo da Waybar: traço em fundo transparente
SAFE_RADIUS = 33  # zona segura: círculo de 66/108 no centro (54, 54)
PREVIEW_MASKS = ("círculo", "squircle", "quadrado arredondado")

REQUIRED_TOKENS = ('viewBox="0 0 108 108"',)
FORBIDDEN = ("<text", "<filter", "<image", "<script", "<foreignObject")


def require_rsvg() -> None:
    if shutil.which("rsvg-convert") is None:
        raise SystemExit("rsvg-convert não encontrado (pacote librsvg)")


def check_source(text: str) -> None:
    """Recusa o SVG que sai da grade: sem texto, filtro ou imagem, viewBox 108, fundo cheio."""
    for token in REQUIRED_TOKENS:
        if token not in text:
            raise ValueError(f"SVG sem {token}")
    for token in FORBIDDEN:
        if token in text:
            raise ValueError(f"SVG com {token}: o ícone é só path e rect")
    if len(re.findall(r"<rect\b", text)) != 1:
        raise ValueError("SVG precisa de exatamente um rect de fundo")


def background_color(text: str) -> str:
    match = re.search(r'<rect\b[^>]*\bfill="(#[0-9a-fA-F]{6})"', text)
    if not match:
        raise ValueError("rect de fundo sem fill hexadecimal")
    return match.group(1)


def background_svg(text: str) -> str:
    """Só o quadrado cheio (camada de fundo do adaptativo)."""
    return re.sub(r"<g\b[\s\S]*?</g>", "", text, count=1)


def foreground_svg(text: str) -> str:
    """Só o traço, fundo transparente (camada de frente e monocromática)."""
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


def ico_bytes(pngs: dict[int, bytes]) -> bytes:
    """ICO com PNG dentro (aceito desde o Windows Vista)."""
    entries = sorted(pngs.items())
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = b""
    payload = b""
    for size, png in entries:
        dim = 0 if size >= 256 else size
        directory += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        payload += png
    return header + directory + payload


def squircle_path(cx: float = 54, r: float = 54, n: float = 4, steps: int = 180) -> str:
    """Superelipse (expoente 4), a forma de máscara que os launchers usam."""
    pts = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        c, s = math.cos(t), math.sin(t)
        x = cx + r * math.copysign(abs(c) ** (2 / n), c)
        y = cx + r * math.copysign(abs(s) ** (2 / n), s)
        pts.append(f"{x:.2f} {y:.2f}")
    return "M" + " L".join(pts) + " Z"


MASK_SHAPES = {
    "círculo": '<circle cx="54" cy="54" r="54"/>',
    "squircle": f'<path d="{squircle_path()}"/>',
    "quadrado arredondado": '<rect width="108" height="108" rx="24"/>',
}


def preview_svg(text: str, small: dict[int, bytes]) -> str:
    """Quadro com o ícone em cada máscara e as miniaturas reais de 16, 32 e 48 px."""
    tile = 280
    gap = 40
    width = gap + 3 * (tile + gap)
    height = 40 + tile + 40 + 80 + 40
    inner = inner_svg(text)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="#061b31"/>',
    ]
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
    for size in ICO_SIZES:
        data = base64.b64encode(small[size]).decode("ascii")
        parts.append(
            f'<image x="{x}" y="{row_y}" width="{size}" height="{size}" '
            f'xlink:href="data:image/png;base64,{data}"/>'
        )
        x += size + gap
    parts.append("</svg>")
    return "".join(parts)


def build(out: pathlib.Path, source: pathlib.Path) -> list[pathlib.Path]:
    require_rsvg()
    text = source.read_text(encoding="utf-8")
    check_source(text)
    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []

    def save(name: str, data: bytes | str) -> pathlib.Path:
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_bytes(data)
        written.append(path)
        return path

    # PNG pelo lado do SVG, nunca desenhado à parte
    pngs = {size: rasterize(text, size) for size in sorted(set(SIZES) | set(ICO_SIZES))}
    for size in SIZES:
        save(f"redemoinho-{size}.png", pngs[size])
    save("favicon-32.png", pngs[32])
    save("favicon.ico", ico_bytes({size: pngs[size] for size in ICO_SIZES}))

    # Ícone adaptativo: fundo, frente e monocromático (só alfa, a cor vem do sistema)
    fg_text = foreground_svg(text)
    save("adaptive-background.svg", background_svg(text))
    save("adaptive-foreground.svg", fg_text)
    save("adaptive-monochrome.svg", fg_text)
    for name in ("adaptive-background", "adaptive-foreground", "adaptive-monochrome"):
        svg = (out / f"{name}.svg").read_text(encoding="utf-8")
        save(f"{name}.png", rasterize(svg, ADAPTIVE_PX))

    # Logo da Waybar: o traço em 64 px, sem o fundo (a barra já tem a cor dela)
    save("waybar/redemoinho.png", rasterize(fg_text, WAYBAR_PX))

    save("preview-masks.png", rasterize(preview_svg(text, pngs), 1200))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--source", type=pathlib.Path, default=DEFAULT_SOURCE)
    args = parser.parse_args(argv)
    files = build(args.out, args.source)
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
