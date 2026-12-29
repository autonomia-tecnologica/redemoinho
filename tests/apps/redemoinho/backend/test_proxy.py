"""Modo atrás do Caddy: o certificado do aparelho chega por cabeçalho em loopback.

O Caddy do NAS termina o mTLS e repassa o certificado em `X-Redemoinho-Client-Cert`
(base64 DER). A API só confia no cabeçalho quando a conexão vem de 127.0.0.1 e
reconfere cadeia, validade e revogação. Cabeçalho de fora do loopback é forja e
é recusado, mesmo com um certificado válido.
"""

from __future__ import annotations

import base64
import http.client
import json
import ssl

import pytest

from conftest import ApiClient, start_api, stop_api

import http_api

HEADER = "X-Redemoinho-Client-Cert"
CLIENT_IP_HEADER = "X-Redemoinho-Client-IP"


def _der_b64(path) -> str:
    pem = path.read_text(encoding="ascii")
    return base64.b64encode(ssl.PEM_cert_to_DER_cert(pem)).decode("ascii")


class ProxyClient:
    """HTTP simples para a API em modo proxy (sem TLS)."""

    def __init__(self, port: int):
        self.port = port

    def request(self, method: str, path: str, body: dict | None = None,
                headers: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        payload = None if body is None else json.dumps(body).encode("utf-8")
        all_headers = dict(headers or {})
        if payload is not None:
            all_headers["Content-Type"] = "application/json"
        try:
            connection.request(method, path, body=payload, headers=all_headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read().decode("utf-8"))
        finally:
            connection.close()

    def get(self, path: str, cert: str | None = None):
        headers = {HEADER: _der_b64(cert)} if cert is not None else {}
        return self.request("GET", path, headers=headers)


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
        trust_proxy=True,
        proxy_header=HEADER,
        proxy_client_ip_header=CLIENT_IP_HEADER,
    )
    client = ProxyClient(server.server_address[1])
    try:
        yield client, app, revoked
    finally:
        stop_api(server, thread)


def test_proxy_status_without_header_is_401(api):
    client, _, _ = api
    status, document = client.get("/api/status")
    assert status == 401
    assert "certificado" in document["error"]


def test_proxy_valid_device_certificate_is_accepted(api, pki):
    client, _, _ = api
    status, document = client.get("/api/status", cert=pki["client_cert"])
    assert status == 200
    assert set(document) == {"nas", "services", "hosts", "updated_at", "map"}


def test_proxy_accepts_a_pem_certificate(api, pki):
    """O Caddy manda base64 DER; a verificação também aceita PEM vindo do teste/local."""
    _, app, _ = api
    name, serial = http_api.load_proxy_certificate(
        pki["client_cert"].read_text(encoding="ascii"), app.config.ca_file
    )
    assert name == "celular-a17"
    assert serial == pki["client_serial"]


def test_proxy_revoked_certificate_is_401(api, pki):
    client, _, revoked = api
    revoked.write_text(f"{pki['client_serial']:X}\n", encoding="utf-8")
    status, document = client.get("/api/status", cert=pki["client_cert"])
    assert status == 401
    assert "revogado" in document["error"]


def test_proxy_expired_certificate_is_401(api, pki):
    client, _, _ = api
    status, _ = client.get("/api/status", cert=pki["expired_cert"])
    assert status == 401


def test_proxy_certificate_from_another_ca_is_401(api, pki):
    client, _, _ = api
    status, _ = client.get("/api/status", cert=pki["foreign_cert"])
    assert status == 401


def test_proxy_malformed_header_is_401(api):
    client, _, _ = api
    status, _ = client.request("GET", "/api/status", headers={HEADER: "nao-e-certificado"})
    assert status == 401


def test_proxy_unreadable_revocation_list_fails_closed(api, pki):
    client, _, revoked = api
    revoked.write_text("NAO-E-HEX\n", encoding="utf-8")
    status, _ = client.get("/api/status", cert=pki["client_cert"])
    assert status == 401


def test_enrollment_without_header_works(api, pki):
    client, _, _ = api
    body = {"nonce": "n" * 32, "device": "celular-a17", "csr": pki["csr"].decode("ascii")}
    status, document = client.request("POST", "/api/enroll", body=body)
    assert status == 201
    assert document == {"state": "pending"}


class _Probe:
    """Só o que `_device` usa no modo proxy: endereço remoto, cabeçalhos e resposta."""

    def __init__(self, address: str, headers: dict):
        self.client_address = (address, 1234)
        self.headers = headers
        self.sent: list[tuple[int, dict]] = []

    def _send(self, status: int, document: dict) -> None:
        self.sent.append((status, document))


def test_forged_header_from_outside_loopback_is_refused(api, pki):
    """Cabeçalho de fora do loopback é forja: recusa mesmo com certificado válido."""
    _, app, _ = api
    probe = _Probe("203.0.113.5", {HEADER: _der_b64(pki["client_cert"])})

    device = http_api.make_handler(app)._proxy_device(probe)

    assert device is None
    assert probe.sent == [(401, {"error": "proxy não confiável"})]


def test_header_from_loopback_is_accepted(api, pki):
    _, app, _ = api
    probe = _Probe("127.0.0.1", {HEADER: _der_b64(pki["client_cert"])})

    device = http_api.make_handler(app)._proxy_device(probe)

    assert device is not None
    assert device.common_name == "celular-a17"
    assert probe.sent == []


def test_proxy_mode_refuses_bind_outside_loopback(pki, tmp_path):
    config = http_api.Config(
        ca_file=pki["ca"],
        revoked_file=tmp_path / "revoked.txt",
        data_dir=tmp_path / "data",
        bind="0.0.0.0",
        port=0,
        trust_proxy=True,
    )
    with pytest.raises(ValueError, match="loopback"):
        http_api.build_server(config)


def test_direct_mode_still_uses_tls(pki, tmp_path, ntfy_stub, beszel_stub):
    """O modo direto continua igual: cliente TLS, sem cabeçalho de proxy."""
    server, _, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
    )
    try:
        client = ApiClient(server.server_address[1], pki)
        assert client.get("/api/status", cert=None)[0] == 401
        assert client.get("/api/status", cert="client")[0] == 200
    finally:
        stop_api(server, thread)
