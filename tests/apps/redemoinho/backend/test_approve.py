"""Enrollment cycle with the real API: CSR, desktop approval, certificate delivered.

The API runs on an ephemeral port with the same CA as the desktop store. The
`admin.py approve` subprocess signs the CSR and posts the certificate with the
admin certificate; the phone then reads the approved PEM back from the API.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import datetime as dt
import ipaddress

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

import hostcert
import pki
from conftest import ApiClient, make_csr, start_api, stop_api

TESTS = Path(__file__).resolve().parent
BACKEND = TESTS.parents[3] / "apps" / "redemoinho" / "backend"
SCRIPT = BACKEND / "admin.py"
PASSPHRASE = "senha-de-teste-do-ciclo"
NONCE = "nonce-approve-0123456789"


@pytest.fixture
def desktop(tmp_path):
    home = tmp_path / "home"
    directory = home / ".config" / "redemoinho-api"
    pki.init_ca(directory, PASSPHRASE)
    files = {
        "ca": directory / "ca.pem",
        "server_cert": directory / "server.pem",
        "server_key": directory / "server.key",
        "tls_ca": directory / "tls-ca.pem",
        "revoked": directory / "revoked.txt",
        "directory": directory,
        "home": home,
    }
    (directory / "revoked.txt").write_text("# vazia\n", encoding="utf-8")
    _test_tls(files["tls_ca"], files["server_cert"], files["server_key"])
    hostcert.ensure_admin_certificate(directory, PASSPHRASE)
    return files


def _test_tls(ca_path: Path, cert_path: Path, key_path: Path) -> None:
    """TLS do servidor de teste, com CA própria: o TLS real é o do Caddy."""
    now = dt.datetime.now(dt.timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CA TLS de teste")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(ca_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    ca_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )


def _environment(home: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("REDEMOINHO_API_")}
    env["HOME"] = str(home)
    env.pop("XDG_CONFIG_HOME", None)
    return env


def _approve(files, csr: Path, port: int, extra: list[str] | None = None):
    command = [
        sys.executable,
        str(SCRIPT),
        "approve",
        NONCE,
        "--csr",
        str(csr),
        "--url",
        f"https://127.0.0.1:{port}",
        "--ca",
        str(files["tls_ca"]),
    ]
    command.extend(extra or [])
    return subprocess.run(
        command,
        env=_environment(files["home"]),
        input=f"{PASSPHRASE}\n",
        text=True,
        capture_output=True,
        timeout=60,
    )


def test_approve_signs_and_delivers_the_certificate(desktop, tmp_path):
    device_csr = tmp_path / "device.csr"
    device_csr.write_bytes(make_csr("celular-a17"))
    server, app, thread = start_api(desktop, tmp_path / "data")
    client = ApiClient(server.server_address[1], desktop)
    try:
        status, _ = client.post(
            "/api/enroll",
            {"csr": device_csr.read_text(encoding="utf-8"), "nonce": NONCE,
             "device": "celular-a17"},
            cert=None,
        )
        assert status == 201

        result = _approve(desktop, device_csr, server.server_address[1])
        assert result.returncode == 0, result.stderr
        assert "certificado emitido" in result.stdout
        assert "API:" in result.stdout

        status, document = client.get(f"/api/enroll/{NONCE}", cert=None)
        assert status == 200
        assert document["state"] == "approved"
        certificate = x509.load_pem_x509_certificate(
            document["certificate"].encode("ascii")
        )
        assert certificate.subject.rfc4514_string() == "CN=celular-a17"

        issued = Path(desktop["directory"]) / "issued" / f"{certificate.serial_number:X}.pem"
        assert issued.is_file()
        pki.verify_certificate(Path(desktop["directory"]), issued)
    finally:
        stop_api(server, thread)


def test_approve_rejects_a_csr_with_the_admin_cn(desktop, tmp_path):
    admin_csr = tmp_path / "admin.csr"
    admin_csr.write_bytes(make_csr("redemoinho-admin"))

    result = _approve(desktop, admin_csr, 1)

    assert result.returncode == 1
    assert "--admin" in result.stderr
