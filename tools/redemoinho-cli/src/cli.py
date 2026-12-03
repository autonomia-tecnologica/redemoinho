"""The `redemoinho` built-in commands.

`tools/redemoinho-cli/redemoinho` is the only dispatcher: `commands.json` names the commands and this
module routes the built-in ones. Config, installer, drift, backlog, theme, completion and the statusline
keep their own owners; nothing here opens a window or starts an agent.
"""
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import backlog          # noqa: E402
import completion       # noqa: E402
import config_cmd       # noqa: E402
import deploy_cmd       # noqa: E402
import drift            # noqa: E402
import installer        # noqa: E402
import links            # noqa: E402
import pending          # noqa: E402
import theme_cmd        # noqa: E402
import values_cmd       # noqa: E402
import view3d_cmd       # noqa: E402
from i18n import t      # noqa: E402

PROGRAM = "redemoinho"
BACKLOG_NAME = "BACKLOG.md"
STATUSLINE_SCRIPT = Path("brand", "desktop", "claude-statusline.py")


def version():
    """Repository revision as the project reports it, or `dev` outside a git checkout."""
    try:
        result = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--always"],
                                capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "dev"
    return result.stdout.strip() or "dev"


def repo_root(root=None):
    """The monorepo root: `tools/redemoinho-cli` sits two levels below it."""
    return (ROOT if root is None else Path(root)).resolve().parent.parent


def backlog_path(root=None):
    """The monorepo BACKLOG.md; `root` is the CLI folder, two levels below the repo root."""
    return repo_root(root) / BACKLOG_NAME


def _backlog_items():
    path = backlog_path()
    doc = backlog.document(path)
    if doc is None:
        print(t("cli.backlog.missing", path=str(path)), file=sys.stderr)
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
        if item.get("missing_category"):
            print(t("cli.backlog.issue.missing_category", id=item["id"]))
            issues += 1
        if item.get("missing_description"):
            print(t("cli.backlog.issue.missing_description", id=item["id"]))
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
    print(t("cli.harness.usage", program=PROGRAM), file=sys.stderr)
    return 2


def install_command(rest):
    """Install the CLI itself: the `~/.local/bin/redemoinho` link (and retire the old command names)."""
    if rest not in ([], ["--dry-run"]):
        print(t("cli.install.usage", program=PROGRAM), file=sys.stderr)
        return 2
    code, pending = links.step(apply="--dry-run" not in rest)
    if pending and rest:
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
    "backlog": backlog_command,
    "deploy": deploy_cmd.main,
    "vars": values_cmd.main,
    "set": lambda rest: values_cmd.main(["set", *rest]),
    "get": lambda rest: values_cmd.main(["get", *rest]),
    "unset": lambda rest: values_cmd.main(["unset", *rest]),
    "theme": theme_cmd.main,
    "claude-statusline": statusline_command,
    "completion": completion.main,
    "pending": pending.main,
    "3d": view3d_cmd.main,
}


def run(name, rest):
    """Entry for the dispatcher: `name` is a built-in already validated against commands.json."""
    handler = COMMANDS.get(name)
    if handler is None:
        print(t("cli.unknown_command", command=name), file=sys.stderr)
        return 2
    return handler(rest)
