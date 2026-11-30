"""The Working Folder, and the paths that live inside it.

The rule comes from §3 (Código e delivery): the folder the binary was opened in
is the binary's folder, and that folder is the Working Folder.

**The name on disk is the face; the machine reads the internal name.** `app`,
`data`, `files`, `projects`, `shared` and `harness` are the product's words — the
engine branches on them and on nothing a person says. What a person reads is the
declared name, and it is a DECLARATION of the table below, never an `if` in the
code that acts: the same rule that makes a table's id `task` while the name on
screen comes from `i18n`.

A folder that kept an old name is still the same folder, so the resolution
accepts every name the product has ever given it — the current face first, then
the retired faces, and the internal name itself last.
Without that, declining a rename would break Atchi instead of leaving the cost with
whoever declined.

`ATCHI_ROOT` overrides the resolution so a test — or a developer running
`python3 -m atchi` from the checkout — can aim the engine somewhere else without
moving anything. It is the only environment variable that decides where Atchi
writes; nothing here creates a directory. Creation belongs to `boot`, which asks
first.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_ENV = "ATCHI_ROOT"

# The name before the rename, still read so a folder that exported it keeps
# working. The canonical spelling is `ROOT_ENV`; this one is an alias, never
# written by the product.
ROOT_ENV_ALIAS = "AT_ROOT"

# Every internal name, and the folder it is spelled with. One home: a name that
# is added here gains its resolution and its birth at once, and no surface has
# to learn it.
NAMES: dict[str, str] = {
    "app": "App",
    "data": "Tabelas",
    "files": "Arquivos",
    "shared": "Compartilhado",
    # The word for what an agent loads; it is declared here rather than spelled
    # in the code, which is what keeps the engine branching on the internal name.
    "harness": "Harness",
}

# As faces que uma pasta carregou ANTES da de hoje, na ordem em que foram
# declaradas. Uma casa só, como `NAMES`: a resolução lê esta tabela para ainda
# achar uma pasta que carrega uma grafia aposentada — inclusive as antigas em
# inglês, de quando o produto tinha dois idiomas.
#
# Aceitá-las é a promessa do docstring: quem recusou um rename — ou a pasta que
# ainda não migrou — não vê o material sumir porque o nome em disco não é mais o
# que o produto escreve hoje.
FORMER: dict[str, tuple[str, ...]] = {
    "data": ("Tables",),
    "files": ("Biblioteca", "Library"),
    "shared": ("Compartilhada", "Shared"),
}

# O nome interno que a pasta de arquivos carregou antes de `files`. A resolução
# o aceita na LEITURA, e nunca o escreve: uma pasta que ainda o carrega continua
# sendo a mesma pasta, com o material da pessoa dentro.
LEGACY: dict[str, tuple[str, ...]] = {
    "files": ("Files", "prose"),
}

# A pasta da instância, e ela não se move: `App/` é o nome em qualquer versão.
INSTANCE = "App"

# What the instance folder was called before, newest first. `instance_dir` reads
# this list: a folder that carries one of these and no `App/` is the same
# instance under its old name, never a new one.
LEGACY_INSTANCE = (".bill", "app")

# The note whoever starts inside the folder reads (§0, ). NOT localized,
# and that is the point: it presents the folder to whoever works in it, and both
# a person and a model look for it by that name — exactly the way `README.md`
# keeps its spelling in every language. The TEXT is translated; the name is not.
ROOT_NOTE = "README.md"

# The artifact, and the file it is on each platform (§3, items 28 and 29). `.app`
# was refused on purpose: on the Mac it is a BUNDLE, a folder, and the product
# promises ONE file. The rule is a rule of the FILE: `.exe` on Windows, and NO
# extension on Linux and macOS, where the file's name is the command a person types.
#
# **The app's is `atchi` and not `at`** (). `at` is a command a UNIX
# machine may already answer to — the `at`/`atd` job scheduler — and the product
# does not take a name that is not only its own.
#
# It is declared here because the name is what the product EXECUTES and not only
# what it publishes. The spec writes the same name, and `atchi/tests/test_lifecycle.py`
# holds the two to each other.
ARTIFACT = "atchi"
WINDOWS = ".exe"
UNIX = ""


def artifact_file() -> str:
    """The app's file on this platform — `atchi`, or `atchi.exe` on Windows."""
    return ARTIFACT + _extension()


def _extension() -> str:
    """The platform's answer, which on Linux and macOS is an empty one.

    A name and not a convenience: the two constants above ARE the rule, and this
    is the one place that reads the platform to choose between them. An
    extensionless file is executable because of its mode, and it is what keeps
    the file's name and the command's name the same word on those two platforms.
    """
    return WINDOWS if sys.platform == "win32" else UNIX


def source() -> bool:
    """Whether this run is the CHECKOUT and not the bundle.

    The one place that asks, and the readers ask for reasons of their own:
    `working_folder` asks whose folder this is — a run from the source tree
    belongs to whoever is testing it.

    **It is the ARTIFACT that answers, and nothing else does.** No flag and no
    environment variable turns the entrance off, because both of them travel:
    one typed on the row of a shortcut, one exported in front of a process, and
    the release would carry the switch that closes its own door. What the bundle
    IS cannot be typed by accident.
    """
    return not getattr(sys, "frozen", False)


def working_folder() -> Path:
    """Where Atchi is running. Resolved fresh on every call, never cached."""
    override = os.environ.get(ROOT_ENV) or os.environ.get(ROOT_ENV_ALIAS)
    if override:
        return Path(override).expanduser().resolve()
    if not source():
        # Packaged as the single binary: the binary IS the folder's owner, so
        # the folder is wherever the binary sits — not where it was called from.
        return Path(sys.executable).resolve().parent
    # Running from source: the checkout is the Working Folder.
    return Path.cwd().resolve()


def candidates(internal: str) -> tuple[str, ...]:
    """Every name the folder may carry, in the order the resolution tries.

    A face atual primeiro, depois as faces aposentadas (`FORMER`) e os nomes
    legados (`LEGACY`), e o nome interno por último. Uma pasta que recusou um
    rename — ou que ainda não migrou — continua sendo a pasta que o nome diz, e
    é por isso que toda face é tentada.
    """
    ordered = [NAMES[internal]]
    for name in FORMER.get(internal, ()):
        if name not in ordered:
            ordered.append(name)
    for name in LEGACY.get(internal, ()):
        if name not in ordered:
            ordered.append(name)
    if internal not in ordered:
        # The internal name itself, last: a folder hand-created under it, or one
        # born before this table existed, is still the folder it names.
        ordered.append(internal)
    return tuple(ordered)



def folders(internal: str) -> list[Path]:
    """Every folder of the internal name (one, today)."""
    return [folder(internal)]


def folder(internal: str) -> Path:
    """The folder the internal name points at, as this folder spells it.

    The first name that EXISTS wins, so a folder that kept an old name answers
    under the name it kept. When none exists the current face is returned — that
    is where a folder about to be born is written.
    """
    root = working_folder()
    for name in candidates(internal):
        if (root / name).is_dir():
            return root / name
    return root / NAMES[internal]


def instance_dir() -> Path:
    """The folder the instance's own state lives in — `App/`.

    Resolved by what is ON DISK. A folder carrying a legacy name is the SAME
    instance, and finding it is what keeps a folder with `.bill/` on disk from
    reading as a new one.
    """
    root = working_folder()
    if (root / INSTANCE).is_dir():
        return root / INSTANCE
    for name in LEGACY_INSTANCE:
        if (root / name).is_dir():
            return root / name
    return root / INSTANCE


def app_dir() -> Path:
    """The instance folder — `App/` (§4). The internal name is `app`."""
    return instance_dir()


def settings_file() -> Path:
    """`App/settings.json` — the presence of this file is what makes a folder
    a Working Folder, so `boot` asks whenever it is missing."""
    return app_dir() / "settings.json"


def root_note() -> Path:
    """`README.md`, at the folder's root — where such a reader looks first.

    It is the folder presenting itself: written once, by Atchi, and never brought
    back after the person deletes it. Not inside `Arquivos/`: that folder is
    the person's material. The name does not follow the language.
    """
    return working_folder() / ROOT_NOTE


def jev_key_file() -> Path:
    """`App/jev.key` — a credencial do Jev, uma linha e modo `0600`.

    A chave não mora em `settings.json`: settings é o que a pessoa ajusta, e um
    segredo que aparecesse numa listagem de ajustes seria um segredo mostrado. O
    nome do arquivo é o do serviço, e quem o lê e escreve é
    `atchi.core.credentials`, a porta única da credencial.
    """
    return app_dir() / "jev.key"



def services_dir() -> Path:
    """`App/services/` — where EVERY service's state lives (§7), both paths.

    Inside `App/` and not a folder of its own at the root: it is what Atchi
    wrote to run, and §7 puts every service's persistent state under it —
    `App/services/<serviço>`,
    so a service that does not fit its state here is a service that does not
    enter. The name does not move with the language for the same reason `App/`
    does not: what a person opens is `App/`, and the services inside it are the
    machine's words.

    **A service lives here, whichever path runs it.** `<serviço>` is the same
    word in either path, and the root of `App/` keeps only what is not a
    service (the settings, the counters, the install record, the language).
    """
    return app_dir() / "services"


def service_dir(name: str) -> Path:
    """`App/services/<serviço>/` — one service's own state, whichever path runs it.

    The one place that spells the join, so a module that carries a service never
    resolves a path of its own (§4: no surface resolves a path beyond `core`).
    `name` is the machine's internal name for the service and not a word on
    screen, exactly like every other internal name here.
    """
    return services_dir() / name


def data_dir() -> Path:
    """`Tabelas/` — the tables, as `.jsonl`, and their schemas under `schema/`."""
    return folder("data")


def files_dir() -> Path:
    """`Arquivos/` — every file that is not structured data (§4)."""
    return folder("files")


def shared_dir() -> Path:
    """`Compartilhado/` — the files shared with other people. Named here, and
    treated later: the transport, and what this does to the backup promise, are
    the session that comes after (§3)."""
    return folder("shared")


def harness_dir() -> Path:
    """`Harness/` — where what the agent loads lives (§2, ).

    Nobody's material and not Atchi's own state: it is what governs whoever works
    in the folder — the skill that guides a project's work, the rule that
    belongs to a project — beside the note that presents the folder, which sits
    at the root because that is where such a reader looks first. Atchi guarantees
    the place and writes nothing in it: it is born named and empty, like
    `Projetos/` and `Compartilhado/`.
    """
    return folder("harness")



