"""Allowlist dos comandos: lê e valida `commands.json`. Falha fechada em qualquer entrada suspeita.

Só stdlib e `redemoinho_cli.base`: o dispatcher importa isto no topo, os comandos internos não.

Schema 1 é a allowlist só de comandos; schema 2 acrescenta `extensions`, a lista de pastas de
extensão relativa à raiz. Uma pasta ausente (extras não clonado) é pulada pelo loader, não é erro
aqui; o caminho, porém, nunca escapa da raiz.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from redemoinho_cli.base import help_spec
from redemoinho_cli.base.names import NAME_RE, RESERVED

CLI_DIR = Path(__file__).resolve().parents[2]          # tools/desktop/redemoinho-cli
ROOT = CLI_DIR.parent.parent.parent                    # raiz do repositório
COMMANDS_FILE = CLI_DIR / "commands.json"


class ConfigError(Exception):
    """`commands.json` ausente, malformado ou fora das regras de segurança."""


@dataclass(frozen=True)
class Allowlist:
    """Core commands plus the extension folders, both read from `commands.json`."""

    commands: dict[str, dict]
    extensions: tuple[Path, ...]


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


def _read_document() -> dict:
    """The parsed JSON object; fail closed on anything else."""
    try:
        raw = COMMANDS_FILE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"não foi possível ler {COMMANDS_FILE}: {error}") from None
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ConfigError(f"{COMMANDS_FILE} não é JSON válido: {error}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{COMMANDS_FILE}: o documento deve ser um objeto")
    return data


def _commands(entries: object) -> dict[str, dict]:
    """Validated core commands, the same shape the dispatcher consumes."""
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

        try:
            complete = help_spec.complete(entry.get("complete"), subcommands)
            notes = help_spec.notes(entry.get("notes"))
            arguments = help_spec.args(entry.get("args"), subcommands)
        except ValueError as error:
            raise ConfigError(f"{name}: {error}") from None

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
            "complete": complete,
            "notes": notes,
            "args": arguments,
        }
    return commands


def _extensions(raw: object, schema: int) -> tuple[Path, ...]:
    """Validated extension folders; schema 1 has no extensions."""
    if raw is None:
        return ()
    if schema != 2:
        raise ConfigError(f"{COMMANDS_FILE}: 'extensions' exige schema 2")
    if not isinstance(raw, list):
        raise ConfigError(f"{COMMANDS_FILE}: 'extensions' deve ser uma lista")
    folders: list[Path] = []
    for item in raw:
        if not isinstance(item, str):
            raise ConfigError(f"{COMMANDS_FILE}: cada extensão deve ser um caminho em texto")
        folder = _resolve_relative(item, "extension")
        if folder in folders:
            raise ConfigError(f"{COMMANDS_FILE}: extensão repetida: {item}")
        folders.append(folder)
    return tuple(folders)


def load_allowlist() -> Allowlist:
    """Lê e valida a allowlist inteira. Falha fechada em qualquer entrada suspeita."""
    data = _read_document()
    schema = data.get("schema")
    if schema not in (1, 2):
        raise ConfigError(f"{COMMANDS_FILE}: schema deve ser 1 ou 2")
    return Allowlist(
        commands=_commands(data.get("commands")),
        extensions=_extensions(data.get("extensions"), schema),
    )


def load_commands() -> dict[str, dict]:
    """The core commands only; kept for callers that do not know extensions."""
    return load_allowlist().commands
