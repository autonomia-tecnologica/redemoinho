"""CSS exclusivo do GTK3: menu de contexto `menu`/`menuitem` e widgets nativos."""
from __future__ import annotations

from .core import rgba_css


def css_rules(tokens: dict) -> list[str]:
    """Regras que só existem no GTK3 (o GTK4 trocou o menu por popover.menu)."""
    radius = tokens["radius"]
    control = radius["control"]
    card = radius["card"]
    shadow = rgba_css(tokens["palette"]["navy-deep"], 0.32)
    return [
        "/* GTK3: o menu de contexto é `menu`/`menuitem`. */",
        "menu {",
        "    background-color: @popover_bg_color;",
        "    color: @popover_fg_color;",
        "    border: 1px solid @borders;",
        f"    border-radius: {card}px;",
        f"    box-shadow: 0 1px 2px {shadow};",
        "    background-image: none;",
        "}",
        "",
        "menuitem {",
        "    background-color: transparent;",
        "    color: @popover_fg_color;",
        "    padding: 3px 8px;",
        "    min-height: 0;",
        "    background-image: none;",
        "}",
        "",
        "menuitem:hover {",
        "    background-color: @accent_bg_color;",
        "    color: @accent_fg_color;",
        "    background-image: none;",
        "}",
        "",
        "menuitem:disabled {",
        "    color: @luna_muted;",
        "}",
        "",
        "menuitem accelerator {",
        "    color: @luna_muted;",
        "}",
        "",
        "menuitem:hover accelerator {",
        "    color: @accent_fg_color;",
        "}",
        "",
        "menu separator {",
        "    background-color: @borders;",
        "    min-height: 1px;",
        "}",
        "",
        "/* Cabeçalho de coluna do treeview (abas do pavucontrol e afins). */",
        "treeview header button {",
        "    background-color: @theme_base_color;",
        "    color: @theme_fg_color;",
        "    border: 1px solid @borders;",
        "    padding: 4px 6px;",
        "}",
        "",
        "scale marks {",
        "    color: @luna_muted;",
        "}",
        "",
        "scale value {",
        "    color: @theme_fg_color;",
        "}",
        "",
    ]
