"""A primeira escrita: uma pasta vazia vira Pasta de Trabalho.

O boot é PREGUIÇOSO e não pergunta nada. Um comando de leitura não cria nem
`App/`: ler é ler, e uma pasta que só foi olhada continua vazia. A primeira
escrita é que nasce a pasta — `App/` com o `settings.json`, e `Arquivos/` para o
que não é dado estruturado. `Tabelas/` nasce quando houver uma tabela para
guardar, e não antes: uma pasta nova nasce com zero tabelas.

**Substituir não é apagar.** `exist_ok` em toda criação, e o `settings.json` que
já existe é mesclado, não reescrito: uma pasta que carrega chaves antigas as
mantém, e a versão do formato sobe sem levar nada junto.
"""

from __future__ import annotations

from atchi.core import paths, settings
from atchi.i18n import active_code, tr, write_active

# O que toda Pasta de Trabalho carrega. `Tabelas/` não está aqui de propósito:
# ela nasce com a primeira declaração ou linha, nunca com o boot.
BORN = ("app", "files")


def is_configured() -> bool:
    """Whether this folder already has a `settings.json`."""
    return settings.exists()


def ensure_working_folder() -> bool:
    """Make sure Atchi has a Working Folder, creating it on the first write.

    It always answers `True`: the boot no longer asks, and a folder is created
    when a command is about to write into it. The return keeps the old shape for
    the callers that already treat a `False` as "stop".
    """
    if not is_configured():
        create_working_folder()
    return True


def create_working_folder() -> None:
    """Lay down what a Working Folder is born with (§4).

    `App/` and `Arquivos/`, the settings with the current shape, and the chosen
    language. No `Tabelas/` and no schema: a new folder is born with ZERO tables.
    """
    for internal in BORN:
        paths.folder(internal).mkdir(parents=True, exist_ok=True)

    settings.save({**settings.load(), "schema": settings.SCHEMA})

    # The catalogs are packed into the binary; the folder keeps only the choice.
    write_active(active_code())

    _write_welcome()


def _write_welcome() -> None:
    """The welcome note is written once: a person who deleted it meant it."""
    welcome = paths.files_dir() / tr("files.welcome.filename")
    if welcome.exists():
        return
    welcome.write_text(tr("files.welcome.body"), encoding="utf-8", newline="\n")
