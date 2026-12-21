"""QEMU of the lab: accelerator, overlay disks, the machine line, start and stop.

No root and no host network device: each node gets one slirp NIC (internet, with the management
`hostfwd` bound to 127.0.0.1 only) and, when it is on the house LAN, one `-netdev stream` NIC
connected as a client to the hub socket. The edge node (the VPS) also forwards its port 443 to
`127.0.0.1:<edge_port>`, and every node reaches that port at the VPS "public" address through a
`guestfwd` whose command is the lab relay (lab_relay): the internet between the VPS and the house. QEMU daemonizes with a pidfile; stop goes through the
QMP of `redemoinho vm` (ACPI powerdown, then quit) and only then signals.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from lab_reuse import vm_lib
from lab_state import Paths, pid_owned, read_pid
from lab_topology import EDGE_NODE, EDGE_PUBLIC_IP, Node

QEMU = "qemu-system-x86_64"
QEMU_IMG = "qemu-img"
KVM_DEVICE = Path("/dev/kvm")
ACCELS = ("auto", "kvm", "tcg")
HUB_RECONNECT_MS = 1000
ENTRY = Path(__file__).resolve().parent / "redemoinho-lab"


class QemuError(RuntimeError):
    """QEMU or qemu-img failed; the message is for the person."""


def kvm_usable(device: Path = KVM_DEVICE) -> bool:
    return device.exists() and os.access(device, os.R_OK | os.W_OK)


def pick_accel(choice: str, device: Path = KVM_DEVICE) -> str:
    """`kvm` or `tcg`; `auto` uses KVM when `/dev/kvm` is usable without root."""
    if choice not in ACCELS:
        raise QemuError(f"acelerador inválido: {choice!r} (use {', '.join(ACCELS)})")
    if choice == "auto":
        return "kvm" if kvm_usable(device) else "tcg"
    if choice == "kvm" and not kvm_usable(device):
        raise QemuError(f"{device} ausente ou sem permissão; use --accel tcg (lento) "
                        "ou dê acesso ao KVM ao seu usuário (decisão da pessoa, fora do lab)")
    return choice


def overlay_argv(base: Path, disk: Path, size_gb: int, qemu_img: str = QEMU_IMG) -> list[str]:
    return [qemu_img, "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", str(base), str(disk),
            f"{size_gb}G"]


def create_overlay(base: Path, disk: Path, size_gb: int, qemu_img: str = QEMU_IMG) -> bool:
    """qcow2 overlay over the checked image; an existing disk is kept (down/up preserves it)."""
    if disk.exists():
        return False
    result = subprocess.run(overlay_argv(base, disk, size_gb, qemu_img),
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise QemuError(f"qemu-img falhou para {disk.name}: {result.stderr.strip()[-300:]}")
    disk.chmod(0o600)
    return True


def _no_comma(path: Path) -> str:
    text = str(path)
    if "," in text or not path.is_absolute():
        raise QemuError(f"caminho inválido para o QEMU: {text}")
    return text


def inet_netdev(node: Node, port: int, edge_port: int | None, python: str | None = None) -> str:
    """The slirp netdev: management hostfwd, the edge hostfwd (VPS) and the edge guestfwd (all)."""
    netdev = f"user,id=inet,hostfwd=tcp:127.0.0.1:{port}-:22"
    if edge_port is None:
        return netdev
    if not 1024 <= edge_port <= 65535 or edge_port == port:
        raise QemuError(f"porta da borda inválida: {edge_port}")
    if node.name == EDGE_NODE:
        netdev += f",hostfwd=tcp:127.0.0.1:{edge_port}-:443"
    python = python or sys.executable
    relay = f"{_no_comma(Path(python))} -I {_no_comma(ENTRY)} relay {edge_port}"
    return netdev + f",guestfwd=tcp:{EDGE_PUBLIC_IP}:443-cmd:{relay}"


def qemu_argv(paths: Paths, node: Node, port: int, accel: str, qemu: str = QEMU,
              edge_port: int | None = None) -> list[str]:
    """Machine line of one node; every path is absolute and comma-free."""
    if accel not in ("kvm", "tcg"):
        raise QemuError(f"acelerador inválido: {accel!r}")
    if not 1024 <= port <= 65535:
        raise QemuError(f"porta de gerência inválida: {port}")
    argv = [
        qemu,
        "-name", f"redemoinho-lab-{node.name}",
        "-machine", "q35",
        "-accel", "kvm" if accel == "kvm" else "tcg,thread=multi",
        "-cpu", "host" if accel == "kvm" else "max",
        "-smp", str(node.cpus),
        "-m", str(node.mem_mb),
        "-drive", f"file={_no_comma(paths.disk(node.name))},if=virtio,format=qcow2",
        "-drive", f"file={_no_comma(paths.seed_iso(node.name))},if=virtio,format=raw,readonly=on",
        "-netdev", inet_netdev(node, port, edge_port),
        "-device", f"virtio-net-pci,netdev=inet,mac={node.inet_mac}",
    ]
    if node.lan is not None:
        argv += [
            "-netdev",
            f"stream,id=lan,server=off,addr.type=unix,addr.path={_no_comma(paths.hub_sock)},"
            f"reconnect-ms={HUB_RECONNECT_MS}",
            "-device", f"virtio-net-pci,netdev=lan,mac={node.lan.mac}",
        ]
    argv += [
        "-device", "virtio-rng-pci",
        "-display", "none",
        "-serial", f"file:{_no_comma(paths.serial_log(node.name))}",
        "-monitor", "none",
        "-qmp", f"unix:{_no_comma(paths.qmp(node.name))},server=on,wait=off",
        "-pidfile", _no_comma(paths.pidfile(node.name)),
        "-daemonize",
    ]
    return argv


def start(paths: Paths, node: Node, port: int, accel: str, qemu: str = QEMU,
          edge_port: int | None = None) -> int:
    """Start the node daemonized; return its pid (checked against the state directory)."""
    paths.pidfile(node.name).unlink(missing_ok=True)
    try:
        result = subprocess.run(qemu_argv(paths, node, port, accel, qemu, edge_port),
                                capture_output=True,
                                text=True, timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        raise QemuError(f"QEMU de {node.name} não voltou em 120 s") from exc
    if result.returncode != 0:
        raise QemuError(f"QEMU de {node.name} falhou: {result.stderr.strip()[-400:]}")
    pid = read_pid(paths.pidfile(node.name))
    if not pid_owned(pid, paths.root):
        raise QemuError(f"QEMU de {node.name} não ficou no ar (veja {paths.serial_log(node.name)})")
    return pid  # type: ignore[return-value]


def _wait_gone(pid: int, root: Path, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pid_owned(pid, root):
            return True
        time.sleep(0.5)
    return not pid_owned(pid, root)


def stop(paths: Paths, name: str, pid: int, timeout: float, force: bool = False,
         say=print) -> str:
    """Stop one node: ACPI powerdown, then QMP quit, then SIGTERM/SIGKILL. Returns how."""
    lib = vm_lib()
    sock = str(paths.qmp(name))
    if not force:
        try:
            lib.qmp_send(sock, [lib.qmp_message("system_powerdown")])
            if _wait_gone(pid, paths.root, timeout):
                return "desligou (ACPI)"
            say(f"{name}: não desligou em {timeout:.0f} s; mando quit")
        except lib.LibError as exc:
            say(f"{name}: QMP sem resposta ({exc}); mando quit")
    try:
        lib.qmp_send(sock, [lib.qmp_message("quit")])
        if _wait_gone(pid, paths.root, 10):
            return "parado (quit)"
    except lib.LibError:
        pass
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if not pid_owned(pid, paths.root):
            break
        os.kill(pid, sig)
        if _wait_gone(pid, paths.root, 5):
            return f"parado ({sig.name})"
    return "parado" if not pid_owned(pid, paths.root) else "ainda no ar"
