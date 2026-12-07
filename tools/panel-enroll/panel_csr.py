"""Subject e SAN de um CSR, para o `sign` mostrar antes de assinar."""

from __future__ import annotations

from pathlib import Path

from cryptography import x509
from cryptography.x509.oid import NameOID

ADMIN_CN = "painel-admin"  # CN do certificado de admin (PAINEL_ADMIN_CN da API)


def common_names(name: x509.Name) -> list[str]:
    return [attribute.value for attribute in name.get_attributes_for_oid(NameOID.COMMON_NAME)]


def describe_csr(csr: x509.CertificateSigningRequest, csr_path: Path) -> str:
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
