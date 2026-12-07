"""Qt sem Plasma/KDE: paleta e config do qt6ct geradas dos tokens.

O `qgtk3` lê o tema GTK3 pelo nome, e no Sway o `gtk-theme-name` do
`settings.ini` não chega ao plugin; forçar `GTK_THEME` mudaria todos os apps
GTK. O caminho escolhido é o qt6ct: uma paleta Qt6 completa (QPalette) e o
`qt6ct.conf` que a seleciona com o estilo Fusion. Os apps KDE (Okular,
Kdenlive) continuam lendo o esquema `Redemoinho.colors` pelo KColorScheme.

Gerador puro: devolve texto e não escreve arquivo.
"""
from __future__ import annotations

from .core import desktop_size, header, mono_family, ui_family

# Ordem fixa de `QPalette::ColorRole` no Qt6. A última posição é o Accent
# (Qt >= 6.6); o qt6ct preenche as demais a partir da Highlight se faltar.
# Light/Midlight/Dark/Mid vêm do próprio esquema KDE para não inventar cor.
ROLES = (
    "window_text",        # WindowText
    "button",             # Button
    "light",              # Light
    "midlight",           # Midlight
    "dark",               # Dark
    "mid",                # Mid
    "text",               # Text
    "bright_text",        # BrightText
    "button_text",        # ButtonText
    "base",               # Base
    "window",             # Window
    "shadow",             # Shadow
    "highlight",          # Highlight
    "highlighted_text",   # HighlightedText
    "link",               # Link
    "visited_link",       # LinkVisited
    "alternate_base",     # AlternateBase
    "default",            # NoRole/Default
    "tooltip_base",       # ToolTipBase
    "tooltip_text",       # ToolTipText
    "placeholder_text",   # PlaceholderText
    "accent",             # Accent (Qt >= 6.6)
)


def _qt_color(value: str) -> str:
    """Token `#rrggbb` -> `#aarrggbb` opaco, formato do qt6ct."""
    return "#ff" + value.lstrip("#")


def _palette(tokens: dict, *, disabled: bool = False) -> list[str]:
    kde = tokens["platform"]["kde"]["dark"]
    selection = kde["selection"]
    fg = kde["muted"] if disabled else kde["foreground"]
    highlight = selection["inactiveBackground"] if disabled else selection["background"]
    return [
        fg,
        kde["button"]["background"],
        kde["button"]["alternate"],
        kde["button"]["alternate"],
        kde["view"]["background"],
        kde["window"]["alternate"],
        fg,
        selection["foreground"],
        fg,
        kde["view"]["background"],
        kde["window"]["background"],
        tokens["palette"]["navy-deep"],
        highlight,
        selection["foreground"],
        kde["link"],
        kde["focus"],
        kde["view"]["alternate"],
        kde["window"]["background"],
        kde["tooltip"]["background"],
        kde["tooltip"]["foreground"],
        kde["muted"],
        kde["focus"],
    ]


def qt6ct_colors(tokens: dict) -> str:
    """Arquivo `~/.config/qt6ct/colors/redemoinho.conf` (QPalette completa)."""
    active = _palette(tokens)
    inactive = _palette(tokens)
    inactive[0] = inactive[6] = inactive[8] = tokens["platform"]["kde"]["dark"]["muted"]
    disabled = _palette(tokens, disabled=True)
    lines = [
        header("#"),
        "",
        "[ColorScheme]",
        "active_colors=" + ", ".join(_qt_color(color) for color in active),
        "inactive_colors=" + ", ".join(_qt_color(color) for color in inactive),
        "disabled_colors=" + ", ".join(_qt_color(color) for color in disabled),
    ]
    return "\n".join(lines) + "\n"


def qt6ct_config(tokens: dict) -> str:
    """Arquivo `~/.config/qt6ct/qt6ct.conf`: Fusion + a paleta do token.

    O caminho usa `~`, que o qt6ct resolve para a home; assim o gerador não
    depende de `$HOME`. `custom_palette=true` é o que faz o qt6ct trocar a
    paleta do estilo pela do esquema de cores.
    """
    ui = (f"{ui_family(tokens)},{desktop_size(tokens, 'body')},"
          "-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0")
    mono = (f"{mono_family(tokens)},{desktop_size(tokens, 'body')},"
            "-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0")
    return "\n".join([
        header("#"),
        "",
        "[Appearance]",
        "style=Fusion",
        "color_scheme_path=~/.config/qt6ct/colors/redemoinho.conf",
        "custom_palette=true",
        "",
        "[Fonts]",
        f'general="{ui}"',
        f'fixed="{mono}"',
    ]) + "\n"
