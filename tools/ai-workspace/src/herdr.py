"""Thin adapter over the external Herdr multiplexer.

The workspace owns no server and no socket: every operation here is one `herdr` CLI call. Only what a
workspace command uses lives here; a Herdr plugin or action calls `herdr` directly, without this wrapper.
The binary comes from `HERDR_BIN_PATH` (Herdr exports it to plugins and panes) or from `PATH`. Responses
are JSON; a missing field raises a short, already translated error and never a traceback.
"""
import json
import os
import re
import shlex
import shutil
import subprocess

from i18n import t

BINARY_ENV = "HERDR_BIN_PATH"
SOURCE = "redemoinho.tasks"
DEFAULT_TIMEOUT = 30
# Herdr accepts `[a-z][a-z0-9_-]{0,31}` as an agent name.
AGENT_NAME_MAX = 32
AGENT_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")


class HerdrError(RuntimeError):
    """The Herdr call failed or returned something the workspace cannot read."""


class Target:
    """Global Herdr options: a saved machine, a named session or an SSH remote.

    The values are passed through exactly as the person typed them; an empty value omits the
    option. The workspace never invents a host. The prefix goes before the Herdr subcommand.
    """

    OPTIONS = {"--machine": "machine", "--session": "session", "--remote": "remote"}

    def __init__(self, machine="", session="", remote=""):
        self.machine = machine or ""
        self.session = session or ""
        self.remote = remote or ""

    @classmethod
    def parse(cls, argv):
        """(Target, remaining args) after removing the global options; ValueError when invalid.

        Accepts `--name value` and `--name=value` anywhere in the command line. A missing or
        empty value, or one that reads as another option, is refused before any Herdr call.
        """
        values, rest = {}, []
        index = 0
        while index < len(argv):
            arg = argv[index]
            name, sep, inline = arg.partition("=")
            field = cls.OPTIONS.get(name)
            if field is None:
                rest.append(arg)
                index += 1
                continue
            if sep:
                value = inline
                index += 1
            else:
                if index + 1 >= len(argv):
                    raise ValueError(name)
                value = argv[index + 1]
                index += 2
            if not value or value.startswith("-"):
                raise ValueError(name)
            values[field] = value
        return cls(**values), rest

    def prefix(self):
        """Global arguments in the fixed order `--machine`, `--session`, `--remote`."""
        args = []
        if self.machine:
            args += ["--machine", str(self.machine)]
        if self.session:
            args += ["--session", str(self.session)]
        if self.remote:
            args += ["--remote", str(self.remote)]
        return args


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


def _call(args, timeout=DEFAULT_TIMEOUT, target=None):
    """Run `herdr [target] *args` and return the parsed JSON object ({} for an empty response).

    `target` is the optional global prefix (machine, session, remote); the command name in an
    error stays the subcommand, without the prefix.
    """
    binary = _binary()
    if not binary:
        raise HerdrError(t("herdr.missing"))
    prefix = target.prefix() if target is not None else []
    try:
        result = subprocess.run([binary, *prefix, *args], capture_output=True, text=True,
                                timeout=timeout, env=dict(os.environ))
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


def _same_path(value, target):
    return isinstance(value, str) and bool(value) and os.path.realpath(value) == target


def _workspace_order(target=None):
    result = _result(_call(["workspace", "list"], target=target), "workspace list")
    workspaces = result.get("workspaces")
    if not isinstance(workspaces, list):
        raise HerdrError(t("herdr.bad_response", command="workspace list"))
    return [entry.get("workspace_id") for entry in workspaces
            if isinstance(entry, dict) and isinstance(entry.get("workspace_id"), str)
            and entry["workspace_id"]]


def _panes(target=None):
    result = _result(_call(["pane", "list"], target=target), "pane list")
    panes = result.get("panes")
    if not isinstance(panes, list):
        raise HerdrError(t("herdr.bad_response", command="pane list"))
    return [pane for pane in panes if isinstance(pane, dict)]


def find_workspace(repo, prefer="", target=None):
    """Workspace id whose pane is at `repo`, preferring `prefer`; "" when no workspace matches.

    A workspace is the same one when a pane's `cwd` or `foreground_cwd` equals the resolved repo.
    The caller's own workspace opens first so `open .` never jumps to another space of the repo.
    """
    resolved = os.path.realpath(str(repo))
    panes = _panes(target=target)
    found = []
    for workspace in _workspace_order(target=target):
        if workspace in found:
            continue
        if any(pane.get("workspace_id") == workspace
               and (_same_path(pane.get("cwd"), resolved)
                    or _same_path(pane.get("foreground_cwd"), resolved))
               for pane in panes):
            found.append(workspace)
    if prefer and prefer in found:
        return prefer
    return found[0] if found else ""


def focus_workspace(workspace_id, target=None):
    """Focus an existing Herdr workspace and return its id."""
    if not workspace_id:
        raise HerdrError(t("herdr.bad_response", command="workspace focus"))
    _call(["workspace", "focus", str(workspace_id)], target=target)
    return str(workspace_id)


def close_workspace(workspace_id, target=None):
    """Close a Herdr workspace and return its id; the panes and agents inside it end with it."""
    if not workspace_id:
        raise HerdrError(t("herdr.bad_response", command="workspace close"))
    _call(["workspace", "close", str(workspace_id)], target=target)
    return str(workspace_id)


def agent_kind(workspace_id, target=None):
    """Herdr agent kind of the first pane in the workspace; "" when no pane has an agent."""
    for pane in _panes(target=target):
        if pane.get("workspace_id") != str(workspace_id):
            continue
        kind = pane.get("agent")
        if isinstance(kind, str) and kind:
            return kind
    return ""


def idle_pane(workspace_id, target=None):
    """First pane of `workspace_id` without an agent; "" when the workspace has none idle.

    `open --ensure-agent` runs the repo agent here. When `agent_kind` is "" every pane is idle, so
    the first one is the root pane Herdr created for the workspace.
    """
    for pane in _panes(target=target):
        if pane.get("workspace_id") != str(workspace_id):
            continue
        if pane.get("agent"):
            continue
        pane_id = pane.get("pane_id")
        if isinstance(pane_id, str) and pane_id:
            return pane_id
    return ""


def server_running(target=None):
    """True when the Herdr server answers `status server` as running."""
    result = _call(["status", "server", "--json"], target=target)
    return result.get("running") is True


def stop_server(target=None):
    """Stop the running Herdr server; the client attaches again with `herdr`."""
    _call(["server", "stop"], target=target)


def start_server(log_path, target=None):
    """Start a headless Herdr server detached from this process and return its pid.

    The server outlives the caller (new session, stdin closed); its output goes to `log_path`.
    The client attaches again with `herdr` once the server answers.
    """
    binary = _binary()
    if not binary:
        raise HerdrError(t("herdr.missing"))
    prefix = target.prefix() if target is not None else []
    try:
        log = open(log_path, "ab")
    except OSError as error:
        raise HerdrError(t("herdr.failed", command="server", error=error))
    try:
        process = subprocess.Popen([binary, *prefix, "server"], stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True, env=dict(os.environ))
    except OSError as error:
        raise HerdrError(t("herdr.failed", command="server", error=error))
    finally:
        log.close()
    return process.pid


def _live_agent_names(target=None):
    result = _result(_call(["agent", "list"], target=target), "agent list")
    agents = result.get("agents")
    if not isinstance(agents, list):
        raise HerdrError(t("herdr.bad_response", command="agent list"))
    return {entry["name"] for entry in agents
            if isinstance(entry, dict) and isinstance(entry.get("name"), str)
            and AGENT_NAME.match(entry["name"])}


def _name_base(repo):
    base = os.path.basename(os.path.realpath(str(repo)))
    base = re.sub(r"[^a-z0-9_-]+", "-", base.lower())
    base = re.sub(r"-{2,}", "-", base).strip("-_")
    if not base or not base[0].isalpha():
        base = f"repo-{base}" if base else "repo"
    return (base[:AGENT_NAME_MAX].strip("-_") or "repo")


def agent_name(repo, target=None):
    """Free Herdr agent name derived from the repo basename.

    The profile name (`claude`/`opencode`) is never used raw: Herdr requires a unique
    `[a-z][a-z0-9_-]{0,31}` name, so a taken base gets `-2`, `-3`… suffixes.
    """
    taken = _live_agent_names(target=target)
    base = _name_base(repo)
    if base not in taken:
        return base
    for number in range(2, 1000):
        suffix = f"-{number}"
        stem = base[:AGENT_NAME_MAX - len(suffix)].strip("-_") or "agent"
        candidate = f"{stem}{suffix}"
        if candidate not in taken:
            return candidate
    raise HerdrError(t("herdr.agent_name_taken", name=base))


def create_workspace(repo, label=None, focus=True, env=None, target=None):
    """Create a Herdr workspace at `repo` and return its workspace, tab and root pane ids.

    The agent starts later in this root pane (the center); `open` creates no shell pane.
    """
    args = ["workspace", "create", "--cwd", os.path.abspath(str(repo))]
    if label:
        args += ["--label", str(label)]
    for name, value in (env or {}).items():
        args += ["--env", f"{name}={value}"]
    if focus:
        args.append("--focus")
    result = _result(_call(args, target=target), "workspace create")
    workspace = _nested(result, "workspace", "workspace_id")
    if not workspace:
        raise HerdrError(t("herdr.bad_response", command="workspace create"))
    return {
        "workspace_id": workspace,
        "tab_id": _nested(result, "tab", "tab_id"),
        "pane_id": _nested(result, "root_pane", "pane_id"),
    }


def start_agent(pane_id, kind, name, args=None, timeout=None, target=None):
    """Start `kind` (`claude` or `opencode`) in an idle shell pane and return Herdr's result."""
    if kind not in ("claude", "opencode"):
        raise HerdrError(t("herdr.bad_kind", kind=kind))
    argv = ["agent", "start", str(name), "--kind", kind, "--pane", str(pane_id)]
    if timeout is not None:
        argv += ["--timeout", str(timeout)]
    extra = shlex.split(args) if isinstance(args, str) else [str(item) for item in (args or [])]
    if extra:
        argv += ["--", *extra]
    return _result(_call(argv, target=target), "agent start")


def report_tasks(workspace_id, tasks, next_id, task_title="", task_desc="", target=None):
    """Publish the backlog summary as the workspace tokens `tasks`, `next`, `task` and `desc`.

    These four are the only sidebar tokens the workspace owns; `tasks` and `next` stay first and
    stable. Herdr already renders `workspace`, `branch`, `git_status`, `agent`, `terminal_title`
    and `state_icon`; the person chooses where the tokens appear in `[ui.sidebar.spaces].rows` of
    their own Herdr config. `task` is the next item's title and `desc` a short one-liner of its
    description.
    """
    count = len(tasks) if isinstance(tasks, (list, tuple)) else int(tasks)
    next_value = "" if next_id is None else str(next_id)
    title = _short(task_title, 120)
    description = _short(task_desc, 120)
    args = ["workspace", "report-metadata", str(workspace_id), "--source", SOURCE,
            "--token", f"tasks={count}", "--token", f"next={next_value}",
            "--token", f"task={title}", "--token", f"desc={description}"]
    _call(args, target=target)  # a successful report-metadata answers with empty stdout
    return {"tasks": count, "next": next_value, "task": title, "desc": description}


def worktree_create(repo, branch, base=None, target=None):
    """Create and open a worktree in Herdr; return its checkout path and workspace id.

    Never passes `--trust-repository`: an untrusted repository fails with Herdr's own message.
    """
    args = ["worktree", "create", "--cwd", os.path.abspath(str(repo)), "--branch", str(branch)]
    if base:
        args += ["--base", str(base)]
    result = _result(_call(args, target=target), "worktree create")
    path = _nested(result, "worktree", "path")
    if not path:
        raise HerdrError(t("herdr.bad_response", command="worktree create"))
    return {"path": path, "branch": _nested(result, "worktree", "branch"),
            "workspace_id": _nested(result, "workspace", "workspace_id")}


def worktree_list(repo, target=None):
    """Worktrees of `repo` as Herdr reports them; each entry carries path, branch and workspace."""
    result = _result(_call(["worktree", "list", "--cwd", os.path.abspath(str(repo))],
                           target=target), "worktree list")
    entries = result.get("worktrees")
    if not isinstance(entries, list):
        raise HerdrError(t("herdr.bad_response", command="worktree list"))
    return [dict(entry) for entry in entries if isinstance(entry, dict)]


def worktree_remove(workspace_id, force=False, target=None):
    """Remove the checkout of the worktree workspace; `force` only when the caller asked for it."""
    if not workspace_id:
        raise HerdrError(t("herdr.bad_response", command="worktree remove"))
    args = ["worktree", "remove", "--workspace", str(workspace_id)]
    if force:
        args.append("--force")
    result = _result(_call(args, target=target), "worktree remove")
    return {"path": _nested(result, "path"), "forced": bool(result.get("forced"))}
