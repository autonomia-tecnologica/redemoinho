"""Os oito atos sobre `Arquivos/`, e o único escritor do material da pessoa.

Cada função valida o caminho, pergunta ao modo somente leitura e só então toca
o disco. `write`, `move`, `copy`, `delete` e `mkdir` passam pela MESMA porta de
escrita (`atchi.core.io`), então `ATCHI_READONLY` recusa antes de qualquer byte —
inclusive antes do boot, que é a primeira coisa que uma pasta vazia ganharia.

`list`, `find` e `read` não criam nada: uma pasta que só foi olhada continua
vazia.
"""

from __future__ import annotations

import fnmatch
import shutil
from pathlib import Path
from typing import List

from atchi.core import io
from atchi.files import listing
from atchi.files import root as fileroot


def _ensure_folder() -> None:
    """A primeira escrita nasce a Pasta de Trabalho — depois da recusa."""
    from atchi.core import boot

    boot.ensure_working_folder()


def _name(rel: str) -> str:
    return fileroot.display(rel)


def list_entries(rel: str = "", *, recursive: bool = False,
                 show_all: bool = False) -> List[str]:
    """`list`: o conteúdo de uma pasta (ou a árvore, com `recursive`)."""
    return listing.list_dir(rel, recursive=recursive, show_all=show_all)


# O nome do ato é `list`, como o comando. `list_entries` é o nome interno que
# a CLI usa; este é o da porta, para quem chega pelo pacote.
def list(rel: str = "", *, recursive: bool = False,
         show_all: bool = False) -> List[str]:
    """`list`: o conteúdo de uma pasta (ou a árvore, com `recursive`)."""
    return list_entries(rel, recursive=recursive, show_all=show_all)


def find(pattern: str, rel: str = "") -> List[str]:
    """`find`: o glob sobre os nomes de `Arquivos/`.

    Sem `/` no padrão, ele casa o NOME do arquivo; com `/`, casa o caminho
    relativo inteiro. `*`, `?` e `[]` são os do glob do shell, e a saída é
    sempre relativa à raiz.
    """
    found: List[str] = []
    for entry in listing.walk(rel):
        name = entry.rsplit("/", 1)[-1]
        target = entry if "/" in pattern else name
        if not fnmatch.fnmatchcase(target, pattern):
            continue
        where = fileroot.inside(entry, follow_last=False)
        if where.is_dir() and not where.is_symlink():
            entry += "/"
        found.append(entry)
    return sorted(found)


def read(rel: str, *, max_bytes: int | None = None) -> dict:
    """`read`: o texto UTF-8 de um arquivo, com o teto que o comando pedir."""
    limit = listing.MAX_READ_BYTES if max_bytes is None else max_bytes
    if limit <= 0:
        limit = listing.MAX_READ_BYTES
    where = fileroot.inside(rel)
    if not where.exists():
        raise fileroot.Refused("files.error.not_found", path=rel)
    if where.is_dir():
        raise fileroot.Refused("files.error.is_dir", path=rel)
    try:
        size = where.stat().st_size
    except OSError as error:
        raise fileroot.Refused("files.error.not_found", path=rel) from error
    if size > limit:
        raise fileroot.Refused("files.error.too_large", path=rel, limit=limit)
    try:
        data = where.read_bytes()
    except OSError as error:
        raise fileroot.Refused("files.error.not_found", path=rel) from error
    if len(data) > limit:
        raise fileroot.Refused("files.error.too_large", path=rel, limit=limit)
    if not listing.is_text(data):
        raise fileroot.Refused("files.error.binary", path=rel)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise fileroot.Refused("files.error.encoding", path=rel) from error
    return {"path": _name(rel), "text": text, "bytes": len(data)}


def write(rel: str, text: str, *, append: bool = False, force: bool = False,
          parents: bool = False) -> dict:
    """`write`: grava (ou anexa) um texto, recusando sobrescrita sem `--force`."""
    fileroot.lexical(rel)
    target = fileroot.inside(rel)
    # A recusa do modo somente leitura vem ANTES do boot: nada de `App/`.
    fileroot.guard(rel)
    _ensure_folder()
    if target.exists() and target.is_dir():
        raise fileroot.Refused("files.error.is_dir", path=rel)
    if target.exists() and not append and not force:
        raise fileroot.Refused("files.error.overwrite", path=rel)
    if not target.parent.is_dir():
        if not parents:
            raise fileroot.Refused("files.error.parent", path=rel)
        target.parent.mkdir(parents=True, exist_ok=True)

    data = text.encode("utf-8")
    if append and target.exists():
        current = target.read_bytes()
        if not listing.is_text(current):
            raise fileroot.Refused("files.error.binary", path=rel)
        data = current + data
    if len(data) > listing.MAX_WRITE_BYTES:
        raise fileroot.Refused("files.error.too_large", path=rel,
                               limit=listing.MAX_WRITE_BYTES)
    try:
        final = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise fileroot.Refused("files.error.encoding", path=rel) from error
    io.atomic_write_text(target, final)
    return {"path": _name(rel), "bytes": len(data), "append": append}


def _target(destination: str, source: Path, *, allow_root: bool) -> tuple[Path, str]:
    """O destino final: uma pasta existente recebe o item DENTRO dela.

    `copy a.md sub` e `copy a.md sub/` são o mesmo ato, e a raiz vazia (`""` ou
    `"."`) também é uma pasta que recebe.
    """
    dst = fileroot.inside(destination, allow_root=allow_root)
    rel = _name(destination)
    if dst.is_dir() and not dst.is_symlink():
        rel = f"{rel}/{source.name}" if rel else source.name
        dst = fileroot.inside(rel)
    return dst, rel


def move(source: str, destination: str, *, force: bool = False,
         parents: bool = False) -> dict:
    """`move`: renomeia (ou muda de pasta) dentro da raiz."""
    src = fileroot.inside(source, follow_last=False)
    fileroot.guard(source, follow_last=False)
    if not src.exists() and not src.is_symlink():
        raise fileroot.Refused("files.error.not_found", path=source)
    dst, rel = _target(destination, src, allow_root=True)
    fileroot.guard(rel, follow_last=False)
    if src == dst:
        raise fileroot.Refused("files.error.exists", path=rel)
    if dst.exists() or dst.is_symlink():
        if dst.is_dir() and not dst.is_symlink():
            raise fileroot.Refused("files.error.exists", path=rel)
        if not force:
            raise fileroot.Refused("files.error.overwrite", path=rel)
        dst.unlink()
    if not dst.parent.is_dir():
        if not parents:
            raise fileroot.Refused("files.error.parent", path=rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    return {"source": _name(source), "destination": rel}


def copy(source: str, destination: str, *, recursive: bool = False,
         force: bool = False, parents: bool = False) -> dict:
    """`copy`: copia um arquivo, ou uma pasta com `--recursive`."""
    src = fileroot.inside(source, follow_last=False)
    if not src.exists() and not src.is_symlink():
        raise fileroot.Refused("files.error.not_found", path=source)
    if src.is_dir() and not src.is_symlink() and not recursive:
        raise fileroot.Refused("files.error.copy_dir", path=source)
    final, final_rel = _target(destination, src, allow_root=True)
    if final == src:
        raise fileroot.Refused("files.error.exists", path=final_rel)
    fileroot.guard(final_rel, follow_last=False)
    if final.exists() or final.is_symlink():
        if not force:
            raise fileroot.Refused("files.error.overwrite", path=final_rel)
        if final.is_dir() and not final.is_symlink():
            shutil.rmtree(final)
        else:
            final.unlink()
    if not final.parent.is_dir():
        if not parents:
            raise fileroot.Refused("files.error.parent", path=final_rel)
        final.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir() and not src.is_symlink():
        shutil.copytree(src, final, symlinks=True)
    else:
        shutil.copy2(src, final, follow_symlinks=False)
    return {"source": _name(source), "destination": final_rel,
            "recursive": recursive}


def delete(rel: str, *, recursive: bool = False, force: bool = False) -> dict:
    """`delete`: sempre com `--force`; pasta sempre com `--recursive`.

    Um symlink é o LINK: apagá-lo remove o link e nunca o alvo. A raiz nunca é
    apagada, e o caminho é validado antes de qualquer toque.
    """
    parts = fileroot.lexical(rel)
    if not parts:
        raise fileroot.Refused("files.error.root")
    if not force:
        raise fileroot.Refused("files.error.delete_force")
    target = fileroot.inside(rel, follow_last=False)
    if not target.exists() and not target.is_symlink():
        raise fileroot.Refused("files.error.not_found", path=rel)
    fileroot.guard(rel, follow_last=False)
    if target.is_symlink():
        target.unlink()
    elif target.is_dir():
        if not recursive:
            raise fileroot.Refused("files.error.delete_dir", path=rel)
        shutil.rmtree(target)
    else:
        target.unlink()
    return {"path": _name(rel)}


def mkdir(rel: str, *, parents: bool = False) -> dict:
    """`mkdir`: cria uma pasta, ou uma árvore com `--parents`."""
    parts = fileroot.lexical(rel)
    if not parts:
        raise fileroot.Refused("files.error.root")
    target = fileroot.inside(rel)
    fileroot.guard(rel)
    _ensure_folder()
    if target.exists():
        if target.is_dir() and parents:
            return {"path": _name(rel)}
        raise fileroot.Refused("files.error.exists", path=rel)
    if not target.parent.is_dir():
        if not parents:
            raise fileroot.Refused("files.error.parent", path=rel)
        target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir()
    return {"path": _name(rel)}
