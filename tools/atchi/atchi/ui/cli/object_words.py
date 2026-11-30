"""The words that are an object's own: `setting`, `ask` and the tables."""

from __future__ import annotations

import json
import sys

from atchi.core import boot, credentials, io, tables
from atchi.data import schema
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
        except io.ReadOnly as error:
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
    except io.ReadOnly as error:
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


def _schema(rest: list[str]) -> int:
    """`atchi schema list|show <tabela>|validate [<tabela>]|new <tabela>`.

    O schema é lido do disco, nunca de uma lista de tabelas do produto: a pasta
    nova nasce sem nenhum, e quem cria o primeiro é a pessoa — por um arquivo
    escrito à mão ou por `new`. O `new` escreve só o `.json`; o `.jsonl` das
    linhas nasce na primeira escrita da tabela, nunca aqui.
    """
    action = rest[0] if rest else "list"
    args = rest[1:] if rest else []
    if action == "list":
        if args:
            return _schema_usage()
        return _schema_list()
    if action == "show":
        if len(args) != 1:
            return _schema_usage()
        return _schema_show(args[0])
    if action == "validate":
        if len(args) > 1:
            return _schema_usage()
        return _schema_validate(args[0] if args else None)
    if action == "new":
        return _schema_new(args)
    print(tr("schema.error.unknown_action", action=action))
    print(tr("schema.error.arguments"))
    return USAGE


def _schema_usage() -> int:
    print(tr("schema.error.arguments"))
    return USAGE


def _schema_list() -> int:
    entries = schema.inventory()
    if not entries:
        print(tr("schema.list.empty"))
        return OK
    for entry in entries:
        marker = f"  {tr('schema.legacy')}" if entry.legacy else ""
        print(
            tr(
                "schema.list.line",
                id=entry.id,
                file=entry.file,
                marker=marker,
            )
        )
    return OK


def _schema_show(table: str) -> int:
    entry = next((found for found in schema.inventory() if found.id == table), None)
    if entry is None or entry.declared is None:
        print(tr("schema.show.not_found", table=table))
        return REFUSED
    print(json.dumps(entry.declared, ensure_ascii=False, indent=2))
    return OK


def _schema_validate(table: str | None) -> int:
    if table is not None:
        entry = next((found for found in schema.inventory() if found.id == table), None)
        if entry is not None and entry.legacy:
            print(tr("schema.legacy_ignored", table=table))
            return OK
        found = schema.problems(table)
        if found:
            return _schema_invalid(table, found)
        print(tr("schema.validate.ok", table=table))
        return OK

    entries = [entry for entry in schema.inventory() if not entry.legacy]
    if not entries:
        print(tr("schema.validate.none"))
        return OK
    bad = False
    seen: set[str] = set()
    for entry in entries:
        if entry.id in seen:
            continue
        seen.add(entry.id)
        found = schema.problems(entry.id)
        if found:
            bad = True
            _schema_invalid(entry.id, found)
    if bad:
        return REFUSED
    print(tr("schema.validate.all_ok"))
    return OK


def _schema_invalid(table: str, found: list[str]) -> int:
    print(tr("schema.validate.invalid", table=table))
    for problem in found:
        print(tr("schema.validate.problem", problem=problem))
    return REFUSED


def _schema_new(args: list[str]) -> int:
    force = False
    store: str | None = None
    positional: list[str] = []
    index = 0
    while index < len(args):
        argument = args[index]
        if argument == "--force":
            force = True
            index += 1
        elif argument == "--store":
            if index + 1 >= len(args):
                return _schema_usage()
            store = args[index + 1]
            index += 2
        elif argument.startswith("--store="):
            store = argument.split("=", 1)[1]
            index += 1
        elif argument.startswith("-"):
            return _schema_usage()
        else:
            positional.append(argument)
            index += 1

    if len(positional) != 1:
        return _schema_usage()
    table = positional[0]

    found = schema.id_problem(table)
    if found is not None:
        print(found)
        return REFUSED
    target = schema.directory() / f"{table}{schema.SUFFIX}"
    if target.exists() and not force:
        print(tr("schema.new.exists", path=target))
        return REFUSED

    declared = schema.template(table, store)
    found_problems = schema.declaration_problems(declared)
    if found_problems:
        print(tr("schema.new.invalid"))
        for problem in found_problems:
            print(tr("schema.validate.problem", problem=problem))
        return REFUSED

    try:
        boot.ensure_working_folder()
        io.atomic_write_text(
            target,
            json.dumps(declared, ensure_ascii=False, indent=2) + "\n",
        )
    except io.ReadOnly as error:
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED
    schema.reset()
    print(tr("schema.new.created", path=target))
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
    except io.ReadOnly as error:
        print(tr("cli.error.read_only", where=error.where))
        return REFUSED
    print(answer)
    return code
