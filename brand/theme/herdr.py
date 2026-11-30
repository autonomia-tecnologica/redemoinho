"""Herdr: fragmento [theme] mesclado no config.toml.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import header

HERDR_ROLES = (
    "accent", "panel_bg", "sidebar_bg", "active_row_bg", "selection_bg",
    "surface0", "surface1", "surface_dim", "overlay0", "overlay1", "text",
    "subtext0", "green", "yellow", "red", "blue", "teal", "mauve", "peach",
)


def herdr_palette(tokens: dict) -> dict[str, str]:
    """Papéis do Herdr a partir dos tokens Luna (só escuro)."""
    theme = tokens["theme"]["dark"]
    term = tokens["terminal"]
    roles = {
        "accent": theme["accent"],
        "panel_bg": theme["surface"],
        "sidebar_bg": theme["bg"],
        "active_row_bg": theme["active"],
        "selection_bg": theme["primary"],
        "surface0": theme["surface"],
        "surface1": theme["track"],
        "surface_dim": theme["hover"],
        "overlay0": theme["line"],
        "overlay1": theme["muted"],
        "text": theme["text"],
        "subtext0": theme["muted"],
        "green": theme["ok"],
        "yellow": theme["warn"],
        "red": theme["bad"],
        "blue": term["ansi"][4],
        "teal": term["ansi"][6],
        "mauve": term["ansi"][13],
        "peach": term["ansi"][11],
    }
    return {role: roles[role].lower() for role in HERDR_ROLES}


def herdr_theme(tokens: dict) -> str:
    """Fragmento TOML mesclado em ~/.config/herdr/config.toml pelo install_herdr.py.

    Só o tema escuro (superfície padrão da marca); sem tabela clara. Não mexe em
    `[ui]`: o merge preserva o resto do config.
    """
    dark = herdr_palette(tokens)
    lines = [
        header("#"),
        "# Aplicado por brand/install_herdr.py; recarregue com `herdr server reload-config`.",
        "",
        "[theme]",
        'name = "catppuccin"',
        "",
    ]
    for title, roles in (
        ("theme.custom", dark),
        ("theme.custom.dark", dark),
    ):
        lines.append(f"[{title}]")
        for role in HERDR_ROLES:
            lines.append(f'{role} = "{roles[role]}"')
        lines.append("")
    return "\n".join(lines)
