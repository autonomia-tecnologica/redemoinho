"""Enrollment do painel (): fila sem certificado e aprovação de admin.

O celular posta o CSR com nonce; o desktop aprova com o certificado de admin. A API
não emite nada: só guarda a fila no SQLite e devolve o certificado aprovado. Sem
certificado de admin a aprovação é 403; o nonce é de uso único.
"""

from __future__ import annotations

import pytest

from conftest import ApiClient, start_api, stop_api

NONCE = "nonce-0123456789abcdef"


@pytest.fixture
def api(pki, tmp_path, ntfy_stub, beszel_stub):
    server, app, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        yield client, app
    finally:
        stop_api(server, thread)


def _body(pki, nonce: str = NONCE) -> dict:
    return {
        "csr": pki["csr"].decode("utf-8"),
        "nonce": nonce,
        "device": "celular-a17",
    }


def _certificate(pki) -> str:
    return pki["client_cert"].read_text(encoding="utf-8")


def test_create_enrollment_without_certificate(api, pki):
    client, _ = api
    status, document = client.post("/api/enroll", _body(pki), cert=None)
    assert status == 201
    assert document == {"state": "pending"}


def test_get_enrollment_without_certificate_is_pending_then_approved(api, pki):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    status, document = client.get(f"/api/enroll/{NONCE}", cert=None)
    assert status == 200
    assert document == {"state": "pending", "certificate": None}

    status, _ = client.post(
        f"/api/enroll/{NONCE}/approve",
        {"certificate": _certificate(pki)},
        cert="admin",
    )
    assert status == 200

    status, document = client.get(f"/api/enroll/{NONCE}", cert=None)
    assert status == 200
    assert document["state"] == "approved"
    assert "BEGIN CERTIFICATE" in document["certificate"]


def test_approval_requires_admin_certificate(api, pki):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    status, document = client.post(
        f"/api/enroll/{NONCE}/approve", {"certificate": _certificate(pki)}
    )
    assert status == 403
    assert "admin" in document["error"]


def test_approval_without_certificate_is_401(api, pki):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    status, _ = client.post(
        f"/api/enroll/{NONCE}/approve", {"certificate": _certificate(pki)}, cert=None
    )
    assert status == 401


def test_denied_enrollment(api, pki):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    status, document = client.post(
        f"/api/enroll/{NONCE}/approve", {"denied": True}, cert="admin"
    )
    assert status == 200
    assert document == {"state": "denied"}
    _, document = client.get(f"/api/enroll/{NONCE}", cert=None)
    assert document == {"state": "denied", "certificate": None}


def test_nonce_is_single_use(api, pki):
    client, _ = api
    assert client.post("/api/enroll", _body(pki), cert=None)[0] == 201
    status, document = client.post("/api/enroll", _body(pki), cert=None)
    assert status == 409
    assert "nonce" in document["error"]


def test_unknown_nonce_is_404(api):
    client, _ = api
    status, _ = client.get("/api/enroll/nonce-inexistente-0123", cert=None)
    assert status == 404


def test_rejects_invalid_fields(api, pki):
    client, _ = api
    cases = [
        {"csr": pki["csr"].decode(), "nonce": "curto", "device": "celular"},
        {"csr": "nao-e-pem", "nonce": NONCE, "device": "celular"},
        {"csr": pki["csr"].decode(), "nonce": NONCE, "device": ""},
        {"nonce": NONCE, "device": "celular"},
    ]
    for body in cases:
        status, _ = client.post("/api/enroll", body, cert=None)
        assert status == 400, body


def test_approval_rejects_invalid_certificate(api, pki):
    client, _ = api
    client.post("/api/enroll", _body(pki), cert=None)
    status, _ = client.post(
        f"/api/enroll/{NONCE}/approve", {"certificate": "nao-e-pem"}, cert="admin"
    )
    assert status == 400


def test_enroll_is_rate_limited(pki, tmp_path, ntfy_stub, beszel_stub):
    server, _, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
        enroll_per_minute=2,
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        first = client.post("/api/enroll", _body(pki, "nonce-aaaaaaaaaaaaaaaa"), cert=None)[0]
        second = client.post("/api/enroll", _body(pki, "nonce-bbbbbbbbbbbbbbbb"), cert=None)[0]
        third = client.post("/api/enroll", _body(pki, "nonce-cccccccccccccccc"), cert=None)[0]
        assert (first, second, third) == (201, 201, 429)
    finally:
        stop_api(server, thread)
