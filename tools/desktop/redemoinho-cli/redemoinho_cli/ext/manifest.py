"""`redemoinho-extension.json`: the declaration of one extension folder.

The manifest is data, never code: the dispatcher, `--help` and completion read it without importing
anything from the extension. `complete` maps a subcommand to the subcommand that lists the
candidates of its argument (`{"start": "lessons"}`): the shell runs that one with stdout piped and
reads `value<TAB>description` lines, so the extension ships no completion code. `install` (api 3) is
a script that `redemoinho install` runs: an extension has no install command of its own. `notes` are
extra lines the CLI prints at the end of the command help. `args` (api 3) describes the arguments of
each subcommand (or of the command, when it has none) for `--help`. `own_help` (api 2) passes the help
arguments to the command. `entry` is `modulo:funcao` (the module
is importable from the extension root); an `exec` extension declares a relative `path` instead.
Unknown keys and unknown capabilities fail closed so a typo does not silently weaken the contract.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from redemoinho_cli.base import help_spec
from redemoinho_cli.base.names import NAME_RE, RESERVED
from redemoinho_cli.ext.api import CAPABILITIES, SUPPORTED_API

MANIFEST_NAME = "redemoinho-extension.json"
MANIFEST_SCHEMA = 1
TYPES = ("python", "exec")
_IDENTIFIER = re.compile(r"^[A-Za-z_]\w*$")
_MODULE = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$")
_TOP_KEYS = {"schema", "id", "api", "type", "capabilities", "commands", "install"}
# What the AI may do with the command (har-209): the triage shows it to the person.
AUTONOMY_LEVELS = ("read", "propose", "approve", "log")
_COMMAND_KEYS = {"description", "subcommands", "complete", "notes", "args", "own_help", "entry", "path", "cwd",
                 "autonomy"}


class ManifestError(Exception):
    """The manifest is missing, malformed or outside the contract; the extension is skipped."""


@dataclass(frozen=True)
class CommandSpec:
    """One command declared by the manifest, ready to be listed or called."""

    name: str
    description: str
    subcommands: dict[str, str]
    entry: str | None = None
    path: Path | None = None
    cwd: Path | None = None
    complete: dict[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    own_help: bool = False
    args: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Manifest:
    """The whole declaration of an extension folder."""

    id: str
    root: Path
    api: int
    type: str
    capabilities: tuple[str, ...]
    commands: dict[str, CommandSpec]
    install: Path | None = None  # run by `redemoinho install` (api 3)


def _relative(root: Path, raw: str, kind: str) -> Path:
    """A path inside the extension folder; absolute paths and `..` are refused."""
    if not raw or "\x00" in raw:
        raise ManifestError(f"{kind} vazio ou inválido")
    path = Path(raw)
    if path.is_absolute():
        raise ManifestError(f"{kind} não pode ser absoluto: {raw}")
    if ".." in path.parts:
        raise ManifestError(f"{kind} não pode conter '..': {raw}")
    try:
        resolved = (root / path).resolve()
        resolved.relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError) as error:
        raise ManifestError(f"{kind} sai da pasta da extensão: {raw}: {error}") from None
    return resolved


def _subcommands(raw: object, name: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict) or not all(
        isinstance(key, str) and NAME_RE.match(key) and isinstance(value, str)
        for key, value in raw.items()
    ):
        raise ManifestError(f"{name}: 'subcommands' deve mapear nome para descrição")
    return dict(raw)


def _help_data(item: dict, name: str, subcommands: dict[str, str], api: int) -> dict:
    """`complete`, `notes` and `args`, validated by their one owner (`base/help_spec.py`)."""
    if "args" in item and api < 3:
        raise ManifestError(f"{name}: 'args' é da api 3")
    try:
        return {
            "complete": help_spec.complete(item.get("complete"), subcommands),
            "notes": help_spec.notes(item.get("notes")),
            "args": help_spec.args(item.get("args"), subcommands),
        }
    except ValueError as error:
        raise ManifestError(f"{name}: {error}") from None


def _own_help(raw: object, name: str, api: int) -> bool:
    """API 2: the command prints its own help instead of the one drawn from the manifest."""
    if raw is None:
        return False
    if api < 2 or not isinstance(raw, bool):
        raise ManifestError(f"{name}: 'own_help' é um booleano da api 2")
    return raw


def _python_command(name: str, raw: dict) -> CommandSpec:
    if "path" in raw or "cwd" in raw:
        raise ManifestError(f"{name}: tipo python não aceita 'path' nem 'cwd'")
    entry = raw.get("entry")
    if not isinstance(entry, str) or ":" not in entry:
        raise ManifestError(f"{name}: 'entry' deve ser 'modulo:funcao'")
    module, _, function = entry.partition(":")
    if not _MODULE.match(module) or not _IDENTIFIER.match(function):
        raise ManifestError(f"{name}: 'entry' inválido: {entry}")
    return CommandSpec(
        name=name,
        description=raw["description"],
        subcommands=_subcommands(raw.get("subcommands"), name),
        entry=entry,
    )


def _exec_command(root: Path, name: str, raw: dict) -> CommandSpec:
    if "entry" in raw:
        raise ManifestError(f"{name}: tipo exec não aceita 'entry'")
    raw_path = raw.get("path")
    if not isinstance(raw_path, str):
        raise ManifestError(f"{name}: tipo exec exige 'path'")
    path = _relative(root, raw_path, f"{name}: path")
    if not path.is_file():
        raise ManifestError(f"{name}: executável não existe: {raw_path}")
    cwd = None
    raw_cwd = raw.get("cwd")
    if raw_cwd is not None:
        if not isinstance(raw_cwd, str):
            raise ManifestError(f"{name}: 'cwd' deve ser texto")
        cwd = _relative(root, raw_cwd, f"{name}: cwd")
        if not cwd.is_dir():
            raise ManifestError(f"{name}: diretório de trabalho não existe: {raw_cwd}")
    return CommandSpec(
        name=name,
        description=raw["description"],
        subcommands=_subcommands(raw.get("subcommands"), name),
        path=path,
        cwd=cwd,
    )


def _commands(root: Path, raw: object, kind: str, api: int) -> dict[str, CommandSpec]:
    if not isinstance(raw, dict) or not raw:
        raise ManifestError("'commands' deve ser um objeto com ao menos um comando")
    commands: dict[str, CommandSpec] = {}
    for name, item in raw.items():
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise ManifestError(f"nome de comando inválido: {name!r}")
        if name in RESERVED:
            raise ManifestError(f"nome de comando reservado: {name}")
        if not isinstance(item, dict):
            raise ManifestError(f"{name}: comando deve ser um objeto")
        unknown = set(item) - _COMMAND_KEYS
        if unknown:
            raise ManifestError(f"{name}: chave desconhecida: {', '.join(sorted(unknown))}")
        if not isinstance(item.get("description"), str):
            raise ManifestError(f"{name}: 'description' deve ser texto")
        if item.get("autonomy", "read") not in AUTONOMY_LEVELS:
            raise ManifestError(f"{name}: 'autonomy' deve ser um de {', '.join(AUTONOMY_LEVELS)}")
        spec = _python_command(name, item) if kind == "python" else _exec_command(root, name, item)
        commands[name] = replace(
            spec,
            **_help_data(item, name, spec.subcommands, api),
            own_help=_own_help(item.get("own_help"), name, api),
        )
    return commands


def _install_step(root: Path, raw: object, api: int) -> Path | None:
    """API 3: the script `redemoinho install` runs for this extension."""
    if raw is None:
        return None
    if api < 3 or not isinstance(raw, str):
        raise ManifestError(f"{MANIFEST_NAME}: 'install' é o caminho de um script, na api 3")
    path = _relative(root, raw, "install")
    if not path.is_file():
        raise ManifestError(f"{MANIFEST_NAME}: script de instalação não existe: {raw}")
    return path


def load(root: Path) -> Manifest:
    """Read and validate `<root>/redemoinho-extension.json`; raise `ManifestError` on anything else."""
    path = root / MANIFEST_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ManifestError(f"{MANIFEST_NAME}: {error}") from None
    if not isinstance(data, dict):
        raise ManifestError(f"{MANIFEST_NAME}: o documento deve ser um objeto")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise ManifestError(f"{MANIFEST_NAME}: chave desconhecida: {', '.join(sorted(unknown))}")

    if data.get("schema") != MANIFEST_SCHEMA:
        raise ManifestError(f"{MANIFEST_NAME}: schema deve ser {MANIFEST_SCHEMA}")
    extension_id = data.get("id")
    if not isinstance(extension_id, str) or not NAME_RE.match(extension_id):
        raise ManifestError(f"{MANIFEST_NAME}: 'id' inválido")
    api = data.get("api")
    if isinstance(api, bool) or not isinstance(api, int) or api not in SUPPORTED_API:
        raise ManifestError(f"{MANIFEST_NAME}: api deve ser um de {', '.join(map(str, SUPPORTED_API))}")
    kind = data.get("type", "python")
    if kind not in TYPES:
        raise ManifestError(f"{MANIFEST_NAME}: 'type' deve ser um de {', '.join(TYPES)}")
    capabilities = data.get("capabilities", [])
    if not isinstance(capabilities, list) or not all(
        isinstance(item, str) and item in CAPABILITIES for item in capabilities
    ):
        raise ManifestError(
            f"{MANIFEST_NAME}: 'capabilities' deve ser uma lista de {', '.join(sorted(CAPABILITIES))}"
        )
    return Manifest(
        id=extension_id,
        root=root,
        api=api,
        type=kind,
        capabilities=tuple(capabilities),
        commands=_commands(root, data.get("commands"), kind, api),
        install=_install_step(root, data.get("install"), api),
    )
