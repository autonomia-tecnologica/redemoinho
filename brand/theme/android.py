"""Android: colors.xml do tema escuro.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

from .core import android_color, header, snake_case

def android_colors(tokens: dict) -> str:
    android = tokens["platform"]["android"]["dark"]
    roles = (
        "bg", "surface", "elevated", "text", "muted", "line", "track", "hover",
        "active", "accent", "onAccent", "primary", "onPrimary", "ok", "warn",
        "bad", "systemBar", "systemBarIcons",
    )
    lines = [
        header("<!--", " -->"),
        "<resources>",
    ]
    for role in roles:
        lines.append(
            f'    <color name="luna_{snake_case(role)}">{android_color(android[role])}</color>'
        )
    lines += [
        "</resources>",
        "",
    ]
    return "\n".join(lines)
