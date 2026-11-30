"""The words that are an object's own: `setting`, `ask` and the tables."""

from __future__ import annotations

import sys

from atchi.core import boot, credentials, files, tables
from atchi.i18n import tr
from atchi.ui import ask as door
from atchi.ui.ask import OK, REFUSED, USAGE
from atchi.ui.ask_settings import ACTIONS
from atchi.ui.cli import jsonout
from atchi.ui.cli.common import reject as _reject


def _setting(rest: list[str]) -> int:
    """`atchi setting list|view|edit` — the settings through the core (§4).

    §5 says the `cli` reaches everything, and the settings are reachable by one
    road only: the three words are the object's own actions, and the door is
    `atchi.ui.ask.setting`, which owns the read and the write.

    `edit` é a escrita, e é a única das três que chama o boot: `list` e `view`
    não criam `App/`.
    """
    action = rest[0] if rest else "list"
    args = rest[1:] if rest else []
    if action not in ACTIONS:
        print(tr("table.error.unknown_action", action=action))
        return USAGE
    if action == "edit":
        boot.ensure_working_folder()
    code, answer = door.setting(action, args)
    print(answer)
    return code


def _jev(rest: list[str]) -> int:
    """`atchi jev status|key [--clear]` — a credencial do Jev.

    `status` responde a origem e um fingerprint, nunca a chave. `key` lê a chave
    do stdin — sem eco quando há um terminal, e do próprio stdin quando não há —
    e a grava em `App/jev.key` (0600); `--clear` apaga o arquivo. A leitura não
    cria pasta nenhuma: só `store` e `clear` chamam o boot.
    """
    action = rest[0] if rest else "status"
    args = rest[1:] if rest else []
    if action == "status":
        if args:
            print(tr("jev.error.arguments"))
            return USAGE
        return _jev_status()
    if action != "key":
        print(tr("jev.error.arguments"))
        return USAGE
    clear = "--clear" in args
    extra = [arg for arg in args if arg != "--clear"]
    if extra:
        print(tr("jev.error.arguments"))
        return USAGE
    if clear:
        try:
            if credentials.clear():
                print(tr("jev.key.cleared"))
        except files.ReadOnly as error:
            print(tr("cli.error.read_only", where=error.where))
            return REFUSED
        return _jev_status()
    value = _secret()
    if not value.strip():
        print(tr("jev.key.nothing"))
        return REFUSED
    try:
        credentials.store(value)
    except credentials.Invalid:
        print(tr("jev.key.nothing"))
        return REFUSED
    except files.ReadOnly as error:
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED
    print(tr("jev.key.stored"))
    return _jev_status()


def _jev_status() -> int:
    """A origem e o fingerprint — as duas coisas que não são a chave."""
    found = credentials.status()
    origin = tr(f"jev.status.{found['source']}")
    fingerprint = (
        tr("jev.status.fingerprint", fingerprint=found["fingerprint"])
        if found["fingerprint"]
        else ""
    )
    print(tr("jev.status.line", source=origin, fingerprint=fingerprint))
    jsonout.attach("source", found["source"])
    jsonout.attach("fingerprint", found["fingerprint"])
    return OK


def _secret() -> str:
    """A chave lida do stdin, sem eco quando há um terminal."""
    if sys.stdin.isatty():
        import getpass

        try:
            return getpass.getpass(tr("jev.key.prompt"))
        except EOFError:
            return ""
    return sys.stdin.readline()


def _ask(rest: list[str]) -> int:
    """`atchi ask "..."` — one sentence becomes one proposal, and runs.

    The sentence is ONE argument: it is a phrase, and a phrase the shell split in
    two is two phrases. `pedir` is the same door, and `ask pedir` is that door
    written out — the spelling the derived document carries.

    The door itself is `atchi.ui.ask`: what a person reads, in order, is the
    proposal and then the answer — the proposal so the reading can be checked,
    and the answer in the ENGINE's own words, because the engine is the one that
    validated and wrote. This surface invents no second sentence for either.
    """
    args = rest[1:] if rest[:1] == ["pedir"] else rest
    # `--yes` confirma a edição (todo `edit` pergunta antes de gravar); sem ele a
    # cli mostra o que muda e não grava. Nada de prompt: só a flag.
    confirmed = "--yes" in args
    args = [arg for arg in args if arg != "--yes"]
    if len(args) != 1:
        return _reject("ask")
    result = door.ask(args[0], confirmed=confirmed)
    # A question and a refusal have no proposal to check — nothing was proposed
    # and nothing was written — and they are the one sentence the result carries.
    if result.proposal:
        print(result.proposal)
    print(result.text)
    if result.kind == "question" and result.confirm:
        print(tr("cli.ask.repeat_yes"))
    return result.code


def _table(table: str, rest: list[str]) -> int:
    action = rest[0] if rest else "list"
    args = rest[1:] if rest else []
    if action not in tables.ACTIONS:
        print(tr("table.error.unknown_action", action=action))
        return USAGE
    jsonout.attach("table", table)
    try:
        code, answer, row, _, _ = door.run(table, action, args)
        jsonout.attach("row", row)
    except tables.TableError as error:
        print(error)
        return REFUSED
    except files.ReadOnly as error:
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED
    print(answer)
    return code
