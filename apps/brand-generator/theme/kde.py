"""KDE/Dolphin: esquema de cores em RGB decimal.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import (
    desktop_size,
    header,
    mono_family,
    rgb_decimal,
    ui_family,
)


def kde_section(title: str, *, background: str, alternate: str, foreground: str,
                muted: str, accent: str, link: str, ok: str, warn: str, bad: str,
                focus: str, hover: str, inactive: dict | None = None) -> list[str]:
    lines = [
        f"[{title}]",
        f"BackgroundNormal={rgb_decimal(background)}",
        f"BackgroundAlternate={rgb_decimal(alternate)}",
        f"ForegroundNormal={rgb_decimal(foreground)}",
        f"ForegroundInactive={rgb_decimal(muted)}",
        f"ForegroundActive={rgb_decimal(accent)}",
        f"ForegroundLink={rgb_decimal(link)}",
        f"ForegroundVisited={rgb_decimal(link)}",
        f"ForegroundNegative={rgb_decimal(bad)}",
        f"ForegroundNeutral={rgb_decimal(warn)}",
        f"ForegroundPositive={rgb_decimal(ok)}",
        f"DecorationFocus={rgb_decimal(focus)}",
        f"DecorationHover={rgb_decimal(hover)}",
    ]
    if inactive:
        lines.extend([
            f"InactiveBackgroundNormal={rgb_decimal(inactive['background'])}",
            f"InactiveBackgroundAlternate={rgb_decimal(inactive['background'])}",
            f"InactiveForegroundNormal={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundInactive={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundActive={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundLink={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundVisited={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundNegative={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundNeutral={rgb_decimal(inactive['foreground'])}",
            f"InactiveForegroundPositive={rgb_decimal(inactive['foreground'])}",
        ])
    return lines


def kde_colors(tokens: dict) -> str:
    k = tokens["platform"]["kde"]["dark"]
    lines = [
        header("#"),
        "",
        "[General]",
        "ColorScheme=Redemoinho",
        "Name=Redemoinho",
        "shadeSortColumn=true",
        "",
    ]
    # Destructive/error is the dull state red of the theme (same as GTK).
    common = dict(
        foreground=k["foreground"], muted=k["muted"], accent=k["focus"], link=k["link"],
        ok=k["ok"], warn=k["warn"], bad=k["bad"], focus=k["focus"], hover=k["hover"],
    )
    lines += kde_section(
        "Colors:Window", background=k["window"]["background"], alternate=k["window"]["alternate"],
        **common,
    )
    lines.append("")
    lines += kde_section(
        "Colors:View", background=k["view"]["background"], alternate=k["view"]["alternate"],
        **common,
    )
    lines.append("")
    lines += kde_section(
        "Colors:Button", background=k["button"]["background"], alternate=k["button"]["alternate"],
        **common,
    )
    lines.append("")
    # A barra de título é uma seção própria no KDE; sem ela o diálogo cai no
    # Header do esquema nativo e aparece cinza.
    lines += kde_section(
        "Colors:Header", background=k["window"]["background"],
        alternate=k["window"]["alternate"], **common,
    )
    lines.append("")
    lines += kde_section(
        "Colors:Header][Inactive", background=k["window"]["background"],
        alternate=k["window"]["alternate"],
        foreground=k["muted"], muted=k["muted"], accent=k["muted"], link=k["muted"],
        ok=k["muted"], warn=k["muted"], bad=k["muted"], focus=k["muted"],
        hover=k["muted"],
    )
    lines.append("")
    selection = k["selection"]
    lines += kde_section(
        "Colors:Selection", background=selection["background"], alternate=selection["background"],
        foreground=selection["foreground"], muted=selection["foreground"], accent=selection["foreground"],
        link=selection["foreground"], ok=selection["foreground"], warn=selection["foreground"],
        bad=selection["foreground"], focus=selection["foreground"], hover=selection["foreground"],
        inactive={
            "background": selection["inactiveBackground"],
            "foreground": selection["inactiveForeground"],
        },
    )
    lines.append("")
    lines += kde_section(
        "Colors:Tooltip", background=k["tooltip"]["background"], alternate=k["tooltip"]["background"],
        foreground=k["tooltip"]["foreground"], muted=k["tooltip"]["foreground"],
        accent=k["tooltip"]["foreground"], link=k["tooltip"]["foreground"],
        ok=k["tooltip"]["foreground"], warn=k["tooltip"]["foreground"], bad=k["tooltip"]["foreground"],
        focus=k["tooltip"]["foreground"], hover=k["tooltip"]["foreground"],
    )
    lines.append("")
    lines += kde_section(
        "Colors:Complementary", background=k["complementary"]["background"],
        alternate=k["complementary"]["background"], foreground=k["complementary"]["foreground"],
        muted=k["complementary"]["foreground"], accent=k["complementary"]["foreground"],
        link=k["complementary"]["foreground"], ok=k["complementary"]["foreground"],
        warn=k["complementary"]["foreground"], bad=k["complementary"]["foreground"],
        focus=k["complementary"]["foreground"], hover=k["complementary"]["foreground"],
    )
    lines.append("")
    return "\n".join(lines)


def _kde_font(family: str, size: int) -> str:
    """Serialização de QFont usada pelo KDE: família, pontos, pixel, hinting, peso..."""
    return f"{family},{size},-1,5,400,0,0,0,0,0,0,0,0,0,0,1,,0,0"


def kde_fonts(tokens: dict) -> str:
    """Trecho de `kdeglobals` com a fonte de UI e a mono na escala de desktop.

    O esquema de cores não carrega fonte; sem este trecho o Dolphin e os
    diálogos KDE ficam no tamanho padrão do sistema, diferente dos apps GTK.
    """
    ui = _kde_font(ui_family(tokens), desktop_size(tokens, "body"))
    small = _kde_font(ui_family(tokens), desktop_size(tokens, "small"))
    title = _kde_font(ui_family(tokens), desktop_size(tokens, "title"))
    mono = _kde_font(mono_family(tokens), desktop_size(tokens, "body"))
    return "\n".join([
        header("#"),
        "",
        "[General]",
        f"font={ui}",
        f"fixed={mono}",
        f"menuFont={ui}",
        f"toolBarFont={ui}",
        f"smallFont={small}",
        f"taskbarFont={ui}",
        "",
        "[WM]",
        f"activeFont={title}",
        "",
    ])
