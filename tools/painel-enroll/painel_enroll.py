#!/usr/bin/env python3
"""CA local do painel: enrollment de aparelho no desktop.

O celular gera a chave ECDSA P-256 e um CSR PKCS#10; este script, rodado no
desktop, lê o CSR, confere a assinatura e emite o certificado X.509 assinado
pela CA local. A chave privada da CA fica cifrada em `~/.config/painel/ca.key`
(0600) e a passphrase vem do terminal (`getpass`), nunca de argv, ambiente ou
arquivo em claro.

Uso:
    painel_enroll.py init
    painel_enroll.py sign aparelho.csr [--days 180] [--out CAMINHO] [--admin]
    painel_enroll.py revoke SERIE
    painel_enroll.py verify aparelho.pem [--ca ca.pem]
"""

from __future__ import annotations

import argparse
import datetime as dt
import getpass
import os
import secrets
import sys
from pathlib import Path
from typing import Iterable

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from painel_csr import ADMIN_CN, common_names, describe_csr

CERT_DAYS = 180
CA_DAYS = 3650
SERIAL_BITS = 128
CA_COMMON_NAME = "Painel CA"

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
    """`~/.config/painel` (ou `$XDG_CONFIG_HOME/painel` quando definido)."""
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "painel"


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


def load_csr(path: Path) -> x509.CertificateSigningRequest:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise EnrollError(f"não consegui ler o CSR {path}: {exc.strerror}") from exc
    try:
        if b"-----BEGIN" in data:
            return x509.load_pem_x509_csr(data)
        return x509.load_der_x509_csr(data)
    except ValueError as exc:
        raise EnrollError(f"CSR PKCS#10 inválido em {path}") from exc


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
                f"chave ECDSA em {public_key.curve.name}; o painel usa P-256 (secp256r1)"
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
    """Valida o CSR, mostra subject e SAN, emite o certificado e copia para `issued/`."""
    ca_cert_path = directory / CA_CERT
    if not ca_cert_path.is_file():
        raise EnrollError(f"CA ausente em {directory}; rode `init` primeiro")
    if days <= 0:
        raise EnrollError("a validade do certificado precisa ser de pelo menos 1 dia")
    if out is not None and Path(out).exists():
        raise EnrollError(f"{out} já existe; não sobrescrevo certificado")

    ca_cert = load_certificate(ca_cert_path)
    ca_key = _load_ca_key(directory, passphrase)
    csr = load_csr(csr_path)

    if not csr.is_signature_valid:
        raise EnrollError(f"assinatura do CSR não confere em {csr_path}")
    if len(csr.subject) == 0:
        raise EnrollError("CSR sem subject; informe ao menos o CN do aparelho")
    if not admin and ADMIN_CN in common_names(csr.subject):
        raise EnrollError(f"CSR pede o CN de admin ({ADMIN_CN}); só assino com --admin")
    print(describe_csr(csr, csr_path))

    device_key = csr.public_key()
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
        .subject_name(csr.subject)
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
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]),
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
        san = csr.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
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
    content = "# séries revogadas da CA do painel, uma por linha (hexadecimal)\n"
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


# ------------------------------------------------------------------ terminal


def _ask_passphrase(confirm: bool) -> str:
    try:
        passphrase = getpass.getpass("Passphrase da CA: ")
        if confirm:
            again = getpass.getpass("Repita a passphrase: ")
    except EOFError as exc:
        raise EnrollError("passphrase não informada no terminal") from exc
    if not passphrase:
        raise EnrollError("passphrase vazia não é aceita")
    if confirm and passphrase != again:
        raise EnrollError("as passphrases não conferem")
    return passphrase


def _common_name(name: x509.Name) -> str:
    values = name.get_attributes_for_oid(NameOID.COMMON_NAME)
    return values[0].value if values else "(sem CN)"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="painel_enroll.py",
        description="CA local do painel: init, sign, revoke e verify do enrollment.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="cria a CA local cifrada por passphrase")
    init.add_argument("--common-name", default=CA_COMMON_NAME, help="CN da CA")
    init.add_argument("--days", type=int, default=CA_DAYS, help="validade da CA em dias")

    sign = commands.add_parser("sign", help="emite certificado de 180 dias para um CSR")
    sign.add_argument("csr", type=Path, help="CSR PKCS#10 do aparelho")
    sign.add_argument("--days", type=int, default=CERT_DAYS, help="validade em dias")
    sign.add_argument("--out", type=Path, help="caminho do certificado emitido")
    sign.add_argument("--admin", action="store_true", help="assina CSR com CN de admin")

    revoke_cmd = commands.add_parser("revoke", help="revoga uma série emitida")
    revoke_cmd.add_argument("serial", help="série em hexadecimal, como emitida")

    verify = commands.add_parser("verify", help="confere cadeia, validade e revogação")
    verify.add_argument("certificate", type=Path, help="certificado do aparelho")
    verify.add_argument("--ca", type=Path, help="CA alternativa para conferir a cadeia")

    return parser


def _run(args: argparse.Namespace) -> int:
    directory = config_dir()

    if args.command == "init":
        certificate = init_ca(
            directory,
            _ask_passphrase(confirm=True),
            common_name=args.common_name,
            days=args.days,
        )
        print(f"CA criada em {directory}")
        print(f"  certificado: {directory / CA_CERT}")
        print(f"  chave:       {directory / CA_KEY} (cifrada, 0600)")
        print(
            "  válida até:  "
            f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
        )
        return 0

    if args.command == "sign":
        if not (directory / CA_CERT).is_file():
            raise EnrollError(f"CA ausente em {directory}; rode `init` primeiro")
        certificate, path = sign_csr(
            directory,
            args.csr,
            _ask_passphrase(confirm=False),
            days=args.days,
            out=args.out,
            admin=args.admin,
        )
        print(f"certificado emitido: {path}")
        print(f"  série:      {serial_hex(certificate.serial_number)}")
        print(f"  aparelho:   {_common_name(certificate.subject)}")
        print(
            "  válido até: "
            f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
        )
        return 0

    if args.command == "revoke":
        serial = revoke(directory, args.serial)
        print(f"série {serial_hex(serial)} revogada")
        return 0

    certificate = verify_certificate(directory, args.certificate, ca_path=args.ca)
    print(f"OK: certificado válido para {_common_name(certificate.subject)}")
    print(f"  série:      {serial_hex(certificate.serial_number)}")
    print(
        "  validade:   "
        f"{certificate.not_valid_before_utc.isoformat(timespec='seconds')} até "
        f"{certificate.not_valid_after_utc.isoformat(timespec='seconds')}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        return _run(args)
    except EnrollError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"erro: falha de arquivo: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrompido", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
