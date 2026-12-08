"""Sway: cores, clientes e o bloco de cores da barra.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import desktop_size, header, ui_font

def sway_colors(tokens: dict) -> str:
    sway = tokens["platform"]["sway"]
    bar = sway["bar"]
    client = sway["client"]
    lines = [
        header("#"),
        "",
        "# Cores, fonte e grade do Redemoinho. Inclua no topo do config do Sway:",
        "#   include ~/.config/sway/redemoinho-colors.conf",
        "",
    ]
    variables = [
        ("bg", sway["background"]),
        ("bar-bg", bar["background"]),
        ("bar-text", bar["text"]),
        ("bar-muted", bar["muted"]),
        ("separator", bar["separator"]),
        ("workspace-focused-bg", bar["focused"]["background"]),
        ("workspace-focused-text", bar["focused"]["text"]),
        ("workspace-active-bg", bar["active"]["background"]),
        ("workspace-active-text", bar["active"]["text"]),
        ("workspace-inactive-bg", bar["inactive"]["background"]),
        ("workspace-inactive-text", bar["inactive"]["text"]),
        ("urgent-bg", bar["urgent"]["background"]),
        ("urgent-text", bar["urgent"]["text"]),
        ("border-focused", client["focused"]["border"]),
        ("border-focused-inactive", client["focusedInactive"]["border"]),
        ("border-unfocused", client["unfocused"]["border"]),
        ("font", ui_font(tokens, desktop_size(tokens, "body"))),
        ("border", sway["border"]),
        ("gaps-inner", sway["gaps"]["inner"]),
        ("gaps-outer", sway["gaps"]["outer"]),
    ]
    for name, value in variables:
        lines.append(f"set $luna-{name} {value}")
    lines.append("")
    lines.append("# client.<estado> <borda> <fundo> <texto> <indicador> <borda do filho>")
    for name, key in (
        ("focused", "focused"),
        ("focused_inactive", "focusedInactive"),
        ("unfocused", "unfocused"),
        ("urgent", "urgent"),
    ):
        state = client[key]
        lines.append(
            f"client.{name} {state['border']} {state['background']} "
            f"{state['text']} {state['indicator']} {state['indicator']}"
        )
    lines.append("")
    lines.append("# Barra (swaybar): cole o bloco de redemoinho-bar-colors.snippet dentro de `bar { }`.")
    return "\n".join(lines)


def sway_bar_snippet(tokens: dict) -> str:
    bar = tokens["platform"]["sway"]["bar"]
    focused = bar["focused"]
    active = bar["active"]
    inactive = bar["inactive"]
    urgent = bar["urgent"]
    binding = bar["binding"]
    lines = [
        header("#"),
        "",
        "colors {",
        f"    background {bar['background']}",
        f"    statusline {bar['text']}",
        f"    separator {bar['separator']}",
        f"    focused_background {focused['background']}",
        f"    focused_statusline {focused['text']}",
        f"    focused_separator {bar['separator']}",
        f"    focused_workspace {focused['background']} {focused['background']} {focused['text']}",
        f"    active_workspace {active['background']} {active['background']} {active['text']}",
        f"    inactive_workspace {inactive['background']} {inactive['background']} {inactive['text']}",
        f"    urgent_workspace {urgent['background']} {urgent['background']} {urgent['text']}",
        f"    binding_mode {binding['background']} {binding['background']} {binding['text']}",
        "}",
        "",
    ]
    return "\n".join(lines)
