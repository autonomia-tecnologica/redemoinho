"""OpenCode: tema V2 em JSON.

Gerador puro: devolve texto/bytes e não escreve arquivo.
"""
from __future__ import annotations

import json

from .core import mix_hex

OPENCODE_HUES = ("gray", "red", "orange", "yellow", "green", "cyan", "blue", "purple")
OPENCODE_HUE_ALIASES = ("accent", "interactive", "neutral")

# Passos da rampa: no escuro, 100 é o mais claro.
OPENCODE_RAMP = {
    100: 0.62, 200: 0.44, 300: 0.24, 400: 0.0,
    500: 0.14, 600: 0.30, 700: 0.47, 800: 0.64, 900: 0.80,
}


def opencode_hue_anchors(tokens: dict) -> dict[str, str]:
    """Cor central (passo 400) de cada família, derivada dos tokens Luna."""
    palette = tokens["palette"]
    theme = tokens["theme"]["dark"]
    ansi = tokens["terminal"]["ansi"]
    orange = mix_hex(theme["warn"], theme["bad"], 0.42)
    return {
        "gray": palette["steel-soft"],
        "red": theme["bad"],
        "orange": orange,
        "yellow": ansi[11],
        "green": theme["ok"],
        "cyan": ansi[6],
        "blue": palette["blue-bright"],
        "purple": ansi[13],
    }


def opencode_hue_palette(tokens: dict) -> dict[str, dict[str, str] | str]:
    """As oito famílias de hue com os nove passos exigidos pelo tema V2."""
    moon = tokens["palette"]["moon"]
    navy = tokens["palette"]["navy-deep"]
    ramp = OPENCODE_RAMP
    palette: dict[str, dict[str, str]] = {}
    for hue, core in opencode_hue_anchors(tokens).items():
        steps: dict[str, str] = {}
        for step, weight in ramp.items():
            if weight == 0:
                steps[str(step)] = core
            else:
                target = moon if step < 500 else navy
                steps[str(step)] = mix_hex(core, target, weight)
        palette[hue] = steps
    palette.update({
        "accent": "$hue.cyan",
        "interactive": "$hue.cyan",
        "neutral": "$hue.gray",
    })
    return palette


def opencode_tokens(tokens: dict) -> dict:
    """Grupos semânticos do tema V2 para o escuro, com as cores Luna."""
    palette = tokens["palette"]
    theme = tokens["theme"]["dark"]
    ansi = tokens["terminal"]["ansi"]
    text = theme["text"]
    bg = theme["bg"]
    muted = theme["muted"]
    line = theme["line"]
    accent = theme["accent"]
    ok = theme["ok"]
    warn = theme["warn"]
    bad = theme["bad"]
    info = ansi[4]
    link_alt = ansi[6]
    keyword = ansi[13]
    faint = palette["steel"]
    subtle = palette["steel-soft"]
    function = ansi[4]
    variable = ansi[1]
    return {
        "text": {
            "base": text,
            "muted": muted,
            "faint": faint,
            "action": {
                "primary": {
                    "base": accent,
                    "$hovered": text,
                    "$focused": theme["onAccent"],
                    "$selected": theme["onAccent"],
                    "$disabled": muted,
                },
                "secondary": {"base": muted, "$hovered": text},
                "destructive": {"base": bad, "$disabled": muted},
            },
            "formfield": {
                "base": text,
                "$hovered": accent,
                "$focused": accent,
                "$pressed": accent,
                "$disabled": muted,
                "$selected": accent,
            },
            "feedback": {
                "error": {"base": bad},
                "warning": {"base": warn},
                "success": {"base": ok},
                "info": {"base": info},
            },
        },
        "background": {
            "base": bg,
            "raised": {
                "base": theme["surface"],
                "high": theme["hover"],
                "max": theme["active"],
            },
            "action": {
                "primary": {
                    "base": "transparent",
                    "$hovered": theme["hover"],
                    "$focused": accent,
                    "$selected": accent,
                },
                "secondary": {"base": "transparent"},
                "destructive": {"base": bad},
            },
            "formfield": {"base": bg},
            "feedback": {
                "error": {"base": bg},
                "warning": {"base": bg},
                "success": {"base": bg},
                "info": {"base": bg},
            },
        },
        "border": {"base": line},
        "scrollbar": {"base": palette["steel-dark"]},
        "diff": {
            "text": {
                "added": ok,
                "removed": bad,
                "context": muted,
                "hunkHeader": subtle,
            },
            "background": {
                "added": mix_hex(bg, ok, 0.16),
                "removed": mix_hex(bg, bad, 0.16),
                "context": theme["surface"],
            },
            "highlight": {
                "added": mix_hex(ok, text, 0.30),
                "removed": mix_hex(bad, text, 0.30),
            },
            "lineNumber": {
                "text": muted,
                "background": {
                    "added": mix_hex(bg, ok, 0.07),
                    "removed": mix_hex(bg, bad, 0.07),
                },
            },
        },
        "syntax": {
            "comment": muted,
            "keyword": keyword,
            "function": function,
            "variable": variable,
            "string": ok,
            "number": warn,
            "type": accent,
            "operator": link_alt,
            "punctuation": text,
        },
        "markdown": {
            "text": text,
            "heading": accent,
            "link": info,
            "linkText": link_alt,
            "code": ok,
            "blockQuote": warn,
            "emphasis": warn,
            "strong": accent,
            "horizontalRule": muted,
            "listItem": info,
            "listEnumeration": link_alt,
            "image": info,
            "imageText": link_alt,
            "codeBlock": text,
        },
        "@dialog": {
            "background": {
                "base": "$background.raised.base",
                "action": {
                    "primary": {"$hovered": "$background.raised.high"},
                    "secondary": {"$hovered": "$background.raised.high"},
                },
            },
        },
    }


def opencode_theme(tokens: dict) -> str:
    """Tema V2 completo em JSON, no formato de ~/.config/opencode/themes/.

    Só o escuro: o `base` traz os grupos semânticos e o `dark` a paleta de
    hues. Referências `$` seguem o formato do OpenCode e são resolvidas na
    leitura. O texto de um item selecionado/em foco usa `on_accent` sobre o
    destaque `accent`, nunca a mesma cor nos dois.
    """
    categorical = ["accent", "cyan", "green", "orange", "red", "blue", "purple"]
    theme = {
        "$schema": "https://opencode.ai/theme.json",
        "base": {"categorical": categorical, **opencode_tokens(tokens)},
        "dark": {"hue": opencode_hue_palette(tokens)},
    }
    return json.dumps(theme, indent=2, ensure_ascii=False) + "\n"
