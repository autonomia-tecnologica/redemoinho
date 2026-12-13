"""Comandos internos da `redemoinho`: a tabela de roteamento e o que cada um chama.

O dispatcher (`app/main.py`) importa este módulo só quando um comando interno roda. Config,
instalador, drift, backlog, completion continuam donos dos seus efeitos; nada
aqui abre janela nem inicia agente.
"""
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.app import allowlist, completion
from redemoinho_cli.base.colors import Theme
from redemoinho_cli.base.i18n import t
from redemoinho_cli.ext import manifest
from redemoinho_cli.features.backlog import command as backlog_cmd
from redemoinho_cli.features.decisions import command as decisions_cmd
from redemoinho_cli.features.doctor import command as doctor
from redemoinho_cli.features.emulation import command as emulation
from redemoinho_cli.features.harness import ai_env_command, assistant, links
from redemoinho_cli.features.harness import hooks as claude_hooks
from redemoinho_cli.features.harness import update as harness_update
from redemoinho_cli.features.logo import command as logo
from redemoinho_cli.features.pii_scan import command as pii_scan
from redemoinho_cli.features.secrets import command as secrets
from redemoinho_cli.features.waydroid import command as waydroid
from redemoinho_cli.features.web_helper import command as web_helper

ROOT = Path(__file__).resolve().parents[2]    # tools/desktop/redemoinho-cli
PROGRAM = "redemoinho"


def version():
    """Repository revision as the project reports it, or `dev` outside a git checkout."""
    try:
        result = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--always"],
                                capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "dev"
    return result.stdout.strip() or "dev"


def repo_root(root=None):
    """The monorepo root: `tools/desktop/redemoinho-cli` sits three levels below it."""
    return (ROOT if root is None else Path(root)).resolve().parent.parent.parent


def backlog_path(root=None):
    """The monorepo JSONL backlog; `root` is the CLI folder, three levels below the repo root."""
    return repo_root(root) / "backlog" / "backlog.jsonl"


def install_hooks_command(rest):
    try:
        result = claude_hooks.install_claude_hooks()
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(claude_hooks.hooks_summary_text(result))
    return 0


def hooks_command(rest):
    if rest != ["install"]:
        print(t("cli.hooks.usage", program=PROGRAM), file=sys.stderr)
        return 2
    return install_hooks_command(rest)


def harness_command(rest):
    sub, args = (rest[0], rest[1:]) if rest else ("", [])
    if sub == "install":
        return assistant.main(args)
    if sub == "remove":
        return assistant.main(["--remove", *args])
    if sub == "update":
        return harness_update.main(["update", *args])
    if sub == "config" and not args:
        return harness_update.main([])
    if sub in ai_env_command.SUBCOMMANDS:
        return ai_env_command.main(sub, args, repo_root(), apply=lambda: harness_update.update(True))
    print(t("cli.harness.usage", program=PROGRAM), file=sys.stderr)
    return 2


def install_command(rest):
    """Install the CLI itself: the `~/.local/bin/redemoinho` link (and retire the old command names)."""
    if rest not in ([], ["--dry-run"]):
        print(t("cli.install.usage", program=PROGRAM), file=sys.stderr)
        return 2
    dry = "--dry-run" in rest
    code, remaining = links.step(apply=not dry)
    failed = extension_installs(dry)
    if remaining and dry:
        print(t("cli.install.dry_run", program=PROGRAM))
    return code or failed


def extension_installs(dry: bool) -> int:
    """Run the `install` script of each extension that declares one; one failure does not stop the rest."""
    folders = allowlist.load_allowlist().extensions
    failed = 0
    for folder in folders:
        try:
            extension = manifest.load(folder)
        except manifest.ManifestError as error:
            print(t("cli.install.broken", name=folder.name, reason=str(error)), file=sys.stderr)
            failed = 1
            continue
        if extension.install is None:
            continue
        print(t("cli.install.step", name=extension.id), flush=True)
        if dry:
            continue
        if subprocess.run([str(extension.install)], check=False).returncode != 0:
            print(t("cli.install.failed", name=extension.id), file=sys.stderr)
            failed = 1
    return failed


def logo_command(rest):
    """`redemoinho logo`: the animated swirl until `q` or Ctrl+C."""
    if rest:
        print(t("cli.logo.usage", program=PROGRAM), file=sys.stderr)
        return 2
    from redemoinho_cli.app import banner  # lazy, as in the help
    theme, revision = Theme(sys.stdout), version()
    if not (sys.stdin.isatty() and banner.utf8(sys.stdout) and banner.can_animate(sys.stdout, theme)):
        banner.show(sys.stdout, revision)
        return 0
    logo.run(sys.stdout, sys.stdin, banner.sweep(theme, revision), banner.render(theme, revision),
             banner.FRAME_DELAY)
    return 0


COMMANDS = {
    "install": install_command,
    "logo": logo_command,
    "harness": harness_command,
    "hooks": hooks_command,
    "doctor": doctor.main,
    "backlog": backlog_cmd.main,
    "decisions": decisions_cmd.main,
    "emulation": emulation.main,
    "completion": completion.main,
    "web-helper": web_helper.main,
    "waydroid-helper": waydroid.main,
    "pii-scan": pii_scan.main,
    "secrets": secrets.main,
}


def run(name, rest):
    """Entry for the dispatcher: `name` is a built-in already validated against commands.json."""
    handler = COMMANDS.get(name)
    if handler is None:
        print(t("cli.unknown_command", command=name), file=sys.stderr)
        return 2
    return handler(rest)
