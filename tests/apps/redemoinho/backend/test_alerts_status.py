"""Status (Beszel) e histórico de alertas (ntfy) da API do Redemoinho.

Os stubs fazem o papel dos dois serviços: a API lê, normaliza e devolve o mínimo.
O histórico é persistido no SQLite: quando o stub esquece as mensagens (o cache do
ntfy de 24 h venceu) o alerta continua na resposta.
"""

from __future__ import annotations

import datetime as dt

import pytest

import alert
from conftest import ApiClient, Stub, start_api, stop_api
from upstream import AlertSource, MetricsSource, UpstreamError, normalize_alert

NTFY_TOKEN = "tk_teste_nao_real"
BESZEL_TOKEN = "token-beszel-nao-real"
NOW = int(dt.datetime.now(dt.timezone.utc).timestamp())


def _iso(epoch: int) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def _message(identifier: str, epoch: int, priority: int, title: str | None = None) -> dict:
    return {
        "id": identifier,
        "time": epoch,
        "event": "message",
        "topic": "alerts",
        "title": title if title is not None else f"Aviso {identifier}",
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
        {"name": "api", "state": "up"},
        {"name": "desktop", "state": "down"},
        {"name": "vps", "state": "up"},
    ]
    dt.datetime.fromisoformat(document["updated_at"].replace("Z", "+00:00"))
    assert stub.headers[-1]["authorization"] == BESZEL_TOKEN


def test_status_with_beszel_down_keeps_the_api_up(api):
    client, _, _, (_, state) = api
    state["status"] = 500
    status, document = client.get("/api/status")
    assert status == 200
    assert document["nas"] == "up"  # a API roda no NAS: se respondeu, ele esta no ar
    assert document["services"] == [{"name": "api", "state": "up"}]


def test_alerts_ingest_schema_fields_and_order(api):
    client, _, (stub, state), _ = api
    state["messages"] = [
        _message("um", NOW - 600, 5, "NAS fora do ar"),
        _message("dois", NOW, 3, "Disco em 85%"),
        {"event": "open", "id": "ignorar"},
    ]
    status, document = client.get("/api/alerts")
    assert status == 200
    alerts = document["alerts"]
    assert [alert["title"] for alert in alerts] == ["Disco em 85%", "NAS fora do ar"]
    first = alerts[0]
    assert first["id"] == alert.occurrence_id(
        "ntfy", "disco-em-85", "availability", _iso(NOW))
    assert first["dedup_key"] == "ntfy.disco-em-85.availability"
    assert first["source"] == "ntfy"
    assert first["asset"] == "disco-em-85"
    assert first["kind"] == "availability"
    assert first["severity"] == "critical"
    assert first["state"] == "open"
    assert first["title"] == "Disco em 85%"
    assert first["message"] == "corpo do alerta"
    assert first["since"] == _iso(NOW)
    assert first["observed_at"] == _iso(NOW)
    assert first["freshness"] == "current"
    assert first["acknowledged_at"] is None
    assert first["resolved_at"] is None
    assert first["silenced_until"] is None
    assert first["silence_reason"] is None
    # Campos legados continuam na resposta para o cliente antigo.
    assert first["level"] == "max"
    assert first["at"] == _iso(NOW)
    assert stub.headers[-1]["authorization"] == f"Bearer {NTFY_TOKEN}"


def test_alerts_dedup_by_dedup_key_keeps_the_latest_occurrence(api):
    client, _, (_, state), _ = api
    state["messages"] = [
        _message("antigo", NOW - 600, 5, "NAS fora do ar"),
        _message("novo", NOW - 60, 5, "NAS fora do ar"),
    ]
    status, document = client.get("/api/alerts")
    assert status == 200
    alerts = document["alerts"]
    assert len(alerts) == 1
    assert alerts[0]["dedup_key"] == "ntfy.nas-fora-do-ar.availability"
    assert alerts[0]["since"] == _iso(NOW - 60)
    assert alerts[0]["observed_at"] == _iso(NOW - 60)


def test_alerts_keep_state_open_when_the_source_is_stale(api):
    client, app, _, _ = api
    now = dt.datetime.now(dt.timezone.utc)
    observed = (now - dt.timedelta(hours=1)).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    since = (now - dt.timedelta(hours=2)).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    record = alert.new_alert(
        source="beszel",
        asset="nas",
        kind="availability",
        title="NAS fora do ar",
        message="O NAS está inacessível desde 08/12 14:05. Verifique energia e rede.",
        since=since,
        observed_at=observed,
    )
    assert app.store.add_alert(record)
    status, document = client.get("/api/alerts")
    assert status == 200
    item = next(item for item in document["alerts"] if item["id"] == record["id"])
    assert item["state"] == "open"
    assert item["freshness"] == "stale"
    assert item["resolved_at"] is None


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
    assert document["alerts"][0]["title"] == "Aviso c"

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
        assert [alert["title"] for alert in document["alerts"]] == ["Aviso persistente"]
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
