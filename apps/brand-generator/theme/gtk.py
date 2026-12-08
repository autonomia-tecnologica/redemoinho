"""GTK 3/4: settings.ini e o CSS do tema escuro.

Gerador puro: devolve texto/bytes e não escreve arquivo. O CSS comum mora em
`gtk_base` e o que muda por versão em `gtk3`/`gtk4`; aqui ficam a fachada
pública e o `settings.ini`.
"""
from __future__ import annotations

from .core import desktop_size, header, ui_family
from .gtk3 import css_rules as gtk3_rules
from .gtk4 import css_rules as gtk4_rules
from .gtk_base import css_base, css_disabled


def gtk_settings(tokens: dict, version: int) -> str:
    """settings.ini do GTK 3/4: fonte, ícones, cursor e o tema escuro.

    O `gtk-font-name` e o `font-family` do CSS saem do mesmo token, então a
    fonte de UI não fica presa no padrão do toolkit. Ficam de fora o
    `gtk-modules` (resíduo do Breeze) e o `gtk-xft-dpi` (é da máquina).
    """
    family = ui_family(tokens)
    size = desktop_size(tokens, "body")
    lines = [
        header("#"),
        "",
        "[Settings]",
        "gtk-application-prefer-dark-theme=true",
        f"gtk-font-name={family} {size}",
        "gtk-icon-theme-name=Papirus-Dark",
        "gtk-cursor-theme-name=redemoinho-cursors",
        "gtk-cursor-theme-size=24",
        "gtk-decoration-layout=icon:minimize,maximize,close",
        "gtk-enable-animations=true",
        "gtk-sound-theme-name=freedesktop",
        "gtk-theme-name=Adwaita",
    ]
    if version < 4:
        lines += [
            "gtk-button-images=true",
            "gtk-menu-images=true",
            "gtk-toolbar-style=3",
            "gtk-primary-button-warps-slider=true",
            "gtk-cursor-blink=true",
            "gtk-cursor-blink-time=1000",
        ]
    lines.append("")
    return "\n".join(lines)


def gtk_css(tokens: dict, version: int) -> str:
    """CSS do GTK 3/4 no tema Luna, com as cores nomeadas do libadwaita.

    O libadwaita (Ghostty, diálogos do portal) só pinta `*_bg_color`/`*_fg_color`;
    sem elas o widget cai no azul do Adwaita. O GTK3 usa a mesma base e completa
    menu, check/radio, switch, scale, scrollbar, combobox e notebook. O gerador
    não importa Gtk: toda cor e toda medida sai de brand/tokens.json.
    """
    rules = gtk4_rules if version >= 4 else gtk3_rules
    return "\n".join(css_base(tokens, version) + rules(tokens) + css_disabled(version))
