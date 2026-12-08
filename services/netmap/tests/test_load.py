"""Testes de parsing e validação das três fontes do mapa (services.yaml, people.yaml, vps.yaml)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from conftest import CATALOG, PEOPLE, VPS, write_inputs
from netmap.load import MapError, load_network

REPO = Path(__file__).resolve().parents[3]
# Dados reais ficam na instância: só roda com NETMAP_DATA apontando para ela (senão pula).
REAL_DATA = Path(os.environ["NETMAP_DATA"]) if os.environ.get("NETMAP_DATA") else None
REAL_CATALOG = REAL_DATA / "services.yaml" if REAL_DATA else None
REAL_PEOPLE = REAL_DATA / "people.yaml" if REAL_DATA else None
REAL_VPS = REAL_DATA / "vps.yaml" if REAL_DATA else None


def load(tmp_path: Path, **texts):
    return load_network(*write_inputs(tmp_path, **texts))


def test_loads_the_three_sources(tmp_path):
    network = load(tmp_path)
    assert network.domain == "example.test"
    assert (network.authelia_host, network.authelia_port) == ("192.0.2.2", 9091)
    assert [node.name for node in network.nodes] == ["desktop", "nas", "gateway"]
    assert [node.role for node in network.nodes] == ["desktop", "nas", "gateway"]
    assert network.service_count == 5


def test_services_are_grouped_and_sorted_by_node(tmp_path):
    network = load(tmp_path)
    by_name = {node.name: node for node in network.nodes}
    assert [svc.name for svc in by_name["desktop"].services] == ["lauda"]
    assert [svc.name for svc in by_name["nas"].services] == ["sync", "webapp"]
    assert [svc.name for svc in by_name["gateway"].services] == ["apps", "painel"]
    assert by_name["nas"].tag == "tag:homenas"
    assert by_name["nas"].groups == ("admins",)
    assert by_name["gateway"].tag is None


def test_internal_service_has_no_route(tmp_path):
    """Exposure internal (painel/monitor no loopback) entra no mapa sem host nem login."""
    catalog = CATALOG + """  - name: monitor
    node: nas
    port: 3001
    exposure: internal
    note: painel interno no loopback.
"""
    network = load(tmp_path, catalog=catalog)
    monitor = next(
        svc for node in network.nodes for svc in node.services if svc.name == "monitor"
    )
    assert monitor.exposure == "internal"
    assert monitor.host is None and monitor.login is None and monitor.gate is None


def test_local_service_has_no_route(tmp_path):
    network = load(tmp_path)
    sync = next(svc for node in network.nodes for svc in node.services if svc.name == "sync")
    assert sync.exposure == "local"
    assert sync.host is None and sync.login is None and sync.gate is None


def test_default_login_and_gate(tmp_path):
    network = load(tmp_path)
    lauda = next(svc for node in network.nodes for svc in node.services if svc.name == "lauda")
    assert lauda.login == "authelia"
    assert lauda.gate == "admin"


@pytest.mark.skipif(REAL_DATA is None, reason="defina NETMAP_DATA com a pasta de dados da instância")
def test_real_inputs_carry_the_netmap_entry():
    network = load_network(REAL_CATALOG, REAL_PEOPLE, REAL_VPS)
    assert network.domain
    assert [node.name for node in network.nodes] == ["desktop", "nas", "gateway"]
    netmap = next(
        svc for node in network.nodes for svc in node.services if svc.name == "netmap"
    )
    assert netmap.host == "map"
    assert netmap.port == 8094
    assert netmap.node == "nas"
    assert netmap.exposure == "admin"
    assert netmap.login == "authelia"
    assert network.service_count >= 20


@pytest.mark.parametrize(
    ("catalog", "message"),
    [
        (CATALOG.replace("node: nas", "node: antigo", 1), "`node` precisa ser um de nodes"),
        (CATALOG.replace("port: 8096", "port: 49374"), "porta 49374 já usada"),
        (CATALOG.replace("port: 22000\n    exposure: local", "port: 22000\n    exposure: local\n    login: authelia"), "exposure local não tem"),
        (CATALOG.replace("port: 49374\n    exposure: admin", "port: 49374\n    exposure: admin\n    login: none"), "exige `note`"),
        (CATALOG.replace("host: webapp", "host: lauda"), "`host` repetido"),
    ],
)
def test_rejects_invalid_catalog(tmp_path, catalog, message):
    with pytest.raises(MapError, match=message):
        load(tmp_path, catalog=catalog)


@pytest.mark.parametrize(
    ("people", "message"),
    [
        (PEOPLE.replace('  nas: "tag:homenas"\n', '  nas: "tag:homenas"\n  antigo: "tag:homedesktop"\n'), "`node_tags` cita nó ausente"),
        (PEOPLE.replace('  nas: "tag:homenas"\n', ""), "tem rota e não está em `node_tags`"),
        (PEOPLE.replace('nas: "tag:homenas"', 'nas: "tag:nova"'), "ausente em `tags`"),
        (PEOPLE.replace("groups: [guest]", "groups: [root]"), "groups` inválido"),
    ],
)
def test_rejects_invalid_people(tmp_path, people, message):
    with pytest.raises(MapError, match=message):
        load(tmp_path, people=people)


@pytest.mark.parametrize(
    ("vps", "message"),
    [
        (VPS.replace("host: apps", "host: webapp"), "repete um serviço do catálogo"),
        (VPS.replace("bind: 192.0.2.2", "bind: 192.0.2.9"), "`bind` precisa ser o `vps_tailnet_ip`"),
    ],
)
def test_rejects_invalid_vps(tmp_path, vps, message):
    with pytest.raises(MapError, match=message):
        load(tmp_path, vps=vps)


def test_rejects_authelia_outside_the_vps(tmp_path):
    catalog = CATALOG.replace("upstream: 192.0.2.2:9091", "upstream: 192.0.2.9:9091")
    with pytest.raises(MapError, match="`authelia.upstream` precisa apontar"):
        load(tmp_path, catalog=catalog)


def test_rejects_gateway_node_name_collision(tmp_path):
    catalog = CATALOG.replace(
        "  nas: 192.0.2.6\n",
        "  nas: 192.0.2.6\n  gateway: 192.0.2.9\n",
    )
    with pytest.raises(MapError, match="`gateway` é reservado"):
        load(tmp_path, catalog=catalog)


def test_rejects_duplicate_app_port(tmp_path):
    vps = VPS.replace(
        "apps:\n  - name: apps\n    host: apps\n    port: 8700\n",
        "apps:\n  - name: apps\n    host: apps\n    port: 8700\n"
        "  - name: outro\n    host: outro\n    port: 8700\n",
    )
    with pytest.raises(MapError, match="já usada por outro app da VPS"):
        load(tmp_path, vps=vps)


def test_rejects_duplicate_app_name(tmp_path):
    vps = VPS.replace(
        "apps:\n  - name: apps\n    host: apps\n    port: 8700\n",
        "apps:\n  - name: apps\n    host: apps\n    port: 8700\n"
        "  - name: apps\n    host: outro\n    port: 8701\n",
    )
    with pytest.raises(MapError, match="app repetido"):
        load(tmp_path, vps=vps)


def test_rejects_app_named_painel(tmp_path):
    vps = VPS.replace("name: apps\n    host: apps", "name: painel\n    host: apps")
    with pytest.raises(MapError, match="já é nome de um app"):
        load(tmp_path, vps=vps)


def test_rejects_missing_catalog_key(tmp_path):
    with pytest.raises(MapError, match="falta a chave `authelia`"):
        load(tmp_path, catalog=CATALOG.replace("authelia:\n", "auth:\n"))


def test_rejects_unreadable_yaml(tmp_path):
    with pytest.raises(MapError, match="não consegui ler"):
        write_inputs(tmp_path)
        (tmp_path / "vps.yaml").write_text("apps: [", encoding="utf-8")
        load_network(tmp_path / "services.yaml", tmp_path / "people.yaml", tmp_path / "vps.yaml")
