#!/usr/bin/env python3
"""Gera o papel de parede de desktop da identidade Luna (Redemoinho).

Campo navy-deep com halo radial suave entre navy-deep e navy, e a espiral do
símbolo centralizada, só o traço em glow a 8% (6–10%), sem texto. Escreve
redemoinho-3840x2160.png e redemoinho-1920x1080.png em brand/dist/wallpapers/
(fora do git). Usa a biblioteca padrão, rsvg-convert e ImageMagick.

Uso:
    python3 apps/brand-generator/desktop/make_wallpaper.py [--out DIR] [--opacity 0.08]
    python3 apps/brand-generator/desktop/make_wallpaper.py --check
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

CODE_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE_ROOT))

from paths import BRAND_ROOT  # noqa: E402

DEFAULT_TOKENS = BRAND_ROOT / "tokens.json"
DEFAULT_SOURCE = BRAND_ROOT / "redemoinho.svg"
DEFAULT_OUT = BRAND_ROOT / "dist" / "wallpapers"

SIZES = ((3840, 2160), (1920, 1080))
DEFAULT_OPACITY = 0.08
OPACITY_RANGE = (0.06, 0.10)
STROKE_WIDTH = 7  # igual ao símbolo, em unidades do viewBox 108
HALO_STOPS = ((0, 1.0), (55, 0.55), (100, 0.0))

REQUIRED = ('viewBox="0 0 108 108"',)
FORBIDDEN = ("<text", "<filter", "<image", "<script", "<foreignObject")


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

def require_tools() -> None:
    if shutil.which("rsvg-convert") is None:
        raise SystemExit("rsvg-convert não encontrado (pacote librsvg)")
    if image_tool() is None:
        raise SystemExit("ImageMagick não encontrado (magick ou convert)")


def image_tool() -> str | None:
    """`magick` (IM7) ou `convert` (IM6), o que existir."""
    return shutil.which("magick") or shutil.which("convert")


def load_tokens(path: pathlib.Path = DEFAULT_TOKENS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_source(text: str) -> None:
    """Recusa o SVG que sai da grade: sem texto, filtro, imagem ou script."""
    for token in REQUIRED:
        if token not in text:
            raise ValueError(f"SVG sem {token}")
    for token in FORBIDDEN:
        if token in text:
            raise ValueError(f"SVG com {token}: o símbolo é só path e rect")
    if len(re.findall(r"<path\b", text)) != 2:
        raise ValueError("SVG precisa dos dois braços da espiral (dois paths)")


def spiral_paths(text: str) -> list[str]:
    paths = re.findall(r'<path\b[^>]*\bd="([^"]+)"', text)
    if len(paths) != 2:
        raise ValueError(f"esperava dois braços da espiral, achei {len(paths)}")
    return paths


def validate_opacity(value: float) -> float:
    """A identidade pede o traço entre 6% e 10%."""
    low, high = OPACITY_RANGE
    if not low <= value <= high:
        raise ValueError(
            f"opacidade {value:g} fora da faixa {low:g}–{high:g} da identidade"
        )
    return value


def default_opacity(tokens: dict) -> float:
    value = float(tokens.get("wallpaper", {}).get("strokeOpacity", DEFAULT_OPACITY))
    return validate_opacity(value)


# --------------------------------------------------------------------------- #
# SVG das camadas
# --------------------------------------------------------------------------- #

def background_svg(tokens: dict, width: int, height: int) -> str:
    """Campo navy-deep com halo radial suave entre navy-deep e navy."""
    palette = tokens["palette"]
    field = palette["navy-deep"]
    navy = palette["navy"]
    halo = tokens["wallpaper"]["halo"]
    center_x = width / 2
    center_y = height / 2
    radius = min(width, height) * halo["radius"]
    stops = "".join(
        f'      <stop offset="{offset}%" stop-color="{navy}" stop-opacity="{opacity:g}"/>\n'
        for offset, opacity in HALO_STOPS
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
        "  <defs>\n"
        '    <radialGradient id="redemoinho-halo" cx="50%" cy="50%" r="50%">\n'
        f"{stops}"
        "    </radialGradient>\n"
        "  </defs>\n"
        f'  <rect width="{width}" height="{height}" fill="{field}"/>\n'
        f'  <circle cx="{center_x:g}" cy="{center_y:g}" r="{radius:g}" '
        'fill="url(#redemoinho-halo)"/>\n'
        "</svg>\n"
    )


def spiral_svg(tokens: dict, width: int, height: int, paths: list[str],
               opacity: float) -> str:
    """Só o traço da espiral, centralizado e em glow, fundo transparente."""
    wall = tokens["wallpaper"]
    stroke = tokens["palette"]["glow"]
    scale = min(width, height) * wall["spiralScale"] / 108
    center_x = width / 2
    center_y = height / 2
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'  <g transform="translate({center_x:g} {center_y:g}) scale({scale:.4f}) '
        'translate(-54 -54)" fill="none" '
        f'stroke="{stroke}" stroke-width="{STROKE_WIDTH}" stroke-linecap="round" '
        f'stroke-linejoin="round" opacity="{opacity:g}">',
    ]
    for path in paths:
        lines.append(f'    <path d="{path}"/>')
    lines += ["  </g>", "</svg>", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Rasterização e composição
# --------------------------------------------------------------------------- #

def rasterize(svg_text: str, width: int, height: int) -> bytes:
    """PNG do SVG no tamanho exato, com alfa quando o fundo é transparente."""
    require_tools()
    with tempfile.TemporaryDirectory() as tmp:
        source = pathlib.Path(tmp, "layer.svg")
        source.write_text(svg_text, encoding="utf-8")
        proc = subprocess.run(
            ["rsvg-convert", "-w", str(width), "-h", str(height), str(source)],
            capture_output=True,
            check=False,
        )
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert falhou: {proc.stderr.decode(errors='replace')}")
    return proc.stdout


def compose(background: bytes, foreground: bytes) -> bytes:
    """Sobrepõe a espiral (alfa) no campo navy e devolve um PNG determinístico."""
    tool = image_tool()
    if tool is None:
        raise SystemExit("ImageMagick não encontrado (magick ou convert)")
    with tempfile.TemporaryDirectory() as tmp:
        bg = pathlib.Path(tmp, "background.png")
        fg = pathlib.Path(tmp, "spiral.png")
        bg.write_bytes(background)
        fg.write_bytes(foreground)
        proc = subprocess.run(
            [
                tool, str(bg), str(fg),
                "-compose", "over", "-composite",
                # sem data/tIME no PNG: duas gerações saem byte a byte iguais
                "-define", "png:exclude-chunks=date,time",
                "+set", "date:create", "+set", "date:modify", "+set", "date:timestamp",
                "PNG24:-",
            ],
            capture_output=True,
            check=False,
        )
    if proc.returncode != 0:
        raise RuntimeError(f"{pathlib.Path(tool).name} falhou: "
                           f"{proc.stderr.decode(errors='replace')}")
    return proc.stdout


# --------------------------------------------------------------------------- #
# Montagem, --check e CLI
# --------------------------------------------------------------------------- #

def build(out: pathlib.Path = DEFAULT_OUT, tokens_path: pathlib.Path = DEFAULT_TOKENS,
          source: pathlib.Path = DEFAULT_SOURCE,
          opacity: float | None = None) -> list[pathlib.Path]:
    require_tools()
    tokens = load_tokens(tokens_path)
    text = source.read_text(encoding="utf-8")
    check_source(text)
    paths = spiral_paths(text)
    stroke_opacity = default_opacity(tokens) if opacity is None else validate_opacity(opacity)
    out.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []
    for width, height in SIZES:
        background = rasterize(background_svg(tokens, width, height), width, height)
        spiral = rasterize(spiral_svg(tokens, width, height, paths, stroke_opacity),
                           width, height)
        path = out / f"redemoinho-{width}x{height}.png"
        path.write_bytes(compose(background, spiral))
        written.append(path)
    return written


def check(out: pathlib.Path = DEFAULT_OUT, tokens_path: pathlib.Path = DEFAULT_TOKENS,
          source: pathlib.Path = DEFAULT_SOURCE,
          opacity: float | None = None) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)
        files = build(tmpdir, tokens_path, source, opacity)
        problems: list[str] = []
        for path in files:
            target = out / path.name
            if not target.exists():
                problems.append(f"falta: {target.name}")
            elif target.read_bytes() != path.read_bytes():
                problems.append(f"difere: {target.name}")
    if problems:
        print(f"papéis de parede desatualizados em {out}:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("rode: python3 apps/brand-generator/desktop/make_wallpaper.py", file=sys.stderr)
        return 1
    print(f"{len(files)} arquivos conferem em {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT,
                        help="pasta de saída (padrão: brand/dist/wallpapers)")
    parser.add_argument("--tokens", type=pathlib.Path, default=DEFAULT_TOKENS,
                        help="tokens.json de origem")
    parser.add_argument("--source", type=pathlib.Path, default=DEFAULT_SOURCE,
                        help="SVG do símbolo")
    parser.add_argument("--opacity", type=float, default=None,
                        help="opacidade do traço, entre 0.06 e 0.10 (padrão: tokens)")
    parser.add_argument("--check", action="store_true",
                        help="falha se a saída estiver ausente ou velha")
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out, args.tokens, args.source, args.opacity)
    files = build(args.out, args.tokens, args.source, args.opacity)
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
