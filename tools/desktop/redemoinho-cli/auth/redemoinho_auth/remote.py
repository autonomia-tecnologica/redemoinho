"""`redemoinho status` and `redemoinho logs`: read the local server through the login session.

Read only. SSH goes through the session node of `auth login`, so there is no key and no password,
and without a login there is nothing to connect with.
"""
import re
import subprocess

from redemoinho_auth import session_node
from redemoinho_auth.command import PROGRAM, ssh_target, usage

TIMEOUT = 60
# Names go into a remote shell line: nothing outside this set, and never something read as an option.
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*")
SINCE = re.compile(r"[0-9]+[smhd]")

STATUS = "; ".join([
    "echo '== ligado'", "uptime",
    "echo '== discos'", "df -h -x tmpfs -x devtmpfs -x overlay",
    "echo '== units com falha'", "systemctl --failed --no-legend --plain",
    "echo '== containers'", "docker ps -a --format '{{.Names}}\\t{{.Status}}'",
])


def run_remote(ctx, command, run=subprocess.run):
    """Runs one line on the server; its output goes straight to the terminal."""
    target, sock = ssh_target(), session_node.socket_path()
    if target is None or sock is None or not sock.exists():
        ctx.out.err(ctx.t("remote.no_session", program=PROGRAM))
        return 1
    argv = ["ssh", "-o", session_node.proxy(sock), "-o", "ControlMaster=no", "-o", "ControlPath=none",
            "-o", "BatchMode=yes", target, command]
    try:
        return run(argv, check=False, timeout=TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        ctx.out.err(ctx.t("remote.timeout", program=PROGRAM))
        return 1


def logs_command(args):
    """The remote line for `logs NAME [--unit] [--tail N] [--since 10m]`, or None."""
    names, unit, options = [], False, {"--tail": "100", "--since": ""}
    items = iter(args)
    for item in items:
        if item == "--unit":
            unit = True
        elif item in options:
            options[item] = next(items, None)
            if options[item] is None:
                return None
        else:
            names.append(item)
    tail, since = options["--tail"], options["--since"]
    if len(names) != 1 or not NAME.fullmatch(names[0]) or not tail.isdigit():
        return None
    if since and not SINCE.fullmatch(since):
        return None
    if unit:
        extra = f" --since=-{since}" if since else ""
        return f"sudo -n journalctl --no-pager -u {names[0]} -n {tail}{extra}"
    extra = f" --since {since}" if since else ""
    return f"docker logs --tail {tail}{extra} {names[0]} 2>&1"


def ssh(ctx, argv, run=subprocess.run):
    """`ssh nas [command]`: only the SSH door. Reuses the session node, or opens one first."""
    args = list(argv)
    if args[:1] != ["nas"]:
        return usage(ctx, args, "remote.ssh_help")
    target = ssh_target()
    if target is None:
        ctx.out.err(ctx.t("remote.no_target"))
        return 1
    if not session_node.running():
        ctx.out.say(ctx.t("auth.ssh", target=target))
        if not session_node.start(target):
            ctx.out.err(ctx.t("remote.ssh_failed", target=target))
            return 1
    argv = ["ssh", "-o", session_node.proxy(session_node.socket_path()),
            "-o", "ControlMaster=no", "-o", "ControlPath=none", target, *args[1:]]
    return run(argv, check=False).returncode


def status(ctx, argv):
    args = list(argv)
    if args:
        return usage(ctx, args, "remote.status_help")
    return run_remote(ctx, STATUS)


def logs(ctx, argv):
    args = list(argv)
    command = logs_command(args)
    if command is None:
        return usage(ctx, args, "remote.logs_help")
    return run_remote(ctx, command)
