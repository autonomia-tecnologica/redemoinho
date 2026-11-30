"""The command line: the surface that reaches everything Atchi can do (§5).

Dispatch is deliberately small and hand-rolled. A framework would put the word
list in a decorator, and the word list has one home already — `tree.py`, which
the help reads too. The table words are not here either: they are generated from
`data/schema/`, every invocation.

Exit codes: `0` success · `1` refused or failed · `2` usage error.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from atchi import __version__
from atchi.core import install, paths
from atchi.data import schema
from atchi.i18n import tr
from atchi.ui import ask as door  # noqa: F401 — the name stays reachable here
from atchi.ui.ask import OK, REFUSED, USAGE  # noqa: F401 — re-exported to the tests
from atchi.ui.cli import jsonout, tree
from atchi.ui.cli.common import Ask
from atchi.ui.cli.common import reject_extra as _reject_extra
from atchi.ui.cli.file_words import _file, _installed, _license, _search
from atchi.ui.cli.object_words import _ask, _jev, _schema, _setting, _table
from atchi.ui.cli.person_words import _assist, _lang
from atchi.ui.words import HELP_WORDS


def main(argv: Sequence[str] | None = None) -> int:
    """The process's whole life. Returns the exit code; `__main__` raises it."""
    words = list(sys.argv[1:] if argv is None else argv)
    if jsonout.FLAG in words:
        # `--json` is global: it swaps what is PRINTED, in any position, and
        # nothing about what runs (`jsonout`).
        return jsonout.run([w for w in words if w != jsonout.FLAG], _dispatch)
    return _dispatch(words)


def _dispatch(words: list[str]) -> int:
    # `install` and `uninstall` run BEFORE the Working Folder is confirmed, and
    # they are the only words that do. Every other word is ABOUT the folder —
    # what it holds, how it is spoken — and the folder belongs to the binary, so
    # no word could run before the folder is Atchi's. These two are about the FILE
    # and where it is found, and the folder is only where the file happens to
    # be: confirming one, or worse, creating one so the install has somewhere to
    # write, is exactly what §3's first run asks before and never assumes.
    if words[:1] in (["install"], ["uninstall"]):
        return _installed(words[0], words[1:])

    if not words:
        # Without a word there is no command to run: the help is the answer,
        # and the same tree `help` prints. Reading writes nothing, so no folder
        # is born for it.
        print(tree.as_text())
        return OK

    word, rest = words[0], words[1:]

    if word in HELP_WORDS:
        if rest:
            return _reject_extra(word, rest[0])
        print(tree.as_text())
        return OK

    if word in ("version", "--version", "-V"):
        if rest:
            return _reject_extra(word, rest[0])
        print(tr("cli.version.line", version=__version__))
        jsonout.attach("version", __version__)
        # A completion written for zsh is not on its `fpath` until the person's
        # `.zshrc` puts it there — `install` said it once, and there is no
        # terminal-free way to know it was read, let alone acted on. `version`
        # is asked often enough to carry the reminder until the inherited
        # `$FPATH` says it was (`install.fpath_needed`'s own heuristic).
        folder = install.fpath_needed(paths.ARTIFACT)
        if folder is not None:
            print(tr("install.completion.fpath", folder=folder))
        return OK

    # `<word> help`: the subtree of that word, and only it.
    if rest[:1] and rest[0] in HELP_WORDS:
        scoped = tree.scoped_text(word)
        if scoped is not None:
            if rest[1:]:
                return _reject_extra(rest[0], rest[1])
            print(scoped)
            return OK

    if word == "license":
        return _license(rest)

    if word in tree.FILE_ACTIONS:
        return _file(word, rest)

    if word == "search":
        return _search(rest)

    if word == "lang":
        return _lang(rest)

    if word == "assist":
        return _assist(rest)

    if word == tree.SETTING.name:
        return _setting(rest)

    if word == tree.JEV.name:
        return _jev(rest)

    if word == tree.SCHEMA.name:
        return _schema(rest)

    # The interpreter's word is read off the tree, so a switch that turns it off
    # takes it out of the dispatch and out of the help in the same breath.
    if word in tree.ask_words():
        return _ask(rest)

    if schema.of(word) is not None:
        return _table(word, rest)

    print(tr("cli.error.unknown_word", word=word))
    print(tr("cli.error.usage"))
    return USAGE


def _readers() -> tuple[Ask | None, Ask | None]:
    """A line reader and a no-echo reader, when there is a terminal to use."""
    if not sys.stdin.isatty():
        return None, None
    import getpass

    return (lambda question: input(question), getpass.getpass)
