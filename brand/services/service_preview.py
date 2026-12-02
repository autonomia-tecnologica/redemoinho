#!/usr/bin/env python3
"""Prévia dos ícones de serviço: a grade com as miniaturas e o quadro de máscaras.

Recebe a lista já validada (título e texto SVG, com as miniaturas em `thumbs`) e devolve o SVG
da folha. Toda a rasterização fica em `svg_raster`; nada aqui escreve arquivo.
"""
from __future__ import annotations

import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from lib.svg_raster import data_uri, png_nearest_up, rasterize

GRID_SIZE = 96
GRID_COLS = 6
GRID_TILE_W = 210
GRID_TILE_H = 250
GRID_MARGIN = 36
GRID_GAP = 18
THUMBS = (16, 32, 48)
PREVIEW_MASKS = ("círculo", "squircle", "quadrado arredondado")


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


def grid_layout(count: int) -> tuple[int, int, int]:
    rows = math.ceil(count / GRID_COLS)
    width = 2 * GRID_MARGIN + GRID_COLS * GRID_TILE_W + (GRID_COLS - 1) * GRID_GAP
    height = 2 * GRID_MARGIN + rows * GRID_TILE_H + (rows - 1) * GRID_GAP
    return width, height, rows


def grid_svg(icons: list[dict]) -> str:
    """Grade com nome, o ícone em 96 px e as miniaturas reais de 16, 32 e 48 px."""
    width, height, _ = grid_layout(len(icons))
    parts = [svg_open(width, height), f'<rect width="{width}" height="{height}" fill="#061b31"/>']
    for index, icon in enumerate(icons):
        column = index % GRID_COLS
        row = index // GRID_COLS
        x = GRID_MARGIN + column * (GRID_TILE_W + GRID_GAP)
        y = GRID_MARGIN + row * (GRID_TILE_H + GRID_GAP)
        tile = rasterize(icon["text"], GRID_SIZE)
        parts.append(
            f'<image x="{x + (GRID_TILE_W - GRID_SIZE) / 2}" y="{y + 14}" '
            f'width="{GRID_SIZE}" height="{GRID_SIZE}" xlink:href="{data_uri(tile)}"/>'
        )
        parts.append(
            f'<text x="{x + GRID_TILE_W / 2}" y="{y + 141}" fill="#e6f3fa" '
            f'font-family="sans-serif" font-size="20" text-anchor="middle">{icon["label"]}</text>'
        )
        cursor = x + 5
        enlarged = png_nearest_up(icon["thumbs"][16], 4)
        cells = [
            (16, icon["thumbs"][16], "16"),
            (32, icon["thumbs"][32], "32"),
            (48, icon["thumbs"][48], "48"),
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


def mask_tile(icon: dict, name: str, index: int, size: int = 432) -> bytes:
    """O ícone cortado pela máscara, rasterizado no tamanho pedido."""
    icon_png = rasterize(icon["text"], size)
    doc = (
        svg_open(108, 108)
        + f'<defs><clipPath id="mask{index}">{MASK_SHAPES[name]}</clipPath></defs>'
        + f'<g clip-path="url(#mask{index})">'
        + f'<image width="108" height="108" xlink:href="{data_uri(icon_png)}"/></g></svg>'
    )
    return rasterize(doc, size)


def masks_svg(icon: dict) -> str:
    """Quadro com o ícone em cada máscara e as miniaturas reais de 16, 32 e 48 px."""
    tile = 280
    gap = 40
    width = gap + 3 * (tile + gap)
    height = 40 + tile + 40 + 80 + 40
    parts = [svg_open(width, height), f'<rect width="{width}" height="{height}" fill="#061b31"/>']
    for index, name in enumerate(PREVIEW_MASKS):
        x = gap + index * (tile + gap)
        parts.append(
            f'<image x="{x}" y="40" width="{tile}" height="{tile}" '
            f'xlink:href="{data_uri(mask_tile(icon, name, index))}"/>'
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
            f'xlink:href="{data_uri(icon["thumbs"][size])}"/>'
        )
        x += size + gap
    parts.append("</svg>")
    return "".join(parts)
