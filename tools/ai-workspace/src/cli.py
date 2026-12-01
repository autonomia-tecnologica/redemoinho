"""Headless `workspace` CLI.

The command is a dispatcher only: config, worktrees, installer, updater and backlog keep their own
owners. Nothing here opens a window, starts an agent or migrates state without being asked; `open` and
`worktree new|list|remove` delegate the Herdr call to their owner modules.
"""
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import backlog          # noqa: E402
import agents           # noqa: E402
import config_cmd       # noqa: E402
import drift            # noqa: E402
import herdr            # noqa: E402
import installer        # noqa: E402
import lib              # noqa: E402
import paths            # noqa: E402
import tasks            # noqa: E402
import updater          # noqa: E402
import worktrees        # noqa: E402
from i18n import t      # noqa: E402

PROGRAM = "workspace"
BACKLOG_NAME = "a lista de pendencias"
RESTART_LOG = "restart.log"
# The visible command exits before the detached helper closes the caller's own workspace.
RESTART_DELAY = 0.75

LIVE_COMMANDS = ("install", "install-hooks", "update", "doctor", "config", "worktree",
                 "backlog", "open", "restart", "tasks", "env", "command", "migrate")

# Commands of the removed drawing/session layer: they are unknown now, not silently ignored.
REMOVED_COMMANDS = frozenset({
    "dev", "side", "left", "send", "type", "options", "menu", "plugins-sync",
    "stop", "kill", "reload", "fit", "mview", "view", "status", "repo", "privileged",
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


def backlog_path(root=None):
    """Backlog file of the CLI: the local one in dev, the monorepo root one in a clean clone.

    `tools/ai-workspace/a lista de pendencias` is gitignored, so a fresh clone only has the monorepo root
    file. The local file wins when it exists; the fallback is used only when `root` really is the
    monorepo's `tools/ai-workspace`, so a standalone install never picks up an unrelated parent."""
    root = (ROOT if root is None else Path(root)).resolve()
    local = root / BACKLOG_NAME
    if local.is_file():
        return local
    monorepo = root.parent.parent
    if root == monorepo / "tools" / "ai-workspace" and (monorepo / BACKLOG_NAME).is_file():
        return monorepo / BACKLOG_NAME
    return local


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


def _launch_parts(command):
    """Env assignments and arguments after the agent binary in a `lib.launch_command` line."""
    parts = shlex.split(command)
    env = {}
    while parts:
        if parts[0] == "env":
            parts = parts[1:]
            continue
        if "=" not in parts[0] or parts[0].startswith("-"):
            break
        name, value = parts[0].split("=", 1)
        env[name] = value
        parts = parts[1:]
    if not parts:
        raise lib.SettingsError(t("cli.open.empty_command"))
    return env, parts[1:]


def _parse_open(rest):
    """(repo, agent, label, ensure, target) from `open <repo> [options]`."""
    target, rest = herdr.Target.parse(rest)
    repo, agent, label, ensure = "", "", "", False
    index = 0
    while index < len(rest):
        arg = rest[index]
        if arg in ("-h", "--help"):
            raise ValueError
        if arg in ("--agent", "--label"):
            if index + 1 >= len(rest):
                raise ValueError
            if arg == "--agent":
                agent = rest[index + 1]
            else:
                label = rest[index + 1]
            index += 2
            continue
        if arg.startswith("--agent="):
            agent = arg.split("=", 1)[1]
        elif arg.startswith("--label="):
            label = arg.split("=", 1)[1]
        elif arg == "--ensure-agent":
            ensure = True
        elif arg.startswith("-"):
            raise ValueError
        elif not repo:
            repo = arg
        else:
            raise ValueError
        index += 1
    return repo, agent, label, ensure, target


def _agent_launch(profile, agent):
    """Launch line for Herdr: the profile adapter, or the adapter of the requested harness.

    `agent` (claude/opencode) wins over the profile when they differ; then the first configured
    profile of that harness is used, or the bare harness command when there is none."""
    harness = agent or lib.profile_harness(profile)
    launch_profile = profile
    if agent and lib.profile_harness(profile) != agent:
        launch_profile = next((name for name in lib.profile_names()
                               if lib.profile_harness(name) == harness), "")
    adapter = agents.adapter(harness, launch_profile or None)
    return adapter.launch(launch_profile or None)


def _publish_tasks(workspace_id, repo_path, target=None):
    """Publish the backlog tokens of `repo_path`; a missing backlog stays silent."""
    try:
        items = tasks.items(repo_path)
    except tasks.TaskError:
        return
    ordered = backlog.ordered(items)
    nxt = ordered[0] if ordered else None
    herdr.report_tasks(workspace_id, items, nxt["id"] if nxt else None,
                       task_title=nxt.get("title", "") if nxt else "",
                       task_desc=nxt.get("description", "") if nxt else "",
                       target=target)


def _create_workspace(repo_path, title, profile, agent="", target=None):
    """Create the Herdr workspace, start the main agent and publish its tokens; return its id.

    One workspace per repo, one agent in the root pane: `open` and `restart` share this path, so
    the launch line, the free agent name and the tokens never drift between them.
    """
    launch = _agent_launch(profile, agent)
    env, agent_args = _launch_parts(launch)
    name = herdr.agent_name(repo_path, target=target)  # before any effect: no space on a taken name
    workspace = herdr.create_workspace(repo_path, title, focus=True, env=env, target=target)
    root_pane = workspace["pane_id"]       # the main agent owns the center pane; no shell pane
    herdr.start_agent(root_pane, agent or lib.profile_harness(profile), name, agent_args,
                      target=target)
    _publish_tasks(workspace["workspace_id"], repo_path, target)
    return workspace["workspace_id"]


def _ensure_agent(workspace_id, repo_path, agent, target=None):
    """Start the repo agent in an existing workspace when no agent is live; return its pane id.

    Idempotent: under `agent_kind == ""` every pane is idle, so the first idle pane is the root the
    workspace owns. The launch line and the free name come from the same adapters as
    `_create_workspace`, so `open --ensure-agent` and a fresh `open` never drift.
    """
    if herdr.agent_kind(workspace_id, target=target):
        return ""
    pane = herdr.idle_pane(workspace_id, target=target)
    if not pane:
        return ""
    profile = agent or lib.default_profile()
    launch = _agent_launch(profile, agent)
    agent_args = _launch_parts(launch)[1]
    name = herdr.agent_name(repo_path, target=target)
    herdr.start_agent(pane, agent or lib.profile_harness(profile), name, agent_args,
                      target=target)
    return pane


def open_command(rest):
    """Open a repo in Herdr: focus the workspace already there, or create one with an agent.

    One workspace per repo. A second `open` on the same repo focuses the existing workspace and
    publishes the tokens, without creating a space, splitting a pane or starting an agent. With
    `--ensure-agent` the existing workspace also gets its agent started when none is live, so the
    Waybar click always lands on a running agent without duplicating a pane or an agent.
    """
    try:
        repo, agent, label, ensure, target = _parse_open(rest)
    except ValueError:
        print(t("cli.open.usage", program=PROGRAM), file=sys.stderr)
        return 2
    if not repo:
        print(t("cli.open.usage", program=PROGRAM), file=sys.stderr)
        return 2
    if agent and agent not in ("claude", "opencode"):
        print(t("cli.open.bad_agent", agent=agent), file=sys.stderr)
        return 2
    if not herdr.available():
        print(t("cli.open.herdr_missing"), file=sys.stderr)
        return 1
    try:
        repo_path = worktrees.resolve_repo(repo)
        title = label or os.path.basename(repo_path.rstrip(os.sep)) or repo_path
        existing = herdr.find_workspace(repo_path, prefer=_herdr_workspace_id(), target=target)
        if existing:
            herdr.focus_workspace(existing, target=target)
            if ensure:
                _ensure_agent(existing, repo_path, agent, target)
            try:
                _publish_tasks(existing, repo_path, target)
            except herdr.HerdrError:
                pass                       # the focus is the important effect; the token is best effort
            print(t("cli.open.existing", label=title, workspace=existing))
            return 0
        profile = agent or lib.default_profile()
        workspace_id = _create_workspace(repo_path, title, profile, agent, target)
    except (worktrees.WorktreeError, lib.SettingsError, herdr.HerdrError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(t("cli.open.done", label=title, workspace=workspace_id))
    return 0


def _parse_restart(rest):
    """(repo, server, detach, help, target) from `restart [repo] [--server] [options]`."""
    target, rest = herdr.Target.parse(rest)
    repo = ""
    server = detach = show_help = False
    for arg in rest:
        if arg in ("-h", "--help"):
            show_help = True
        elif arg == "--server":
            server = True
        elif arg == "--detach":
            detach = True
        elif arg.startswith("-"):
            raise ValueError
        elif repo:
            raise ValueError
        else:
            repo = arg
    if server and repo:
        raise ValueError
    return repo, server, detach, show_help, target


def _restart_log_path():
    """Predictable log of the detached helper; creating the state folder is part of writing it."""
    directory = paths.state_dir()
    directory.mkdir(parents=True, exist_ok=True)
    return directory / RESTART_LOG


def _spawn_restart(repo, server, target):
    """Start the detached helper and return the log path; the visible command returns at once."""
    log_path = _restart_log_path()
    argv = [sys.executable, str(Path(__file__).resolve()), "restart", "--detach"]
    argv += target.prefix()
    argv += ["--server"] if server else [repo]
    with open(log_path, "ab") as log:
        subprocess.Popen(argv, cwd=str(Path.cwd()), stdin=subprocess.DEVNULL,
                         stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                         env=dict(os.environ))
    return log_path


def _restart_now(repo, server, target):
    """Detached helper: wait for the visible command to exit, then close and recreate.

    Closing the caller's workspace ends the process that started the command, so nothing here may
    run in the visible process; the short delay lets it print and exit first.
    """
    time.sleep(RESTART_DELAY)
    if server:
        if not herdr.server_running(target=target):
            print(t("cli.restart.server_not_running"), file=sys.stderr)
            return 1
        herdr.stop_server(target=target)
        herdr.start_server(_restart_log_path(), target=target)
        return 0
    repo_path = worktrees.resolve_repo(repo or os.getcwd())
    workspace = herdr.find_workspace(repo_path, prefer=_herdr_workspace_id(), target=target)
    if not workspace:
        print(t("cli.restart.no_workspace", repo=repo_path), file=sys.stderr)
        return 1
    kind = herdr.agent_kind(workspace, target=target)
    herdr.close_workspace(workspace, target=target)
    title = os.path.basename(repo_path.rstrip(os.sep)) or repo_path
    _create_workspace(repo_path, title, lib.default_profile(), agent=kind, target=target)
    return 0


def restart_command(rest):
    """Restart the agent space of a repo, or the Herdr server with `--server`.

    The visible command only validates and schedules: the close would kill the very process that
    runs it when called from inside the agent, so a detached helper does the close and recreate.
    """
    try:
        repo, server, detach, show_help, target = _parse_restart(rest)
    except ValueError:
        print(t("cli.restart.usage", program=PROGRAM), file=sys.stderr)
        return 2
    if show_help:
        print(t("cli.restart.help", program=PROGRAM,
                log=str(paths.state_dir() / RESTART_LOG)))
        return 0
    if detach:
        try:
            return _restart_now(repo, server, target)
        except (worktrees.WorktreeError, lib.SettingsError, herdr.HerdrError, OSError) as error:
            print(error, file=sys.stderr)
            return 1
    if not herdr.available():
        print(t("cli.open.herdr_missing"), file=sys.stderr)
        return 1
    try:
        if server:
            if not herdr.server_running(target=target):
                print(t("cli.restart.server_not_running"), file=sys.stderr)
                return 1
            log_path = _spawn_restart("", True, target)
            print(t("cli.restart.scheduled_server", log=str(log_path)))
            return 0
        repo_path = worktrees.resolve_repo(repo or os.getcwd())
        if not herdr.find_workspace(repo_path, prefer=_herdr_workspace_id(), target=target):
            print(t("cli.restart.no_workspace", repo=repo_path), file=sys.stderr)
            return 1
        log_path = _spawn_restart(repo_path, False, target)
        print(t("cli.restart.scheduled", repo=repo_path, log=str(log_path)))
        return 0
    except (worktrees.WorktreeError, lib.SettingsError, herdr.HerdrError, OSError) as error:
        print(error, file=sys.stderr)
        return 1


def _herdr_workspace_id():
    """Workspace id from the Herdr pane env or from the plugin context JSON."""
    value = os.environ.get("HERDR_WORKSPACE_ID")
    if value:
        return value
    raw = os.environ.get("HERDR_PLUGIN_CONTEXT_JSON")
    if not raw:
        return ""
    try:
        context = json.loads(raw)
    except ValueError:
        return ""
    if isinstance(context, dict) and isinstance(context.get("workspace_id"), str):
        return context["workspace_id"]
    return ""


def tasks_command(rest):
    """`tasks [--json] [--next]`: the open backlog of the current repo, no Herdr required."""
    as_json = "--json" in rest
    only_next = "--next" in rest
    if any(arg not in ("--json", "--next") for arg in rest):
        print(t("cli.tasks.usage", program=PROGRAM), file=sys.stderr)
        return 2
    try:
        items = tasks.items(Path.cwd())
    except tasks.TaskError as error:
        print(error, file=sys.stderr)
        return 1
    ordered = backlog.ordered(items)
    next_item = ordered[0] if ordered else None
    next_id = next_item["id"] if next_item else None
    workspace_id = _herdr_workspace_id()
    if workspace_id:
        try:
            if herdr.available():
                herdr.report_tasks(workspace_id, items, next_id,
                                   task_title=next_item.get("title", "") if next_item else "",
                                   task_desc=(next_item.get("description", "")
                                              if next_item else ""))
        except herdr.HerdrError:
            pass                          # the list is the important output; the token is best effort
    if only_next:
        item = next_item
        if item is None:
            if as_json:
                print("null")
            else:
                print(t("cli.tasks.empty"))
            return 0
        if as_json:
            print(json.dumps(item, ensure_ascii=False, indent=2))
        else:
            print(tasks.render_text([item]))
        return 0
    if as_json:
        print(tasks.render_json(items))
        return 0
    if not items:
        print(t("cli.tasks.empty"))
        return 0
    print(t("cli.tasks.header", count=len(items), next=next_id if next_id is not None else "-"))
    print(tasks.render_text(items))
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
    if command == "open":
        return open_command(rest)
    if command == "restart":
        return restart_command(rest)
    if command == "tasks":
        return tasks_command(rest)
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
