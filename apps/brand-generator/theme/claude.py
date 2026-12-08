"""Claude Code: tema custom em JSON.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

import json

from .core import mix_hex

def claude_theme(tokens: dict) -> str:
    """Tema custom do Claude Code (`~/.claude/themes/redemoinho.json`).

    O `base` é o preset escuro e os `overrides` cobrem texto, estado, entrada,
    diff, medidor de uso e cores dos subagentes com os tokens Luna.
    """
    theme = tokens["theme"]["dark"]
    palette = tokens["palette"]
    ansi = tokens["terminal"]["ansi"]
    bg = theme["bg"]
    orange = mix_hex(theme["warn"], theme["bad"], 0.42)
    pink = mix_hex(theme["bad"], palette["moon"], 0.35)
    warning_shimmer = mix_hex(theme["warn"], palette["moon"], 0.35)
    subagents = {
        "red": theme["bad"],
        "blue": ansi[4],
        "green": theme["ok"],
        "yellow": ansi[11],
        "purple": ansi[13],
        "orange": orange,
        "pink": pink,
        "cyan": ansi[6],
    }
    overrides = {
        # Texto e acento
        "claude": theme["accent"],
        "text": theme["text"],
        "inverseText": theme["onAccent"],
        "inactive": theme["muted"],
        "subtle": palette["steel-deep"],
        "suggestion": palette["blue-bright"],
        "permission": theme["accent"],
        "remember": ansi[6],
        # Estado
        "success": theme["ok"],
        "error": theme["bad"],
        "warning": theme["warn"],
        "merged": ansi[13],
        # Entrada e modos
        "promptBorder": palette["steel-dark"],
        "planMode": theme["accent"],
        "autoAccept": theme["ok"],
        "bashBorder": theme["warn"],
        "ide": ansi[6],
        "fastMode": theme["warn"],
        "effortUltra": ansi[13],
        # Diff
        "diffAdded": mix_hex(bg, theme["ok"], 0.22),
        "diffRemoved": mix_hex(bg, theme["bad"], 0.22),
        "diffAddedDimmed": mix_hex(bg, theme["ok"], 0.10),
        "diffRemovedDimmed": mix_hex(bg, theme["bad"], 0.10),
        "diffAddedWord": mix_hex(bg, theme["ok"], 0.38),
        "diffRemovedWord": mix_hex(bg, theme["bad"], 0.38),
        # Mensagens e seleção
        "userMessageBackground": theme["surface"],
        "userMessageBackgroundHover": theme["hover"],
        "bashMessageBackgroundColor": mix_hex(bg, palette["teal"], 0.20),
        "memoryBackgroundColor": mix_hex(bg, theme["primary"], 0.22),
        "selectionBg": theme["accent"],
        "composerSidebarBackground": mix_hex(bg, theme["surface"], 0.55),
        # Medidor de uso e rótulos
        "rate_limit_fill": theme["accent"],
        "rate_limit_empty": theme["track"],
        "briefLabelYou": ansi[4],
        "briefLabelClaude": theme["accent"],
        # Shimmer dos indicadores
        "claudeShimmer": palette["moon"],
        "warningShimmer": warning_shimmer,
        "permissionShimmer": palette["moon"],
        "promptBorderShimmer": theme["accent"],
        "inactiveShimmer": palette["steel-soft"],
        "fastModeShimmer": warning_shimmer,
    }
    for hue, color in subagents.items():
        overrides[f"{hue}_FOR_SUBAGENTS_ONLY"] = color
    data = {"name": "Redemoinho", "base": "dark", "overrides": overrides}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
