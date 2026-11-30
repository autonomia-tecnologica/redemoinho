#!/usr/bin/env python3
"""Herdr popup pane with the open tasks of the window's repository.

Herdr runs pane commands with the plugin directory as cwd, so the repository comes from
`HERDR_PLUGIN_CONTEXT_JSON` (workspace/focused pane cwd). The actual list is `bin/workspace tasks`;
when that binary is unavailable this script imports `src/tasks.py` directly.
"""
import importlib.util
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("HERDR_PLUGIN_ROOT") or Path(__file__).resolve().parent).resolve()
WORKSPACE = PLUGIN_ROOT.parent
SRC = WORKSPACE / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    from i18n import t
except Exception:                       # run outside the workspace: keep the failure readable
    def t(key, **kw):
        return key.format(**kw) if kw else key


def _context():
    raw = os.environ.get("HERDR_PLUGIN_CONTEXT_JSON", "")
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _has_backlog(path):
    path = Path(path)
    return (path / "a lista de pendencias").is_file() or (path / "tools" / "ai-workspace" / "a lista de pendencias").is_file()


def target_repo(argv):
    """Repository: first argument, then the Herdr context, then the current directory when it has one."""
    if argv:
        return Path(argv[0]).expanduser().resolve()
    context = _context()
    for key in ("workspace_cwd", "focused_pane_cwd"):
        value = context.get(key)
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser().resolve()
    cwd = Path.cwd()
    return cwd if _has_backlog(cwd) else None


def _task_module():
    """`src/tasks.py` under a private name, so this file (`tasks.py`) never imports itself."""
    path = SRC / "tasks.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("redemoinho_tasks", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _items(repo, module):
    """Items from `workspace tasks --json`; the in-process reader is the fallback."""
    cli = WORKSPACE / "bin" / "workspace"
    if cli.is_file():
        try:
            result = subprocess.run([sys.executable, str(cli), "tasks", "--json"], cwd=str(repo),
                                    capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                data = json.loads(result.stdout)
                if isinstance(data, list):
                    return data
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if module is not None:
        return module.items(repo)
    raise RuntimeError(t("tasks.plugin.missing", path=str(repo)))


def _render(items, module):
    """The same grouped title+description render; `src/tasks.py` owns it when available."""
    if module is not None:
        return module.render_text(items)
    groups = {}
    for item in items:
        groups.setdefault(item.get("category", ""), []).append(item)
    lines = []
    for category, entries in groups.items():
        if lines:
            lines.append("")
        lines.append(category or t("tasks.list.uncategorized"))
        for item in entries:
            lines.append(t("tasks.list.item", id=item["id"], priority=item.get("priority", ""),
                           status=item.get("status", ""), title=item.get("title", "")))
            if item.get("description"):
                lines.append(t("tasks.list.description", description=item["description"]))
    return "\n".join(lines)


def _line_of(backlog_path, item_id):
    try:
        lines = Path(backlog_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    prefix = f"### {item_id}."
    for number, line in enumerate(lines, 1):
        if line.startswith(prefix):
            return number
    return 0


def _open_item(repo, module, item_id):
    path = Path(module.backlog_path(repo)) if module is not None else None
    if path is None or not path.is_file():
        print(t("tasks.plugin.missing", path=str(repo)))
        return
    editor = os.environ.get("EDITOR") or ""
    if not editor:
        print(t("tasks.plugin.no_editor", path=str(path)))
        return
    line = _line_of(path, item_id)
    subprocess.call([*shlex.split(editor), f"+{line}", str(path)])


def _interactive(repo, items, module):
    by_id = {item["id"]: item for item in items}
    next_id = module.summary(items)["next"] if module is not None else (items[0]["id"] if items else None)
    while True:
        try:
            answer = input(t("tasks.plugin.prompt")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if answer.lower() in ("q", "quit", "sair"):
            return 0
        chosen = next_id if not answer else (int(answer) if answer.isdigit() else None)
        if chosen is None:
            continue
        if chosen not in by_id:
            print(t("tasks.plugin.no_item", id=chosen))
            continue
        _open_item(repo, module, chosen)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    repo = target_repo(args)
    if repo is None:
        print(t("tasks.plugin.no_repo"))
        return 1
    module = _task_module()
    try:
        items = _items(repo, module)
    except (RuntimeError, OSError) as error:
        print(error)
        return 1
    print(t("tasks.plugin.title", repo=repo.name or str(repo)))
    if not items:
        print(t("cli.tasks.empty"))
        return 0
    print(_render(items, module))
    if not sys.stdin.isatty() or os.environ.get("HERDR_ENV") != "1":
        return 0
    print(t("tasks.plugin.footer"))
    return _interactive(repo, items, module)


if __name__ == "__main__":
    sys.exit(main())
