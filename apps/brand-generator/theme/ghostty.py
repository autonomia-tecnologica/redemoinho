"""Ghostty: paleta ANSI, cursor, seleção e fonte.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import font_families, header

def ghostty_theme(tokens: dict) -> str:
    term = tokens["terminal"]
    font = term["font"]
    lines = [
        header("#"),
        "",
        f"background = {term['bg']}",
        f"foreground = {term['fg']}",
        f"cursor-color = {term['cursor']}",
        f"cursor-text = {term['cursorText']}",
        f"selection-background = {term['selection']}",
        f"selection-foreground = {term['selectionText']}",
        "",
        "# Fonte única: Hack Nerd Font Mono, com Noto Sans Mono como fallback.",
    ]
    for name in font_families(font["family"]):
        lines.append(f"font-family = {name}")
    lines += [
        f"font-size = {font['size']}",
        "window-padding-x = 12",
        "window-padding-y = 10",
        "window-theme = dark",
        "",
        "# ANSI 0-15 (mesma ordem do DESIGN.md)",
    ]
    for index, color in enumerate(term["ansi"]):
        lines.append(f"palette = {index}={color}")
    lines.append("")
    return "\n".join(lines)
