"""Rofi: tema do launcher e os ícones de ação instalados pelo menu."""
from __future__ import annotations

from .core import BRAND_ROOT, header

# Ícones de interface que o menu do Sway instala na coluna dos apps. A fonte
# continua em brand/ui/ (traço 2, currentColor); aqui só a cor é fixada.
ACTION_ICONS = ("power", "restart", "logout", "lock", "contrast", "reload")


def action_icon(tokens: dict, name: str) -> str:
    """SVG da ação com currentColor trocado pela cor de texto do Waybar.

    O Rofi não pinta SVG, então a cópia instalada carrega a cor do token; o
    arquivo em brand/ui/ continua em currentColor para o portal.
    """
    source = BRAND_ROOT / "ui" / f"{name}.svg"
    text = source.read_text(encoding="utf-8")
    color = tokens["platform"]["waybar"]["text"]
    text = text.replace("currentColor", color)
    return f"{header('<!--', ' -->')}\n{text}"

def rofi_theme(tokens: dict) -> str:
    launcher = tokens["platform"]["launcher"]
    selected = launcher["selected"]
    lines = [
        header("/*"),
        " * Copie para ~/.config/rofi/redemoinho.rasi e use com -theme.",
        " */",
        "",
        "* {",
        f"    bg: {launcher['background']};",
        f"    fg: {launcher['text']};",
        f"    muted: {launcher['muted']};",
        f"    line: {launcher['line']};",
        f"    sel-bg: {selected['background']};",
        f"    sel-fg: {selected['text']};",
        f"    urgent: {launcher['urgent']};",
        f"    font: \"{launcher['font']}\";",
        f"    radius: {launcher['radius']}px;",
        f"    pad: {launcher['padding']}px;",
        "}",
        "",
        "window {",
        f"    transparency: \"{launcher['opacity']}%\";",
        "    background-color: @bg;",
        "    border: 1px;",
        "    border-color: @line;",
        "    border-radius: @radius;",
        "    padding: @pad;",
        f"    width: {launcher['width']}px;",
        "}",
        "",
        "mainbox {",
        "    spacing: 8px;",
        "    background-color: @bg;",
        "}",
        "",
        "inputbar {",
        "    children: [ prompt, entry ];",
        "    spacing: 8px;",
        "    padding: 8px 10px;",
        "    border: 1px;",
        "    border-color: @line;",
        "    border-radius: 6px;",
        "    background-color: @bg;",
        "}",
        "",
        "prompt {",
        "    text-color: @muted;",
        "}",
        "",
        "entry {",
        "    text-color: @fg;",
        "    background-color: @bg;",
        "    placeholder-color: @muted;",
        "    cursor: text;",
        "}",
        "",
        "listview {",
        "    lines: 10;",
        "    spacing: 2px;",
        "    padding: 2px 0 0 0;",
        "    background-color: @bg;",
        "}",
        "",
        "element {",
        "    padding: 6px 8px;",
        "    border-radius: 6px;",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element-text {",
        "    background-color: inherit;",
        "    text-color: inherit;",
        "}",
        "",
        "element-icon {",
        "    background-color: transparent;",
        "}",
        "",
        "textbox {",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element.normal.normal {",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element.alternate.normal {",
        "    background-color: @bg;",
        "    text-color: @fg;",
        "}",
        "",
        "element selected {",
        "    background-color: @sel-bg;",
        "    text-color: @sel-fg;",
        "}",
        "",
        "element.selected.normal {",
        "    background-color: @sel-bg;",
        "    text-color: @sel-fg;",
        "}",
        "",
        "element urgent {",
        "    text-color: @urgent;",
        "}",
        "",
    ]
    return "\n".join(lines)
