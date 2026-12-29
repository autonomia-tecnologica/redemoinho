"""mTLS da API do Redemoinho: cadeia, validade e revogação.

O ssl faz a cadeia e a data no handshake (`CERT_OPTIONAL`, para o enrollment sem
certificado). A API responde 401 sem certificado e com certificado revogado; a
lista de revogação ilegível falha fechado. Certificado de outra CA e certificado
vencido não chegam ao handler: o handshake recusa.
"""

from __future__ import annotations

import ssl

import pytest

from conftest import CLIENT_CN, ApiClient, start_api, stop_api

import http_api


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
    assert set(document) == {"nas", "services", "hosts", "updated_at", "map"}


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


class _DeviceProbe:
    """Só o que `Handler._device` usa: o certificado do par e a resposta enviada."""

    def __init__(self, peer: dict):
        self.peer = peer
        self.sent: list[tuple[int, dict]] = []

    def _peer(self) -> dict:
        return self.peer

    def _send(self, status: int, document: dict) -> None:
        self.sent.append((status, document))


def _subject(common_name: str = CLIENT_CN) -> tuple:
    return ((("commonName", common_name),),)


@pytest.mark.parametrize(
    "peer",
    [
        {"subject": _subject()},
        {"subject": _subject(), "serialNumber": "0"},
        {"subject": _subject(), "serialNumber": ""},
        {"subject": _subject(), "serialNumber": "NAO-E-HEX"},
    ],
    ids=["sem-serial", "serial-zero", "serial-vazio", "serial-ilegivel"],
)
def test_device_without_usable_serial_is_401_before_revocation(api, peer):
    _, app, _ = api
    checked: list[int] = []
    app.revocations.is_revoked = lambda serial: checked.append(serial) or False
    probe = _DeviceProbe(peer)

    device = http_api.make_handler(app)._device(probe)

    assert device is None
    assert probe.sent == [(401, {"error": "certificado sem série válida"})]
    assert checked == []


def test_device_with_serial_goes_through_revocation_check(api):
    _, app, _ = api
    checked: list[int] = []
    app.revocations.is_revoked = lambda serial: checked.append(serial) or False
    probe = _DeviceProbe({"subject": _subject(), "serialNumber": "1A"})

    device = http_api.make_handler(app)._device(probe)

    assert device is not None and device.serial == 0x1A
    assert checked == [0x1A]
    assert probe.sent == []


def test_stalled_handshake_does_not_block_accept(pki, tmp_path, ntfy_stub, beszel_stub):
    import socket

    server, _, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
    )
    stalled = socket.create_connection(("127.0.0.1", server.server_address[1]))
    try:
        # Conexão que abre TCP e não fala TLS: não pode segurar o accept dos outros.
        client = ApiClient(server.server_address[1], pki)
        assert client.get("/api/status", cert=None)[0] == 401
    finally:
        stalled.close()
        stop_api(server, thread)
