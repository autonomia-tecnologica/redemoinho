"""Leitura do subject de um CSR PKCS#10 (DER) para o painel, só com a biblioteca padrão.

Não verifica assinatura (isso é do desktop, em `tools/painel-enroll/`). Serve para
recusar pedido de enrollment cujo CN é o de admin. Quem chama trata `ValueError`
como recusa: na dúvida, não grava o pedido.
"""

from __future__ import annotations

import base64
import re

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


def _der_tlv(data: bytes, pos: int, limit: int) -> tuple[int, int, int]:
    """Lê um TLV DER em `pos` sem passar de `limit`: (tag, início, fim do conteúdo)."""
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
    """CNs do subject de um CSR PKCS#10 em PEM; `ValueError` se não der para ler.

    Só lê a estrutura DER do subject (sem verificar assinatura, que é do desktop).
    Quem chama recusa quando a leitura falha: na dúvida, não grava o pedido.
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
