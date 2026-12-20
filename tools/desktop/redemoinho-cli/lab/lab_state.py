"""State of `redemoinho lab`: where it lives, its permissions and what is running.

The single owner of every path under `$XDG_DATA_HOME/redemoinho-lab`. Directories are `0700`, the
root carries a marker file so `destroy` never removes a directory the lab did not create, and a
process counts as "running" only when its `/proc/<pid>/cmdline` names this state directory.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import stat
from dataclasses import dataclass
from pathlib import Path

STATE_NAME = "redemoinho-lab"
MARKER = ".redemoinho-lab"
STATE_FILE = "lab.json"
SUN_PATH_MAX = 107


class StateError(RuntimeError):
    """State outside the expected form; the message is for the person."""


def data_home(env: dict[str, str] | None = None) -> Path:
    """`$XDG_DATA_HOME`, or `~/.local/share`; a relative value is refused (XDG spec)."""
    env = os.environ if env is None else env
    raw = env.get("XDG_DATA_HOME", "")
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            raise StateError(f"XDG_DATA_HOME precisa ser absoluto: {raw!r}")
        return path
    home = env.get("HOME", "")
    if not home or not Path(home).is_absolute():
        raise StateError("sem HOME absoluto para achar o estado do lab")
    return Path(home) / ".local" / "share"


@dataclass(frozen=True)
class Paths:
    root: Path

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Paths:
        return cls(data_home(env) / STATE_NAME)

    @property
    def marker(self) -> Path:
        return self.root / MARKER

    @property
    def state_file(self) -> Path:
        return self.root / STATE_FILE

    @property
    def images(self) -> Path:
        return self.root / "images"

    @property
    def ssh(self) -> Path:
        return self.root / "ssh"

    @property
    def ssh_key(self) -> Path:
        return self.ssh / "id_ed25519"

    @property
    def known_hosts(self) -> Path:
        return self.ssh / "known_hosts"

    @property
    def run(self) -> Path:
        return self.root / "run"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def hub_sock(self) -> Path:
        return self.run / "hub.sock"

    @property
    def hub_pid(self) -> Path:
        return self.run / "hub.pid"

    @property
    def hub_log(self) -> Path:
        return self.logs / "hub.log"

    # Synthetic instance and the deploy control plane (slice 2). Nothing here is the person's:
    # `instance` mirrors the layout of the real `instance/`, `config_file` is the AT_WS_CONFIG.

    @property
    def instance(self) -> Path:
        return self.root / "instance"

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.yaml"

    @property
    def ws_state(self) -> Path:
        return self.config_dir / "state"

    @property
    def keys(self) -> Path:
        return self.root / "keys"

    @property
    def age_key(self) -> Path:
        return self.keys / "age.txt"

    @property
    def ansible_home(self) -> Path:
        return self.root / "ansible"

    @property
    def collections(self) -> Path:
        return self.ansible_home / "collections"

    @property
    def tmp(self) -> Path:
        return self.root / "tmp"

    @property
    def agent_sock(self) -> Path:
        return self.run / "agent.sock"

    @property
    def control_dir(self) -> Path:
        return self.run / "cp"

    def apply_log(self, name: str) -> Path:
        return self.logs / f"apply-{name}.log"

    def node_dir(self, name: str) -> Path:
        return self.root / "nodes" / name

    def disk(self, name: str) -> Path:
        return self.node_dir(name) / "disk.qcow2"

    def seed_dir(self, name: str) -> Path:
        return self.node_dir(name) / "seed"

    def seed_iso(self, name: str) -> Path:
        return self.node_dir(name) / "seed.iso"

    def qmp(self, name: str) -> Path:
        return self.run / f"{name}.qmp"

    def pidfile(self, name: str) -> Path:
        return self.run / f"{name}.pid"

    def serial_log(self, name: str) -> Path:
        return self.logs / f"{name}-serial.log"

    def sockets(self, names: list[str]) -> list[Path]:
        return [self.hub_sock, self.agent_sock, *(self.qmp(name) for name in names)]


def check_socket_paths(paths: Paths, names: list[str]) -> None:
    """Unix sockets fit `sun_path` and carry no comma (QEMU option separator)."""
    for sock in paths.sockets(names):
        text = str(sock)
        if len(text.encode()) > SUN_PATH_MAX:
            raise StateError(f"caminho de socket longo demais ({len(text)} bytes): {text}; "
                             "use um XDG_DATA_HOME mais curto")
        if "," in text:
            raise StateError(f"vírgula no caminho do estado: {text}")


def ensure_private_dir(path: Path) -> None:
    """Create `path` as `0700`; refuse a symlink or a directory others can enter."""
    if path.is_symlink():
        raise StateError(f"recuso symlink no estado do lab: {path}")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode != 0o700:
        raise StateError(f"{path} com modo {oct(mode)}; o estado precisa ser 0700")


def prepare(paths: Paths, names: list[str]) -> None:
    """Create the state tree with `0700` everywhere and the ownership marker."""
    check_socket_paths(paths, names)
    if paths.root.exists() and not paths.marker.exists() and any(paths.root.iterdir()):
        raise StateError(f"{paths.root} existe e não é do lab (sem {MARKER}); recuso usar")
    for directory in (paths.root, paths.images, paths.ssh, paths.run, paths.logs):
        ensure_private_dir(directory)
    for name in names:
        ensure_private_dir(paths.node_dir(name))
        ensure_private_dir(paths.seed_dir(name))
    if not paths.marker.exists():
        paths.marker.write_text("estado do redemoinho lab; apagar o diretório apaga o lab\n",
                                encoding="utf-8")


def read_state(paths: Paths) -> dict:
    """`lab.json`, or an empty dict when the lab was never brought up."""
    try:
        return json.loads(paths.state_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        raise StateError(f"lab.json ilegível: {exc}") from exc


def write_state(paths: Paths, state: dict) -> None:
    """Write `lab.json` atomically, `0600`."""
    tmp = paths.state_file.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, paths.state_file)


def read_pid(pidfile: Path) -> int | None:
    try:
        text = pidfile.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return int(text) if text.isdigit() and int(text) > 0 else None


def pid_owned(pid: int | None, root: Path) -> bool:
    """True when `pid` is alive and its command line names this state directory.

    The check on `/proc/<pid>/cmdline` keeps a reused PID from passing as a lab process.
    """
    if pid is None:
        return False
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False
    return (str(root) + "/").encode() in raw


def running(paths: Paths, names: list[str]) -> dict[str, int]:
    """Lab processes alive now: `{"hub": pid, "<node>": pid}`."""
    alive: dict[str, int] = {}
    hub = read_pid(paths.hub_pid)
    if pid_owned(hub, paths.root):
        alive["hub"] = hub  # type: ignore[assignment]
    for name in names:
        pid = read_pid(paths.pidfile(name))
        if pid_owned(pid, paths.root):
            alive[name] = pid  # type: ignore[assignment]
    return alive


def unix_sockets_allowed() -> bool:
    """False when the system refuses `socket(AF_UNIX)` (a seccomp sandbox, for example)."""
    try:
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).close()
    except OSError:
        return False
    return True


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def pick_port() -> int:
    """A free TCP port on 127.0.0.1, chosen by the kernel."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def ssh_banner(port: int, timeout: float = 1.0) -> bool:
    """True when 127.0.0.1:port answers with an SSH banner."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as conn:
            conn.settimeout(timeout)
            return conn.recv(8).startswith(b"SSH-")
    except OSError:
        return False


def remove_tree(paths: Paths, keep_images: bool = False) -> None:
    """Delete the state directory; only one that carries the lab marker."""
    root = paths.root
    if not root.exists():
        return
    if root.is_symlink() or not root.is_dir():
        raise StateError(f"{root} não é diretório do lab; recuso apagar")
    if root.name != STATE_NAME or not paths.marker.is_file():
        raise StateError(f"{root} sem a marca {MARKER}; recuso apagar")
    if not keep_images:
        shutil.rmtree(root)
        return
    for child in root.iterdir():
        if child == paths.images:
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    paths.marker.write_text("estado do redemoinho lab; apagar o diretório apaga o lab\n",
                            encoding="utf-8")
