"""Enrollment do Redemoinho: fila sem certificado e aprovação de admin.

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


def test_pending_enrollments_have_global_cap(pki, tmp_path, ntfy_stub, beszel_stub):
    server, _, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
        enroll_per_minute=0,
        enroll_pending_max=2,
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        statuses = [
            client.post("/api/enroll", _body(pki, f"nonce-{letter * 16}"), cert=None)[0]
            for letter in "abc"
        ]
        assert statuses == [201, 201, 429]
    finally:
        stop_api(server, thread)


def _csr_with_names(*common_names: str, cn_type=None) -> str:
    """CSR PEM com um ou mais CN; `cn_type` escolhe a codificação ASN.1 do valor."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    kwargs = {} if cn_type is None else {"_type": cn_type}
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn, **kwargs) for cn in common_names])
    key = ec.generate_private_key(ec.SECP256R1())
    request = x509.CertificateSigningRequestBuilder().subject_name(name).sign(key, hashes.SHA256())
    return request.public_bytes(serialization.Encoding.PEM).decode("utf-8")


def test_csr_asking_for_admin_cn_is_400_and_not_queued(api, pki):
    client, _ = api
    body = _body(pki)
    body["csr"] = _csr_with_names("redemoinho-admin")

    status, document = client.post("/api/enroll", body, cert=None)

    assert status == 400
    assert "admin" in document["error"]
    assert client.get(f"/api/enroll/{NONCE}", cert=None)[0] == 404


def test_csr_with_admin_cn_among_several_is_400(api, pki):
    client, _ = api
    body = _body(pki)
    body["csr"] = _csr_with_names("celular-a17", "redemoinho-admin")

    assert client.post("/api/enroll", body, cert=None)[0] == 400


def test_csr_with_admin_cn_in_bmp_string_is_400(api, pki):
    from cryptography.x509.name import _ASN1Type

    client, _ = api
    body = _body(pki)
    body["csr"] = _csr_with_names("redemoinho-admin", cn_type=_ASN1Type.BMPString)

    assert client.post("/api/enroll", body, cert=None)[0] == 400


def test_csr_cn_is_compared_with_configured_admin_cn(pki, tmp_path, ntfy_stub, beszel_stub):
    server, _, thread = start_api(
        pki,
        tmp_path / "data",
        ntfy_url=ntfy_stub[0].url,
        beszel_url=beszel_stub[0].url,
        admin_cn="ops-redemoinho",
    )
    client = ApiClient(server.server_address[1], pki)
    try:
        allowed = _body(pki, "nonce-aaaaaaaaaaaaaaaa")
        allowed["csr"] = _csr_with_names("redemoinho-admin")
        refused = _body(pki, "nonce-bbbbbbbbbbbbbbbb")
        refused["csr"] = _csr_with_names("ops-redemoinho")

        assert client.post("/api/enroll", allowed, cert=None)[0] == 201
        assert client.post("/api/enroll", refused, cert=None)[0] == 400
    finally:
        stop_api(server, thread)


def test_csr_whose_subject_cannot_be_read_is_400(api, pki):
    import base64

    client, _ = api
    der = base64.b64encode(b"nao-e-der-de-csr").decode("ascii")
    body = _body(pki)
    body["csr"] = f"-----BEGIN CERTIFICATE REQUEST-----\n{der}\n-----END CERTIFICATE REQUEST-----\n"

    status, _ = client.post("/api/enroll", body, cert=None)

    assert status == 400


def test_csr_common_names_reads_every_cn_and_its_encoding():
    import http_api
    from cryptography.x509.name import _ASN1Type

    assert http_api.csr_common_names(_csr_with_names("celular-a17")) == ["celular-a17"]
    assert http_api.csr_common_names(_csr_with_names("a", "b")) == ["a", "b"]
    assert http_api.csr_common_names(_csr_with_names("redemoinho-admin", cn_type=_ASN1Type.BMPString)) == [
        "redemoinho-admin"
    ]
    assert http_api.csr_common_names(pki_free_csr()) == ["celular-a17"]


def pki_free_csr() -> str:
    """CSR PEM de `make_csr`, sem depender da fixture de sessão."""
    from conftest import make_csr

    return make_csr("celular-a17").decode("utf-8")
