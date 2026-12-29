"""The session node: a second, unprivileged Tailscale that only exists while logged in.

The desktop itself is a tagged node, and the SSH check of the tailnet only works from a node owned
by a person. So `auth login` starts a userspace tailscaled, the person logs in at Authelia, and
SSH to the server goes through it. State lives in memory and systemd stops the unit after one hour.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

UNIT = "redemoinho-tailnet"
TTL = 3600


def socket_path():
    """Same path `redemoinho deploy` looks for."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    return Path(runtime) / "redemoinho" / "tailnet.sock" if runtime else None


def login_server(run=subprocess.run):
    """The control server of the tailnet this machine is already in."""
    answer = run(["tailscale", "debug", "prefs"], capture_output=True, text=True, check=False)
    try:
        url = json.loads(answer.stdout)["ControlURL"]
    except (ValueError, KeyError, TypeError):
        return None
    return url if url.startswith("https://") else None


def proxy(sock):
    return f"ProxyCommand=tailscale --socket={sock} nc %h %p"


def follow(argv, opener=webbrowser.open):
    """Runs a login command, showing what it prints and opening the address it asks for."""
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
        for line in process.stdout:
            # Headscale sends this with the request, before any login: it reads as success and is not.
            if "Authentication checked" in line:
                line = "# aguardando o login no navegador\n"
            sys.stdout.write(line)
            sys.stdout.flush()
            address = re.search(r"https://\S+", line)
            if address:
                opener(address.group(0))
    return process.returncode


def running(run=subprocess.run):
    """True while the node of a previous login is still up."""
    sock = socket_path()
    if sock is None or not sock.exists():
        return False
    return run(["systemctl", "--user", "is-active", "--quiet", UNIT], check=False).returncode == 0


def stop(run=subprocess.run):
    sock = socket_path()
    if sock is None or not sock.exists():
        return
    run(["tailscale", f"--socket={sock}", "logout"], capture_output=True, check=False)
    run(["systemctl", "--user", "stop", UNIT], capture_output=True, check=False)
    sock.unlink(missing_ok=True)


def start(target, run=subprocess.run, sleep=time.sleep, interactive=follow):
    """Starts the node, logs it in and passes the SSH check once. True when SSH answered."""
    sock, server = socket_path(), login_server(run)
    if sock is None or server is None:
        return False
    stop(run)
    sock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    started = run(["systemd-run", "--user", "--collect", f"--unit={UNIT}",
                   f"--property=RuntimeMaxSec={TTL}", "tailscaled", "--tun=userspace-networking",
                   "--state=mem:", f"--socket={sock}"], capture_output=True, check=False)
    if started.returncode != 0:
        return False
    for _ in range(50):
        if sock.exists():
            break
        sleep(0.1)
    name = f"{socket.gethostname()}-sessao"
    for command in (
        ["tailscale", f"--socket={sock}", "up", f"--login-server={server}",
         f"--hostname={name}", "--accept-dns=false"],
        ["ssh", "-o", proxy(sock), "-o", "ControlMaster=no", "-o", "ControlPath=none", target, "true"],
    ):
        if interactive(command) != 0:
            stop(run)
            return False
    return True
