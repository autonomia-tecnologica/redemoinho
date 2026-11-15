"""`at-deploy`'s command line: the surface that reaches the WebApp's container.

It is the same shape as `at-cli`'s `cli` and a smaller list, because this artifact
owns one subject: the environment, which is the WebApp's container (§7c). `container`
carries the four words that bring it up, take it down and say what is standing.

**The folder comes first, and it is the same folder.** Every invocation confirms
the Working Folder exactly as `at-cli` does, through the same `boot`: the two
artifacts share the folder's STATE and not an API.

Exit codes: `0` success · `1` refused or failed · `2` usage error.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from at import __version__
from at.core import boot, files, install, licenses, paths
from at.i18n import tr
from at_deploy import environment, tree
from at_deploy.environment import PROVISIONED, UP, UPDATED
from at_deploy.environment_base import Ask

# The container environment's words, read off the tree that OFFERS them — the
# declaration is `tree.py`'s and this is the same list, so a word can never
# dispatch without being offered nor the other way round (§5's one-way rule).
WORDS = tree.environment_words()

# The spellings that ask for the help, at the root and after a word.
HELP_WORDS = ("help", "--help", "-h")

# The exit codes, and they are the product's: one `cli` answers like the other.
OK = 0
REFUSED = 1
USAGE = 2


def main(argv: Sequence[str] | None = None) -> int:
    """The process's whole life. Returns the exit code; `__main__` raises it."""
    words = list(sys.argv[1:] if argv is None else argv)

    # The two words that are about the FILE and where it is found run before the
    # folder is confirmed, for the reason `at-cli` gives them.
    if words[:1] in (["install"], ["uninstall"]):
        return _installed(words[0], words[1:])

    if not boot.ensure_working_folder():
        return REFUSED

    if not words:
        # A wordless command answers the help: nothing here opens a window.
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
        print(tr("deploy.version.line", version=__version__))
        return OK

    if word == "license":
        return _license(rest)

    if word == "container":
        if not rest:
            # A group alone is not a failure of any word under it: it shows what is
            # under it, and is still a usage error (nothing ran).
            print(tree.scoped_text(word))
            return USAGE
        if rest[0] in HELP_WORDS:
            if rest[1:]:
                return _reject_extra(rest[0], rest[1])
            print(tree.scoped_text(word))
            return OK
        if rest[0] not in WORDS:
            return _unknown(rest[0])
        return services(rest)

    return _unknown(word)


def _unknown(word: str) -> int:
    print(tr("deploy.error.unknown_word", word=word))
    print(tr("deploy.error.usage"))
    return USAGE


def _installed(word: str, rest: list[str]) -> int:
    """`at-deploy install` and `at-deploy uninstall` — the second artifact, put
    where commands are found (`core/install.py`)."""
    flag, ok = install.parse(rest)
    if not ok:
        return _reject(word)
    try:
        if word == "install":
            outcome = install.act(paths.DEPLOY, paths.deploy_file(),
                                  tree.completion(), bin_flag=flag)
            return OK if outcome in (install.DONE, install.ALREADY) else REFUSED
        outcome = install.undo(paths.DEPLOY, paths.deploy_file(), bin_flag=flag)
        return OK if outcome in (install.REMOVED, install.NOTHING) else REFUSED
    except files.ReadOnly as error:
        # Both the link and the record are writes, and the read-only switch is the
        # one writer's rule — the same answer every engine gives (§3).
        print(tr("deploy.error.read_only", where=error.where))
        return REFUSED


def services(rest: list[str], secret: Ask | None = None) -> int:
    """The container environment's four words (§7c) — one function behind all of them.

    `main` dispatches every name `WORDS` carries (`up`, `update`, `down`, `status`)
    into `rest[0]` here. `up` brings the environment up the FIRST time, `update` is
    every time after (the release that already replaced the binary), `down` takes it
    down, and `status` says what is standing.

    """
    word = rest[0]
    args = rest[1:]
    if word not in WORDS:
        return _reject(word)
    if args:
        return _reject_extra(word, args[0])

    if word == "status":
        environment.status()
        return OK
    if word == "down":
        environment.down()
        return OK
    secret = secret if secret is not None else _secret()
    try:
        if word == "update":
            outcome = environment.update(secret)
        else:
            outcome = environment.up(secret)
    except files.ReadOnly as error:
        # The pin is written by `up`/`update`, and the read-only switch is the one
        # writer's rule (§3).
        print(tr("deploy.error.read_only", where=error.where))
        return REFUSED
    # A folder that already has its environment, or one that came up, is not a
    # failure. What failed is a machine without Podman (which exits with the way to
    # install it) and a service that did not come up.
    return OK if outcome in (UP, UPDATED, PROVISIONED) else REFUSED


def _readers() -> tuple[Ask | None, Ask | None]:
    """A line reader and a no-echo reader, when there is a terminal to use.

    `getpass` writes its prompt straight to `/dev/tty`, so whatever this surface already
    printed is flushed before every secret question: the prompt lands after it.
    """
    if not sys.stdin.isatty():
        return None, None
    import getpass

    def secret(question: str) -> str:
        sys.stdout.flush()
        return getpass.getpass(question)

    return (lambda question: input(question), secret)


def _secret() -> Ask | None:
    """A no-echo reader, when there is a terminal to type the Main Key in (§4)."""
    return _readers()[1]


def _license(rest: list[str], texts: bool = False) -> int:
    """`at-deploy license` — the same door `at-cli`'s licence word opens."""
    for flag in rest:
        if flag == "--include-texts":
            texts = True
            continue
        return _reject("license")
    print(licenses.report(paths.DEPLOY, texts=texts))
    return OK


def _reject_extra(word: str, argument: str) -> int:
    """The refusal that names what failed: the argument the word did not take."""
    print(tr("deploy.error.surplus_argument", word=word, argument=argument))
    return USAGE


def _reject(word: str) -> int:
    print(tr("deploy.error.rejected_arguments", word=word))
    return USAGE
