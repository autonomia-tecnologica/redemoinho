#!/usr/bin/env python3
"""Herdr popup with the status and diff of the window's worktree.

The pane cwd comes from `HERDR_PLUGIN_CONTEXT_JSON`; the repository is read with `git -C` only.
Every `git` call is read-only (`rev-parse`, `status`, `diff`), with optional locks disabled. This
script does not commit, checkout, reset, push or create/remove a worktree.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("HERDR_PLUGIN_ROOT") or Path(__file__).resolve().parent).resolve()
TIMEOUT = 30


def workspace_root():
    """Nearest parent with `bin/workspace`; the plugin may be linked from a subfolder."""
    for candidate in (PLUGIN_ROOT, *PLUGIN_ROOT.parents):
        if (candidate / "bin" / "workspace").is_file():
            return candidate
    return PLUGIN_ROOT


SRC = workspace_root() / "src"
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


def _target_cwd(argv):
    for value in argv:
        if value and not value.startswith("-"):
            return Path(value).expanduser().resolve()
    context = _context()
    for key in ("workspace_cwd", "focused_pane_cwd"):
        value = context.get(key)
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser().resolve()
    return Path.cwd().resolve()


def _short(text, limit=300):
    return " ".join((text or "").split())[:limit]


def _git(cwd, *args):
    binary = shutil.which("git")
    if not binary:
        return None
    env = dict(os.environ, GIT_PAGER="cat", GIT_OPTIONAL_LOCKS="0", NO_COLOR="1")
    return subprocess.run([binary, "--no-optional-locks", "-C", str(cwd), *args],
                          capture_output=True, text=True, timeout=TIMEOUT, env=env)


def _wait():
    if os.environ.get("HERDR_ENV") != "1" or not sys.stdin.isatty():
        return
    try:
        input(t("diff.plugin.footer"))
    except (EOFError, KeyboardInterrupt):
        print()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    cwd = _target_cwd(args)
    check = _git(cwd, "rev-parse", "--show-toplevel")
    if check is None:
        print(t("diff.plugin.git_missing"))
        return 0
    if check.returncode != 0:
        print(t("diff.plugin.not_repo", path=str(cwd)))
        detail = _short(check.stderr)
        if detail:
            print(detail)
        return 0
    status = _git(cwd, "status", "--short")
    diff = _git(cwd, "diff", "--no-ext-diff", "--no-textconv", "--no-color")
    for run, command in ((status, "status"), (diff, "diff")):
        if run is None:
            print(t("diff.plugin.git_missing"))
            return 0
        if run.returncode != 0:
            print(t("diff.plugin.failed", command=command, error=_short(run.stderr)))
            return 1
    print(t("diff.plugin.title", repo=cwd.name or str(cwd)))
    print(f"{t('diff.plugin.status')}:")
    print(status.stdout.rstrip() or t("diff.plugin.clean"))
    print()
    print(f"{t('diff.plugin.changes')}:")
    print(diff.stdout.rstrip() or t("diff.plugin.clean"))
    _wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
