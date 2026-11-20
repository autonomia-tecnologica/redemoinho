"""The rows a sentence names: by number, by title, by a reference, and the residue.

A row is named the way a person names one (`3`, `TASK-3`, a piece of its
title, `projeto tr4`); what does not resolve is a question or a refusal, never
a guess.
"""

from __future__ import annotations

from typing import cast

from at.core import tables
from at.data import schema, store
from at.nlu import pending, vocabulary
from at.nlu.matcher_fields import REASON, declared_fields, field_before
from at.nlu.matcher_segment import PARTICLE
from at.nlu.normalizer import fold
from at.nlu.reading import Question, Refused

# Quantos candidatos a pergunta lista antes de cortar.
MAX_CHOICES = 10


# A palavra que só anuncia o número (`nota numero 3`): gasta ao nomear a linha.
NUMBER_WORDS = frozenset({"numero", "number", "nr", "num"})


def reference_target(table: str, field: str | None) -> str | None:
    """A tabela para onde o campo `field` de `table` aponta — quando aponta para
    UMA só, que é o caso em que um nome escrito acha a linha."""
    if not field:
        return None
    declared = declared_fields(table).get(field)
    targets = declared.get("ref") if isinstance(declared, dict) else None
    if isinstance(targets, list) and len(targets) == 1 and schema.of(targets[0]):
        return str(targets[0])
    return None


def reference_row(target: str, chunk: str) -> int | Question:
    """O número da linha de `target` que o texto nomeia, ou a pergunta.

    O nome é comparado por `fold` (caixa e acento) com o campo principal da
    tabela, e só a IGUALDADE resolve. Um único igual vale; vários iguais, ou
    nenhum igual mas alguns que CONTÊM o que foi dito, voltam como pergunta,
    com a lista; nenhum parecido é recusa, com o que existe. Um identificador
    (`3`, `PRJ-3`) nomeia a linha pelo número, se ela existe.
    """
    primary = schema.primary(target)
    rows = tables.rows(target, show_all=True)
    name = tables.table_name(target)
    wanted = fold(chunk)
    number = tables.number_of(target, chunk.strip())
    if number is not None:
        for row in rows:
            if store.number_of(row) == number:
                return number
    titled = [
        row for row in rows if primary and isinstance(row.get(primary), str)
    ]
    exact = [row for row in titled if fold(row[primary]) == wanted]
    if len(exact) == 1:
        return cast("int | Question", store.number_of(exact[0]))
    similar = exact or [row for row in titled if wanted and wanted in fold(row[primary])]
    if similar:
        lines = [
            f"{index}. {tables.format_id(target, store.number_of(row))} · {row[primary]}"
            for index, row in enumerate(similar[:MAX_CHOICES], 1)
        ]
        if len(similar) > MAX_CHOICES:
            lines.append("…")
        return Question("nlu.ask.which_ref", f"{name} \"{chunk}\":\n" + "\n".join(lines))
    existing = ", ".join(str(row[primary]) for row in titled[:MAX_CHOICES]) or "—"
    raise Refused("nlu.error.no_ref", table=name, text=chunk, existing=existing)


# As palavras que anunciam o valor novo (`pra amanhã`, `para sexta`, `por X`):
# o título de `edit` e `cancel` termina antes delas.
VALUE_CUT = frozenset({"pra", "para", "por"})


def value_cut(words: list[str], marks: list[str | None], language: str) -> int | None:
    """Onde o título de `edit`/`cancel` termina: a primeira palavra que anuncia o
    valor ou o motivo, ou `None` quando a frase não anuncia nenhum.

    Anuncia: `pra`/`para`/`por`, uma palavra de motivo (`porque`, `pois`) ou a
    palavra de campo `motivo`. A palavra precisa ter sido gasta pela segmentação
    — a de um título comum (`pro`, `do`) não corta.
    """
    implied = vocabulary.implies(language)
    reasons = {fold(word) for word in vocabulary.reasons(language)}
    for index, word in enumerate(words):
        if marks[index] is None:
            continue
        folded = fold(word)
        if folded in VALUE_CUT or folded in implied or folded in reasons:
            return index
        if marks[index] == REASON:
            return index
    return None


def take_title(
    table: str, words: list[str], runs: list[tuple[int, int]],
    windowed: bool = False, cut: int | None = None,
    marks: list[str | None] | None = None,
):
    """A linha nomeada pelo TÍTULO. Com `windowed` (edit e cancel), é o que a
    frase traz ANTES do valor (`cut`): ver `_take_titled_before_value`. Sem ele,
    é o texto que sobrou da frase, buscado no campo principal (`_take_plain`)."""
    if windowed:
        return _take_titled_before_value(table, words, runs, cut, marks or [])
    return _take_plain(table, words, runs)


def _take_titled_before_value(
    table: str, words: list[str], runs: list[tuple[int, int]], cut: int | None,
    marks: list[str | None],
):
    """O título de `edit`/`cancel`: as palavras de `runs` antes de `cut` (o início
    é a primeira peça não gasta, e o título inteiro entra — `do`, `em`, o que
    está no meio dele). O que vem depois de `cut` fica nas `runs` para ser lido
    como valor ou motivo. Sem título nenhum e com valor dito (`cut` não é
    `None`), a pergunta é qual das linhas da tabela — a pessoa só disse o valor.
    """
    end = len(words) if cut is None else cut
    # O título para no primeiro pedaço já gasto que não seja partícula (um
    # campo, um número, um valor): `nome X pai 3` não tem título, tem valores.
    for index in range(runs[0][0] if runs else end, end):
        if marks[index] not in (None, PARTICLE):
            end = index
            break
    # Um trecho que um campo anuncia (`nome X`) é valor do campo, nunca título.
    before = [
        run for run in runs
        if run[0] < end and field_before(table, marks, run[0]) is None
    ]
    tail = [run for run in runs if run not in before]
    pinned = pending.pinned(table)
    if pinned is not None:
        return pinned, tail
    if not before:
        rows = tables.rows(table, show_all=True) if cut is not None else []
        if not rows:
            return None, runs
        return _ask_which_row(table, rows), tail
    start = before[0][0]
    chunk = [word for word in words[start:end] if fold(word) not in NUMBER_WORDS]
    if not chunk:
        return None, runs
    if len(chunk) == 1:
        number = tables.number_of(table, chunk[0])
        if number is not None:
            return number, tail
    primary = schema.primary(table)
    if not primary or tables.opaque(table, primary) is not None:
        return None, runs
    wanted = fold(" ".join(chunk))
    found = [
        row for row in tables.rows(table, show_all=True)
        if isinstance(row.get(primary), str) and wanted in fold(row[primary])
    ]
    exact = [row for row in found if fold(row[primary]) == wanted]
    found = exact or found
    if not found:
        raise Refused("nlu.error.no_title", table=tables.table_name(table), text=" ".join(chunk))
    if len(found) == 1:
        return store.number_of(found[0]), tail
    return _ask_which_row(table, found), tail


def _ask_which_row(table: str, found: list[dict]) -> Question:
    """A pergunta "qual?" com as linhas `found`, e a resposta por número (a mesma
    de `delete` e `view`: `pending.offer`)."""
    primary = schema.primary(table)
    lines = [
        f"{index}. {tables.format_id(table, store.number_of(row))} · {row.get(primary, '')}"
        for index, row in enumerate(found[:MAX_CHOICES], 1)
    ]
    if len(found) > MAX_CHOICES:
        lines.append("…")
    numbers = [number for number in map(store.number_of, found[:MAX_CHOICES]) if number is not None]
    pending.offer(table, numbers)
    return Question("nlu.ask.which_row", "\n".join(lines))


def _take_plain(table: str, words: list[str], runs: list[tuple[int, int]]):
    """A linha nomeada pelo TÍTULO: o texto que sobrou da frase, buscado no campo
    principal que a tabela declara (`schema.primary`), sem diferenciar caixa nem
    acento. Uma só linha: devolve o número dela. Uma linha cujo título é IGUAL ao
    texto vence as que apenas o contêm. Várias: devolve a `Question`. Nenhuma:
    `Refused`. Sem texto algum: `None` (a frase continua sem linha).

    Um `2323` dentro de um texto de várias palavras é parte do texto, nunca o id:
    o número só nomeia a linha quando é a única coisa dita (`numero 3`).
    """
    chunk = [
        word for start, end in runs for word in words[start:end]
        if fold(word) not in NUMBER_WORDS
    ]
    if not chunk:
        return None, runs
    pinned = pending.pinned(table)
    if pinned is not None:
        return pinned, []
    if len(chunk) == 1:
        number = tables.number_of(table, chunk[0])
        if number is not None:
            return number, []
    wanted = fold(" ".join(chunk))
    primary = schema.primary(table)
    if not primary or tables.opaque(table, primary) is not None:
        return None, runs
    found = [
        row for row in tables.rows(table, show_all=True)
        if isinstance(row.get(primary), str) and wanted in fold(row[primary])
    ]
    exact = [row for row in found if fold(row[primary]) == wanted]
    found = exact or found
    if not found:
        raise Refused("nlu.error.no_title", table=tables.table_name(table), text=" ".join(chunk))
    if len(found) == 1:
        return store.number_of(found[0]), []
    lines = [
        f"{index}. {tables.format_id(table, store.number_of(row))} · {row[primary]}"
        for index, row in enumerate(found[:MAX_CHOICES], 1)
    ]
    if len(found) > MAX_CHOICES:
        lines.append("…")
    numbers = [number for number in map(store.number_of, found[:MAX_CHOICES]) if number is not None]
    pending.offer(table, numbers)
    return Question("nlu.ask.which_row", "\n".join(lines)), runs


# A pontuação que a pessoa cola ao fim de um número (`56:`, `56,`): não é dele.
TRAILING_MARKS = ":,."


def take_row(
    table: str, words: list[str], runs: list[tuple[int, int]],
    marks: list[str | None] | None = None,
):
    """The piece that names a row, and the pieces that are left.

    A row is named the way a person names one — `3`, `TASK-3` — and only a piece
    of one word is looked at, so `dia 3` stays a day. UM NÚMERO LIGADO A UM CAMPO
    (`pai 3`, `prioridade 2`) é o valor dele, nunca a linha (03/11/2026); e a
    pontuação colada ao fim (`56:`, `56,`) não é do número. Dois números soltos
    não dizem qual é a linha: voltam como pergunta, nunca como palpite.
    """
    candidates: list[tuple[int, tuple[int, int]]] = []
    for start, end in runs:
        if end - start != 1:
            continue
        if marks is not None and field_before(table, marks, start) is not None:
            continue
        number = tables.number_of(table, words[start].rstrip(TRAILING_MARKS))
        if number is not None:
            candidates.append((number, (start, end)))
    if len(candidates) > 1:
        return Question(
            "nlu.ask.which_number", ", ".join(words[span[0]] for _, span in candidates)
        ), runs
    if not candidates:
        return None, list(runs)
    number, spent = candidates[0]
    return number, [run for run in runs if run != spent]


def joined(
    leftover: list[tuple[int, int, list[str]]], words: list[str], marks: list[str | None]
) -> str:
    """O resíduo, com as partículas que ficam NO MEIO dele.

    `não falar com fulano` é um texto só: o `com` está entre duas palavras que
    ficaram, e gastá-lo escreveria "não falar fulano". A partícula da BORDA
    (`uma`, `pra`) continua gasta, e a que separa um resíduo de um valor que a
    gramática leu também — só a que une dois pedaços de resíduo é do texto.
    """
    out: list[str] = []
    previous_end: int | None = None
    for start, end, piece in leftover:
        if previous_end is not None and start > previous_end and all(
            marks[at] == PARTICLE for at in range(previous_end, start)
        ):
            out.extend(words[previous_end:start])
        out.extend(piece)
        previous_end = end
    return " ".join(out)
