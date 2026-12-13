"""Load extension manifests, merge their commands with the core and call one command.

Help and completion use `load_catalog()` and `metadata()` only: these functions read JSON, never
import extension code. The import happens in `run_extension()`, after the dispatcher has chosen the
command, so a broken extension fails only its own call (code 70) and `--help` still exits 0.
"""

from __future__ import annotations

import importlib
import os
import signal
import subprocess
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from redemoinho_cli.ext import api, manifest

DEBUG_ENV = "REDEMOINHO_DEBUG"


@dataclass(frozen=True)
class Command:
    """A command the dispatcher can list: core (entry dict) or extension (manifest + spec)."""

    name: str
    description: str
    subcommands: dict[str, str]
    core: dict | None = None
    extension: manifest.Manifest | None = None
    spec: manifest.CommandSpec | None = None
    complete: dict[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    args: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass
class Catalog:
    """Everything the dispatcher needs: commands by name, warnings and the checkout root."""

    commands: dict[str, Command]
    warnings: list[str] = field(default_factory=list)
    repo: Path = Path(".")


def _core_command(name: str, entry: dict) -> Command:
    return Command(
        name=name,
        description=entry["description"],
        subcommands=dict(entry.get("subcommands", {})),
        core=entry,
        complete=dict(entry.get("complete", {})),
        notes=tuple(entry.get("notes", ())),
        args=dict(entry.get("args", {})),
    )


def load_catalog(core: dict[str, dict], extension_folders: tuple[Path, ...], repo: Path) -> Catalog:
    """Merge the core allowlist with every extension manifest; missing folders are skipped."""
    catalog = Catalog(commands={name: _core_command(name, entry) for name, entry in core.items()},
                      repo=repo)
    for folder in extension_folders:
        if not folder.is_dir():
            continue
        try:
            extension = manifest.load(folder)
        except manifest.ManifestError as error:
            catalog.warnings.append(f"{folder}: extensão ignorada: {error}")
            continue
        clashes = [name for name in extension.commands if name in catalog.commands]
        if clashes:
            catalog.warnings.append(
                f"{folder}: extensão {extension.id} ignorada: comando já existe: "
                + ", ".join(sorted(clashes))
            )
            continue
        for name, spec in extension.commands.items():
            catalog.commands[name] = Command(
                name=name,
                description=spec.description,
                subcommands=dict(spec.subcommands),
                extension=extension,
                spec=spec,
                complete=dict(spec.complete),
                notes=spec.notes,
                args=dict(spec.args),
            )
    return catalog


def metadata(catalog: Catalog) -> dict[str, dict]:
    """Name -> description, subcommands and dynamic candidates (`complete`) for help and completion;
    no extension code is imported."""
    return {
        name: {
            "description": command.description,
            "subcommands": dict(command.subcommands),
            "complete": dict(command.complete),
        }
        for name, command in sorted(catalog.commands.items())
    }


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):
        return False
    return True


def _import(extension: manifest.Manifest, module_name: str):
    """Import a module from the extension root, refusing a module already loaded from elsewhere."""
    loaded = sys.modules.get(module_name)
    if loaded is not None:
        source = getattr(loaded, "__file__", None)
        if source is None or not _inside(Path(source), extension.root):
            raise ImportError(f"{module_name} já está carregado fora da extensão {extension.id}")
        return loaded
    root = str(extension.root)
    if root not in sys.path:
        # Append, never prepend: a module in the extension must not shadow the stdlib for the
        # dispatcher. A name already importable from elsewhere is caught by the `__file__` check.
        sys.path.append(root)
    module = importlib.import_module(module_name)
    source = getattr(module, "__file__", None)
    if source is None or not _inside(Path(source), extension.root):
        raise ImportError(f"{module_name} não veio da extensão {extension.id}")
    return module


def _python(extension: manifest.Manifest, spec: manifest.CommandSpec, repo: Path, argv: list[str]) -> int:
    module_name, _, function_name = (spec.entry or "").partition(":")
    module = _import(extension, module_name)
    function = getattr(module, function_name)
    if not callable(function):
        raise TypeError(f"{function_name} não é chamável")
    context = api.make_context(extension.id, extension.root, repo)
    result = function(context, list(argv))
    if isinstance(result, bool) or not isinstance(result, int):
        raise TypeError("main deve devolver um inteiro")
    return result


def _exec(extension: manifest.Manifest, spec: manifest.CommandSpec, argv: list[str]) -> int:
    if spec.path is None:
        raise RuntimeError("executável não declarado")
    if not os.access(spec.path, os.X_OK):
        raise OSError(f"executável sem permissão: {spec.path}")
    with subprocess.Popen([str(spec.path), *argv], cwd=str(spec.cwd or extension.root)) as child:
        # Ctrl-C reaches the whole process group: the child decides, the dispatcher only waits.
        # Set after the spawn so the child does not inherit an ignored SIGINT.
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            code = child.wait()
        finally:
            signal.signal(signal.SIGINT, previous)
    return code if code >= 0 else 128 - code


def run_extension(catalog: Catalog, name: str, argv: list[str]) -> int:
    """Run one extension command; any failure becomes one message and code 70."""
    command = catalog.commands[name]
    extension, spec = command.extension, command.spec
    if extension is None or spec is None:
        raise ValueError(f"{name} não é uma extensão")
    try:
        if extension.type == "python":
            return _python(extension, spec, catalog.repo, argv)
        return _exec(extension, spec, argv)
    except Exception as error:  # noqa: BLE001 - the process boundary: one command, one message
        if os.environ.get(DEBUG_ENV) == "1":
            traceback.print_exc()
        print(
            f"{api.PROGRAM}: extensão {extension.id}: {name}: {error}",
            file=sys.stderr,
        )
        return api.EXTENSION_FAILURE
