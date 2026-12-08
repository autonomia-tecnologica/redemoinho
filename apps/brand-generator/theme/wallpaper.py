"""Papel de parede: SVG retrato a partir da espiral.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import header

def wallpaper_svg(tokens: dict, width: int, height: int, paths: list[str]) -> str:
    wall = tokens["wallpaper"]
    halo = wall["halo"]
    center_x = width / 2
    center_y = height / 2
    halo_radius = min(width, height) * halo["radius"]
    scale = min(width, height) * wall["spiralScale"] / 108
    lines = [
        header("<!--", " -->"),
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        "  <defs>",
        '    <radialGradient id="luna-halo" cx="50%" cy="50%" r="50%">',
        f'      <stop offset="0%" stop-color="{halo["color"]}" stop-opacity="{halo["opacity"]}"/>',
        f'      <stop offset="55%" stop-color="{halo["color"]}" stop-opacity="{halo["opacity"] * 0.4:g}"/>',
        f'      <stop offset="100%" stop-color="{wall["background"]}" stop-opacity="0"/>',
        "    </radialGradient>",
        "  </defs>",
        f'  <rect width="{width}" height="{height}" fill="{wall["background"]}"/>',
        f'  <circle cx="{center_x:g}" cy="{center_y:g}" r="{halo_radius:g}" fill="url(#luna-halo)"/>',
        f'  <g transform="translate({center_x:g} {center_y:g}) scale({scale:.4f}) '
        'translate(-54 -54)" fill="none" '
        f'stroke="{wall["stroke"]}" stroke-width="7" stroke-linecap="round" '
        f'stroke-linejoin="round" opacity="{wall["strokeOpacity"]}">',
    ]
    for path in paths:
        lines.append(f'    <path d="{path}"/>')
    lines += [
        "  </g>",
        "</svg>",
        "",
    ]
    return "\n".join(lines)
