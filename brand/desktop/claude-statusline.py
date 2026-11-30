#!/usr/bin/env python3
"""Status line do Claude Code no visual Redemoinho/Luna.

Lê o JSON de sessão do stdin e imprime uma linha só: modelo, repositório,
branch e uso do contexto. Só usa a biblioteca padrão e ANSI truecolor; se
qualquer campo faltar (ou o JSON vier quebrado), ainda imprime uma linha.

Instalado por redemoinho-theme em ~/.local/bin/redemoinho-claude-statusline.
As cores abaixo são as mesmas de brand/tokens.json (o script fica sozinho em
~/.local/bin, por isso repete os hex da paleta).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

# Paleta Luna usada no status line (espelha brand/tokens.json).
GLOW = "#8fd0f0"
MOON = "#e6f3fa"
STEEL = "#5b7c93"
MUTED = "#94aebf"
TEAL = "#7fd1d9"
OK = "#4ade80"
WARN = "#fbbf24"
BAD = "#f87171"

RESET = "\x1b[0m"
CONTEXT_WARN = 70
CONTEXT_BAD = 90


def truecolor(value: str) -> str:
    """Sequência ANSI truecolor de primeiro plano para um hex #rrggbb."""
    raw = value.lstrip("#")
    red, green, blue = (int(raw[index:index + 2], 16) for index in (0, 2, 4))
    return f"\x1b[38;2;{red};{green};{blue}m"


def paint(value: str, color: str, bold: bool = False) -> str:
    weight = "\x1b[1m" if bold else ""
    return f"{weight}{truecolor(color)}{value}{RESET}"


def read_payload() -> dict:
    """Lê o JSON do stdin; devolve {} em qualquer entrada inválida."""
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def field(data: dict, *path: str):
    """Acessa um caminho aninhado sem estourar quando falta um nível."""
    current = data
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
        if current is None:
            return None
    return current


def first_text(*values) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def base_name(value) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    return os.path.basename(value.rstrip("/")) or value.rstrip("/")


def git_branch(cwd: str) -> str:
    if not cwd or not os.path.isdir(cwd):
        return ""
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "branch", "--show-current"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def context_percent(data: dict):
    """Porcentagem usada do contexto, ou None quando ainda não há dado."""
    value = field(data, "context_window", "used_percentage")
    if isinstance(value, bool):
        value = None
    if isinstance(value, (int, float)):
        return max(0, min(100, round(float(value))))
    if isinstance(value, str):
        try:
            return max(0, min(100, round(float(value))))
        except ValueError:
            pass
    usage = field(data, "context_window", "current_usage")
    size = field(data, "context_window", "context_window_size")
    if isinstance(usage, dict) and isinstance(size, (int, float)) and size > 0:
        keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        used = sum(usage.get(key, 0) for key in keys if isinstance(usage.get(key), (int, float)))
        return max(0, min(100, round(used * 100 / size)))
    return None


def build_line(data: dict) -> str:
    model = first_text(
        field(data, "model", "display_name"),
        field(data, "model", "id"),
    ) or "claude"
    cwd = first_text(
        field(data, "workspace", "current_dir"),
        field(data, "cwd"),
        os.getcwd(),
    )
    repo = first_text(
        field(data, "workspace", "repo", "name"),
        base_name(field(data, "workspace", "project_dir")),
        base_name(cwd),
    ) or "—"
    branch = first_text(
        field(data, "worktree", "branch"),
        git_branch(cwd),
    )
    percent = context_percent(data)

    separator = paint("·", STEEL)
    parts = [
        paint("◉", GLOW),
        paint(model, MOON, bold=True),
        separator,
        paint(repo, GLOW),
    ]
    if branch:
        parts += [separator, paint(branch, TEAL)]
    if percent is None:
        parts += [separator, paint("ctx", MUTED), paint("—", MUTED)]
    else:
        tone = BAD if percent >= CONTEXT_BAD else WARN if percent >= CONTEXT_WARN else OK
        parts += [separator, paint("ctx", MUTED), paint(f"{percent}%", tone, bold=True)]
    return " ".join(parts)


def main() -> int:
    try:
        line = build_line(read_payload())
    except Exception:  # nunca derrubar o Claude Code por causa do status line
        line = paint("◉", GLOW) + " " + paint("Redemoinho", MOON)
    sys.stdout.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
