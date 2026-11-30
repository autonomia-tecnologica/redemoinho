"""Listar e andar a árvore de `Arquivos/` sem seguir symlink para fora.

A árvore é a da pasta, e não a do disco inteiro: `..` e caminho absoluto já
morreram em `root`, e um symlink é listado como LINK — nunca como um segundo
caminho para o que ele aponta. Um symlink de diretório não é percorrido, então
um link para fora não vira uma árvore sem fim nem uma fuga silenciosa.

`is_text` é a pergunta única que a leitura e a busca fazem: NUL nos primeiros
8 KiB é o que um binário é daqui. O limite de leitura é do comando (`read`), e
o de escrita é o da porta.
"""

from __future__ import annotations

import os
from pathlib import Path

from atchi.files import root as fileroot

# O teto padrão de `read`: uma nota de 10 MiB abre; acima disso o comando pede
# `--max-bytes` para quem sabe o que está pedindo.
MAX_READ_BYTES = 10 * 1024 * 1024

# O teto de uma escrita: o material da pessoa é texto, e um write maior que
# isso é engano — o comando diz o limite em vez de encher o disco.
MAX_WRITE_BYTES = 10 * 1024 * 1024

# Quanto do começo de um arquivo é lido para decidir se ele é texto.
HEAD_BYTES = 8 * 1024


def is_text(data: bytes) -> bool:
    """Se estes bytes são TEXTO: sem NUL nos primeiros 8 KiB."""
    return b"\0" not in data[:HEAD_BYTES]


def relative(where: Path) -> str:
    """`where` como caminho POSIX relativo à raiz."""
    return where.relative_to(fileroot.root()).as_posix()


def _visible(entry: Path, show_all: bool) -> bool:
    return show_all or not entry.name.startswith(".")


def _children(where: Path, show_all: bool) -> list[Path]:
    try:
        entries = sorted(where.iterdir(), key=lambda entry: entry.name)
    except OSError:
        return []
    return [entry for entry in entries if _visible(entry, show_all)]


def _walk(directory: Path, prefix: str, show_all: bool, out: list[str]) -> None:
    for entry in _children(directory, show_all):
        rel = f"{prefix}/{entry.name}" if prefix else entry.name
        out.append(rel)
        # Um symlink nunca é percorrido: listar é olhar, e olhar não segue.
        if entry.is_dir() and not entry.is_symlink():
            _walk(entry, rel, show_all, out)


def walk(rel: str = "", *, show_all: bool = False) -> list[str]:
    """Toda entrada sob `rel`, recursivamente, como POSIX relativo à raiz.

    A raiz ausente devolve `[]`: listar uma pasta que ainda não nasceu é uma
    leitura vazia, não a criação dela.
    """
    where = fileroot.inside(rel, allow_root=True)
    if not where.exists():
        if not fileroot.lexical(rel):
            return []
        raise fileroot.Refused("files.error.not_found", path=rel)
    if not where.is_dir():
        raise fileroot.Refused("files.error.not_dir", path=rel or fileroot.ROOT_NAME)
    found: list[str] = []
    _walk(where, fileroot.display(rel), show_all, found)
    return sorted(found)


def list_dir(rel: str = "", *, recursive: bool = False,
             show_all: bool = False) -> list[str]:
    """O conteúdo de uma pasta, ou a árvore inteira com `recursive`.

    Uma pasta aparece com `/` no fim, como numa listagem de shell; um symlink
    para pasta NÃO recebe a barra, porque ele não é percorrido.
    """
    if recursive:
        return [
            entry + "/" if (fileroot.root() / entry).is_dir()
            and not (fileroot.root() / entry).is_symlink() else entry
            for entry in walk(rel, show_all=show_all)
        ]
    where = fileroot.inside(rel, allow_root=True)
    if not where.exists():
        if not fileroot.lexical(rel):
            return []
        raise fileroot.Refused("files.error.not_found", path=rel)
    if not where.is_dir():
        raise fileroot.Refused("files.error.not_dir", path=rel or fileroot.ROOT_NAME)
    prefix = fileroot.display(rel)
    out: list[str] = []
    for entry in _children(where, show_all):
        name = f"{prefix}/{entry.name}" if prefix else entry.name
        if entry.is_dir() and not entry.is_symlink():
            name += "/"
        out.append(name)
    return out


def stat_size(rel: str) -> int:
    """O tamanho em bytes de um arquivo regular, sem abrir o conteúdo."""
    where = fileroot.inside(rel)
    try:
        return os.stat(where, follow_symlinks=False).st_size
    except FileNotFoundError as error:
        raise fileroot.Refused("files.error.not_found", path=rel) from error
