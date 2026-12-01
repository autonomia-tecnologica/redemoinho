"""mTLS da API do painel: cadeia, validade e revogação ().

O ssl faz a cadeia e a data no handshake (`CERT_OPTIONAL`, para o enrollment sem
certificado). A API responde 401 sem certificado e com certificado revogado; a
lista de revogação ilegível falha fechado. Certificado de outra CA e certificado
vencido não chegam ao handler: o handshake recusa.
"""

from __future__ import annotations

import ssl

import pytest

from conftest import ApiClient, start_api, stop_api


@pytest.fixture
def api(pki, tmp_path, ntfy_stub, beszel_stub):
    revoked = tmp_path / "revoked.txt"
    revoked.write_text("# nenhuma série revogada\n", encoding="utf-8")
    server, app, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
        revoked_file=revoked,
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        yield client, app, revoked
    finally:
        stop_api(server, thread)


def test_status_without_certificate_is_401(api):
    client, _, _ = api
    status, document = client.get("/api/status", cert=None)
    assert status == 401
    assert "certificado" in document["error"]


def test_alerts_without_certificate_is_401(api):
    client, _, _ = api
    status, _ = client.get("/api/alerts", cert=None)
    assert status == 401


def test_valid_device_certificate_is_accepted(api):
    client, _, _ = api
    status, document = client.get("/api/status")
    assert status == 200
    assert set(document) == {"nas", "services", "updated_at"}


def test_revoked_certificate_is_401(api):
    client, _, revoked = api
    revoked.write_text(f"{client.pki['client_serial']:X}\n", encoding="utf-8")
    status, document = client.get("/api/status")
    assert status == 401
    assert "revogado" in document["error"]


def test_unreadable_revocation_list_fails_closed(api):
    client, _, revoked = api
    revoked.write_text("NAO-E-HEX\n", encoding="utf-8")
    status, _ = client.get("/api/status")
    assert status == 401


def test_expired_certificate_fails_handshake(api):
    client, _, _ = api
    with pytest.raises((ssl.SSLError, OSError)):
        client.get("/api/status", cert="expired")


def test_certificate_from_another_ca_fails_handshake(api):
    client, _, _ = api
    with pytest.raises((ssl.SSLError, OSError)):
        client.get("/api/status", cert="foreign")


def test_unknown_path_is_404_not_a_route(api):
    client, _, _ = api
    status, document = client.get("/api/beszel")
    assert status == 404
    assert document == {"error": "não encontrado"}
    assert "beszel" not in str(document)


def test_response_does_not_leak_upstream(api, ntfy_stub, beszel_stub):
    client, _, _ = api
    status, document = client.get("/api/status")
    text = repr(document)
    assert status == 200
    assert ntfy_stub[0].url not in text
    assert beszel_stub[0].url not in text
    assert "token" not in text.lower()
