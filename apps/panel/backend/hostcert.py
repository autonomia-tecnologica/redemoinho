"""Host certificates of the panel: server TLS and desktop admin.

The CA library is `pki.py`; this module owns the key/CSR generation for the two
certificates the deploy needs. The CA private key never leaves the desktop
store. The server key is unencrypted so the API can start unattended, with file
mode 0600.
"""

from __future__ import annotations

import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

import csr as csrlib
from pki import (
    ADMIN_DAYS,
    CA_CERT,
    SERVER_DAYS,
    EnrollError,
    _ensure_dir,
    _write_private,
    _write_public,
    load_certificate,
    sign_csr,
)


def _private_key_pem(key: ec.EllipticCurvePrivateKey | rsa.RSAPrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _san_for(common_name: str) -> list[x509.GeneralName]:
    try:
        return [x509.IPAddress(ipaddress.ip_address(common_name))]
    except ValueError:
        return [x509.DNSName(common_name)]


def _certified_host(
    directory: Path,
    common_name: str,
    passphrase: str,
    *,
    prefix: str,
    days: int,
    admin: bool,
    server: bool,
    force: bool,
) -> tuple[x509.Certificate, Path]:
    directory = Path(directory)
    if not (directory / CA_CERT).is_file():
        raise EnrollError(f"CA ausente em {directory}; rode `init` primeiro")
    cert_file = directory / f"{prefix}.pem"
    key_file = directory / f"{prefix}.key"
    request_file = directory / f"{prefix}.csr"
    if cert_file.exists() and not force:
        if not key_file.is_file():
            raise EnrollError(f"{cert_file} existe sem {key_file}; use --force")
        return load_certificate(cert_file), cert_file

    _ensure_dir(directory)
    for path in (cert_file, key_file):
        path.unlink(missing_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
        .add_extension(x509.SubjectAlternativeName(_san_for(common_name)), critical=False)
        .sign(key, hashes.SHA256())
    )
    _write_public(request_file, request.public_bytes(serialization.Encoding.PEM))
    _write_private(key_file, _private_key_pem(key))
    try:
        certificate, path = sign_csr(
            directory,
            request_file,
            passphrase,
            days=days,
            out=cert_file,
            admin=admin,
            server=server,
        )
    except Exception:
        key_file.unlink(missing_ok=True)
        raise
    return certificate, path


def ensure_host_certificate(
    directory: Path,
    common_name: str,
    passphrase: str,
    *,
    days: int = SERVER_DAYS,
    force: bool = False,
) -> tuple[x509.Certificate, Path]:
    """Server certificate for `common_name`: SAN, serverAuth, unencrypted key."""
    return _certified_host(
        directory,
        common_name,
        passphrase,
        prefix="server",
        days=days,
        admin=False,
        server=True,
        force=force,
    )


def ensure_admin_certificate(
    directory: Path,
    passphrase: str,
    *,
    days: int = ADMIN_DAYS,
    force: bool = False,
) -> tuple[x509.Certificate, Path]:
    """Desktop admin certificate (CN from `csr.ADMIN_CN`, clientAuth)."""
    return _certified_host(
        directory,
        csrlib.ADMIN_CN,
        passphrase,
        prefix="admin",
        days=days,
        admin=True,
        server=False,
        force=force,
    )
