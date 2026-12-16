"""PKCS#10 CSR parsing for the Redemoinho API: the single owner of CSR reading.

The API uses only the standard-library part (`csr_common_names`) to refuse a
request whose subject asks for the admin CN; it never verifies a signature.
The desktop PKI (`pki.py`) uses the `cryptography` helpers to load the CSR,
show subject and SAN, and check the signature before signing.

Standard library at import time, so the API image stays dependency free.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from cryptography import x509

ADMIN_CN = "redemoinho-admin"  # CN of the admin certificate (REDEMOINHO_API_ADMIN_CN default)

PEM_CSR_RE = re.compile(
    r"-----BEGIN (?:NEW )?CERTIFICATE REQUEST-----\s*(.+?)\s*"
    r"-----END (?:NEW )?CERTIFICATE REQUEST-----",
    re.S,
)

CN_OID_DER = b"\x55\x04\x03"  # 2.5.4.3 (commonName)
_DER_SEQUENCE, _DER_SET, _DER_INTEGER, _DER_OID = 0x30, 0x31, 0x02, 0x06
_CN_DECODERS = {
    0x0C: "utf-8",  # UTF8String
    0x13: "ascii",  # PrintableString
    0x16: "ascii",  # IA5String
    0x14: "latin-1",  # TeletexString
    0x1E: "utf-16-be",  # BMPString
    0x1C: "utf-32-be",  # UniversalString
}


class CsrError(ValueError):
    """A CSR that cannot be read; callers fail closed."""


def _der_tlv(data: bytes, pos: int, limit: int) -> tuple[int, int, int]:
    """Read one DER TLV at `pos` without passing `limit`: (tag, content start, end)."""
    if pos + 2 > limit:
        raise ValueError("DER truncado")
    tag, length = data[pos], data[pos + 1]
    if tag & 0x1F == 0x1F:
        raise ValueError("tag DER não suportada")
    pos += 2
    if length & 0x80:
        count = length & 0x7F
        if count == 0 or count > 4 or pos + count > limit:
            raise ValueError("comprimento DER inválido")
        length = int.from_bytes(data[pos:pos + count], "big")
        pos += count
    end = pos + length
    if end > limit:
        raise ValueError("DER além do limite")
    return tag, pos, end


def csr_common_names(text: str) -> list[str]:
    """CNs of a PKCS#10 CSR subject in PEM; `ValueError` when it cannot be read.

    Only the DER structure of the subject is read (the signature is the
    desktop's job). Callers refuse when parsing fails: when in doubt, do not
    store the request.
    """
    match = PEM_CSR_RE.search(text)
    if not match:
        raise ValueError("sem bloco PEM de CSR")
    der = base64.b64decode("".join(match.group(1).split()), validate=True)
    tag, start, end = _der_tlv(der, 0, len(der))
    if tag != _DER_SEQUENCE:
        raise ValueError("CSR não é SEQUENCE")
    tag, info_start, info_end = _der_tlv(der, start, end)  # certificationRequestInfo
    if tag != _DER_SEQUENCE:
        raise ValueError("certificationRequestInfo inválido")
    tag, _, version_end = _der_tlv(der, info_start, info_end)  # version
    if tag != _DER_INTEGER:
        raise ValueError("version inválida")
    tag, subject_start, subject_end = _der_tlv(der, version_end, info_end)
    if tag != _DER_SEQUENCE:
        raise ValueError("subject inválido")

    names: list[str] = []
    pos = subject_start
    while pos < subject_end:
        tag, rdn_start, rdn_end = _der_tlv(der, pos, subject_end)
        if tag != _DER_SET:
            raise ValueError("RDN inválido")
        pos = rdn_end
        atv_pos = rdn_start
        while atv_pos < rdn_end:
            tag, atv_start, atv_end = _der_tlv(der, atv_pos, rdn_end)
            if tag != _DER_SEQUENCE:
                raise ValueError("AttributeTypeAndValue inválido")
            atv_pos = atv_end
            tag, oid_start, oid_end = _der_tlv(der, atv_start, atv_end)
            if tag != _DER_OID:
                raise ValueError("OID inválido")
            value_tag, value_start, value_end = _der_tlv(der, oid_end, atv_end)
            if der[oid_start:oid_end] != CN_OID_DER:
                continue
            decoder = _CN_DECODERS.get(value_tag)
            if decoder is None:
                raise ValueError("tipo de CN não suportado")
            names.append(der[value_start:value_end].decode(decoder))
    return names


def common_names(name: "x509.Name") -> list[str]:
    """Common names of a parsed `x509.Name` (lazy `cryptography` import)."""
    from cryptography.x509.oid import NameOID

    return [attribute.value for attribute in name.get_attributes_for_oid(NameOID.COMMON_NAME)]


def load_csr(path: Path) -> "x509.CertificateSigningRequest":
    """Load a PEM or DER CSR; raises `CsrError` with the path, never the value."""
    from cryptography import x509

    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise CsrError(f"não consegui ler o CSR {path}: {exc.strerror}") from exc
    try:
        if b"-----BEGIN" in data:
            return x509.load_pem_x509_csr(data)
        return x509.load_der_x509_csr(data)
    except ValueError as exc:
        raise CsrError(f"CSR PKCS#10 inválido em {path}") from exc


def describe_csr(csr: "x509.CertificateSigningRequest", csr_path: Path) -> str:
    """Subject and SAN of a parsed CSR, shown before signing."""
    from cryptography import x509

    try:
        san = csr.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        san = []
    names = [
        f"DNS:{name.value}" if isinstance(name, x509.DNSName)
        else f"IP:{name.value}" if isinstance(name, x509.IPAddress)
        else type(name).__name__
        for name in san
    ]
    return (
        f"CSR a assinar: {csr_path}\n"
        f"  subject:    {csr.subject.rfc4514_string()}\n"
        f"  SAN:        {', '.join(names) or '(sem SAN)'}"
    )
