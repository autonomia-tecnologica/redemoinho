"""A raiz de `Arquivos/`, e o caminho que não escapa dela.

Todo caminho que chega de fora é LEXICAL antes de tocar o disco: `..`, caminho
absoluto, `\\` e NUL são recusados antes de qualquer `open`. A segunda pergunta
é a do `resolve`: um symlink no meio do caminho que aponte para fora da raiz é
recusado, mesmo que o nome pareça inocente.

**A leitura aceita os nomes antigos.** `Files/`, `Biblioteca/`, `Library/` e
`prose/` são a mesma pasta com outro nome, e a resolução os tenta na ordem em que
a pasta foi batizada — o material de quem não migrou nunca desaparece por causa
de um rename.

A raiz nunca é apagada, movida, copiada nem escrita: ela é o limite, e não um
alvo.
"""

from __future__ import annotations

from pathlib import Path

from atchi.core import io, paths
from atchi.i18n import tr

# O nome canônico. `paths` é quem resolve a pasta que já existe; este módulo é a
# porta que valida o que entra e o que sai.
ROOT_NAME = paths.NAMES["files"]["pt_BR"]

# Os nomes que a pasta já carregou, na ordem em que a resolução os tenta. A
# lista vive em `paths.candidates`; aqui ela só é exposta para quem precisa
# dizer o que é legado.
LEGACY = tuple(
    name for name in paths.candidates("files") if name not in (ROOT_NAME, "files")
)


class Refused(Exception):
    """Um caminho, ou uma operação sobre ele, recusado antes do disco.

    A mensagem já vem no idioma ativo, como a do motor de tabelas: cada
    superfície a imprime como está, e não inventa uma segunda.
    """

    def __init__(self, key: str, **kw: object) -> None:
        self.key = key
        self.kw = kw
        super().__init__(tr(key, **kw))


def root() -> Path:
    """A pasta de arquivos, com o nome que ela carrega nesta Pasta de Trabalho."""
    return paths.files_dir()


def lexical(rel: str) -> tuple[str, ...]:
    """As partes de `rel`, ou uma recusa — sem disco, sem surpresa.

    NUL, `\\`, caminho absoluto e `..` não são nomes: são tentativas de sair da
    raiz por outro caminho, e todas são recusadas aqui.
    """
    if not isinstance(rel, str):
        raise Refused("files.error.invalid", path=str(rel))
    if "\x00" in rel or "\\" in rel:
        raise Refused("files.error.invalid", path=rel)
    if rel.startswith("/") or Path(rel).is_absolute() or (len(rel) > 1 and rel[1] == ":"):
        raise Refused("files.error.invalid", path=rel)
    parts: list[str] = []
    for part in rel.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise Refused("files.error.invalid", path=rel)
        parts.append(part)
    return tuple(parts)


def display(rel: str) -> str:
    """`rel` como a pasta o escreve: POSIX, sem `./`, e vazio para a raiz."""
    return "/".join(lexical(rel))


def inside(rel: str, *, allow_root: bool = False, follow_last: bool = True) -> Path:
    """O caminho que `rel` nomeia dentro de `Arquivos/`, ou uma recusa.

    `follow_last=False` é para o `delete`: um symlink é o LINK, e apagar o link
    não pode tocar o alvo. O pai continua resolvido, então um diretório
    symlinkado que escapa da raiz ainda é recusado.
    """
    parts = lexical(rel)
    if not parts and not allow_root:
        raise Refused("files.error.root")
    base = root().resolve()
    target = base.joinpath(*parts) if parts else base
    if follow_last:
        resolved = target.resolve(strict=False)
    else:
        resolved = target.parent.resolve(strict=False) / target.name
    if resolved != base and not resolved.is_relative_to(base):
        raise Refused("files.error.outside", path=rel or ROOT_NAME)
    return target


def guard(rel: str, *, follow_last: bool = True) -> None:
    """A recusa do modo somente leitura, ANTES de qualquer escrita.

    O caminho é resolvido primeiro para que a recusa nomeie o arquivo que a
    escrita tocaria, e não o nome relativo que a pessoa digitou.
    """
    io.guard(inside(rel, allow_root=False, follow_last=follow_last))
