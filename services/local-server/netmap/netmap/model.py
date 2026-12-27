"""Modelo do mapa da rede: nós e serviços, sem YAML e sem HTML.

O `load` preenche estes objetos e o `render` só lê. Manter o modelo separado deixa a
validação testável sem gerar página.
"""

from __future__ import annotations

from dataclasses import dataclass

# Ordem fixa de exibição: a máquina da pessoa, o servidor da casa e a borda pública.
ROLE_ORDER = {"desktop": 0, "nas": 1, "server": 2, "gateway": 3}
ROLE_LABELS = {
    "desktop": "Desktop",
    "nas": "NAS",
    "server": "Servidor",
    "gateway": "Gateway",
}

# Origem de cada linha: o catálogo do desktop ou um bloco da VPS.
SOURCE_CATALOG = "catalog"
SOURCE_VPS_APP = "vps-app"
SOURCE_VPS_API = "vps-api"


class MapError(ValueError):
    """Entrada inválida. A mensagem diz qual arquivo e qual campo corrigir."""


@dataclass(frozen=True)
class Service:
    """Um serviço da topologia, já validado."""

    name: str
    label: str
    description: str
    note: str
    port: int
    node: str
    source: str
    host: str | None = None
    exposure: str | None = None
    login: str | None = None
    gate: str | None = None
    bind: str | None = None


@dataclass(frozen=True)
class Node:
    """Uma máquina da topologia e o que ela serve."""

    name: str
    role: str
    address: str
    tag: str | None
    groups: tuple[str, ...]
    services: tuple[Service, ...]

    @property
    def role_label(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)


@dataclass(frozen=True)
class NetworkMap:
    """A topologia inteira, pronta para renderizar."""

    domain: str
    authelia_host: str
    authelia_port: int
    nodes: tuple[Node, ...]

    @property
    def service_count(self) -> int:
        return sum(len(node.services) for node in self.nodes)
