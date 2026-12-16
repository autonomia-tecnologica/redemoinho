"""Fixtures da API do Redemoinho: PKI temporária, stubs de ntfy/Beszel e cliente mTLS.

Nada abre no desktop e nada toca a rede real: os stubs escutam em 127.0.0.1 e a API
sobe em porta efêmera. A CA, os certificados e o SQLite vivem em `tmp_path`.
"""

from __future__ import annotations

import datetime as dt
import http.client
import ipaddress
import json
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

BACKEND = Path(__file__).resolve().parents[4] / "apps" / "redemoinho" / "backend"
sys.path.insert(0, str(BACKEND))

import http_api  # noqa: E402

CLIENT_CN = "celular-a17"
ADMIN_CN = "redemoinho-admin"
AGENT_CN = "redemoinho-agent-nas"
SERVER_NAME = "api.test"


def _name(common_name: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def make_ca(common_name: str):
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(_name(common_name))
        .issuer_name(_name(common_name))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    return key, certificate


def make_leaf(ca_key, ca_cert, common_name: str, *, eku, days: int = 30,
              not_before=None, not_after=None, san=None):
    now = dt.datetime.now(dt.timezone.utc)
    start = not_before or now - dt.timedelta(minutes=5)
    end = not_after or now + dt.timedelta(days=days)
    key = ec.generate_private_key(ec.SECP256R1())
    builder = (
        x509.CertificateBuilder()
        .subject_name(_name(common_name))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(end)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([eku]), critical=False)
        # AKI/SKI: the default client context of Python 3.13+ is X.509 strict.
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
    )
    if san:
        builder = builder.add_extension(x509.SubjectAlternativeName(san), critical=False)
    return key, builder.sign(ca_key, hashes.SHA256())


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def _cert_pem(certificate) -> bytes:
    return certificate.public_bytes(serialization.Encoding.PEM)


def _key_pem(key) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def make_csr(common_name: str) -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(_name(common_name))
        .sign(key, hashes.SHA256())
    )
    return request.public_bytes(serialization.Encoding.PEM)


@pytest.fixture(scope="session")
def pki(tmp_path_factory):
    root = tmp_path_factory.mktemp("pki")
    ca_key, ca_cert = make_ca("Redemoinho CA de teste")
    other_key, other_cert = make_ca("Outra CA de teste")

    server_key, server_cert = make_leaf(
        ca_key, ca_cert, SERVER_NAME, eku=ExtendedKeyUsageOID.SERVER_AUTH,
        san=[x509.DNSName(SERVER_NAME), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))],
    )
    client_key, client_cert = make_leaf(
        ca_key, ca_cert, CLIENT_CN, eku=ExtendedKeyUsageOID.CLIENT_AUTH
    )
    admin_key, admin_cert = make_leaf(
        ca_key, ca_cert, ADMIN_CN, eku=ExtendedKeyUsageOID.CLIENT_AUTH
    )
    agent_key, agent_cert = make_leaf(
        ca_key, ca_cert, AGENT_CN, eku=ExtendedKeyUsageOID.CLIENT_AUTH
    )
    foreign_key, foreign_cert = make_leaf(
        other_key, other_cert, "aparelho-de-fora", eku=ExtendedKeyUsageOID.CLIENT_AUTH
    )
    now = dt.datetime.now(dt.timezone.utc)
    expired_key, expired_cert = make_leaf(
        ca_key, ca_cert, "celular-vencido", eku=ExtendedKeyUsageOID.CLIENT_AUTH,
        not_before=now - dt.timedelta(days=10), not_after=now - dt.timedelta(days=1),
    )

    files = {
        "ca": _write(root / "ca.pem", _cert_pem(ca_cert)),
        "other_ca": _write(root / "other-ca.pem", _cert_pem(other_cert)),
        "server_cert": _write(root / "server.pem", _cert_pem(server_cert)),
        "server_key": _write(root / "server.key", _key_pem(server_key)),
        "client_cert": _write(root / "client.pem", _cert_pem(client_cert)),
        "client_key": _write(root / "client.key", _key_pem(client_key)),
        "admin_cert": _write(root / "admin.pem", _cert_pem(admin_cert)),
        "admin_key": _write(root / "admin.key", _key_pem(admin_key)),
        "agent_cert": _write(root / "agent.pem", _cert_pem(agent_cert)),
        "agent_key": _write(root / "agent.key", _key_pem(agent_key)),
        "foreign_cert": _write(root / "foreign.pem", _cert_pem(foreign_cert)),
        "foreign_key": _write(root / "foreign.key", _key_pem(foreign_key)),
        "expired_cert": _write(root / "expired.pem", _cert_pem(expired_cert)),
        "expired_key": _write(root / "expired.key", _key_pem(expired_key)),
        "revoked": _write(root / "revoked.txt", b"# vazia\n"),
        "client_serial": client_cert.serial_number,
        "admin_serial": admin_cert.serial_number,
        "csr": make_csr("celular-a17"),
    }
    return files


class ApiClient:
    """Cliente HTTPS com certificado opcional; hostname conferido contra o SAN."""

    def __init__(self, port: int, pki: dict):
        self.port = port
        self.pki = pki

    def _context(self, cert: str | None):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # O TLS do servidor é do Caddy (no teste, uma CA própria); a CA do Redemoinho
        # só importa para o certificado de cliente.
        context.load_verify_locations(cafile=str(self.pki.get("tls_ca", self.pki["ca"])))
        context.check_hostname = True
        if cert:
            context.load_cert_chain(
                certfile=str(self.pki[f"{cert}_cert"]),
                keyfile=str(self.pki[f"{cert}_key"]),
            )
        return context

    def request(self, method: str, path: str, body: dict | None = None, cert: str = "client"):
        connection = http.client.HTTPSConnection(
            "127.0.0.1", self.port, context=self._context(cert), timeout=10
        )
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        try:
            connection.request(method, path, body=payload, headers=headers)
            response = connection.getresponse()
            raw = response.read()
            return response.status, json.loads(raw.decode("utf-8"))
        finally:
            connection.close()

    def get(self, path: str, cert: str = "client"):
        return self.request("GET", path, cert=cert)

    def post(self, path: str, body: dict, cert: str = "client"):
        return self.request("POST", path, body, cert=cert)


class Stub:
    """Servidor HTTP local com resposta mutável; registra cabeçalhos recebidos."""

    def __init__(self, responder):
        self.responder = responder
        self.headers: list[dict] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                stub.headers.append({k.lower(): v for k, v in self.headers.items()})
                status, payload = stub.responder(self.path)
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, fmt, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


@pytest.fixture
def ntfy_stub():
    state = {"messages": [], "status": 200}
    stub = Stub(lambda path: (state["status"], "\n".join(
        json.dumps(message) for message in state["messages"]
    ).encode()))
    try:
        yield stub, state
    finally:
        stub.close()


@pytest.fixture
def beszel_stub():
    state = {"systems": [], "status": 200}
    stub = Stub(lambda path: (state["status"], {"items": state["systems"]}))
    try:
        yield stub, state
    finally:
        stub.close()


def start_api(pki: dict, data_dir: Path, *, ntfy_url: str = "", beszel_url: str = "",
              **overrides):
    config = http_api.Config(
        tls_cert=pki["server_cert"],
        tls_key=pki["server_key"],
        ca_file=pki["ca"],
        revoked_file=pki["revoked"],
        data_dir=data_dir,
        bind="127.0.0.1",
        port=0,
        ntfy_url=ntfy_url,
        beszel_url=beszel_url,
        poll_seconds=0,
    )
    for key, value in overrides.items():
        setattr(config, key, value)
    server, app = http_api.build_server(config)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, app, thread


def stop_api(server, thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(5)
