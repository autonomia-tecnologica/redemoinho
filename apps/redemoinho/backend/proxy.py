"""Certificado repassado pelo Caddy em loopback: um só ponto lê e confere.

O Caddy do NAS termina o mTLS (`require_and_verify`) e manda o certificado do
aparelho em `X-Redemoinho-Client-Cert` como base64 DER. A API repete a conferência
de cadeia, validade e `clientAuth` porque o cabeçalho só é confiável quando a
conexão vem do loopback; sem isso o header seria confiança cega.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import ipaddress
from pathlib import Path

PROXY_HEADER_DEFAULT = "X-Redemoinho-Client-Cert"
PROXY_CLIENT_IP_HEADER_DEFAULT = "X-Redemoinho-Client-IP"
MAX_PROXY_CERT = 16 * 1024


class ProxyCertificateError(Exception):
    """Certificado repassado pelo Caddy inválido: a API recusa em vez de confiar."""


def loopback(host: str) -> bool:
    """`127.0.0.0/8` e `::1`, inclusive IPv4 mapeado em IPv6."""
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        return False
    if address.is_loopback:
        return True
    mapped = getattr(address, "ipv4_mapped", None)
    return bool(mapped and mapped.is_loopback)


def load_proxy_certificate(encoded: str, ca_file: Path, *,
                           now: dt.datetime | None = None) -> tuple[str, int]:
    """Lê o certificado repassado (base64 DER ou PEM) e confere cadeia, validade e tipo.

    O Caddy valida o cliente no handshake (`require_and_verify`); a API repete a
    conferência porque o cabeçalho só é confiável enquanto o loopback também é.
    Devolve (CN, série). `cryptography` é importado só neste modo.
    """
    if not isinstance(encoded, str) or not encoded or len(encoded) > MAX_PROXY_CERT:
        raise ProxyCertificateError("certificado do proxy ausente ou grande demais")
    from cryptography import x509
    from cryptography.exceptions import InvalidSignature
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    try:
        if "-----BEGIN CERTIFICATE-----" in encoded:
            certificate = x509.load_pem_x509_certificate(encoded.encode("ascii"))
        else:
            certificate = x509.load_der_x509_certificate(
                base64.b64decode("".join(encoded.split()), validate=True)
            )
    except (ValueError, TypeError, binascii.Error, UnicodeError) as exc:
        raise ProxyCertificateError("certificado do proxy ilegível") from exc

    try:
        ca_bytes = Path(ca_file).read_bytes()
        ca_cert = x509.load_pem_x509_certificate(ca_bytes)
    except (OSError, ValueError) as exc:
        raise ProxyCertificateError(f"CA do Redemoinho ilegível em {ca_file}") from exc

    try:
        certificate.verify_directly_issued_by(ca_cert)
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise ProxyCertificateError("cadeia inválida: certificado não foi assinado pela CA") from exc

    moment = now or dt.datetime.now(dt.timezone.utc)
    if moment < certificate.not_valid_before_utc:
        raise ProxyCertificateError("certificado ainda não é válido")
    if moment > certificate.not_valid_after_utc:
        raise ProxyCertificateError("certificado expirado")

    try:
        usage = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    except x509.ExtensionNotFound:
        pass
    else:
        if ExtendedKeyUsageOID.CLIENT_AUTH not in usage:
            raise ProxyCertificateError("certificado sem clientAuth")

    common_names = certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not common_names:
        raise ProxyCertificateError("certificado sem CN")
    return str(common_names[0].value), int(certificate.serial_number)
