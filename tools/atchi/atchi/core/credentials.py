"""A credencial do Jev — uma porta só, e um lugar só.

A precedência é fechada: `ATCHI_JEV_API_KEY` primeiro, e quando ela existe a
leitura não toca a pasta; sem ela, `App/jev.key`, uma linha e modo `0600`.
Nunca `settings.json`: aquele arquivo é o que a pessoa ajusta e lista, e uma
chave listada é uma chave mostrada.

**O valor não sai por esta porta, a não ser para quem vai chamar o serviço.**
`status` responde a origem e um fingerprint curto — o suficiente para saber se a
chave mudou, e nada que permita usá-la.

`store` e `clear` são escritas, e a primeira escrita é o que cria a pasta: eles
chamam `boot`, e não criam `App/` por conta própria. O arquivo nasce `0600` na
gravação atômica (`files.atomic_write_text`), sem uma janela em que o valor
esteja legível.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from atchi.core import boot, files, paths

# A variável do ambiente, e a precedência que ela tem sobre o arquivo.
ENV = "ATCHI_JEV_API_KEY"

# As três origens que `source` responde.
ENV_SOURCE = "env"
FILE_SOURCE = "file"
NONE = "none"

# Quantos caracteres hexadecimais do hash bastam para reconhecer uma chave sem
# dizer nada dela.
FINGERPRINT_LENGTH = 12


class Invalid(Exception):
    """O valor não é uma chave: vazio, ou mais de uma linha."""


def key_file() -> Path:
    """`App/jev.key`."""
    return paths.jev_key_file()


def _from_env() -> str | None:
    raw = os.environ.get(ENV, "")
    value = raw.strip()
    return value or None


def _from_file() -> str | None:
    try:
        value = key_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def api_key() -> str | None:
    """A chave que a chamada leva: a do ambiente, senão a do arquivo, senão nada."""
    return _from_env() or _from_file()


def source() -> str:
    """De onde a chave vem: `env`, `file` ou `none`."""
    if _from_env() is not None:
        return ENV_SOURCE
    if _from_file() is not None:
        return FILE_SOURCE
    return NONE


def fingerprint(value: str | None = None) -> str | None:
    """Um identificador curto da chave — nunca a chave."""
    if value is None:
        value = api_key()
    if not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:FINGERPRINT_LENGTH]


def status() -> dict[str, str | None]:
    """A origem e o fingerprint; nunca o valor."""
    return {"source": source(), "fingerprint": fingerprint()}


def store(value: str) -> None:
    """Grava a chave em `App/jev.key`, sozinha numa linha e em modo `0600`."""
    key = value.strip()
    if not key:
        raise Invalid("empty")
    if "\n" in key or "\r" in key:
        raise Invalid("not a single line")
    boot.ensure_working_folder()
    files.atomic_write_text(key_file(), key + "\n", mode=0o600)


def clear() -> bool:
    """Apaga `App/jev.key`; um arquivo que não existe não é erro.

    `True` quando havia um arquivo para apagar. A variável de ambiente não é
    tocada — ela não é da pasta.
    """
    where = key_file()
    if not where.exists():
        return False
    files.guard(where)
    where.unlink()
    return True
