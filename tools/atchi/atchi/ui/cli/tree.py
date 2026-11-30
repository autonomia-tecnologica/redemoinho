"""The word tree — the single declaration every surface reads.

Help and dispatch both read this, so a word can never dispatch without being
offered, nor the other way round. A word is declared here once and named nowhere
else.

`about` is an **i18n key**, never the text: the word is the machine's, the
sentence is the person's. The table words are not written here at all — they come
from `data/schema/`, which is what makes a table a table (§4). Add a
declaration and the word appears, with its actions, in the help and in the
dispatch at once. The SETTINGS are the exception, and it is what the exception
proves: they are an object of the catalogue and not a table, so the word is
declared here (`SETTING`) and the actions it answers are still read from the
catalogue, never listed twice.

The SHAPE of the help — the node, the column, the block — is `atchi/ui/words.py`,
shared with the deploy's tree, which is the other command line of the same
product ().
"""

from __future__ import annotations

from atchi import __version__, nlu
from atchi.core import tables
from atchi.data import schema
from atchi.i18n import tr
from atchi.ui.words import Node, completion_words, scoped, section, width

# The settings' three words. The object is NOT a table — there is no schema to
# generate the word from — so it is declared here. `list` and `view` are the
# read, `edit` is the write, and the door reads the same three.
SETTING_ACTIONS = ("list", "view", "edit")

SETTING = Node(
    "setting",
    "setting.about",
    tuple(Node(action, f"table.action.{action}") for action in SETTING_ACTIONS),
)

# A credencial do Jev: ler a origem, e gravar ou apagar a chave. É um objeto do
# catálogo, como `setting`, e as ações são estáticas porque não há schema nem
# tabela por trás — só a porta única de `atchi.core.credentials`.
JEV_STATUS = "status"
JEV_KEY = "key"
JEV = Node(
    "jev",
    "jev.about",
    (
        Node(JEV_STATUS, "jev.status.about"),
        Node(JEV_KEY, "jev.key.about"),
    ),
)

# O schema das tabelas: ler, conferir e criar. É um objeto próprio, e não um ato
# de uma tabela, porque a tabela que ele descreve pode ainda não existir.
SCHEMA = Node(
    "schema",
    "schema.about",
    (
        Node("list", "schema.action.list"),
        Node("show", "schema.action.show"),
        Node("validate", "schema.action.validate"),
        Node("new", "schema.action.new"),
    ),
)

# Os oito atos de `Arquivos/`. São palavras do nível raiz, como `search`, e
# cada uma responde a uma ação do pacote `atchi.files`.
FILE_ACTIONS = ("list", "find", "read", "write", "move", "copy", "delete", "mkdir")
FILE_WORDS: tuple[Node, ...] = tuple(
    Node(action, f"files.{action}.about") for action in FILE_ACTIONS
)

WORDS: tuple[Node, ...] = (
    *FILE_WORDS,
    Node("search", "cli.search.about"),
    Node("lang", "cli.lang.about"),
    # The dry run of the slang layer (TASK-180, /3): what Jev would
    # propose for a phrase, never applied. No child of its own — a child
    # named `ask` would be the very word `ASK` below already is, and the
    # help's `·` line would show two doors under one spelling. Its own switch
    # (`assist.SWITCH`) is a setting, not a condition on this word — unlike
    # `ASK`, which the INTERPRETER's switch does take out of the tree.
    Node("assist", "cli.assist.about"),
    SETTING,
    JEV,
    SCHEMA,
    # The pair that puts the file where commands are found (§3, ). They
    # are words like the others here and unlike the others in `cli/main`, which
    # runs them BEFORE the Working Folder is confirmed: what they are about is
    # the file and where it sits, not the folder.
    Node("install", "cli.install.about"),
    Node("uninstall", "cli.uninstall.about"),
    # The last two are about the FILE, like `install` above and unlike everything
    # else here: `version` says which build this is, and `license` says what that
    # build carries from outside and under which terms (§3, ). Neither is
    # about the folder, so neither asks anything — and `license` is the only
    # door the notices have out of a single-file artifact (`atchi/core/licenses.py`).
    Node("license", "cli.license.about"),
    Node("help", "cli.help.about"),
    Node("version", "cli.version.about"),
)

# The interpreter's word, and the other spelling that answers to it: `ask` is
# the machine's, `pedir` is the one the derived document writes, and they are
# one door.
ASK = Node("ask", "cli.ask.about", (Node("pedir", "cli.ask.pedir.about"),))

# Command and subcommand words exist only in their canonical English spelling,
# in every language: the text around them is interface and goes through `i18n`,
# the word of a command is not (the technology's historical convention).


def words() -> tuple[Node, ...]:
    """The words that are not a table.

    The interpreter's is here while its switch is on, and gone the moment it is
    off: help and dispatch both read this one list, so the word leaves both at
    once — which is what the item means by turning it off taking the word out of
    the tree, and taking nothing else.
    """
    return ((ASK,) if nlu.enabled() else ()) + WORDS


def ask_words() -> tuple[str, ...]:
    """Every word that reaches the interpreter — and nothing at all when it is
    off, so a spelling can never dispatch without the help offering it."""
    if not nlu.enabled():
        return ()
    return (ASK.name, *(child.name for child in ASK.children))


def table_nodes() -> tuple[Node, ...]:
    """One root per declared table, each carrying the actions it answers.

    The action list is the engine's own (`tables.ACTIONS`) and not a copy made
    here: a word that dispatches is a word the help offers, and the KEY of each
    action is `table.action.<ação>`, the engine's block.
    """
    return tuple(
        Node(
            str(declared["id"]),
            schema.name_key(str(declared["id"]), many=True) or str(declared["id"]),
            tuple(
                Node(action, f"table.action.{action}")
                for action in tables.ACTIONS
            ),
        )
        for declared in schema.declared()
    )


def roots() -> tuple[Node, ...]:
    return words() + table_nodes()


def find(name: str) -> Node | None:
    return next((node for node in roots() if node.name == name), None)


def completion() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Every word the completion offers — which is every word the help does."""
    return completion_words(roots())


def scoped_text(word: str) -> str | None:
    """The help of one word: only the words under it, in the top help's shape.

    `None` when the word has no subtree to show (a word that takes an argument
    — `search`, the interpreter's — keeps `help` as its argument).
    """
    node = find(word)
    if node is None or not node.children or word in ask_words():
        return None
    return scoped(node, "cli.help.title", "cli.help.scoped_usage", "cli.help.words",
                  version=__version__)


def as_text() -> str:
    """The help, in the active language."""
    declared = table_nodes()
    spelled_words = words()
    column = width(roots())

    lines = [
        tr("cli.help.title", version=__version__),
        "",
        tr("cli.help.usage"),
        tr("cli.help.json"),
    ]
    if declared:
        lines += section(declared, column, "cli.help.tables")
    lines += section(spelled_words, column, "cli.help.words")
    lines += ["", tr("cli.help.no_args")]
    return "\n".join(lines)
