"""The request: which ACTION and which TABLE a sentence asks for.

The action the sentence names, the table it is about, and the two-actions and
two-tables refusals — all read off the vocabulary and the declared schema.
"""

from __future__ import annotations

from datetime import datetime

from atchi.core import tables
from atchi.data import schema
from atchi.i18n import tr
from atchi.nlu.interpreter import resolve
from atchi.nlu.matcher_rows import reference_target
from atchi.nlu.matcher_segment import PARTICLE, marks_named
from atchi.nlu.reading import Refused, Value

# The actions that act upon a row, and cannot be done without naming one.
ROW_ACTIONS = frozenset({"view", "edit", "cancel", "delete"})


# As ações que podem nomear a linha pelo TÍTULO. `edit` e `cancel` entram: o
# título vai até a primeira palavra que anuncia o valor novo ou o motivo
# (`pra`, `para`, `por`, ou uma palavra de motivo como `porque`), e o resto
# da frase é esse valor — ver `matcher_rows.value_cut`.
TITLED_ACTIONS = frozenset({"view", "delete", "edit", "cancel"})


def find_action(marks: list[str | None], text: str, language: str | None = None) -> str:
    found = marks_named(marks, tables.ACTIONS)
    if not found:
        raise Refused("nlu.error.no_action", text=text)
    if len(found) > 1:
        raise Refused(
            "nlu.error.two_actions",
            first=tr(f"table.action.{found[0]}"),
            second=tr(f"table.action.{found[1]}"),
        )
    return found[0]


def find_table(
    marks: list[str | None], text: str, words: list[str], action: str,
    language: str, now: datetime,
) -> str:
    found: list[str] = []
    for mark in marks:
        if mark and schema.of(mark) and mark not in found:
            found.append(mark)
    found = object_tables(found, marks)
    if not found:
        guessed = " ".join(
            words[index] for index, mark in enumerate(marks) if mark is None
        )
        # The word the person most likely MEANT as the object: whatever the
        # vocabulary did not place at all (not a particle, not the action, not
        # a closed value) AND is not a day or a number either — "listar teste"
        # names no table, and "teste" is the one word left with nowhere else to
        # have gone. "cria pra sexta" is NOT this: "sexta" is residue too, but
        # it is a day with nowhere to land, the same incompleteness a bare
        # "cria" has — not a guess at an object's name.
        if guessed and not reads_as_a_value(guessed, language, now):
            raise Refused(
                "nlu.error.no_such_table", word=guessed, action=tr(f"table.action.{action}").lower(),
            )
        # A BARE VERB — "listar", nothing after it (or an argument with
        # nowhere to land, which names just as little) — and the one useful
        # answer is what IS there to name: every declared table, the same
        # catalogue `--help` reads off (`canonical` carries the action through
        # for `lib/chat.ts`'s own follow-up, below `{action}`'s own label).
        names = ", ".join(tables.table_name(name) for name in schema.tables())
        raise Refused(
            "nlu.error.no_table_bare",
            action=tr(f"table.action.{action}").lower(), names=names, canonical=action,
        )
    if len(found) > 1:
        raise Refused(
            "nlu.error.two_tables",
            first=tables.table_name(found[0]),
            second=tables.table_name(found[1]),
        )
    return found[0]


def object_tables(found: list[str], marks: list[str | None]) -> list[str]:
    """As tabelas que a frase nomeia, sem as que são só o NOME DE UM CAMPO.

    `criar tarefa limpar carro em projeto tr4` escreve `projeto` — e `projeto`
    é a tabela e também o campo `project` da tarefa, que aponta para ela. Uma
    tabela que outra tabela da frase declara como campo (da mesma palavra, com
    `ref` para ela) e que TRAZ um nome logo depois (`projeto tr4`) é a palavra
    do campo e não um segundo objeto: o objeto é a outra. Sem o nome depois
    (`uma tarefa num projeto`) são mesmo duas tabelas, e o pedido continua
    recusado. Lido da declaração, sem nome nenhum escrito aqui.
    """
    if len(found) < 2:
        return found
    return [
        name for name in found
        if not (
            carries_a_name(marks, name)
            and any(
                other != name and reference_target(other, name) == name
                for other in found
            )
        )
    ]


def carries_a_name(marks: list[str | None], word: str) -> bool:
    """Se a palavra `word` tem um texto sem marca logo depois dela, saltadas as
    partículas — o nome que o campo recebe."""
    for index, mark in enumerate(marks):
        if mark != word:
            continue
        after = index + 1
        while after < len(marks) and marks[after] == PARTICLE:
            after += 1
        if after < len(marks) and marks[after] is None:
            return True
    return False


def reads_as_a_value(chunk: str, language: str, now: datetime) -> bool:
    """Whether the grammar reads `chunk` as a day or a number ON ITS OWN —
    "sexta", "amanhã", "3" — regardless of there being any field for it to
    fill. A residue this reads as is a VALUE with nowhere to land, never a
    guess at a word the vocabulary does not know."""
    for kind in ("day", "number"):
        try:
            if isinstance(resolve(chunk, kind, language=language, now=now), Value):
                return True
        except Refused:
            continue
    return False
