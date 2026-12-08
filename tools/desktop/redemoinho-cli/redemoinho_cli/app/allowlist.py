"""Allowlist dos comandos: lê e valida `commands.json`. Falha fechada em qualquer entrada suspeita.

Só stdlib e `redemoinho_cli.base`: o dispatcher importa isto no topo, os comandos internos não.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
RESERVED = frozenset({"list"})

CLI_DIR = Path(__file__).resolve().parents[2]          # tools/desktop/redemoinho-cli
ROOT = CLI_DIR.parent.parent.parent                    # raiz do repositório
COMMANDS_FILE = CLI_DIR / "commands.json"


class ConfigError(Exception):
    """`commands.json` ausente, malformado ou fora das regras de segurança."""


def _resolve_relative(raw: str, kind: str) -> Path:
    """Resolve um caminho relativo à raiz e recusa o que escapa dela."""
    if not raw or "\x00" in raw:
        raise ConfigError(f"{kind} vazio ou inválido")
    path = Path(raw)
    if path.is_absolute():
        raise ConfigError(f"{kind} não pode ser absoluto: {raw}")
    if ".." in path.parts:
        raise ConfigError(f"{kind} não pode conter '..': {raw}")
    try:
        resolved = (ROOT / path).resolve()
    except (OSError, RuntimeError) as error:
        raise ConfigError(f"{kind} não pôde ser resolvido: {raw}: {error}") from None
    try:
        resolved.relative_to(ROOT)
    except ValueError:
        raise ConfigError(f"{kind} sai da raiz do repositório: {raw}") from None
    return resolved


def load_commands() -> dict[str, dict]:
    """Lê e valida a allowlist. Falha fechada em qualquer entrada suspeita."""
    try:
        raw = COMMANDS_FILE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"não foi possível ler {COMMANDS_FILE}: {error}") from None
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ConfigError(f"{COMMANDS_FILE} não é JSON válido: {error}") from None

    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ConfigError(f"{COMMANDS_FILE}: schema deve ser 1")
    entries = data.get("commands")
    if not isinstance(entries, dict):
        raise ConfigError(f"{COMMANDS_FILE}: falta o objeto 'commands'")

    commands: dict[str, dict] = {}
    for name, entry in entries.items():
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise ConfigError(f"nome de comando inválido: {name!r}")
        if name in RESERVED:
            raise ConfigError(f"nome de comando reservado: {name}")
        if not isinstance(entry, dict):
            raise ConfigError(f"{name}: entrada deve ser um objeto")

        description = entry.get("description")
        if not isinstance(description, str):
            raise ConfigError(f"{name}: 'description' deve ser texto")

        builtin = entry.get("builtin", False)
        if not isinstance(builtin, bool):
            raise ConfigError(f"{name}: 'builtin' deve ser verdadeiro ou falso")
        subcommands = entry.get("subcommands", {})
        if not isinstance(subcommands, dict) or not all(
            isinstance(key, str) and NAME_RE.match(key) and isinstance(value, str)
            for key, value in subcommands.items()
        ):
            raise ConfigError(f"{name}: 'subcommands' deve mapear nome para descrição")

        folder = entry.get("folder")
        if folder is not None:
            if not isinstance(folder, str) or not NAME_RE.match(folder):
                raise ConfigError(f"{name}: 'folder' deve ser um nome de pasta simples")

        target = None
        if not builtin:
            raw_path = entry.get("path")
            if not isinstance(raw_path, str):
                raise ConfigError(f"{name}: 'path' deve ser texto")
            target = _resolve_relative(raw_path, f"{name}: path")

        fallback = entry.get("fallback")
        if fallback is not None:
            if (
                not isinstance(fallback, list)
                or not fallback
                or not all(isinstance(part, str) and part for part in fallback)
            ):
                raise ConfigError(f"{name}: 'fallback' deve ser uma lista de argumentos")

        cwd = None
        raw_cwd = entry.get("cwd")
        if raw_cwd is not None:
            if not isinstance(raw_cwd, str):
                raise ConfigError(f"{name}: 'cwd' deve ser texto")
            cwd = _resolve_relative(raw_cwd, f"{name}: cwd")

        commands[name] = {
            "description": description,
            "path": target,
            "fallback": fallback,
            "cwd": cwd,
            "builtin": builtin,
            "subcommands": subcommands,
            "folder": folder,
        }
    return commands
