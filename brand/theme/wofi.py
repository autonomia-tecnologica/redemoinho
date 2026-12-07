"""Wofi: CSS do launcher do Sway.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import desktop_size, header, rgba_css, ui_family

def wofi_style(tokens: dict) -> str:
    launcher = tokens["platform"]["launcher"]
    selected = launcher["selected"]
    opacity = launcher["opacity"] / 100
    lines = [
        header("/*"),
        " * Copie para ~/.config/wofi/style.css.",
        " */",
        "",
        "window {",
        f"    background-color: {rgba_css(launcher['background'], opacity)};",
        f"    border: 1px solid {launcher['line']};",
        f"    border-radius: {launcher['radius']}px;",
        f"    padding: {launcher['padding']}px;",
        f"    color: {launcher['text']};",
        f'    font-family: "{ui_family(tokens)}";',
        f"    font-size: {desktop_size(tokens, 'body')}pt;",
        "}",
        "",
        "#input {",
        f"    background-color: {launcher['background']};",
        f"    color: {launcher['text']};",
        f"    border: 1px solid {launcher['line']};",
        f"    border-radius: {launcher['radius']}px;",
        "    padding: 8px 10px;",
        "    margin-bottom: 8px;",
        "}",
        "",
        "#input:focus {",
        f"    border-color: {selected['background']};",
        "}",
        "",
        "#input::placeholder {",
        f"    color: {launcher['muted']};",
        "}",
        "",
        "#entry {",
        "    padding: 8px 12px;",
        "    border-radius: 8px;",
        f"    color: {launcher['text']};",
        "}",
        "",
        "#entry:hover {",
        f"    background-color: {launcher['selected']['background']};",
        f"    color: {launcher['selected']['text']};",
        "}",
        "",
        "#entry:selected, #text:selected {",
        f"    background-color: {selected['background']};",
        f"    color: {selected['text']};",
        "}",
        "",
        "#entry.urgent {",
        f"    color: {launcher['urgent']};",
        "}",
        "",
    ]
    return "\n".join(lines)
