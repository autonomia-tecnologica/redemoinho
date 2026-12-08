"""VLC: fragmento [qt] do vlcrc com o slider de volume.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import HEX_COLOR, header, hex_rgb

VLC_SLIDER_STOPS = 4


def vlc_slider_colours(tokens: dict) -> str:
    """`qt-slider-colours` do VLC 3: 4 paradas em RGB decimal, `;` entre canais.

    As paradas são as do token `platform.vlc.slider` (0%, 80%−, 80%+ e 100% do
    volume). O VLC espera os três canais em decimal separados por `;`, sem hex.
    """
    stops = tokens["platform"]["vlc"]["slider"]
    if len(stops) != VLC_SLIDER_STOPS:
        raise ValueError(
            f"platform.vlc.slider deve ter {VLC_SLIDER_STOPS} cores "
            f"(achei {len(stops)})"
        )
    channels: list[str] = []
    for stop in stops:
        if not HEX_COLOR.match(stop):
            raise ValueError(f"cor hexadecimal inválida em platform.vlc.slider: {stop}")
        channels.extend(str(channel) for channel in hex_rgb(stop))
    return ";".join(channels)


def vlc_config(tokens: dict) -> str:
    """Fragmento `[qt]` mesclado no vlcrc pelo install_vlc.py.

    O VLC 3 é Qt via plugin GTK3: herda a paleta do sistema, então o gerador só
    desliga a paleta escura própria e pinta o slider de volume. Sem skin `.vlt`.
    """
    lines = [
        header("#"),
        "# Aplicado por apps/brand-generator/desktop/install_vlc.py no vlcrc (~/.config/vlc/vlcrc).",
        "",
        "[qt] # Qt interface",
        "qt-dark-palette=0",
        f"qt-slider-colours={vlc_slider_colours(tokens)}",
        "",
    ]
    return "\n".join(lines)
