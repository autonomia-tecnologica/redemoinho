"""Gerador do netmap.json do Redemoinho a partir do modelo declarativo."""

from __future__ import annotations

from netmap.document import build_api_document


def model() -> dict:
    return {
        "values": {"LOCAL_SERVER_LAN_IP": {"value": "192.0.2.6"}},
        "entities": [
            {"id": "provider", "kind": "external", "role": "provider", "name": "Provedora",
             "expected": "up", "click": {"summary": "Borda"}},
            {"id": "modem-huawei", "kind": "asset", "role": "modem", "name": "Modem Huawei",
             "expected": "up"},
            {"id": "router-deco", "kind": "asset", "role": "router", "name": "Roteador Deco",
             "expected": "up"},
            {"id": "nas", "kind": "asset", "role": "server", "name": "NAS", "layer": ["lan"],
             "expected": "up",
             "addresses": [{"family": "ipv4", "scope": "lan", "value": "ref:LOCAL_SERVER_LAN_IP"}],
             "click": {"summary": "Servidor", "docs": ["docs/x.md"], "token": "nao-entra"}},
            {"id": "net:lan", "kind": "network", "role": "lan", "name": "LAN",
             "expected": "up"},
        ],
        "relations": [
            {"id": "r-provider-modem", "from": "provider", "to": "modem-huawei",
             "layer": "wan", "transport": "ethernet"},
            {"id": "r-modem-router", "from": "modem-huawei", "to": "router-deco",
             "layer": "physical", "transport": "ethernet"},
            {"id": "r-router-nas", "from": "router-deco", "to": "nas",
             "layer": "physical", "transport": "ethernet"},
            {"id": "r-lan-nas", "from": "net:lan", "to": "nas", "layer": "lan",
             "transport": "ethernet"},
        ],
    }


def test_document_keeps_assets_and_drops_network_nodes():
    document = build_api_document(model(), "2026-01-01T00:00:00Z")
    ids = [node["id"] for node in document["nodes"]]
    assert ids == ["modem-huawei", "nas", "provider", "router-deco"]
    assert "net:lan" not in ids
    edge_ids = [edge["id"] for edge in document["edges"]]
    assert "r-router-nas" in edge_ids
    assert "r-lan-nas" not in edge_ids


def test_click_metadata_is_filtered_and_address_is_resolved():
    document = build_api_document(model())
    nas = next(node for node in document["nodes"] if node["id"] == "nas")
    assert nas["address"] == "192.0.2.6"
    assert nas["click"] == {"summary": "Servidor", "docs": ["docs/x.md"]}
    assert "token" not in nas["click"]
    assert nas["expected"] == "up"
