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

from atchi.core import actors, files, paths, settings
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
    print(tr("boot.first_run.notice", folder=folder))

    if ask is None:
        print(tr("boot.first_run.no_tty"))
        return False

    if not is_yes(ask(tr("boot.first_run.confirm"))):
        print(tr("boot.first_run.cancelled"))
        return False

    create_working_folder(ask)
    print(tr("boot.first_run.created", folder=folder))
    # The folder is born without an administrator ON PURPOSE, and the person is
    # told where the first one comes from: seeding one would be a published
    # credential, and the door that creates it lives in the `cli` (§3, ).
    print(tr("boot.first_run.admin_needed"))
    return True


def create_working_folder(ask: Ask | None = None) -> None:
    """Lay down what a Working Folder is born with (§4).

    `exist_ok` everywhere: running Atchi from a checkout means the folders may
    already be there, and finding them is not a conflict.

    Every folder is born under the name the ACTIVE LANGUAGE gives it, and the
    ones that no session fills yet — `Compartilhado/` and `Harness/` — are born
    empty here: the folder is whole on its own from the first run on.
    """
    paths.app_dir().mkdir(parents=True, exist_ok=True)
    for directory in (
        paths.data_dir(),
        paths.prose_dir(),
        paths.shared_dir(),
        paths.strongbox_dir(),
        paths.harness_dir(),
    ):
        directory.mkdir(parents=True, exist_ok=True)

    # The system tables arrive with the product and land in the folder here, so
    # that the folder is whole on its own from the first run on (§4).
    schema.seed(paths.data_dir() / schema.SCHEMA_DIR)

    # The engine's row is born with the folder, because every act of the engine
    # needs a row to be named in the `audit` (). The first ADMIN is not:
    # it is asked for, and `atchi admin` is the door (§3, ).
    actors.seed_engine()

    _write_harness_readme()

    settings.save({"schema": settings.SCHEMA})

    # The catalogs are packed into the binary; the folder keeps only the choice.
    write_active(active_code())

    _write_welcome()
    _write_root_note()


def _write_welcome() -> None:
    """The welcome note is written once: a person who deleted it meant it."""
    welcome = paths.prose_dir() / tr("prose.welcome.filename")
    if welcome.exists():
        return
    welcome.write_text(tr("prose.welcome.body"), encoding="utf-8", newline="\n")


def _write_harness_readme() -> None:
    """`Harness/README.md` — the format, written once like the root note."""
    readme = paths.harness_dir() / "README.md"
    if readme.exists():
        return
    files.atomic_write_text(readme, tr("folder.harness.readme"))


def _write_root_note() -> None:
    """`README.md` — the folder introducing itself (§0, ).

    Whoever opens the folder — a person, or a model working in it — reads what
    its root carries, so the root carries a note that says what this folder is,
    what it holds and how to reach the rest. It POINTS: the rules are the
    product's, they live in the founding document, and a note that restated them
    here would be the second copy of a rule (§0).

    Written ONCE, like the welcome note and for the same reason: it is the
    folder's, and a note that comes back is a note arguing with whoever deleted
    it. It is deliberately NOT inside `Biblioteca/` — that folder is the person's
    material, and this one is the folder's own.
    """
    note = paths.root_note()
    if note.exists():
        return
    files.atomic_write_text(note, tr("folder.agent.body"))


def _ask(question: str) -> str:
    try:
        return input(question)
    except EOFError:
        # A closed stdin is an unanswered question, never a yes.
        return ""
