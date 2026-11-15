"""The deploy's word tree — the single declaration its surfaces read.

It is the same shape as `at-cli`'s (`at/ui/words.py`) and a different list: the
environment of §7 is this artifact's, and the words that reach it left `at-cli`'s
tree with it (). One declaration, read by the help and by the dispatch at
once — a word can never dispatch without being offered, nor the other way round.

**Only the container's four words remain** (, decided 2026-11-14): `up`
brings the WebApp's container up the FIRST time, `update` every time after, `down`
takes it down and `status` says what is standing. The hosted path's words (`host`),
the switch and its return (`switch`, `forms`) and the operator's credential word
(`credential`) left with the identity provider that they existed to drive.
"""

from __future__ import annotations

from at import __version__
from at.i18n import tr
from at.ui.words import Node, completion_words, scoped, section, width

# The container environment's words, nested under `container`. The group keeps its
# name so that `at-deploy container <word>` reads the same as it always did.
_CONTAINER: tuple[Node, ...] = (
    Node("up", "deploy.up.about"),
    Node("update", "deploy.update.about"),
    Node("down", "deploy.down.about"),
    Node("status", "deploy.status.about"),
)


WORDS: tuple[Node, ...] = (
    Node("container", "deploy.container.about", _CONTAINER),
    # The second artifact puts ITSELF where commands are found, and it does not
    # install the first one: §3's cut is the same sentence here.
    Node("install", "deploy.install.about"),
    Node("uninstall", "deploy.uninstall.about"),
    # About the FILE, like the pair above and like `at-cli`'s own: this artifact
    # carries the interpreter, the bootloader and the crypto binding, so the
    # licences of those travel inside it too — and this word is the only door
    # they have out of a single file (`at/core/licenses.py`).
    Node("license", "deploy.license.about"),
    Node("help", "deploy.help.about"),
    Node("version", "deploy.version.about"),
)


def roots() -> tuple[Node, ...]:
    return WORDS


def find(name: str) -> Node | None:
    """A root by name, or — one level down — a child's."""
    for node in roots():
        if node.name == name:
            return node
        for child in node.children:
            if child.name == name:
                return child
    return None


def environment_words() -> tuple[str, ...]:
    """The names of the four words the container environment offers.

    Read off `_CONTAINER` and not off `WORDS`, so `cli.py`'s dispatch group can
    never drift from what this declaration actually offers under `container`.
    """
    return tuple(node.name for node in _CONTAINER)


def completion() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Every word the completion offers — which is every word the help does."""
    return completion_words(roots())


def scoped_text(word: str) -> str | None:
    """The help of one root word: only the words under it, in the top help's
    shape. `None` for a root with nothing under it."""
    node = next((n for n in roots() if n.name == word), None)
    if node is None or not node.children:
        return None
    return scoped(node, "deploy.help.title", "deploy.help.scoped_usage",
                  "deploy.help.words", version=__version__)


def as_text() -> str:
    """The help, in the active language."""
    lines = [
        tr("deploy.help.title", version=__version__),
        "",
        tr("deploy.help.usage"),
        *section(WORDS, width(WORDS), "deploy.help.words"),
        "",
        tr("deploy.help.no_args"),
    ]
    return "\n".join(lines)
