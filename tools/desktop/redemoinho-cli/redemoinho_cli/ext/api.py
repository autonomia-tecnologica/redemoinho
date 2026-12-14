"""Public API of a CLI extension: version, context, paths and output helpers.

An extension is a folder declared in `commands.json` by a `redemoinho-extension.json` manifest.
A `python` extension runs in this process and receives a `Context`; an `exec` extension receives
the same argv in a child process. This module is the only `redemoinho_cli` import an extension
should use (see `docs/tools/redemoinho-cli/target-architecture.md`).
"""

from __future__ import annotations

import json
import os
import sys
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from redemoinho_cli.base import paths, yaml_min
from redemoinho_cli.base.colors import Theme
from redemoinho_cli.base.yaml_min import YamlError, dumps as yaml_dumps, loads as yaml_loads
from redemoinho_cli.core import values as house_values
from redemoinho_cli.core.config import store
from redemoinho_cli.core.values import checkout_root
from redemoinho_cli.ui.web import server as web
from redemoinho_cli.ui.web.server import Page

# 2 adds: Out.err, checkout_root, config_section, house_values, yaml_loads/yaml_dumps/YamlError and
# the `own_help` manifest key. 3 adds: Context.theme, Out.ok/row/heading, painted warn/error and
# the `args` manifest key. 4 adds: Page, serve_page and settings_file. 5 adds: action body and the
# `text` page section. Older manifests keep working.
API_VERSION = 5
SUPPORTED_API = (1, 2, 3, 4, 5)
EXTENSION_FAILURE = 70
PROGRAM = "redemoinho"
CAPABILITIES = frozenset({"loopback-server", "opens-browser"})
LOCALE = "pt-BR"


@dataclass(frozen=True)
class Paths:
    """Where the extension may look: the checkout, the instance and its own state folder."""

    repo: Path
    instance: Path
    state: Path
    root: Path


class Out:
    """User-facing output: one owner for the lines, their colors and the yes/no question.

    Without color (pipe, `NO_COLOR`) every line is the plain text.
    """

    def say(self, message: str = "") -> None:
        print(message)

    def ok(self, message: str) -> None:
        print(f"{Theme(sys.stdout).paint('ok', '✓')} {message}")

    def heading(self, message: str) -> None:
        print(Theme(sys.stdout).paint("heading", message))

    def row(self, label: str, value: str, style: str = "text", width: int = 14) -> None:
        """`label  value` with the label muted and aligned, for summaries."""
        theme = Theme(sys.stdout)
        print(f"  {theme.paint('muted', label.ljust(width))}{theme.paint(style, value)}")

    def warn(self, message: str) -> None:
        print(Theme(sys.stderr).paint("warn", f"{PROGRAM}: {message}"), file=sys.stderr)

    def error(self, message: str) -> None:
        print(Theme(sys.stderr).paint("error", f"{PROGRAM}: {message}"), file=sys.stderr)

    def err(self, message: str = "") -> None:
        """A line on stderr written as given, without the program prefix."""
        print(message, file=sys.stderr)

    def confirm(self, question: str) -> bool:
        answer = input(f"{question} [s/N] ").strip().lower()
        return answer in ("s", "sim", "y", "yes")


@dataclass
class Context:
    """What an extension receives: paths, read-only config, its own texts, output and log."""

    id: str
    paths: Paths
    config: Mapping[str, Any]
    t: Callable[..., str]
    out: Out
    log: Callable[[str], None]
    theme: Theme = field(default_factory=Theme)


def _strings(root: Path) -> dict[str, str]:
    """The extension's own i18n file; an empty map when it ships none."""
    path = root / "i18n" / f"{LOCALE}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: value for key, value in data.items() if isinstance(value, str)}


def _translator(strings: dict[str, str]) -> Callable[..., str]:
    def t(key: str, **kw: Any) -> str:
        template = strings.get(key, key)
        try:
            return template.format(**kw) if kw else template
        except (KeyError, IndexError, ValueError):
            return template

    return t


def extension_config(extension_id: str) -> Mapping[str, Any]:
    """Read-only `extensions.<id>` from the CLI config; `{}` when absent or unreadable."""
    try:
        data = yaml_min.loads(paths.config_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml_min.YamlError):
        return {}
    if not isinstance(data, dict):
        return {}
    section = data.get("extensions")
    if not isinstance(section, dict):
        return {}
    value = section.get(extension_id)
    return value if isinstance(value, dict) else {}


def config_section(name: str) -> Mapping[str, Any]:
    """Read-only top-level section of the CLI config (e.g. `deploy`); `{}` when absent or unreadable."""
    value = store.read_config().get(name)
    return value if isinstance(value, dict) else {}


def settings_file(extension_id: str) -> Path:
    """The settings of this machine for one extension, next to the CLI config."""
    return paths.config_dir() / "ext" / f"{extension_id}.json"


def serve_page(ctx: Context, page: Page, opener: Callable[[str], Any] = webbrowser.open) -> None:
    """Shows a command's page in the default browser until Ctrl+C. Loopback only."""

    def announce(url: str) -> None:
        ctx.out.ok(ctx.t("page.open", url=url))
        ctx.out.say(ctx.t("page.stop"))

    web.serve(page, ctx.paths.repo / "brand" / "dist" / "web" / "tokens.css", announce, opener)


def make_context(extension_id: str, root: Path, repo: Path) -> Context:
    """Build the context for one extension. Its state folder is created by the first write (`log`),
    so a `--dry-run` or a read-only command leaves nothing behind."""
    state = paths.state_dir() / "ext" / extension_id
    out = Out()

    def log(message: str) -> None:
        state.mkdir(parents=True, exist_ok=True)
        os.chmod(state, 0o700)
        with (state / "extension.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{message}\n")

    return Context(
        id=extension_id,
        paths=Paths(repo=repo, instance=repo / "instance", state=state, root=root),
        config=extension_config(extension_id),
        t=_translator(_strings(root)),
        out=out,
        log=log,
        theme=Theme(sys.stdout),
    )
