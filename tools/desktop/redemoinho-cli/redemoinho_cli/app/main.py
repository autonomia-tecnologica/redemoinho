"""Dispatcher da CLI `redemoinho`: valida o nome contra a allowlist e roda o comando.

Ajuda, `list`, `--version` e comandos externos não importam nenhum comando interno. Os internos
(`app/builtins.py`) são importados só quando um deles roda; assim o `--help` não carrega a árvore.
"""

from __future__ import annotations

import os
import subprocess
import sys

from redemoinho_cli.app.allowlist import NAME_RE, ROOT, ConfigError, load_allowlist
from redemoinho_cli.base.colors import Theme

PROGRAM = "redemoinho"


def version() -> str:
    """Revisão do checkout, ou `dev` quando não há repositório Git."""
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "describe", "--tags", "--always"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return "dev"
    if result.returncode != 0:
        return "dev"
    return result.stdout.strip() or "dev"


def _command_lines(commands: dict[str, dict], theme: Theme | None = None) -> list[str]:
    names = sorted(commands)
    if not names:
        return ["  (nenhum comando definido)"]
    width = max(len(name) for name in names)
    paint = theme.paint if theme else (lambda _style, text: text)
    return [
        f"  {paint('command', f'{name:<{width}}')}  {commands[name]['description']}" for name in names
    ]


def help_text(commands: dict[str, dict], theme: Theme | None = None) -> str:
    """The help; with a `theme` that has color, headings and commands are painted (same text)."""
    paint = theme.paint if theme else (lambda _style, text: text)

    def usage(rest: str, note: str) -> str:
        return f"  {paint('command', PROGRAM)}{rest}{note}"

    lines = [
        f"{paint('brand', PROGRAM)}: a CLI única do ambiente (comandos em tools/desktop/redemoinho-cli/commands.json)",
        "",
        paint("heading", "Uso:"),
        usage("                    ", "mostra esta ajuda"),
        usage(" --help | -h        ", "idem"),
        usage(" --version | -V     ", "versão do checkout"),
        usage(" list               ", "lista os comandos permitidos"),
        usage(" <nome> [args...]   ", "executa o comando <nome>"),
        "",
        paint("heading", "Comandos permitidos:"),
    ]
    lines.extend(_command_lines(commands, theme))
    return "\n".join(lines)


def list_text(commands: dict[str, dict], theme: Theme | None = None) -> str:
    return "\n".join(_command_lines(commands, theme))


def show_help(commands: dict[str, dict]) -> None:
    """Banner (only on a terminal) and the help, painted when stdout takes color."""
    from redemoinho_cli.app import banner  # lazy: a piped help never loads it

    if banner.show_in_help(sys.stdout, version()):
        print()
    print(help_text(commands, Theme(sys.stdout)))


def extension_help_text(
    name: str,
    description: str,
    subcommands: dict[str, str],
    theme: Theme | None = None,
    notes: tuple[str, ...] = (),
) -> str:
    """Help of an extension command, from its manifest; the extension draws nothing of its own."""
    paint = theme.paint if theme else (lambda _style, text: text)
    width = max((len(sub) for sub in subcommands), default=0)
    lines = [
        f"{paint('brand', f'{PROGRAM} {name}')}: {description}",
        "",
        paint("heading", "Uso:"),
        f"  {paint('command', f'{PROGRAM} {name}')} <subcomando> [args...]",
        "",
        paint("heading", "Subcomandos:"),
        *(f"  {paint('command', sub.ljust(width))}  {text}" for sub, text in subcommands.items()),
    ]
    if notes:
        lines.extend(["", *(paint("muted", line) for line in notes)])
    return "\n".join(lines)


def show_extension_help(name: str, catalog) -> None:
    from redemoinho_cli.app import banner  # lazy: a piped help never loads it

    spec = catalog.commands[name].spec
    if banner.show_in_help(sys.stdout, version()):
        print()
    theme = Theme(sys.stdout)
    print(extension_help_text(name, spec.description, spec.subcommands, theme, spec.notes))


def unknown(token: str, commands: dict[str, dict], invalid: bool = False) -> int:
    label = "nome de comando inválido" if invalid else "comando desconhecido"
    shown = token if NAME_RE.match(token) else repr(token)
    print(f"{PROGRAM}: {label}: {shown}", file=sys.stderr)
    names = ", ".join(sorted(commands)) or "(nenhum)"
    print(f"Comandos permitidos: {names}", file=sys.stderr)
    return 2


def _exec(argv: list[str]) -> int:
    """Substitui o processo pelo alvo; o exit code do alvo é preservado."""
    try:
        os.execvpe(argv[0], argv, os.environ)
    except OSError as error:
        print(f"{PROGRAM}: falha ao executar {argv[0]}: {error}", file=sys.stderr)
        return 127
    return 127  # inalcançável: execvpe bem-sucedido não retorna


def run_builtin(name: str, rest: list[str]) -> int:
    """Roda um comando interno. O import é feito aqui, só quando o comando roda."""
    try:
        from redemoinho_cli.app import builtins
    except ImportError as error:
        print(f"{PROGRAM}: comando interno indisponível: {error}", file=sys.stderr)
        return 2
    return builtins.run(name, rest)


def run_command(name: str, rest: list[str], catalog) -> int:
    command = catalog.commands[name]
    if command.extension is not None:
        from redemoinho_cli.ext import loader

        return loader.run_extension(catalog, name, rest)

    entry = command.core
    if entry["builtin"]:
        return run_builtin(name, rest)

    cwd = entry["cwd"]
    if cwd is not None:
        if not cwd.is_dir():
            print(f"{PROGRAM}: diretório de trabalho inexistente: {cwd}", file=sys.stderr)
            return 2
        try:
            os.chdir(cwd)
        except OSError as error:
            print(f"{PROGRAM}: falha ao entrar em {cwd}: {error}", file=sys.stderr)
            return 2

    target = entry["path"]
    if target.exists():
        if not target.is_file():
            print(f"{PROGRAM}: alvo não é arquivo: {target}", file=sys.stderr)
            return 2
        if not os.access(target, os.X_OK):
            print(f"{PROGRAM}: alvo não é executável: {target}", file=sys.stderr)
            return 2
        return _exec([str(target), *rest])

    fallback = entry["fallback"]
    if fallback:
        return _exec([*fallback, *rest])

    print(f"{PROGRAM}: comando indisponível, alvo não existe: {target}", file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    try:
        allowlist = load_allowlist()
    except ConfigError as error:
        print(f"{PROGRAM}: {error}", file=sys.stderr)
        return 2

    # The extension loader only reads manifests here: no command code is imported for help/list.
    from redemoinho_cli.ext import loader

    catalog = loader.load_catalog(allowlist.commands, allowlist.extensions, ROOT)
    commands = loader.metadata(catalog)

    if not args:
        show_help(commands)
        return 0

    token = args[0]
    if token in ("--help", "-h"):
        show_help(commands)
        return 0
    if token in ("--version", "-V"):
        print(version())
        return 0
    if token == "list":
        for warning in catalog.warnings:
            print(f"{PROGRAM}: {warning}", file=sys.stderr)
        print(list_text(commands, Theme(sys.stdout)))
        return 0

    if not NAME_RE.match(token):
        return unknown(token, commands, invalid=True)
    if token not in catalog.commands:
        return unknown(token, commands)
    command = catalog.commands[token]
    if (
        command.extension is not None
        and command.spec is not None
        and command.spec.subcommands
        and not command.spec.own_help
        and args[1:] in ([], ["--help"], ["-h"])
    ):
        show_extension_help(token, catalog)  # same banner and look as `redemoinho --help`
        return 0
    return run_command(token, args[1:], catalog)
