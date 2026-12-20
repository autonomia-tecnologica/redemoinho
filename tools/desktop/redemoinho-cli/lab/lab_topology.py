"""Topology and image pins of `redemoinho lab`, in closed form.

`topology.json` (next to this file) declares the nodes and `deps/pins/lab-images.txt` the dated
image URLs and their sha256. Both are read as data and validated here: a node name, MAC, address
or URL outside the closed form is refused before anything touches the disk.
"""
from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TOPOLOGY_FILE = HERE / "topology.json"
PINS_FILE = REPO / "deps" / "pins" / "lab-images.txt"

NODE_NAME = re.compile(r"^[a-z][a-z0-9-]{0,15}$")
IFNAME = re.compile(r"^[a-z][a-z0-9]{1,14}$")
MAC = re.compile(r"^52:54:00(:[0-9a-f]{2}){3}$")
IMAGE_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{0,31}$")
IMAGE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.qcow2$")
IMAGE_URL = re.compile(r"^https://[A-Za-z0-9.-]+/[A-Za-z0-9._/-]+\.qcow2$")
SHA256 = re.compile(r"^sha256:([0-9a-f]{64})$")
DOMAIN = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
USER = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
# The edge of the lab: the node that plays the VPS and its "public" address as every node sees it
# (a slirp guestfwd per VM, lab_qemu). The lab edge names resolve to it (lab_edge).
EDGE_NODE = "vps"
EDGE_PUBLIC_IP = "10.0.2.100"
MEM_RANGE = (512, 32768)
CPU_RANGE = (1, 16)
DISK_RANGE = (4, 200)


class TopologyError(ValueError):
    """Topology or pin outside the closed form."""


@dataclass(frozen=True)
class Image:
    ident: str
    filename: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Lan:
    mac: str
    ifname: str
    ip: str


@dataclass(frozen=True)
class Node:
    name: str
    image: str
    mem_mb: int
    cpus: int
    disk_gb: int
    role: str
    inet_mac: str
    lan: Lan | None


@dataclass(frozen=True)
class Topology:
    domain: str
    user: str
    lan_cidr: str
    nodes: tuple[Node, ...]
    images: dict[str, Image]

    def node(self, name: str) -> Node:
        for node in self.nodes:
            if node.name == name:
                return node
        raise TopologyError(f"nó desconhecido: {name!r} (nós: {', '.join(self.names())})")

    def names(self) -> list[str]:
        return [node.name for node in self.nodes]

    @property
    def prefixlen(self) -> int:
        return ipaddress.ip_network(self.lan_cidr).prefixlen

    def lan_macs(self) -> list[str]:
        return [node.lan.mac for node in self.nodes if node.lan]


def _int_in(value: object, bounds: tuple[int, int], what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not bounds[0] <= value <= bounds[1]:
        raise TopologyError(f"{what} fora da faixa {bounds[0]}..{bounds[1]}: {value!r}")
    return value


def _match(pattern: re.Pattern[str], value: object, what: str) -> str:
    if not isinstance(value, str) or not pattern.match(value):
        raise TopologyError(f"{what} inválido: {value!r}")
    return value


def parse_pins(text: str) -> dict[str, Image]:
    """`<id> <arquivo> <url> sha256:<hash>` per line; comments and blank lines are skipped."""
    images: dict[str, Image] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 4:
            raise TopologyError(f"pin de imagem na linha {number}: esperava 4 campos")
        ident = _match(IMAGE_ID, parts[0], "id de imagem")
        filename = _match(IMAGE_FILE, parts[1], "arquivo de imagem")
        url = _match(IMAGE_URL, parts[2], "URL de imagem")
        if not url.endswith("/" + filename):
            raise TopologyError(f"URL de {ident} não termina no arquivo {filename}")
        digest = SHA256.match(parts[3])
        if not digest:
            raise TopologyError(f"sha256 de {ident} inválido")
        if ident in images:
            raise TopologyError(f"imagem repetida nos pins: {ident}")
        images[ident] = Image(ident, filename, url, digest.group(1))
    return images


def parse_topology(data: object, images: dict[str, Image]) -> Topology:
    """Validated topology: unique names, MACs and LAN addresses, images that exist in the pins."""
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise TopologyError("topology.json sem schema 1")
    domain = _match(DOMAIN, data.get("domain"), "domínio")
    user = _match(USER, data.get("user"), "usuário")
    lan = data.get("lan")
    if not isinstance(lan, dict):
        raise TopologyError("topology.json sem lan")
    try:
        network = ipaddress.ip_network(lan.get("cidr"), strict=True)
    except (TypeError, ValueError) as exc:
        raise TopologyError(f"cidr da LAN inválido: {exc}") from exc
    if not network.is_private or network.version != 4:
        raise TopologyError("a LAN do lab precisa ser IPv4 privada")
    raw_nodes = data.get("nodes")
    if not isinstance(raw_nodes, dict) or not raw_nodes:
        raise TopologyError("topology.json sem nós")
    nodes: list[Node] = []
    macs: set[str] = set()
    addresses: set[str] = set()
    for name, raw in raw_nodes.items():
        _match(NODE_NAME, name, "nome de nó")
        if not isinstance(raw, dict):
            raise TopologyError(f"nó {name} não é objeto")
        image = raw.get("image")
        if image not in images:
            raise TopologyError(f"nó {name}: imagem {image!r} sem pin em deps/pins/lab-images.txt")
        inet_mac = _match(MAC, raw.get("inet_mac"), f"MAC de internet de {name}")
        lan_node = None
        if raw.get("lan") is not None:
            raw_lan = raw["lan"]
            if not isinstance(raw_lan, dict):
                raise TopologyError(f"nó {name}: lan não é objeto")
            mac = _match(MAC, raw_lan.get("mac"), f"MAC de LAN de {name}")
            ifname = _match(IFNAME, raw_lan.get("ifname"), f"interface de LAN de {name}")
            try:
                address = ipaddress.ip_address(raw_lan.get("ip"))
            except (TypeError, ValueError) as exc:
                raise TopologyError(f"IP de LAN de {name} inválido") from exc
            if address not in network or address in (network.network_address,
                                                      network.broadcast_address):
                raise TopologyError(f"IP de LAN de {name} fora de {network}")
            if str(address) in addresses:
                raise TopologyError(f"IP de LAN repetido: {address}")
            addresses.add(str(address))
            if mac in macs:
                raise TopologyError(f"MAC repetido: {mac}")
            macs.add(mac)
            lan_node = Lan(mac, ifname, str(address))
        if inet_mac in macs:
            raise TopologyError(f"MAC repetido: {inet_mac}")
        macs.add(inet_mac)
        role = raw.get("role", "")
        if not isinstance(role, str):
            raise TopologyError(f"papel de {name} não é texto")
        nodes.append(Node(
            name=name,
            image=image,
            mem_mb=_int_in(raw.get("mem_mb"), MEM_RANGE, f"RAM de {name}"),
            cpus=_int_in(raw.get("cpus"), CPU_RANGE, f"vCPUs de {name}"),
            disk_gb=_int_in(raw.get("disk_gb"), DISK_RANGE, f"disco de {name}"),
            role=role,
            inet_mac=inet_mac,
            lan=lan_node,
        ))
    return Topology(domain, user, str(network), tuple(nodes), images)


def load(topology_file: Path = TOPOLOGY_FILE, pins_file: Path = PINS_FILE) -> Topology:
    """Read and validate `topology.json` and the image pins."""
    try:
        images = parse_pins(pins_file.read_text(encoding="utf-8"))
        data = json.loads(topology_file.read_text(encoding="utf-8"))
    except OSError as exc:
        raise TopologyError(f"não li a topologia: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise TopologyError(f"topology.json não é JSON: {exc}") from exc
    return parse_topology(data, images)


def select(topology: Topology, only: list[str] | None) -> list[Node]:
    """Nodes to act on: all of them, or the names in `only` (each must exist)."""
    if not only:
        return list(topology.nodes)
    return [topology.node(name) for name in dict.fromkeys(only)]
