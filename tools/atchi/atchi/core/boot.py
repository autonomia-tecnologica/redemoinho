"""The first run: a folder becomes a Working Folder.

The folder is the binary's, so Atchi describes it and asks before writing a
single file (§3). Two refusals are deliberate:

- **No terminal to ask in means no folder is created.** A folder is a decision,
  and a decision made where nobody could answer is not one. That is the
  fail-closed posture: what was not authorized does not happen.
- **Declining is not an error.** Nothing is written, and Atchi says what to do
  instead of insisting.
"""

from __future__ import annotations

import sys
from typing import Callable

from atchi.core import paths, settings
from atchi.data import schema
from atchi.i18n import active_code, tr, write_active

# What a person answers with, injected so a test can answer without a terminal.
Ask = Callable[[str], str]

# The answers that count as yes. A closed stdin is an unanswered question, never a yes.
YES = frozenset({"s", "sim", "y", "yes"})


def is_yes(answer: str) -> bool:
    return answer.strip().lower() in YES


def is_configured() -> bool:
    return settings.exists()


def ensure_working_folder(ask: Ask | None = None) -> bool:
    """Make sure Atchi has a Working Folder to work in.

    `True` when the folder is ready — already configured, or just confirmed.
    `False` when it is not, and Atchi must stop without doing anything else.
    """
    if ask is None and sys.stdin.isatty():
        ask = _ask

    if is_configured():
        return True

    folder = paths.working_folder()
    print(
        f"O Atchi foi aberto na pasta {folder}.\n\n"
        "Como não existe um arquivo App/settings.json aqui, entende-se que é uma "
        "nova Pasta de Trabalho.\n\n"
        "Confirma que o Atchi utilize essa pasta? Recomenda-se a utilização de "
        "uma pasta vazia, em qualquer local do seu computador. Cancele e mova o "
        "arquivo para outra pasta, se não concordar."
    )

    if ask is None:
        print(
            "Não há um terminal onde perguntar, então nada foi criado. Rode o "
            "Atchi interativamente para confirmar a Pasta de Trabalho."
        )
        return False

    if not is_yes(ask("Confirma? [s/N] ")):
        print("Nada foi criado. Mova o Atchi para outra pasta, se não era esta.")
        return False

    create_working_folder(ask)
    print(f"Pasta de Trabalho criada em {folder}.")
    return True


def create_working_folder(ask: Ask | None = None) -> None:
    """Lay down what a Working Folder is born with (§4).

    `exist_ok` everywhere: running Atchi from a checkout means the folders may
    already be there, and finding them is not a conflict.

    A new folder is born with ZERO tables: the declarations are the instance's,
    and the product ships none. The folders are empty until the person writes
    into them.
    """
    paths.app_dir().mkdir(parents=True, exist_ok=True)
    for directory in (paths.data_dir(), paths.prose_dir()):
        directory.mkdir(parents=True, exist_ok=True)
    (paths.data_dir() / schema.SCHEMA_DIR).mkdir(parents=True, exist_ok=True)

    settings.save({"schema": settings.SCHEMA})

    # The catalogs are packed into the binary; the folder keeps only the choice.
    write_active(active_code())

    _write_welcome()


def _write_welcome() -> None:
    """The welcome note is written once: a person who deleted it meant it."""
    welcome = paths.prose_dir() / tr("prose.welcome.filename")
    if welcome.exists():
        return
    welcome.write_text(tr("prose.welcome.body"), encoding="utf-8", newline="\n")


def _ask(question: str) -> str:
    try:
        return input(question)
    except EOFError:
        # A closed stdin is an unanswered question, never a yes.
        return ""
