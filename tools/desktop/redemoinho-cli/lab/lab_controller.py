"""The controller of the lab: a userspace tailscaled on the host, node of the lab's own Headscale.

The single owner of the controller's tailnet: it starts `tailscaled --tun=userspace-networking` with
its state, socket and logs in the lab state (never the system tailscaled, never the person's
tailnet), the CONNECT proxy that is its only way to the lab edge (lab_relay), and every call of the
`tailscale` CLI, always with `--socket` of the lab. No tun, no root, no route on the host: the
controller reaches a VM only through `tailscale nc`, the SSH ProxyCommand of the lab.

The tailscaled runs with `--no-logs-no-support` (no log upload) and trusts only the lab CA
(`SSL_CERT_FILE`); the proxy opens only the lab edge (`vpn.`, `auth.`, port 443).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import lab_instance
import lab_pki
import lab_state
from lab_state import Paths
from lab_topology import Topology

TAILSCALE = "tailscale"
TAILSCALED = "tailscaled"
ENTRY = Path(__file__).resolve().parent / "redemoinho-lab"
CONTROLLER_HOSTNAME = "lab-controller"
DETACHED: list[subprocess.Popen] = []


class ControllerError(RuntimeError):
    """The controller could not start or join; the message is for the person."""


def statedir(paths: Paths) -> Path:
    return paths.root / "controller"


def socket_path(paths: Paths) -> Path:
    return paths.run / "tailscaled.sock"


def pidfile(paths: Paths) -> Path:
    return paths.run / "tailscaled.pid"


def proxy_pidfile(paths: Paths) -> Path:
    return paths.run / "proxy.pid"


def tailscale_bin() -> str:
    return shutil.which(TAILSCALE) or TAILSCALE


def cli(paths: Paths, *args: str) -> list[str]:
    """argv of the `tailscale` CLI against the lab socket only."""
    return [tailscale_bin(), f"--socket={socket_path(paths)}", *args]


def proxy_command(paths: Paths) -> str:
    """OpenSSH ProxyCommand: TCP to the VM through the controller's tailnet."""
    return " ".join(cli(paths, "nc", "%h", "%p"))


def running(paths: Paths) -> dict[str, int]:
    alive = {}
    for name, path in (("tailscaled", pidfile(paths)), ("proxy", proxy_pidfile(paths))):
        pid = lab_state.read_pid(path)
        if lab_state.pid_owned(pid, paths.root):
            alive[name] = pid  # type: ignore[assignment]
    return alive


def _detach(argv: list[str], env: dict[str, str], log: Path, pid_path: Path) -> int:
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        proc = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=fd,
                                stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)
    finally:
        os.close(fd)
    DETACHED.append(proc)
    pid_path.write_text(f"{proc.pid}\n", encoding="ascii")
    return proc.pid


def proxy_url(paths: Paths) -> str:
    port = lab_state.read_state(paths).get("proxy_port")
    if not isinstance(port, int):
        raise ControllerError("sem porta do proxy da borda no lab.json; `redemoinho lab up` antes")
    return f"http://127.0.0.1:{port}"


def start(topology: Topology, paths: Paths, timeout: float = 20.0) -> list[str]:
    """Start the edge proxy and the userspace tailscaled when not running; returns what started."""
    if shutil.which(TAILSCALED) is None or shutil.which(TAILSCALE) is None:
        raise ControllerError("faltam tailscale e tailscaled no host (deps/arch/lab.txt)")
    state = lab_state.read_state(paths)
    edge = state.get("edge_port")
    if not isinstance(edge, int):
        raise ControllerError("sem porta da borda no lab.json; `redemoinho lab down` e `up` "
                              "para a VPS ganhar a porta 443 de laboratório")
    alive = running(paths)
    started = []
    if "proxy" not in alive:
        port = state.get("proxy_port")
        if not isinstance(port, int) or not lab_state.port_free(port):
            port = lab_state.pick_port()
            state["proxy_port"] = port
            lab_state.write_state(paths, state)
        argv = [sys.executable, "-I", str(ENTRY), "proxy", "--port", str(port), "--edge",
                str(edge), "--domain", topology.domain, "--state", f"{paths.root}/"]
        # The trailing "/" lets lab_state.pid_owned recognize the process as the lab's.
        _detach(argv, {"PATH": os.environ.get("PATH", "")}, paths.logs / "proxy.log",
                proxy_pidfile(paths))
        started.append(f"proxy da borda em 127.0.0.1:{port}")
        _wait(lambda: not lab_state.port_free(port), timeout, "o proxy da borda não subiu")
    if "tailscaled" not in alive:
        lab_state.ensure_private_dir(statedir(paths))
        socket_path(paths).unlink(missing_ok=True)
        url = proxy_url(paths)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(statedir(paths)),
            "HTTPS_PROXY": url,
            "HTTP_PROXY": url,
            "SSL_CERT_FILE": str(lab_pki.ca_cert(paths)),
            "TS_LOGS_DIR": str(statedir(paths)),
        }
        argv = [shutil.which(TAILSCALED) or TAILSCALED, "--tun=userspace-networking",
                f"--statedir={statedir(paths)}", f"--socket={socket_path(paths)}", "--port=0",
                "--no-logs-no-support"]
        _detach(argv, env, paths.logs / "controller-tailscaled.log", pidfile(paths))
        started.append("tailscaled do controlador (userspace)")
        _wait(lambda: socket_path(paths).exists(), timeout, "o tailscaled do controlador não subiu")
    return started


def _wait(check, timeout: float, message: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.2)
    raise ControllerError(message)


def stop(paths: Paths) -> list[str]:
    """Stop tailscaled and the proxy of the controller (state kept, the node stays registered)."""
    stopped = []
    for name, pid in running(paths).items():
        os.kill(pid, 15)
        for _ in range(50):
            if not lab_state.pid_owned(pid, paths.root):
                break
            time.sleep(0.1)
        else:
            os.kill(pid, 9)
        stopped.append(name)
    socket_path(paths).unlink(missing_ok=True)
    return stopped


def run(paths: Paths, *args: str, timeout: float = 60.0) -> subprocess.CompletedProcess:
    return subprocess.run(cli(paths, *args), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)


def status(paths: Paths) -> dict:
    result = run(paths, "status", "--json", timeout=20)
    if result.returncode != 0:
        return {}
    try:
        return json.loads(result.stdout)
    except ValueError:
        return {}


def self_ip(paths: Paths) -> str | None:
    ips = (status(paths).get("Self") or {}).get("TailscaleIPs") or []
    v4 = [ip for ip in ips if "." in ip]
    return v4[0] if v4 else None


def join(topology: Topology, paths: Paths, key_file: Path) -> str:
    """`tailscale up` of the controller with a pre-auth key by file; returns its tailnet IPv4."""
    if (status(paths).get("BackendState")) == "Running" and self_ip(paths):
        return self_ip(paths)  # type: ignore[return-value]
    result = run(paths, "up", f"--login-server=https://vpn.{topology.domain}",
                 f"--auth-key=file:{key_file}", f"--hostname={CONTROLLER_HOSTNAME}",
                 "--accept-dns=false", "--accept-routes=false", "--timeout=90s", timeout=120)
    if result.returncode != 0:
        raise ControllerError(f"tailscale up do controlador falhou: "
                              f"{(result.stderr or result.stdout).strip()[-400:]}")
    ip = self_ip(paths)
    if not ip:
        raise ControllerError("o controlador entrou mas não tem IPv4 da tailnet")
    return ip


def reachable(paths: Paths, ip: str, port: int = 22, timeout: float = 10) -> bool:
    """True when `tailscale nc` reaches ip:port and the far side speaks first (an SSH banner)."""
    import selectors

    proc = subprocess.Popen(cli(paths, "nc", ip, str(port)), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        sel = selectors.DefaultSelector()
        sel.register(proc.stdout, selectors.EVENT_READ)  # type: ignore[arg-type]
        ready = sel.select(timeout)
        sel.close()
        return bool(ready) and os.read(proc.stdout.fileno(), 8).startswith(b"SSH-")  # type: ignore[union-attr]
    finally:
        proc.kill()
        proc.wait(5)


def via_tailnet(topology: Topology, paths: Paths, only: str | None = None,
                locked_wait: float = 120) -> dict[str, str]:
    """Nodes reached by tailnet now (or just `only`): recorded address, controller running and the
    SSH banner read through `tailscale nc`. A node that does not answer goes by management, except
    the VPS after `ssh_lock` (management is closed there): it is polled for `locked_wait` seconds,
    since after an `up` the controller reconnects through the VPS itself."""
    if "tailscaled" not in running(paths):
        return {}
    ips = lab_instance.tailnet_ips(paths)
    found = {name: ips[name] for name in topology.names()
             if name in ips and only in (None, name)}
    locked = bool(lab_state.read_state(paths).get("ssh_lock"))
    for name, ip in list(found.items()):
        keep = locked and name == "vps"
        deadline = time.monotonic() + (locked_wait if keep else 0)
        while not reachable(paths, ip):
            if time.monotonic() >= deadline:
                if not keep:
                    del found[name]
                break
            time.sleep(3)
    return found
    locked = bool(lab_state.read_state(paths).get("ssh_lock"))
    for name, ip in list(found.items()):
        deadline = time.monotonic() + (locked_wait if locked and name == "vps" else 0)
        while not reachable(paths, ip):
            if time.monotonic() >= deadline:
                if not (locked and name == "vps"):
                    del found[name]
                break
            time.sleep(3)
    return found
