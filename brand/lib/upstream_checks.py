#!/usr/bin/env python3
"""Confere o `SHA256SUMS` dos logos versionados em `brand/desktop/upstream/`.

O gerador de ícones chama `verify_upstream` antes de gerar. A conferência falha
fechado: sem `SHA256SUMS`, com soma diferente, com arquivo versionado fora da
lista ou com caminho que sai da pasta, o gerador recusa.

O `SHA256SUMS` usa o formato do `sha256sum`, uma linha por arquivo. `README.md`
e o próprio `SHA256SUMS` não entram na soma; o resto dos arquivos da pasta entra
obrigatoriamente.
"""
from __future__ import annotations

import hashlib
import pathlib
import re

BRAND = pathlib.Path(__file__).resolve().parent.parent
UPSTREAM = BRAND / "desktop" / "upstream"
SUMS_NAME = "SHA256SUMS"
EXEMPT = frozenset({"README.md", SUMS_NAME})
CHECKSUM_LINE = re.compile(r"^(?P<digest>[0-9a-f]{64}) [ *](?P<path>.+)$")


def upstream_files(root: pathlib.Path) -> list[str]:
    """Arquivos versionados da pasta, relativo à raiz e em ordem estável."""
    names: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"upstream: symlink não é logo versionado: {path.name}")
        if not path.is_file():
            continue
        if path.parent == root and path.name in EXEMPT:
            continue
        names.append(path.relative_to(root).as_posix())
    return names


def parse_sums(text: str) -> dict[str, str]:
    """Lê o `SHA256SUMS`; comentário e linha vazia são ignorados."""
    sums: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = CHECKSUM_LINE.match(line)
        if not match:
            raise ValueError(f"upstream: linha {number} inválida em {SUMS_NAME}")
        name = match.group("path")
        if name != name.strip():
            raise ValueError(f"upstream: caminho com espaço sobrando na linha {number}")
        relative = pathlib.PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"upstream: caminho fora da pasta em {SUMS_NAME}: {name}")
        if name in EXEMPT:
            raise ValueError(f"upstream: {name} não entra no {SUMS_NAME}")
        if name in sums:
            raise ValueError(f"upstream: {name} repetido em {SUMS_NAME}")
        sums[name] = match.group("digest")
    return sums


def verify_upstream(root: pathlib.Path = UPSTREAM) -> int:
    """Confere a soma de todos os arquivos versionados; devolve quantos conferiu."""
    root = pathlib.Path(root)
    if not root.is_dir():
        raise ValueError(f"upstream: pasta ausente: {root}")
    sums_path = root / SUMS_NAME
    if sums_path.is_symlink() or not sums_path.is_file():
        raise ValueError(f"upstream: falta {SUMS_NAME}")
    sums = parse_sums(sums_path.read_text(encoding="utf-8"))
    for name, expected in sorted(sums.items()):
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"upstream: {name} listado em {SUMS_NAME} e ausente")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"upstream: sha256 não bate em {name} ({actual} != {expected})")
    missing = sorted(set(upstream_files(root)) - set(sums))
    if missing:
        raise ValueError(f"upstream: fora do {SUMS_NAME}: {', '.join(missing)}")
    return len(sums)


def verify_manifest(manifest: dict, root: pathlib.Path = UPSTREAM) -> dict:
    """Confere o upstream e devolve o manifesto, para encadear no gerador."""
    verify_upstream(root)
    return manifest
