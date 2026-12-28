#!/usr/bin/env python3
"""Local Redemoinho CA: device enrollment and admin approval.

The phone generates the ECDSA P-256 key and a PKCS#10 CSR. The desktop reads
the CSR, checks the signature and issues the X.509 certificate with the local
CA. The CA private key stays encrypted in `~/.config/redemoinho-api/ca.key` (0600) and
the passphrase comes from the terminal (`getpass`), never from argv, the
environment or a plaintext file.

The API never receives the CA key and never signs; the desktop approves an
enrollment by signing the CSR and posting the certificate to the API.

Command line lives in `admin.py`; this module is the library.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import secrets
import ssl
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterable
from urllib.parse import quote

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

import csr as csrlib

CERT_DAYS = 180
ADMIN_DAYS = 180
SERVER_DAYS = 365
CA_DAYS = 3650
SERIAL_BITS = 128
CA_COMMON_NAME = "Redemoinho CA"
NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")

DIR_MODE = 0o700
KEY_MODE = 0o600
PUBLIC_MODE = 0o644

CA_KEY = "ca.key"
CA_CERT = "ca.pem"
REVOKED = "revoked.txt"
ISSUED = "issued"


class EnrollError(Exception):
    """Falha esperada: mensagem para a pessoa, sem saída com segredo."""


# ------------------------------------------------------------------ caminhos


def config_dir() -> Path:
    """`~/.config/redemoinho-api` (ou `$XDG_CONFIG_HOME/redemoinho-api` quando definido)."""
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "redemoinho-api"


def issued_dir(directory: Path) -> Path:
    return directory / ISSUED


def cert_path(directory: Path, serial: int) -> Path:
    return issued_dir(directory) / f"{serial_hex(serial)}.pem"


def serial_hex(serial: int) -> str:
    """Série como o `openssl x509 -serial` imprime, em hexadecimal maiúsculo."""
    return f"{serial:X}"


def parse_serial(value: str) -> int:
    """Aceita `0x` opcional; qualquer outra coisa vira erro, sem adivinhar base."""
    text = value.strip()
    if text.lower().startswith("0x"):
        text = text[2:]
    if not text or any(char not in "0123456789abcdefABCDEF" for char in text):
        raise EnrollError(f"série inválida: {value!r} (use hexadecimal)")
    serial = int(text, 16)
    if serial <= 0:
        raise EnrollError("série precisa ser maior que zero")
    return serial


# ------------------------------------------------------------------ arquivos


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
    os.chmod(path, DIR_MODE)
    return path


def _write_private(path: Path, data: bytes) -> None:
    """Escreve com 0600 desde a criação, sem janela em que o arquivo fique aberto."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, KEY_MODE)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    os.chmod(path, KEY_MODE)


def _write_public(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    os.chmod(path, PUBLIC_MODE)


def load_certificate(path: Path) -> x509.Certificate:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise EnrollError(f"não consegui ler o certificado {path}: {exc.strerror}") from exc
    try:
        if b"BEGIN CERTIFICATE" in data:
            return x509.load_pem_x509_certificate(data)
        return x509.load_der_x509_certificate(data)
    except ValueError as exc:
        raise EnrollError(f"certificado inválido em {path}") from exc


def read_revoked(directory: Path) -> set[int]:
    """Séries revogadas; lista ilegível ou corrompida falha fechada."""
    path = directory / REVOKED
    if not path.exists():
        return set()
    revoked: set[int] = set()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise EnrollError(f"não consegui ler {path}: {exc.strerror}") from exc
    for number, line in enumerate(lines, start=1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        try:
            revoked.add(parse_serial(text))
        except EnrollError as exc:
            raise EnrollError(f"{path}:{number}: {exc}") from exc
    return revoked


def _load_ca_key(directory: Path, passphrase: str) -> ec.EllipticCurvePrivateKey:
    path = directory / CA_KEY
    if not path.is_file():
        raise EnrollError(f"chave da CA ausente em {path}; rode `init` primeiro")
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise EnrollError(
            f"{path} está com permissão {mode:04o}; a chave da CA precisa ser 0600"
        )
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise EnrollError(f"não consegui ler {path}: {exc.strerror}") from exc
    try:
        key = serialization.load_pem_private_key(data, password=passphrase.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise EnrollError("passphrase inválida ou chave da CA corrompida") from exc
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise EnrollError("a chave da CA não é ECDSA P-256; gere uma CA nova com `init`")
    return key


# ------------------------------------------------------------------ CA


def init_ca(
    directory: Path,
    passphrase: str,
    *,
    common_name: str = CA_COMMON_NAME,
    days: int = CA_DAYS,
) -> x509.Certificate:
    """Cria a CA ECDSA P-256 com chave cifrada; nunca sobrescreve uma existente."""
    if not passphrase:
        raise EnrollError("passphrase vazia não é aceita")
    if days <= 0:
        raise EnrollError("a validade da CA precisa ser de pelo menos 1 dia")
    for name in (CA_KEY, CA_CERT):
        if (directory / name).exists():
            raise EnrollError(
                f"já existe CA em {directory} ({name}); apague a pasta para recomeçar"
            )

    _ensure_dir(directory)
    _ensure_dir(issued_dir(directory))

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = dt.datetime.now(dt.timezone.utc)
    subject_key_id = x509.SubjectKeyIdentifier.from_public_key(key.public_key())

    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=days))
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
        .add_extension(subject_key_id, critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    cert_bytes = certificate.public_bytes(serialization.Encoding.PEM)
    key_bytes = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(passphrase.encode("utf-8")),
    )
    try:
        _write_public(directory / CA_CERT, cert_bytes)
        _write_private(directory / CA_KEY, key_bytes)
    except OSError:
        (directory / CA_KEY).unlink(missing_ok=True)
        (directory / CA_CERT).unlink(missing_ok=True)
        raise
    return certificate


# ------------------------------------------------------------------ emissão


def _public_key_bytes(public_key: object) -> bytes:
    return public_key.public_bytes(  # type: ignore[attr-defined]
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _check_device_key(public_key: object) -> None:
    """Aceita o que o app suporta hoje: ECDSA P-256 preferida, RSA >= 2048."""
    if isinstance(public_key, ec.EllipticCurvePublicKey):
        if public_key.curve.name != "secp256r1":
            raise EnrollError(
                f"chave ECDSA em {public_key.curve.name}; o Redemoinho usa P-256 (secp256r1)"
            )
        return
    if isinstance(public_key, rsa.RSAPublicKey):
        if public_key.key_size < 2048:
            raise EnrollError("chave RSA menor que 2048 bits não é aceita")
        return
    raise EnrollError("tipo de chave não suportado; use ECDSA P-256")


def _revoked_key(directory: Path, revoked: Iterable[int], public_key: object) -> int | None:
    """Série revogada cuja chave é a mesma do CSR, ou None.

    Um CSR não carrega série: a série nasce na emissão. Por isso a recusa olha a
    chave do certificado revogado, que é o que identifica o aparelho.
    """
    candidate = _public_key_bytes(public_key)
    for serial in revoked:
        path = cert_path(directory, serial)
        if not path.is_file():
            raise EnrollError(
                f"série {serial_hex(serial)} revogada sem certificado em {path}; "
                "lista de revogação inconsistente"
            )
        if _public_key_bytes(load_certificate(path).public_key()) == candidate:
            return serial
    return None


def sign_csr(
    directory: Path,
    csr_path: Path,
    passphrase: str,
    *,
    days: int = CERT_DAYS,
    out: Path | None = None,
    admin: bool = False,
) -> tuple[x509.Certificate, Path]:
    """Validate the CSR, show subject and SAN, issue the certificate into `issued/`."""
    ca_cert_path = directory / CA_CERT
    if not ca_cert_path.is_file():
        raise EnrollError(f"CA ausente em {directory}; rode `init` primeiro")
    if days <= 0:
        raise EnrollError("a validade do certificado precisa ser de pelo menos 1 dia")
    if out is not None and Path(out).exists():
        raise EnrollError(f"{out} já existe; não sobrescrevo certificado")

    ca_cert = load_certificate(ca_cert_path)
    ca_key = _load_ca_key(directory, passphrase)
    request = csrlib.load_csr(csr_path)

    if not request.is_signature_valid:
        raise EnrollError(f"assinatura do CSR não confere em {csr_path}")
    if len(request.subject) == 0:
        raise EnrollError("CSR sem subject; informe ao menos o CN do aparelho")
    if not admin and csrlib.ADMIN_CN in csrlib.common_names(request.subject):
        raise EnrollError(
            f"CSR pede o CN de admin ({csrlib.ADMIN_CN}); só assino com --admin"
        )
    print(csrlib.describe_csr(request, csr_path))

    device_key = request.public_key()
    _check_device_key(device_key)

    revoked = read_revoked(directory)
    revoked_serial = _revoked_key(directory, revoked, device_key)
    if revoked_serial is not None:
        raise EnrollError(
            f"aparelho revogado (série {serial_hex(revoked_serial)}); "
            "gere uma chave nova no aparelho antes de pedir outro certificado"
        )

    _ensure_dir(issued_dir(directory))
    used = revoked | {
        int(path.stem, 16)
        for path in issued_dir(directory).glob("*.pem")
        if all(char in "0123456789abcdefABCDEF" for char in path.stem)
    }
    while True:
        serial = secrets.randbits(SERIAL_BITS)
        if serial > 0 and serial not in used:
            break

    now = dt.datetime.now(dt.timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(request.subject)
        .issuer_name(ca_cert.subject)
        .public_key(device_key)
        .serial_number(serial)
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=days))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=isinstance(device_key, rsa.RSAPublicKey),
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage(
                [ExtendedKeyUsageOID.CLIENT_AUTH]
            ),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(device_key), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
    )
    try:
        san = request.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        pass
    else:
        builder = builder.add_extension(san, critical=False)

    certificate = builder.sign(ca_key, hashes.SHA256())
    data = certificate.public_bytes(serialization.Encoding.PEM)

    stored = cert_path(directory, serial)
    target = Path(out) if out else stored
    try:
        if target != stored and target.exists():
            raise EnrollError(f"{target} já existe; não sobrescrevo certificado")
        _write_public(stored, data)
        if target != stored:
            _write_public(target, data)
    except OSError as exc:
        raise EnrollError(f"não consegui gravar o certificado: {exc.strerror}") from exc
    return certificate, target


# ------------------------------------------------------------------ revogação


def revoke(directory: Path, serial_text: str) -> int:
    """Marca a série como revogada; o certificado fica em `issued/` para conferência."""
    if not (directory / CA_CERT).is_file():
        raise EnrollError(f"CA ausente em {directory}; rode `init` primeiro")
    serial = parse_serial(serial_text)
    revoked = read_revoked(directory)
    if serial in revoked:
        raise EnrollError(f"série {serial_hex(serial)} já está revogada")
    if not cert_path(directory, serial).is_file():
        raise EnrollError(f"série {serial_hex(serial)} não foi emitida por esta CA")

    path = directory / REVOKED
    known = sorted(revoked | {serial})
    content = "# séries revogadas da CA do Redemoinho, uma por linha (hexadecimal)\n"
    content += "".join(f"{serial_hex(item)}\n" for item in known)
    _write_private(path, content.encode("utf-8"))
    return serial


# ------------------------------------------------------------------ verificação


def verify_certificate(
    directory: Path,
    certificate_path: Path,
    *,
    ca_path: Path | None = None,
    now: dt.datetime | None = None,
) -> x509.Certificate:
    """Confere cadeia, validade e revogação contra a CA local."""
    ca_file = ca_path or directory / CA_CERT
    if not ca_file.is_file():
        raise EnrollError(f"CA ausente em {ca_file}; rode `init` primeiro")
    ca_cert = load_certificate(ca_file)
    certificate = load_certificate(certificate_path)

    try:
        certificate.verify_directly_issued_by(ca_cert)
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise EnrollError("cadeia inválida: o certificado não foi assinado por esta CA") from exc

    moment = now or dt.datetime.now(dt.timezone.utc)
    if moment < certificate.not_valid_before_utc:
        raise EnrollError(
            f"certificado ainda não é válido (a partir de "
            f"{certificate.not_valid_before_utc.isoformat(timespec='seconds')})"
        )
    if moment > certificate.not_valid_after_utc:
        raise EnrollError(
            f"certificado expirado em "
            f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
        )
    if certificate.serial_number in read_revoked(directory):
        raise EnrollError(f"certificado revogado (série {serial_hex(certificate.serial_number)})")
    return certificate


# ------------------------------------------------------------------ host certificates


def common_name_of(name: x509.Name) -> str:
    values = name.get_attributes_for_oid(NameOID.COMMON_NAME)
    return values[0].value if values else "(sem CN)"


# ------------------------------------------------------------------ approval


def _error_detail(raw: bytes) -> str:
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return ""
    if isinstance(document, dict):
        detail = document.get("error")
        if isinstance(detail, str):
            return detail[:200]
    return ""


# The pending queue carries one CSR per request.
MAX_REPLY = 1024 * 1024


def admin_request(
    url: str,
    path: str,
    admin_cert: Path,
    admin_key: Path,
    ca_file: Path,
    *,
    body: dict | None = None,
    token: str = "",
    timeout: float = 10.0,
) -> dict:
    """Call an admin route of the Redemoinho API: GET, or POST when there is a body."""
    for file in (admin_cert, admin_key, ca_file):
        if not Path(file).is_file():
            raise EnrollError(f"arquivo ausente: {file}")

    request = urllib.request.Request(
        f"{url.rstrip('/')}{path}",
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})},
        method="GET" if body is None else "POST",
    )
    # O TLS da API é o do Caddy (Let's Encrypt), então a confiança padrão é a do
    # sistema; `ca_file` só acrescenta a CA local, para o servidor de teste.
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=str(ca_file))
    context.load_cert_chain(str(admin_cert), str(admin_key))
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read(MAX_REPLY + 1)
    except urllib.error.HTTPError as exc:
        detail = _error_detail(exc.read(4096))
        message = f"API recusou o pedido (HTTP {exc.code})"
        raise EnrollError(f"{message}: {detail}" if detail else message) from exc
    except (urllib.error.URLError, ssl.SSLError, OSError) as exc:
        raise EnrollError(f"não consegui falar com a API em {url}: {exc}") from exc
    if len(raw) > MAX_REPLY:
        raise EnrollError("resposta da API grande demais")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise EnrollError("resposta da API não é JSON") from exc
    if not isinstance(document, dict):
        raise EnrollError("resposta da API não é um objeto JSON")
    return document


def approve_enrollment(
    nonce: str,
    certificate_pem: str,
    url: str,
    admin_cert: Path,
    admin_key: Path,
    ca_file: Path,
    *,
    timeout: float = 10.0,
) -> dict:
    """POST the signed certificate to the Redemoinho API using the admin certificate."""
    if not NONCE_RE.match(nonce):
        raise EnrollError("nonce inválido (16 a 128 caracteres A-Z a-z 0-9 _ -)")
    if not certificate_pem.startswith("-----BEGIN CERTIFICATE-----"):
        raise EnrollError("certificado emitido não está em PEM")
    document = admin_request(
        url, f"/api/enroll/{quote(nonce, safe='')}/approve", admin_cert, admin_key, ca_file,
        body={"certificate": certificate_pem}, timeout=timeout,
    )
    if document.get("state") != "approved":
        raise EnrollError("a API não confirmou a aprovação")
    return document
