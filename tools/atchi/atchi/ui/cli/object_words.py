"""The words that are an object's own: `setting`, `ask` and the tables."""

from __future__ import annotations

from atchi.core import files, tables
from atchi.i18n import tr
from atchi.ui import ask as door
from atchi.ui.ask import REFUSED, USAGE
from atchi.ui.ask_settings import ACTIONS
from atchi.ui.cli import jsonout
from atchi.ui.cli.common import reject as _reject


def _setting(rest: list[str]) -> int:
    """`atchi setting list|view|edit` — the settings through the core (§4).

    §5 says the `cli` reaches everything, and the settings are reachable by one
    road only: the three words are the object's own actions, and the door is
    `atchi.ui.ask.setting`, which owns the read and the write.
    """
    action = rest[0] if rest else "list"
    args = rest[1:] if rest else []
    if action not in ACTIONS:
        print(tr("table.error.unknown_action", action=action))
        return USAGE
    code, answer = door.setting(action, args)
    print(answer)
    return code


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
