"""Comandos internos da `redemoinho`: a tabela de roteamento e o que cada um chama.

O dispatcher (`app/main.py`) importa este módulo só quando um comando interno roda. Instalador e completion continuam donos dos seus efeitos; nada
aqui abre janela nem inicia agente.
"""
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.app import allowlist, completion, links
from redemoinho_cli.base.colors import Theme
from redemoinho_cli.base.i18n import t
from redemoinho_cli.ext import manifest
from redemoinho_cli.features.emulation import command as emulation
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
