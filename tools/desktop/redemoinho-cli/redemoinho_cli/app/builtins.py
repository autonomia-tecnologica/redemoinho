"""Comandos internos da `redemoinho`: a tabela de roteamento e o que cada um chama.

O dispatcher (`app/main.py`) importa este módulo só quando um comando interno roda. Config,
instalador, drift, backlog, tema, completion e statusline continuam donos dos seus efeitos; nada
aqui abre janela nem inicia agente.
"""
import runpy
import subprocess
import sys
from pathlib import Path

from redemoinho_cli.base.i18n import t
from redemoinho_cli.features.backlog import command as backlog_cmd

ROOT = Path(__file__).resolve().parents[2]    # tools/desktop/redemoinho-cli
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import ai_env_cmd       # noqa: E402
import completion       # noqa: E402
import config_cmd       # noqa: E402
import decisions_cmd    # noqa: E402
import deploy_cmd       # noqa: E402
import drift            # noqa: E402
import emulation_cmd    # noqa: E402
import installer        # noqa: E402
import links            # noqa: E402
import pii_scan_cmd     # noqa: E402
import secrets_cmd      # noqa: E402
import theme_cmd        # noqa: E402
import values_cmd       # noqa: E402
import waydroid_cmd     # noqa: E402
import web_helper_cmd   # noqa: E402

PROGRAM = "redemoinho"
STATUSLINE_SCRIPT = Path("apps", "brand-generator", "desktop", "claude-statusline.py")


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
        result = installer.install_claude_hooks()
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(installer.hooks_summary_text(result))
    return 0


def hooks_command(rest):
    if rest != ["install"]:
        print(t("cli.hooks.usage", program=PROGRAM), file=sys.stderr)
        return 2
    return install_hooks_command(rest)


def harness_command(rest):
    sub, args = (rest[0], rest[1:]) if rest else ("", [])
    if sub == "install":
        return installer.main(args)
    if sub == "remove":
        return installer.main(["--remove", *args])
    if sub == "update":
        return config_cmd.main(["update", *args])
    if sub == "config" and not args:
        return config_cmd.main([])
    if sub in ai_env_cmd.SUBCOMMANDS:
        return ai_env_cmd.main(sub, args, repo_root(), apply=lambda: config_cmd.update(True))
    print(t("cli.harness.usage", program=PROGRAM), file=sys.stderr)
    return 2


def install_command(rest):
    """Install the CLI itself: the `~/.local/bin/redemoinho` link (and retire the old command names)."""
    if rest not in ([], ["--dry-run"]):
        print(t("cli.install.usage", program=PROGRAM), file=sys.stderr)
        return 2
    code, remaining = links.step(apply="--dry-run" not in rest)
    if remaining and rest:
        print(t("cli.install.dry_run", program=PROGRAM))
    return code


def statusline_command(rest):
    """Run the Claude Code status line from the checkout's brand layer; stdin and stdout pass through."""
    script = repo_root() / STATUSLINE_SCRIPT
    if not script.is_file():
        print(t("cli.statusline.missing", path=str(script)), file=sys.stderr)
        return 1
    sys.argv = [str(script), *rest]
    runpy.run_path(str(script), run_name="__main__")
    return 0


COMMANDS = {
    "install": install_command,
    "harness": harness_command,
    "hooks": hooks_command,
    "doctor": drift.main,
    "backlog": backlog_cmd.main,
    "decisions": decisions_cmd.main,
    "deploy": deploy_cmd.main,
    "emulation": emulation_cmd.main,
    "vars": values_cmd.main,
    "set": lambda rest: values_cmd.main(["set", *rest]),
    "get": lambda rest: values_cmd.main(["get", *rest]),
    "unset": lambda rest: values_cmd.main(["unset", *rest]),
    "theme": theme_cmd.main,
    "claude-statusline": statusline_command,
    "completion": completion.main,
    "web-helper": web_helper_cmd.main,
    "waydroid-helper": waydroid_cmd.main,
    "pii-scan": pii_scan_cmd.main,
    "secrets": secrets_cmd.main,
}


def run(name, rest):
    """Entry for the dispatcher: `name` is a built-in already validated against commands.json."""
    handler = COMMANDS.get(name)
    if handler is None:
        print(t("cli.unknown_command", command=name), file=sys.stderr)
        return 2
    return handler(rest)
