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

import pytest
from cryptography import x509

import hostcert
import pki
from conftest import ApiClient, make_csr, start_api, stop_api

TESTS = Path(__file__).resolve().parent
BACKEND = TESTS.parents[3] / "apps" / "panel" / "backend"
SCRIPT = BACKEND / "admin.py"
PASSPHRASE = "senha-de-teste-do-ciclo"
NONCE = "nonce-approve-0123456789"


@pytest.fixture
def desktop(tmp_path):
    home = tmp_path / "home"
    directory = home / ".config" / "painel"
    pki.init_ca(directory, PASSPHRASE)
    files = {
        "ca": directory / "ca.pem",
        "server_cert": directory / "server.pem",
        "server_key": directory / "server.key",
        "revoked": directory / "revoked.txt",
        "directory": directory,
        "home": home,
    }
    (directory / "revoked.txt").write_text("# vazia\n", encoding="utf-8")
    hostcert.ensure_host_certificate(directory, "127.0.0.1", PASSPHRASE)
    hostcert.ensure_admin_certificate(directory, PASSPHRASE)
    return files


def _environment(home: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("PAINEL_")}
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
    admin_csr.write_bytes(make_csr("painel-admin"))

    result = _approve(desktop, admin_csr, 1)

    assert result.returncode == 1
    assert "--admin" in result.stderr
