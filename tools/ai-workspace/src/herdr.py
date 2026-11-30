"""Thin adapter over the external Herdr multiplexer.

The workspace owns no server and no socket: every operation here is one `herdr` CLI call. Only what a
workspace command uses lives here; a Herdr plugin or action calls `herdr` directly, without this wrapper.
The binary comes from `HERDR_BIN_PATH` (Herdr exports it to plugins and panes) or from `PATH`. Responses
are JSON; a missing field raises a short, already translated error and never a traceback.
"""
import json
import os
import shlex
import shutil
import subprocess

from i18n import t

BINARY_ENV = "HERDR_BIN_PATH"
SOURCE = "redemoinho.tasks"
DEFAULT_TIMEOUT = 30


class HerdrError(RuntimeError):
    """The Herdr call failed or returned something the workspace cannot read."""


def _binary():
    """The binary to call: `HERDR_BIN_PATH` when set, else `herdr` from PATH ("" when absent)."""
    explicit = os.environ.get(BINARY_ENV)
    if explicit:
        return explicit
    return shutil.which("herdr") or ""


def available():
    """True when a Herdr binary is present and executable in this environment."""
    path = _binary()
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def _command_name(args):
    return " ".join(args[:2]) if len(args) >= 2 else " ".join(args)


def _short(text, limit=300):
    text = " ".join((text or "").split())
    return text[:limit]


def _call(args, timeout=DEFAULT_TIMEOUT):
    """Run `herdr *args` and return the parsed JSON object ({} for an empty response)."""
    binary = _binary()
    if not binary:
        raise HerdrError(t("herdr.missing"))
    try:
        result = subprocess.run([binary, *args], capture_output=True, text=True, timeout=timeout,
                                env=dict(os.environ))
    except FileNotFoundError:
        raise HerdrError(t("herdr.missing"))
    except subprocess.TimeoutExpired:
        raise HerdrError(t("herdr.timeout", command=_command_name(args), timeout=timeout))
    except OSError as error:
        raise HerdrError(t("herdr.failed", command=_command_name(args), error=error))
    if result.returncode != 0:
        detail = _short(result.stderr) or _short(result.stdout) or str(result.returncode)
        raise HerdrError(t("herdr.failed", command=_command_name(args), error=detail))
    text = (result.stdout or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        data = _json_from_mixed_output(text)
    if not isinstance(data, dict):
        raise HerdrError(t("herdr.bad_response", command=_command_name(args)))
    return data


def _json_from_mixed_output(text):
    """Last JSON object in a response that also carries warnings before or after it."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise HerdrError(t("herdr.invalid_json", error=_short(text)))
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        raise HerdrError(t("herdr.invalid_json", error=_short(text)))
    return data


def _result(data, command):
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(result, dict):
        raise HerdrError(t("herdr.bad_response", command=command))
    return result


def _nested(result, *path):
    value = result
    for key in path:
        if not isinstance(value, dict):
            return ""
        value = value.get(key)
    return value if isinstance(value, str) and value else ""


def create_workspace(repo, label=None, focus=True):
    """Create a Herdr workspace at `repo` and return its workspace, tab and root pane ids."""
    args = ["workspace", "create", "--cwd", os.path.abspath(str(repo))]
    if label:
        args += ["--label", str(label)]
    if focus:
        args.append("--focus")
    result = _result(_call(args), "workspace create")
    workspace = _nested(result, "workspace", "workspace_id")
    if not workspace:
        raise HerdrError(t("herdr.bad_response", command="workspace create"))
    return {
        "workspace_id": workspace,
        "tab_id": _nested(result, "tab", "tab_id"),
        "pane_id": _nested(result, "root_pane", "pane_id"),
    }


def split_pane(pane_id, direction="right", ratio=None, cwd=None, env=None):
    """Split `pane_id` and return the new pane id. `direction` is `right` or `down`."""
    if isinstance(pane_id, dict):
        pane_id = pane_id.get("pane_id") or pane_id.get("pane") or pane_id.get("root_pane_id", "")
    if direction not in ("right", "down"):
        raise HerdrError(t("herdr.bad_direction", direction=direction))
    if not pane_id:
        raise HerdrError(t("herdr.bad_response", command="pane split"))
    args = ["pane", "split", str(pane_id), "--direction", direction]
    if ratio is not None:
        args += ["--ratio", str(ratio)]
    if cwd:
        args += ["--cwd", os.path.abspath(str(cwd))]
    for name, value in (env or {}).items():
        args += ["--env", f"{name}={value}"]
    result = _result(_call(args), "pane split")
    pane = _nested(result, "pane", "pane_id")
    if not pane:
        raise HerdrError(t("herdr.bad_response", command="pane split"))
    return pane


def start_agent(pane_id, kind, name, args=None, timeout=None):
    """Start `kind` (`claude` or `opencode`) in an idle shell pane and return Herdr's result."""
    if kind not in ("claude", "opencode"):
        raise HerdrError(t("herdr.bad_kind", kind=kind))
    argv = ["agent", "start", str(name), "--kind", kind, "--pane", str(pane_id)]
    if timeout is not None:
        argv += ["--timeout", str(timeout)]
    extra = shlex.split(args) if isinstance(args, str) else [str(item) for item in (args or [])]
    if extra:
        argv += ["--", *extra]
    return _result(_call(argv), "agent start")


def report_tasks(workspace_id, tasks, next_id):
    """Publish the backlog summary as the workspace tokens `tasks` and `next`.

    These two are the only sidebar tokens the workspace owns. Herdr already renders `workspace`,
    `branch`, `git_status`, `agent`, `terminal_title` and `state_icon`; the person chooses where
    `$tasks` and `$next` appear in `[ui.sidebar.spaces].rows` of their own Herdr config.
    """
    count = len(tasks) if isinstance(tasks, (list, tuple)) else int(tasks)
    next_value = "" if next_id is None else str(next_id)
    args = ["workspace", "report-metadata", str(workspace_id), "--source", SOURCE,
            "--token", f"tasks={count}", "--token", f"next={next_value}"]
    _call(args)  # a successful report-metadata answers with empty stdout
    return {"tasks": count, "next": next_value}


def worktree_create(repo, branch, base=None):
    """Create and open a worktree in Herdr; return its checkout path and workspace id.

    Never passes `--trust-repository`: an untrusted repository fails with Herdr's own message.
    """
    args = ["worktree", "create", "--cwd", os.path.abspath(str(repo)), "--branch", str(branch)]
    if base:
        args += ["--base", str(base)]
    result = _result(_call(args), "worktree create")
    path = _nested(result, "worktree", "path")
    if not path:
        raise HerdrError(t("herdr.bad_response", command="worktree create"))
    return {"path": path, "branch": _nested(result, "worktree", "branch"),
            "workspace_id": _nested(result, "workspace", "workspace_id")}


def worktree_list(repo):
    """Worktrees of `repo` as Herdr reports them; each entry carries path, branch and workspace."""
    result = _result(_call(["worktree", "list", "--cwd", os.path.abspath(str(repo))]),
                     "worktree list")
    entries = result.get("worktrees")
    if not isinstance(entries, list):
        raise HerdrError(t("herdr.bad_response", command="worktree list"))
    return [dict(entry) for entry in entries if isinstance(entry, dict)]


def worktree_remove(workspace_id, force=False):
    """Remove the checkout of the worktree workspace; `force` only when the caller asked for it."""
    if not workspace_id:
        raise HerdrError(t("herdr.bad_response", command="worktree remove"))
    args = ["worktree", "remove", "--workspace", str(workspace_id)]
    if force:
        args.append("--force")
    result = _result(_call(args), "worktree remove")
    return {"path": _nested(result, "path"), "forced": bool(result.get("forced"))}
