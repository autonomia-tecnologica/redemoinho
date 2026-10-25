"""`at-deploy`'s command line: the surface that reaches §7 whole.

It is the same shape as `at-cli`'s `cli` and a smaller list, because this artifact
owns one subject: the environment — now two of them (TASK-190). `container` carries
the eight words 2026-09-28 flattened to the root (bring the environment up, take
it down, say what is standing, move the folder between the two paths, and prove
the delivery), and `host` carries the two words the hosted path's own systemd
persistence needs. The Wizard of §7 ('s third slice) is the screen that
walks a person through the container path's steps, every one of them reachable
from here, because §5's one-way rule does not bend for a second artifact.

**The folder comes first, and it is the same folder.** Every invocation confirms
the Working Folder exactly as `at-cli` does, through the same `boot`: the two
artifacts share the folder's STATE and not an API, and nothing here may assume a
folder the other one has not made — or make one this one would not recognise.

Exit codes: `0` success · `1` refused or failed · `2` usage error.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence

from at import __version__
from at.core import actors, boot, files, install, licenses, paths, tables
from at.i18n import tr
from at_deploy import environment, host, tree
from at_deploy.environment import HOSTED, INSTALL, PROVISIONED, UP, UPDATED

# What a person answers with, injected so a test can answer without a terminal —
# the same shape `boot` and `at-cli`'s `cli` take. The credential's door takes two
# readers, because one of them reads WITHOUT ECHO (the account's own shape,
# `at-cli admin`).
Ask = Callable[[str], str]

# The container environment's seven words, read off the tree that OFFERS them
# — the declaration is `tree.py`'s and this is the same list, so a word can
# never dispatch without being offered nor the other way round (§5's one-way
# rule). They sit under `container` now (TASK-190): a second environment, the
# host's own systemd, arrived needing the same seven-word shape for a
# different thing to stand up.
WORDS = tree.environment_words()

# The host environment's two words, the same guarantee, one level down.
HOST_WORDS = tree.host_words()

# The spellings that ask for the help, at the root and after a word.
HELP_WORDS = ("help", "--help", "-h")

# The one word that takes an argument, and it is a NAME: the gate asserts a name
# and the `users.yml` it derives is keyed by one (§7b). The tree carries what a
# word IS and not how it is spelled after it, which is why this is said here.
ARGUMENT = "credential"

# The exit codes, and they are the product's: one `cli` answers like the other.
OK = 0
REFUSED = 1
USAGE = 2


def main(argv: Sequence[str] | None = None) -> int:
    """The process's whole life. Returns the exit code; `__main__` raises it."""
    words = list(sys.argv[1:] if argv is None else argv)

    # The same two words run before the folder is confirmed here, and for the
    # same reason `at-cli` gives them: they are about the FILE and where it is
    # found, and not about the folder the file happens to sit in.
    if words[:1] in (["install"], ["uninstall"]):
        return _installed(words[0], words[1:])

    if not boot.ensure_working_folder():
        return REFUSED

    if not words:
        # THE `Tk` IS GONE, for good (TASK-169, /3) — the same decision
        # `at-cli` took for its own Wizard in , made permanent. The
        # sequence of §7 is still here (`at_deploy/wizard.py`), with NO CALLER:
        # it is what TASK-130's own front — still to come — will walk, and
        # until then a wordless command answers the help. A machine with no
        # display and a machine with one behave the same way, because nothing
        # here opens a window.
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
            # A group alone is not a failure of any word under it: it shows
            # what is under it, and is still a usage error (nothing ran).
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

    if word == "host":
        if not rest:
            # A group alone is not a failure of any word under it: it shows
            # what is under it, and is still a usage error (nothing ran).
            print(tree.scoped_text(word))
            return USAGE
        if rest[0] in HELP_WORDS:
            if rest[1:]:
                return _reject_extra(rest[0], rest[1])
            print(tree.scoped_text(word))
            return OK
        if rest[0] not in HOST_WORDS:
            return _unknown(rest[0])
        return _host(rest)

    return _unknown(word)


def _unknown(word: str) -> int:
    print(tr("deploy.error.unknown_word", word=word))
    print(tr("deploy.error.usage"))
    return USAGE


def _installed(word: str, rest: list[str]) -> int:
    """`at-deploy install` and `at-deploy uninstall` — the second artifact, put
    where commands are found.

    The same word as `at-cli`'s and the same core (`core/install.py`), because
    where a command is found is one rule (§3, ) — and a different
    artifact all the same: this one installs itself and never the other, which
    is §3's cut read from the side of §7. Whoever stays on the hosted path never
    needs this binary, and installing it is the act of whoever does not.
    """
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
        # Both the link and the record are writes, and the read-only switch is
        # the one writer's rule — the same answer every engine gives (§3).
        print(tr("deploy.error.read_only", where=error.where))
        return REFUSED


def services(
    rest: list[str],
    ask: Ask | None = None,
    secret: Ask | None = None,
) -> int:
    """The container environment's seven words (§7a) — one function behind all of them.

    `main` dispatches every name `WORDS` carries (`up`, `update`, `down`,
    `status`, `switch`, `forms`, `credential`) into `rest[0]` here, called
    with `container`'s own `rest` — the words themselves unchanged since
    2026-09-28, only reached through one more name now that `host` (TASK-190)
    needed the same shape for a different environment. The Wizard is the
    screen that installs the environment, and
    it reads THIS door and no other (`at_deploy/wizard.py` walks it one word at
    a time): §5's rule is that everything of the Wizard is reachable from the
    `cli`, and the way to make that a property instead of a promise is for the
    screen to have no other road. `up` brings the environment up the FIRST
    time, `update` is every time after (the release that already replaced the
    binary), `down` takes it down, and `status` says what is standing.

    Two of the words are not about the environment at all, and they live here
    because this is the surface §6 says reaches them: `switch` is the
    TRANSACTIONAL change from the hosted path to the container one, and `forms`
    is the way back — both local, which is the whole point of the return existing
    (`at_deploy/switch.py`).

    **The last one is the OPERATOR's act** (), and it is here because the
    environment is what it is about. `credential` is §7b's: it gives a person
    the credential the gate proves, and it is the one word of this surface that
    takes an ARGUMENT (a NAME).

    The Podman is checked by the ENVIRONMENT and not here: the two ways out of a
    machine without it are §7a's sentence, and they are composed where the
    environment is (`at_deploy/environment.py`). What this surface does is read
    the answer and turn it into an exit code — the `no_answer` of a terminal
    that could not ask being the one that decided nothing.

    `ask` and `secret` are injectable the way `boot` takes its own: a test walks
    the whole offer, and the whole credential conversation, without a terminal.
    """
    from at_deploy import switch

    word = rest[0]
    args = rest[1:]
    if word not in WORDS:
        return _reject(word)
    if word == ARGUMENT:
        if len(args) > 1:
            return _reject_extra(word, args[1])
        if not args:
            # The word needs to know WHOSE credential, and saying which words
            # exist would not say that: the usage is this word's own.
            print(tr("deploy.credential.ask"))
            return USAGE
    elif args:
        return _reject_extra(word, args[0])

    if word == "status":
        environment.status()
        return OK
    if word == "down":
        environment.down()
        return OK
    if word == ARGUMENT:
        return _credential(args[0], ask, secret)
    try:
        if word == "switch":
            outcome = switch.to_gate(
                ask if ask is not None else _reader(),
                secret=secret if secret is not None else _secret(),
            )
            # The environment's own answers come back through the switch
            # unchanged, and they mean here what they mean there.
            return OK if outcome in (
                switch.SWITCHED, switch.ALREADY, INSTALL, HOSTED,
            ) else REFUSED
        if word == "forms":
            # The return is the person's act and never a side effect of anything
            # else (§6): nothing about it needs a Podman, because a folder whose
            # environment vanished is exactly the folder that needs this door.
            return OK if switch.to_forms() in (
                switch.FORMS_OUTCOME, switch.ALREADY,
            ) else REFUSED
        if word == "update":
            outcome = environment.update(
                ask if ask is not None else _reader(),
                secret if secret is not None else _secret(),
            )
        else:
            outcome = environment.up(
                ask if ask is not None else _reader(),
                secret if secret is not None else _secret(),
            )
    except files.ReadOnly as error:
        # The pin and the services' files are written by `up`/`update`, and the
        # read-only switch is the one writer's rule — the same answer `at-cli`'s
        # table route and every other engine give (§3).
        print(tr("deploy.error.read_only", where=error.where))
        return REFUSED
    # A person who chose either way out, or an environment that came up, is not
    # a failure. `PROVISIONED` is `up` pointing at the other word, and that is
    # guidance and not a refusal either. What failed is a machine that could not
    # be asked, and a service that did not come up.
    return OK if outcome in (
        UP, UPDATED, PROVISIONED, INSTALL, HOSTED,
    ) else REFUSED


def _host(rest: list[str]) -> int:
    """`at-deploy host up|update` (TASK-190) — the hosted path's own two
    processes, kept standing across a reboot by `systemd --user`.

    The flags are `at-cli webapp`'s own three (`--host`, `--port`,
    `--public-port`), because the unit this writes runs that exact word with
    them — a person who already knows how to start the bundle by hand types
    the same thing here, in front of `host up` instead of `webapp`.
    """
    word, args = rest[0], rest[1:]

    host_name: str | None = None
    port = host.DEFAULT_PORT
    public_port: int | None = None

    PORT_FLAGS = ("--port", "--porta")
    PUBLIC_PORT_FLAGS = ("--public-port", "--porta-publica")

    while args:
        flag, args = args[0], args[1:]
        if flag not in (*PORT_FLAGS, *PUBLIC_PORT_FLAGS, "--host") or not args:
            return _reject(word)
        value, args = args[0], args[1:]
        if flag == "--host":
            if not value or value.startswith("-"):
                return _reject(word)
            host_name = value
            continue
        if not value.isdigit():
            return _reject(word)
        chosen = int(value)
        if not 0 < chosen < 65536:
            return _reject(word)
        if flag in PUBLIC_PORT_FLAGS:
            public_port = chosen
        else:
            port = chosen

    act = host.host_up if word == "up" else host.host_update
    outcome = act(host_name, port, public_port)
    return OK if outcome in (host.UP, host.UPDATED, host.PROVISIONED) else REFUSED


def _credential(name: str, ask: Ask | None, secret: Ask | None) -> int:
    """`at-deploy container credential <name>` — the operator's act (§7b).

    The credential is read WITHOUT ECHO and twice, exactly as the first
    administrator's is (`at-cli admin`): it does not travel through the command
    line, so it stays out of the shell's history and out of anybody's `ps`, and
    it is read twice because a credential is not recovered — there is no
    "forgot the password" in a folder on your own disk.

    **The rules are the core's, and so are their sentences.** The length is
    `actors.check_credential`'s and the mismatch is the same refusal the first
    administrator's door raises, because it is the same rule and §3 is explicit
    that whoever asks does not get to decide it. What this surface owns is the
    conversation and the outcome: everything the ACT says is the environment's
    (`environment.set_credential`).

    A person nobody names is refused here with the deploy's own word and not as
    an engine error: the name is what the gate asserts and what the `users.yml`
    is keyed by, so a name nobody wears is a gate with nothing to prove.
    """
    if ask is None and secret is None:
        ask, secret = _readers()
    if ask is None or secret is None:
        # The same refusal the first administrator's door makes: a credential
        # typed where nobody could answer is not a credential.
        print(tr("services.credential.no_tty"))
        return REFUSED

    try:
        credential = secret(tr("services.credential.secret"))
        if credential != secret(tr("services.credential.again")):
            raise actors.AdminError("error.mismatch")
        outcome = environment.set_credential(name, credential, secret)
    except (actors.AdminError, tables.TableError) as refused:
        print(refused)
        return REFUSED
    except files.ReadOnly as error:
        # The row is a write of the folder's, and the read-only switch is the
        # one writer's rule — the same answer every other engine gives (§3).
        print(tr("deploy.error.read_only", where=error.where))
        return REFUSED

    if outcome == environment.CREDENTIAL_UNKNOWN:
        print(tr("services.credential.unknown", name=name))
        return REFUSED
    # `CHANGED` did everything it set out to; `PENDING` already said, in its own
    # words, that the folder has the new credential and the gate does not.
    return OK if outcome == environment.CREDENTIAL_CHANGED else REFUSED


def _readers() -> tuple[Ask | None, Ask | None]:
    """A line reader and a no-echo reader, when there is a terminal to use.

    **`getpass` writes its prompt straight to `/dev/tty`, bypassing `stdout`
    entirely** — so a `print()` still sitting in `stdout`'s buffer (block-
    buffered whenever this runs through anything that is not a live tty: a
    wrapper, a pipe, a frozen PyInstaller launch) surfaces AFTER the prompt
    instead of before it, gluing "Chave Principal: " to whatever the terminal
    last showed with no line of its own in between. The flush before every
    secret question closes that gap: whatever this surface already printed
    lands on the screen before the prompt that follows it does.
    """
    if not sys.stdin.isatty():
        return None, None
    import getpass

    def secret(question: str) -> str:
        sys.stdout.flush()
        return getpass.getpass(question)

    return (lambda question: input(question), secret)


def _reader() -> Ask | None:
    """A line reader, when there is a terminal to ask a YES/NO question in."""
    return _readers()[0]


def _secret() -> Ask | None:
    """A no-echo reader, when there is a terminal to type a secret in.

    Ele é o leitor da Chave Principal (§4): o mesmo `getpass` que a credencial
    do primeiro administrador usa, pela mesma razão — o que se digita sem eco
    não fica no histórico do shell nem no `ps` de ninguém.
    """
    return _readers()[1]


def _license(rest: list[str], texts: bool = False) -> int:
    """`at-deploy license` — the same door `at-cli`'s licence word opens.

    It is the same answer and a different list: this artifact carries the
    interpreter, the bootloader and the crypto binding, and none of the WebApp's
    payload — no typeface, no Vue bundle, no Caddy —, so what it declares is what
    it holds. The reading is `at/core/licenses.py`'s, shared by both artifacts,
    and the flag is the same one.
    """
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
