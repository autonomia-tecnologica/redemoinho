"""cloud-init seed of each lab node: `user-data`, `meta-data`, `network-config` v2 and the ISO.

The texts are rendered from validated topology values only (names, MACs and addresses already in
closed form, the public key checked here), so nothing in them comes from the real instance. The
ISO carries the `CIDATA` label (NoCloud) and exactly the three file names; both are checked before
any VM boots.
"""
from __future__ import annotations

import ipaddress
import json
import re
import subprocess
from pathlib import Path

from lab_topology import Node, Topology

SEED_FILES = ("user-data", "meta-data", "network-config")
VOLUME_ID = "CIDATA"
PUBKEY = re.compile(r"^ssh-ed25519 [A-Za-z0-9+/]{68} [A-Za-z0-9@._-]{1,64}$")
RUN_ID = re.compile(r"^[0-9a-f]{12}$")
INET_IFNAME = "wan0"
# slirp's fixed user network: guest, gateway and DNS (QEMU defaults for `-netdev user`).
SLIRP_GUEST = "10.0.2.15/24"
SLIRP_GATEWAY = "10.0.2.2"
SLIRP_DNS = "10.0.2.3"
ISO_PVD_OFFSET = 16 * 2048
ISO_VOLUME_ID_SLICE = slice(40, 72)


class SeedError(RuntimeError):
    """Seed outside the closed form."""


def check_pubkey(pubkey: str) -> str:
    key = pubkey.strip()
    if not PUBKEY.match(key):
        raise SeedError("chave pública do lab fora do formato ssh-ed25519")
    return key


def user_data(topology: Topology, node: Node, pubkey: str) -> str:
    """`#cloud-config`: the lab account with the lab key, hostname, no password, no root SSH."""
    key = json.dumps(check_pubkey(pubkey))
    return "\n".join([
        "#cloud-config",
        f"hostname: {node.name}",
        f"fqdn: {node.name}.{topology.domain}",
        "manage_etc_hosts: true",
        "disable_root: true",
        "ssh_pwauth: false",
        "users:",
        f"  - name: {topology.user}",
        "    shell: /bin/bash",
        "    lock_passwd: true",
        '    sudo: "ALL=(ALL) NOPASSWD:ALL"',
        "    ssh_authorized_keys:",
        f"      - {key}",
        "",
    ])


def meta_data(node: Node, run_id: str) -> str:
    """NoCloud `meta-data`; the instance id is stable across `down`/`up` of the same lab."""
    if not RUN_ID.match(run_id):
        raise SeedError(f"run id inválido: {run_id!r}")
    return f"instance-id: redemoinho-lab-{run_id}-{node.name}\nlocal-hostname: {node.name}\n"


def network_config(topology: Topology, node: Node) -> str:
    """`network-config` v2, static: the slirp NIC and, for LAN nodes, the hub NIC matched by MAC."""
    lines = [
        "version: 2",
        "ethernets:",
        f"  {INET_IFNAME}:",
        "    match:",
        f'      macaddress: "{node.inet_mac}"',
        f"    set-name: {INET_IFNAME}",
        "    dhcp4: false",
        f"    addresses: [{SLIRP_GUEST}]",
        "    routes:",
        "      - to: default",
        f"        via: {SLIRP_GATEWAY}",
        "    nameservers:",
        f"      addresses: [{SLIRP_DNS}]",
    ]
    if node.lan is not None:
        address = ipaddress.ip_interface(f"{node.lan.ip}/{topology.prefixlen}")
        lines += [
            f"  {node.lan.ifname}:",
            "    match:",
            f'      macaddress: "{node.lan.mac}"',
            f"    set-name: {node.lan.ifname}",
            "    dhcp4: false",
            f"    addresses: [{address.with_prefixlen}]",
        ]
    return "\n".join(lines) + "\n"


def render(topology: Topology, node: Node, pubkey: str, run_id: str) -> dict[str, str]:
    return {
        "user-data": user_data(topology, node, pubkey),
        "meta-data": meta_data(node, run_id),
        "network-config": network_config(topology, node),
    }


def write_seed(seed_dir: Path, files: dict[str, str]) -> None:
    """Write the three seed files (and nothing else) into `seed_dir`."""
    if tuple(sorted(files)) != tuple(sorted(SEED_FILES)):
        raise SeedError(f"seed precisa de exatamente {', '.join(SEED_FILES)}")
    for stale in seed_dir.iterdir():
        if stale.name not in SEED_FILES:
            raise SeedError(f"arquivo estranho no seed: {stale}")
    for name, text in files.items():
        (seed_dir / name).write_text(text, encoding="utf-8")
        (seed_dir / name).chmod(0o600)


def xorriso_argv(seed_dir: Path, iso: Path, xorriso: str = "xorriso") -> list[str]:
    """xorriso in mkisofs mode, with each file grafted by name so the ISO holds only these."""
    argv = [xorriso, "-as", "mkisofs", "-quiet", "-output", str(iso), "-volid", VOLUME_ID,
            "-joliet", "-rock", "-graft-points"]
    argv += [f"{name}={seed_dir / name}" for name in SEED_FILES]
    return argv


def volume_id(iso: Path) -> str:
    """Volume identifier read from the ISO 9660 primary volume descriptor."""
    with iso.open("rb") as handle:
        handle.seek(ISO_PVD_OFFSET)
        pvd = handle.read(2048)
    if len(pvd) < 72 or pvd[0:6] != b"\x01CD001":
        raise SeedError(f"{iso.name} não é ISO 9660")
    return pvd[ISO_VOLUME_ID_SLICE].decode("ascii", "replace").strip()


def build_iso(seed_dir: Path, iso: Path, xorriso: str = "xorriso") -> None:
    """Build and check the seed ISO: the three names exist and the label is CIDATA."""
    for name in SEED_FILES:
        if not (seed_dir / name).is_file():
            raise SeedError(f"falta {name} em {seed_dir}")
    if iso.exists():
        iso.unlink()
    result = subprocess.run(xorriso_argv(seed_dir, iso, xorriso), capture_output=True, text=True)
    if result.returncode != 0:
        raise SeedError(f"xorriso falhou: {result.stderr.strip()[-400:]}")
    label = volume_id(iso)
    if label != VOLUME_ID:
        raise SeedError(f"seed {iso} com rótulo {label!r}; o cloud-init espera {VOLUME_ID}")
    iso.chmod(0o600)
