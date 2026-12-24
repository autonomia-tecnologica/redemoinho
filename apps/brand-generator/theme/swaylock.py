"""Swaylock: tela de bloqueio do Sway com os tokens da marca.

Gerador puro: devolve texto e não escreve arquivo.
"""
from __future__ import annotations

from .core import desktop_size, header, pt_to_px, ui_family


def swaylock_config(tokens: dict) -> str:
    theme = tokens["theme"]["dark"]
    background = tokens["wallpaper"]["background"]
    lines = [
        header("#"),
        "",
        "# Tela de bloqueio. Copie para ~/.config/swaylock/config.",
        "# O fundo é o navy do papel de parede, o anel de digitação é o acento e a",
        "# senha errada usa o vermelho suave com a palavra.",
        f"color={background}",
        f"font={ui_family(tokens)}",
        f"font-size={pt_to_px(desktop_size(tokens, 'body'))}",
        f"key-hl-color={theme['accent']}",
        f"bs-hl-color={theme['accent']}",
        f"caps-lock-key-hl-color={theme['warn']}",
        f"caps-lock-bs-hl-color={theme['warn']}",
        f"separator-color={theme['line']}",
        f"ring-color={theme['accent']}",
        f"ring-ver-color={theme['accent']}",
        f"ring-clear-color={theme['muted']}",
        f"ring-wrong-color={theme['bad']}",
        f"ring-caps-lock-color={theme['warn']}",
        f"inside-color={theme['surface']}",
        f"inside-ver-color={theme['surface']}",
        f"inside-clear-color={theme['surface']}",
        f"inside-wrong-color={theme['surface']}",
        f"inside-caps-lock-color={theme['surface']}",
        f"line-color={theme['line']}",
        f"line-ver-color={theme['accent']}",
        f"line-clear-color={theme['line']}",
        f"line-wrong-color={theme['bad']}",
        f"line-caps-lock-color={theme['warn']}",
        f"text-color={theme['text']}",
        f"text-ver-color={theme['text']}",
        f"text-clear-color={theme['muted']}",
        f"text-wrong-color={theme['bad']}",
        f"text-caps-lock-color={theme['warn']}",
        "",
    ]
    return "\n".join(lines)
