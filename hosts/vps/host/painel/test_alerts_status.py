"""Status (Beszel) e histórico de alertas (ntfy) da API do painel ().

Os stubs fazem o papel dos dois serviços: a API lê, normaliza e devolve o mínimo.
O histórico é persistido no SQLite: quando o stub esquece as mensagens (o cache do
ntfy de 24 h venceu) o alerta continua na resposta.
"""

from __future__ import annotations

import datetime as dt

import pytest

from conftest import ApiClient, Stub, start_api, stop_api
from upstream import AlertSource, MetricsSource, UpstreamError, normalize_alert

NTFY_TOKEN = "tk_teste_nao_real"
BESZEL_TOKEN = "token-beszel-nao-real"
NOW = int(dt.datetime.now(dt.timezone.utc).timestamp())


def _iso(epoch: int) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def _message(identifier: str, epoch: int, priority: int, title: str = "Aviso") -> dict:
    return {
        "id": identifier,
        "time": epoch,
        "event": "message",
        "topic": "alerts",
        "title": title,
        "message": "corpo do alerta",
        "priority": priority,
    }


@pytest.fixture
def api(pki, tmp_path, ntfy_stub, beszel_stub):
    server, app, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
        ntfy_token=NTFY_TOKEN,
        beszel_token=BESZEL_TOKEN,
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        yield client, app, ntfy_stub, beszel_stub
    finally:
        stop_api(server, thread)


def test_status_maps_nas_and_services(api):
    client, _, _, (stub, state) = api
    state["systems"] = [
        {"name": "nas", "status": "up"},
        {"name": "vps", "status": "up"},
        {"name": "desktop", "status": "down"},
    ]
    status, document = client.get("/api/status")
    assert status == 200
    assert document["nas"] == "up"
    assert document["services"] == [
        {"name": "painel", "state": "up"},
        {"name": "desktop", "state": "down"},
        {"name": "vps", "state": "up"},
    ]
    dt.datetime.fromisoformat(document["updated_at"].replace("Z", "+00:00"))
    assert stub.headers[-1]["authorization"] == BESZEL_TOKEN


def test_status_with_beszel_down_keeps_the_panel_up(api):
    client, _, _, (_, state) = api
    state["status"] = 500
    status, document = client.get("/api/status")
    assert status == 200
    assert document["nas"] == "down"
    assert document["services"] == [{"name": "painel", "state": "up"}]


def test_alerts_ingest_levels_and_order(api):
    client, _, (stub, state), _ = api
    state["messages"] = [
        _message("um", NOW - 600, 5, "NAS fora do ar"),
        _message("dois", NOW, 3, "Disco em 85%"),
        {"event": "open", "id": "ignorar"},
    ]
    status, document = client.get("/api/alerts")
    assert status == 200
    assert [alert["id"] for alert in document["alerts"]] == ["dois", "um"]
    assert document["alerts"][0] == {
        "id": "dois",
        "title": "Disco em 85%",
        "message": "corpo do alerta",
        "level": "default",
        "at": _iso(NOW),
    }
    assert document["alerts"][1]["level"] == "max"
    assert stub.headers[-1]["authorization"] == f"Bearer {NTFY_TOKEN}"


def test_alerts_limit(api):
    client, _, (_, state), _ = api
    state["messages"] = [
        _message("a", NOW - 200, 1),
        _message("b", NOW - 100, 2),
        _message("c", NOW, 3),
    ]
    status, document = client.get("/api/alerts?limit=1")
    assert status == 200
    assert len(document["alerts"]) == 1
    assert document["alerts"][0]["id"] == "c"

    for query in ("?limit=0", "?limit=201", "?limit=x"):
        status, _ = client.get(f"/api/alerts{query}")
        assert status == 400, query


def test_alerts_survive_ntfy_cache_expiry_and_restart(api, pki, tmp_path):
    client, _, (_, state), _ = api
    state["messages"] = [_message("persistente", NOW - 300, 4)]
    assert len(client.get("/api/alerts")[1]["alerts"]) == 1

    # O cache de 24 h do ntfy venceu: a fonte fica vazia e a API responde do SQLite.
    state["messages"] = []
    assert len(client.get("/api/alerts")[1]["alerts"]) == 1

    # Restart: novo servidor, mesmo diretório de dados, mesma resposta.
    server, _, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url="",
        beszel_url="",
    )
    restarted = ApiClient(server.server_address[1], pki)
    try:
        status, document = restarted.get("/api/alerts")
        assert status == 200
        assert [alert["id"] for alert in document["alerts"]] == ["persistente"]
    finally:
        stop_api(server, thread)


def test_normalize_alert_discards_non_messages_and_missing_fields():
    assert normalize_alert({"event": "open", "id": "x", "time": 1}, "alerts") is None
    assert normalize_alert({"id": "x", "time": 1}, "alerts") is not None
    assert normalize_alert({"event": "message", "time": 1}, "alerts") is None
    assert normalize_alert({"event": "message", "id": "x"}, "alerts") is None
    assert normalize_alert("nao-e-mapa", "alerts") is None


def test_sources_send_the_configured_token():
    def responder(path):
        if "/api/collections/systems/records" in path:
            return 200, {"items": []}
        return 200, b""

    stub = Stub(responder)
    try:
        AlertSource(stub.url, "tk_abc", "alerts").fetch()
        assert stub.headers[-1]["authorization"] == "Bearer tk_abc"
        assert MetricsSource(stub.url, "tok", "nas").status() == {"nas": "down", "services": []}
        assert stub.headers[-1]["authorization"] == "tok"
    finally:
        stub.close()


def test_sources_fail_closed_without_url():
    with pytest.raises(UpstreamError):
        AlertSource("", "", "alerts").fetch()
    with pytest.raises(UpstreamError):
        MetricsSource("", "", "nas").status()


def test_alert_source_rejects_bad_topic():
    with pytest.raises(ValueError):
        AlertSource("http://127.0.0.1:1", "", "alerts/../x")
