#!/usr/bin/env python3
"""Herdr popup with the repositories named by the workspace config.

Herdr runs the pane command with the plugin directory as cwd. The list comes from the config owner
(`src/worktrees.py`, `configured_repos`); this script has no second config parser. Picking a repo
delegates to `bin/workspace open`, so this plugin starts no agent, sends no input and closes no pane.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("HERDR_PLUGIN_ROOT") or Path(__file__).resolve().parent).resolve()


def workspace_root():
    """Nearest parent with `bin/workspace`; the plugin may be linked from a subfolder."""
    for candidate in (PLUGIN_ROOT, *PLUGIN_ROOT.parents):
        if (candidate / "bin" / "workspace").is_file():
            return candidate
    return PLUGIN_ROOT


WORKSPACE = workspace_root()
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


def _current_cwd(context):
    for key in ("workspace_cwd", "focused_pane_cwd"):
        value = context.get(key)
        if isinstance(value, str) and value.strip():
            return os.path.realpath(os.path.expanduser(value))
    return ""


def _repo_pairs():
    """(path, name) from the config owner; no config or parser is duplicated here."""
    try:
        import worktrees
    except Exception as error:
        raise RuntimeError(t("repos.plugin.workspace_missing", root=str(WORKSPACE))) from error
    return worktrees.configured_repos()


def _resolve(selection, repos):
    """Configured path for a 1-based index, repo name, basename or absolute path; None when absent."""
    value = selection.strip()
    if value.isdigit():
        index = int(value)
        return repos[index - 1][0] if 1 <= index <= len(repos) else None
    target = os.path.realpath(os.path.expanduser(value))
    for path, name in repos:
        if value in (name, os.path.basename(path)) or target == os.path.realpath(path):
            return path
    return None


def _open_repo(path):
    cli = WORKSPACE / "bin" / "workspace"
    if not cli.is_file():
        print(t("repos.plugin.workspace_missing", root=str(WORKSPACE)))
        return 1
    print(t("repos.plugin.open", path=str(path)))
    try:
        result = subprocess.run([str(cli), "open", str(path)], timeout=180)
    except (OSError, subprocess.SubprocessError) as error:
        print(t("repos.plugin.open_failed", path=str(path), code=str(error)))
        return 1
    if result.returncode != 0:
        print(t("repos.plugin.open_failed", path=str(path), code=result.returncode))
        return 1
    return 0


def _prompt(repos):
    while True:
        try:
            answer = input(t("repos.plugin.prompt")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if answer.lower() in ("q", "quit", "sair"):
            return 0
        path = repos[0][0] if not answer else _resolve(answer, repos)
        if path is None:
            print(t("repos.plugin.no_item", value=answer))
            continue
        return _open_repo(path)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        repos = _repo_pairs()
    except RuntimeError as error:
        print(error)
        return 1
    print(t("repos.plugin.title"))
    if not repos:
        print(t("repos.plugin.empty"))
        return 0
    current = _current_cwd(_context())
    for index, (path, name) in enumerate(repos, 1):
        marker = f"  {t('repos.plugin.current')}" if current == os.path.realpath(path) else ""
        print(f"{index:>2}. {name}  {path}{marker}")
    if args:
        path = _resolve(args[0], repos)
        if path is None:
            print(t("repos.plugin.no_item", value=args[0]))
            return 1
        return _open_repo(path)
    if os.environ.get("HERDR_ENV") != "1" or not sys.stdin.isatty():
        return 0
    print(t("repos.plugin.footer"))
    return _prompt(repos)


if __name__ == "__main__":
    sys.exit(main())
