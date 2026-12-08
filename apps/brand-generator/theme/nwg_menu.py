"""nwg-menu: CSS do menu de aplicativos do Sway.

O nwg-menu é GTK3 e lê `menu-start.css` do diretório de config dele
(`~/.config/nwg-panel/menu-start.css` no pacote `extra/nwg-menu` 0.1.9).
O gerador só devolve texto; quem instala é o `redemoinho theme`.
"""
from __future__ import annotations

from .core import desktop_size, header, rgba_css, ui_font


def split_font(value: str) -> tuple[str, str]:
    """Separa "Noto Sans 10" em família e tamanho para o CSS do GTK."""
    family, _, size = value.rpartition(" ")
    if not family or not size:
        return value, "10pt"
    return family, size if size.endswith(("pt", "px")) else f"{size}pt"


def nwg_menu_style(tokens: dict) -> str:
    launcher = tokens["platform"]["launcher"]
    selected = launcher["selected"]
    theme = tokens["theme"]["dark"]
    family, size = split_font(ui_font(tokens, desktop_size(tokens, "body")))
    surface = rgba_css(theme["surface"], 0.92)
    lines = [
        header("/*"),
        " * Tema do nwg-menu (menu de aplicativos do Sway).",
        " * Copie para ~/.config/nwg-panel/menu-start.css: o nwg-menu lê o",
        " * arquivo desse diretório, não o de ~/.config/nwg-menu.",
        " */",
        "",
        "window {",
        f"    background-color: {rgba_css(launcher['background'], launcher['opacity'] / 100)};",
        f"    color: {launcher['text']};",
        f'    font-family: "{family}";',
        f"    font-size: {size};",
        "    border: 1px solid " + launcher["line"] + ";",
        f"    border-radius: {launcher['radius']}px;",
        "}",
        "",
        "/* Fundo do -k (clique fora fecha): escurece sem trocar o papel de parede. */",
        "#bcg-window {",
        f"    background-color: {rgba_css(theme['bg'], 0.55)};",
        "}",
        "",
        "list {",
        "    background: none;",
        "    border: none;",
        "}",
        "",
        "list row {",
        f"    border-radius: {launcher['radius'] - 2}px;",
        f"    padding: {launcher['padding'] // 2}px {launcher['padding']}px;",
        "    background: none;",
        "}",
        "",
        "list row:hover,",
        "list row:selected {",
        f"    background-color: {selected['background']};",
        f"    color: {selected['text']};",
        "}",
        "",
        "entry {",
        f"    background-color: {surface};",
        f"    color: {launcher['text']};",
        "    border: 1px solid " + launcher["line"] + ";",
        f"    border-radius: {launcher['radius'] - 2}px;",
        "    padding: 4px 8px;",
        "}",
        "",
        "entry:focus {",
        f"    border-color: {theme['accent']};",
        "}",
        "",
        "button {",
        "    background: none;",
        "    border: none;",
        f"    border-radius: {launcher['radius'] - 2}px;",
        "    padding: 4px;",
        "}",
        "",
        "button:hover {",
        f"    background-color: {rgba_css(selected['background'], 0.65)};",
        "}",
        "",
        "button:active {",
        f"    background-color: {selected['background']};",
        "}",
        "",
        "label {",
        "    color: inherit;",
        "}",
        "",
        "separator {",
        f"    background-color: {launcher['line']};",
        "}",
        "",
    ]
    return "\n".join(lines)
