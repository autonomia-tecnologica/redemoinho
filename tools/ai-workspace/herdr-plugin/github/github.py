#!/usr/bin/env python3
"""Herdr popup with the open pull requests and checks of the window's repository.

`gh` is used when it is on `PATH`; without it the popup prints a short hint and exits. Only `gh pr
list` and `gh pr checks` run, both read-only: this script never merges, comments, pushes or changes
a pull request.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("HERDR_PLUGIN_ROOT") or Path(__file__).resolve().parent).resolve()
TIMEOUT = 60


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


def _gh(cwd, *args):
    binary = shutil.which("gh")
    if not binary:
        return None
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_PAGER="cat", PAGER="cat",
               NO_COLOR="1", CLICOLOR="0")
    return subprocess.run([binary, *args], cwd=str(cwd), capture_output=True, text=True,
                          timeout=TIMEOUT, env=env)


def _wait():
    if os.environ.get("HERDR_ENV") != "1" or not sys.stdin.isatty():
        return
    try:
        input(t("github.plugin.footer"))
    except (EOFError, KeyboardInterrupt):
        print()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    cwd = _target_cwd(args)
    pull_requests = _gh(cwd, "pr", "list", "--limit", "10", "--state", "open")
    if pull_requests is None:
        print(t("github.plugin.gh_missing"))
        return 0
    print(t("github.plugin.title", repo=cwd.name or str(cwd)))
    if pull_requests.returncode != 0:
        print(t("github.plugin.failed", command="pr list",
                error=_short(pull_requests.stderr) or _short(pull_requests.stdout)))
        _wait()
        return 0
    if not pull_requests.stdout.strip():
        print(t("github.plugin.empty"))
        _wait()
        return 0
    print(f"{t('github.plugin.pull_requests')}:")
    print(pull_requests.stdout.rstrip())
    checks = _gh(cwd, "pr", "checks")
    print()
    print(f"{t('github.plugin.checks')}:")
    if checks is None:
        print(t("github.plugin.gh_missing"))
    else:
        text = (checks.stdout or "").strip() or (checks.stderr or "").strip()
        print(text or t("github.plugin.no_checks"))
    _wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
