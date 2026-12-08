"""Contrato do mapa da rede: estado, layout, clique e a rota /api/netmap."""

from __future__ import annotations

import json
from pathlib import Path

import netmap
from conftest import ApiClient, start_api, stop_api

LIMITS = netmap.Limits()


def document() -> dict:
    return {
        "version": 1,
        "generated_at": "2026-01-01T00:00:00Z",
        "nodes": [
            {"id": "provider", "kind": "external", "role": "provider", "label": "Provedora",
             "expected": "up", "click": {"summary": "Provedora da casa"}},
            {"id": "modem-huawei", "kind": "asset", "role": "modem", "label": "Modem Huawei",
             "expected": "up", "click": {"summary": "Sem agente"}},
            {"id": "router-deco", "kind": "asset", "role": "router", "label": "Roteador Deco",
             "expected": "up"},
            {"id": "nas", "kind": "asset", "role": "server", "layer": ["lan"], "label": "NAS",
             "expected": "up", "address": "192.0.2.6",
             "click": {"summary": "Servidor da casa", "docs": ["docs/services/backup.md"],
                       "threats": ["E-07"]}},
            {"id": "kvm", "kind": "asset", "role": "kvm", "label": "KVM", "expected": "off"},
            {"id": "printer", "kind": "asset", "role": "printer", "label": "Impressora",
             "expected": "maintenance"},
        ],
        "edges": [
            {"id": "provider-modem", "from": "provider", "to": "modem-huawei",
             "layer": "wan", "transport": "ethernet", "label": "WAN"},
            {"id": "modem-router", "from": "modem-huawei", "to": "router-deco",
             "layer": "physical", "transport": "ethernet"},
            {"id": "router-nas", "from": "router-deco", "to": "nas",
             "layer": "physical", "transport": "ethernet"},
            {"id": "router-kvm", "from": "router-deco", "to": "kvm",
             "layer": "physical", "transport": "ethernet"},
            {"id": "router-printer", "from": "router-deco", "to": "printer",
             "layer": "physical", "transport": "usb"},
        ],
    }


def write_document(tmp_path: Path) -> Path:
    target = tmp_path / "netmap.json"
    target.write_text(json.dumps(document()), encoding="utf-8")
    return target


def test_state_machine_never_turns_missing_reading_into_ok():
    assert netmap.derive_state("up", {}, LIMITS) == ("unknown", "sem leitura")
    assert netmap.derive_state("up", {"age_s": 901}, LIMITS)[0] == "unknown"
    assert netmap.derive_state("up", {"reachable": False, "age_s": 5}, LIMITS)[0] == "bad"
    assert netmap.derive_state("up", {"reachable": False, "age_s": 600}, LIMITS)[0] == "warn"
    state, reason = netmap.derive_state("up", {"reachable": True, "age_s": 0}, LIMITS)
    assert (state, reason) == ("ok", "no ar e recente")


def test_expected_off_and_maintenance_win_without_respawning_bad():
    assert netmap.derive_state("off", {"reachable": False, "age_s": 10}, LIMITS)[0] == "off"
    assert netmap.derive_state("off", {"reachable": True, "age_s": 10}, LIMITS)[0] == "warn"
    assert netmap.derive_state("maintenance", {"reachable": False, "age_s": 1},
                               LIMITS)[0] == "maintenance"


def test_edge_state_follows_the_worst_end():
    assert netmap.derive_edge("ok", "bad") == "bad"
    assert netmap.derive_edge("ok", "warn") == "warn"
    assert netmap.derive_edge("off", "ok") == "off"
    assert netmap.derive_edge("ok", "ok") == "ok"


def test_shape_and_layout_put_provider_far_and_house_near(tmp_path):
    source = write_document(tmp_path)
    snapshot = netmap.Netmap(source, LIMITS).snapshot(
        beszel={"nas": "up", "services": []}, kuma=None)
    by_id = {node["id"]: node for node in snapshot["nodes"]}
    assert by_id["provider"]["shape"] == "provider"
    assert by_id["nas"]["shape"] == "nas"
    assert by_id["modem-huawei"]["shape"] == "modem"
    assert by_id["provider"]["position"]["x"] == 0.0
    assert by_id["modem-huawei"]["position"]["x"] == -1.0
    assert by_id["nas"]["position"]["x"] < by_id["modem-huawei"]["position"]["x"]


def test_snapshot_uses_live_beszel_and_declared_off(tmp_path):
    source = write_document(tmp_path)
    snapshot = netmap.Netmap(source, LIMITS).snapshot(
        beszel={"nas": "up", "services": []}, kuma=None)
    by_id = {node["id"]: node for node in snapshot["nodes"]}
    assert by_id["nas"]["state"] == "ok"
    assert by_id["nas"]["source"] == "beszel"
    assert by_id["kvm"]["state"] == "off"
    assert by_id["printer"]["state"] == "maintenance"
    assert by_id["modem-huawei"]["state"] == "unknown"
    assert by_id["router-deco"]["state"] == "unknown"
    assert by_id["provider"]["state"] == "unknown"
    assert by_id["nas"]["click"]["summary"] == "Servidor da casa"
    assert by_id["nas"]["since"] is None


def test_since_records_a_transition(tmp_path):
    source = write_document(tmp_path)
    graph = netmap.Netmap(source, LIMITS)
    first = graph.snapshot(beszel={"nas": "up", "services": []}, kuma=None)
    assert {node["id"]: node for node in first["nodes"]}["nas"]["since"] is None
    second = graph.snapshot(beszel={"nas": "down", "services": []}, kuma=None)
    nas = {node["id"]: node for node in second["nodes"]}["nas"]
    assert nas["state"] == "bad"
    assert nas["since"] is not None


def test_api_serves_the_map_without_token(tmp_path, pki, beszel_stub):
    stub, state = beszel_stub
    state["systems"] = [{"name": "nas", "status": "up"}]
    source = write_document(tmp_path)
    server, _, thread = start_api(
        pki, tmp_path, beszel_url=stub.url, netmap_file=source,
        beszel_token="segredo-do-beszel")
    try:
        client = ApiClient(server.server_address[1], pki)
        status, body = client.get("/api/netmap")
        assert status == 200
        assert body["source"] == "netmap.json"
        assert len(body["nodes"]) == 6
        states = {node["id"]: node["state"] for node in body["nodes"]}
        assert states["nas"] == "ok"
        assert states["kvm"] == "off"
        assert states["printer"] == "maintenance"
        assert states["modem-huawei"] == "unknown"
        assert "segredo-do-beszel" not in json.dumps(body)
    finally:
        stop_api(server, thread)


def test_api_requires_device_certificate(tmp_path, pki, beszel_stub):
    stub, state = beszel_stub
    state["systems"] = []
    source = write_document(tmp_path)
    server, _, thread = start_api(pki, tmp_path, beszel_url=stub.url, netmap_file=source)
    try:
        client = ApiClient(server.server_address[1], pki)
        status, body = client.get("/api/netmap", cert=None)
        assert status == 401
        assert "error" in body
    finally:
        stop_api(server, thread)


def test_missing_document_is_unavailable_not_ok(tmp_path, pki):
    missing = tmp_path / "sem-mapa.json"
    server, _, thread = start_api(pki, tmp_path, netmap_file=missing)
    try:
        client = ApiClient(server.server_address[1], pki)
        status, body = client.get("/api/netmap")
        assert status == 503
        assert "error" in body
    finally:
        stop_api(server, thread)
