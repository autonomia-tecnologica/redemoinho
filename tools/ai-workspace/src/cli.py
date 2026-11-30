"""Headless `workspace` CLI.

The command is a dispatcher only: config, worktrees, installer, updater and backlog keep their own
owners. Nothing here opens a window, starts an agent or migrates state without being asked.
"""
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import backlog          # noqa: E402
import agents           # noqa: E402
import config_cmd       # noqa: E402
import drift            # noqa: E402
import installer        # noqa: E402
import lib              # noqa: E402
import paths            # noqa: E402
import updater          # noqa: E402
import worktrees        # noqa: E402
from i18n import t      # noqa: E402

PROGRAM = "workspace"
BACKLOG = ROOT / "a lista de pendencias"

LIVE_COMMANDS = ("install", "install-hooks", "update", "doctor", "config", "worktree",
                 "backlog", "env", "command", "migrate")

# Commands of the removed drawing/session layer: they are unknown now, not silently ignored.
REMOVED_COMMANDS = frozenset({
    "open", "dev", "side", "left", "send", "type", "options", "menu", "plugins-sync",
    "stop", "kill", "restart", "reload", "fit", "mview", "view", "status", "repo", "privileged",
})


def version():
    """Repository revision as the project reports it, or `dev` outside a git checkout."""
    try:
        result = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--always"],
                                capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "dev"
    return result.stdout.strip() or "dev"


def help_text():
    return t("cli.help", program=PROGRAM)


def unknown(command):
    print(t("cli.unknown_command", command=command), file=sys.stderr)
    return 2


def is_removed(command):
    return command in REMOVED_COMMANDS or command.startswith("session-") or command.startswith("tab-")


def env_command(rest):
    """Exports for the external session tool; reads only, never runs an agent."""
    profile = rest[0] if rest else ""
    name = profile or lib.default_profile()
    exports = [
        f"WS_PYTHON={shlex.quote(sys.executable)}",
        f"WS_DIR={shlex.quote(str(ROOT))}",
        f"WS_PROFILE={shlex.quote(name)}",
    ]
    try:
        adapter = agents.adapter_for(name)
        config = adapter.prepare(name) if lib.profile_harness(name) == lib.HARNESS_OPENCODE else ""
    except (lib.SettingsError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    if config:
        exports.append(f"OPENCODE_CONFIG={shlex.quote(config)}")
    for line in exports:
        print(f"export {line}")
    return 0


def command_command(rest):
    """The launch line, printed and not executed."""
    profile = rest[0] if rest else ""
    name = profile or lib.default_profile()
    try:
        lib.validate_command(lib.profile_command(name), name)
        print(agents.adapter_for(name).launch(name))
    except lib.SettingsError as error:
        print(error, file=sys.stderr)
        return 2
    return 0


def _backlog_items():
    doc = backlog.document(BACKLOG)
    if doc is None:
        print(t("cli.backlog.missing", path=str(BACKLOG)), file=sys.stderr)
        return None
    return doc["items"]


def _status(item):
    reason = item.get("status_reason") or ""
    return f"{item.get('status', '')}: {reason}" if reason else item.get("status", "")


def backlog_command(rest):
    sub = rest[0] if rest else "list"
    if sub not in ("list", "check", "parallel"):
        print(t("cli.backlog.usage", program=PROGRAM), file=sys.stderr)
        return 2
    items = _backlog_items()
    if items is None:
        return 1
    if sub == "list":
        if not items:
            print(t("cli.backlog.empty"))
            return 0
        for item in backlog.ordered(items):
            print(t("cli.backlog.item", id=item["id"], priority=item.get("priority", ""),
                    status=_status(item), title=item.get("title", "")))
        return 0
    if sub == "parallel":
        ids = backlog.parallel_ids(items)
        print("\n".join(str(i) for i in ids) if ids else t("cli.backlog.parallel_empty"))
        return 0
    issues = 0
    for item in items:
        if item.get("cycle"):
            print(t("cli.backlog.issue.cycle", id=item["id"]))
            issues += 1
        if item.get("typo"):
            print(t("cli.backlog.issue.typo", id=item["id"],
                    deps=", ".join(str(d) for d in item["typo"])))
            issues += 1
        if item.get("cross"):
            print(t("cli.backlog.issue.cross", id=item["id"],
                    deps=", ".join(str(d) for d in item["cross"])))
            issues += 1
    if not issues:
        print(t("cli.backlog.check_ok", count=len(items)))
    return 1 if issues else 0


def install_hooks_command(rest):
    try:
        result = installer.install_claude_hooks()
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(installer.hooks_summary_text(result))
    return 0


def migrate_command(rest):
    try:
        moved = paths.migrate_layout()
        moved += paths.ensure_layout()
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    if moved:
        print(t("cli.migrate.moved", names=", ".join(moved)))
    else:
        print(t("cli.migrate.none", path=str(paths.config_dir())))
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(help_text())
        return 0
    command, rest = args[0], args[1:]
    if command in ("-h", "--help", "help"):
        print(help_text())
        return 0
    if command in ("-V", "--version"):
        print(t("cli.version", program=PROGRAM, version=version()))
        return 0
    if is_removed(command):
        return unknown(command)
    if command == "install":
        return installer.main(rest)
    if command == "install-hooks":
        return install_hooks_command(rest)
    if command == "update":
        return updater.main(rest)
    if command == "doctor":
        return drift.main(rest)
    if command == "config":
        return config_cmd.main(rest)
    if command == "worktree":
        return worktrees.main(rest)
    if command == "backlog":
        return backlog_command(rest)
    if command == "env":
        return env_command(rest)
    if command == "command":
        return command_command(rest)
    if command == "migrate":
        return migrate_command(rest)
    return unknown(command)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
