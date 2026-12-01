#!/usr/bin/env python3
"""Herdr popup with the window's pull requests, checks, commit and push.

Without arguments the popup is read-only: it runs `gh pr list` and `gh pr checks`. The explicit
`commit` and `push` subcommands let the session finish its work without an interactive passphrase:
git runs with `GIT_TERMINAL_PROMPT=0` and ssh with `BatchMode=yes` and `SSH_ASKPASS_REQUIRE=never`.
The key comes from `HERDR_GIT_SSH_KEY` or, when present, `~/.ssh/agent_ed25519`, which the person
authorizes on GitHub. This script reads no secret, keeps no credential, never forces a push and
starts no server or socket.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("HERDR_PLUGIN_ROOT") or Path(__file__).resolve().parent).resolve()
TIMEOUT = 60
PUSH_TIMEOUT = 300
KEY_ENV = "HERDR_GIT_SSH_KEY"
DEFAULT_KEY = Path("~/.ssh/agent_ed25519")
REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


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


def _context_cwd():
    context = _context()
    for key in ("workspace_cwd", "focused_pane_cwd"):
        value = context.get(key)
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser().resolve()
    return Path.cwd().resolve()


def _target_cwd(argv):
    """Popup mode: the first positional argument is the repo, then the pane context, then cwd."""
    for value in argv:
        if value and not value.startswith("-"):
            return Path(value).expanduser().resolve()
    return _context_cwd()


def _option_value(argv, name):
    for index, value in enumerate(argv):
        if value == name and index + 1 < len(argv):
            return argv[index + 1]
        if value.startswith(f"{name}="):
            return value.split("=", 1)[1]
    return None


def _action_cwd(argv):
    raw = _option_value(argv, "--cwd")
    if raw:
        return Path(raw).expanduser().resolve()
    return _context_cwd()


def _short(text, limit=300):
    return " ".join((text or "").split())[:limit]


def _ssh_key():
    """(path, missing) for the configured agent or deploy key; no key is not an error."""
    raw = os.environ.get(KEY_ENV, "").strip()
    if raw:
        path = Path(raw).expanduser()
        return (path, None) if path.is_file() else (None, path)
    default = DEFAULT_KEY.expanduser()
    return (default, None) if default.is_file() else (None, None)


def _ssh_command(key):
    parts = ["ssh", "-o", "BatchMode=yes"]
    if key is not None:
        parts.extend(["-i", str(key), "-o", "IdentitiesOnly=yes"])
    return " ".join(shlex.quote(part) for part in parts)


def _git_env(key):
    env = dict(os.environ, GIT_PAGER="cat", GIT_TERMINAL_PROMPT="0", NO_COLOR="1",
               GIT_SSH_COMMAND=_ssh_command(key), SSH_ASKPASS_REQUIRE="never")
    askpass = shutil.which("true")
    if askpass:
        env["GIT_ASKPASS"] = askpass      # empty answer, never a GUI prompt
    return env


def _git(cwd, *args, key=None, timeout=TIMEOUT):
    binary = shutil.which("git")
    if not binary:
        return None
    return subprocess.run([binary, "-C", str(cwd), *args], capture_output=True, text=True,
                          timeout=timeout, env=_git_env(key))


def _failure(run):
    detail = _short(run.stderr) or _short(run.stdout)
    return detail or f"exit {run.returncode}"


def _wait():
    if os.environ.get("HERDR_ENV") != "1" or not sys.stdin.isatty():
        return
    try:
        input(t("github.plugin.footer"))
    except (EOFError, KeyboardInterrupt):
        print()


def _gh(cwd, *args):
    binary = shutil.which("gh")
    if not binary:
        return None
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_PAGER="cat", PAGER="cat",
               NO_COLOR="1", CLICOLOR="0")
    return subprocess.run([binary, *args], cwd=str(cwd), capture_output=True, text=True,
                          timeout=TIMEOUT, env=env)


def _parse_commit(argv):
    """(message, paths, dry_run, error_key) from `commit` arguments; repeated -m adds paragraphs."""
    messages = []
    paths = []
    dry_run = False
    index = 0
    while index < len(argv):
        value = argv[index]
        if value in ("-m", "--message"):
            if index + 1 >= len(argv):
                return None, None, None, "github.plugin.message_required"
            messages.append(argv[index + 1])
            index += 2
        elif value.startswith("--message="):
            messages.append(value.split("=", 1)[1])
            index += 1
        elif value == "--dry-run":
            dry_run = True
            index += 1
        elif value == "--cwd":
            index += 2
        elif value.startswith("--cwd="):
            index += 1
        elif value == "--":
            paths.extend(argv[index + 1:])
            break
        elif value.startswith("-"):
            return None, None, None, "github.plugin.usage"
        else:
            paths.append(value)
            index += 1
    message = "\n\n".join(messages)
    if not message.strip():
        return None, None, None, "github.plugin.message_required"
    return message, paths, dry_run, None


def _parse_push(argv):
    """(remote, dry_run, error_key) from `push` arguments; only one positional remote."""
    remote = "origin"
    positional = []
    dry_run = False
    index = 0
    while index < len(argv):
        value = argv[index]
        if value == "--dry-run":
            dry_run = True
            index += 1
        elif value == "--cwd":
            index += 2
        elif value.startswith("--cwd="):
            index += 1
        elif value.startswith("-"):
            return None, None, "github.plugin.usage"
        else:
            positional.append(value)
            index += 1
    if len(positional) > 1:
        return None, None, "github.plugin.usage"
    if positional:
        remote = positional[0]
    if not REMOTE_RE.match(remote):
        return None, None, "github.plugin.usage"
    return remote, dry_run, None


def _check_repo(cwd):
    """True when `cwd` is inside a git repository; prints the reason otherwise."""
    check = _git(cwd, "rev-parse", "--show-toplevel")
    if check is None:
        print(t("github.plugin.git_missing"))
        return False
    if check.returncode != 0:
        print(t("github.plugin.not_repo", path=str(cwd)))
        detail = _short(check.stderr)
        if detail:
            print(detail)
        return False
    return True


def _commit(cwd, argv):
    message, paths, dry_run, error = _parse_commit(argv)
    if error:
        print(t(error))
        print(t("github.plugin.usage"))
        return 2
    if not _check_repo(cwd):
        return 1
    if dry_run:
        if paths:
            print(t("github.plugin.add_dry_run", path=str(cwd), paths=" ".join(paths)))
        print(t("github.plugin.commit_dry_run", path=str(cwd), message=message))
        return 0
    if paths:
        add = _git(cwd, "add", "-A", "--", *paths)
        if add is None:
            print(t("github.plugin.git_missing"))
            return 1
        if add.returncode != 0:
            print(t("github.plugin.add_failed", error=_failure(add)))
            return 1
    run = _git(cwd, "commit", "-m", message)
    if run is None:
        print(t("github.plugin.git_missing"))
        return 1
    if run.returncode != 0:
        detail = _failure(run)
        if "nothing to commit" in detail or "nada para commitar" in detail:
            print(t("github.plugin.nothing_to_commit"))
        else:
            print(t("github.plugin.commit_failed", error=detail))
        return 1
    head = _git(cwd, "rev-parse", "--short", "HEAD")
    commit = _short(head.stdout, 40) if head is not None and head.returncode == 0 else ""
    print(t("github.plugin.commit_ok", repo=cwd.name or str(cwd), commit=commit or "?"))
    return 0


def _push(cwd, argv):
    remote, dry_run, error = _parse_push(argv)
    if error:
        print(t(error))
        print(t("github.plugin.usage"))
        return 2
    key, missing = _ssh_key()
    if missing is not None:
        print(t("github.plugin.key_missing", path=str(missing)))
        return 1
    if not _check_repo(cwd):
        return 1
    branch_run = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    if branch_run is None:
        print(t("github.plugin.git_missing"))
        return 1
    branch = branch_run.stdout.strip()
    if branch_run.returncode != 0 or branch == "HEAD" or not BRANCH_RE.match(branch):
        print(t("github.plugin.branch_failed", error=_failure(branch_run)))
        return 1
    refspec = f"HEAD:refs/heads/{branch}"
    if dry_run:
        print(t("github.plugin.push_dry_run", path=str(cwd), remote=remote, branch=branch))
        return 0
    run = _git(cwd, "push", remote, refspec, key=key, timeout=PUSH_TIMEOUT)
    if run is None:
        print(t("github.plugin.git_missing"))
        return 1
    if run.returncode != 0:
        print(t("github.plugin.push_failed", error=_failure(run)))
        return 1
    print(t("github.plugin.push_ok", remote=remote, branch=branch))
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("commit", "push"):
        cwd = _action_cwd(args[1:])
        if args[0] == "commit":
            return _commit(cwd, args[1:])
        return _push(cwd, args[1:])
    if args and args[0] in ("-h", "--help", "help"):
        print(t("github.plugin.usage"))
        return 0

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
