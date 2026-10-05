"""The matcher: a sentence becomes one proposal, and never two.

The grammar reads a phrase WHOLE (`interpreter.resolve`), and nobody writes in
whole phrases: `cria uma tarefa pra sexta` is an action, a table, a connecting
word and a day. What this module does is SEGMENT the sentence and hand piece
after piece to the vocabulary and to the grammar, and to guess at neither.

**The widest window the vocabulary knows wins.** At each position the longest
expression the packed list carries is the one that is spent, which is what keeps
`em andamento` from being read as `em` and something else. What is left goes to
the grammar — the whole piece, never a smaller reading fished out of it — and
what the grammar does not read is **residue**: the words that carry content, and
the field a table declares as `primary` is where they go. The connecting words
are neither: they are particles, spent and silent, which is why `uma` and `pra`
never become a title.

**One action per request.** A sentence naming two actions is refused and not
disambiguated — a batch would be an action of its own the day a batch API
exists, with its own permission — and the same holds for two tables. A sentence
the catalogue does not reach is refused BY NAME, with the reason's key: what does
not resolve is residue, never a guess.

**The field a value lands in comes off the DECLARATION.** A day with a field word
before it (`desde sexta`) goes to that field; a day with no field word on it goes
to the `day` field the declaration does NOT fill by itself — the one whose
default is null — which is how `deadline` is the right field without that name
appearing anywhere below. A table that declares no such field (a `project`, whose
only day is `since`) has nowhere to put a day said alone, and asks which field
holds it instead of picking one.

Nothing here writes and nothing here measures a risk: the interpreter proposes,
the core validates and writes (§4).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from at import i18n
from at.core import tables
from at.data import schema
from at.i18n import tr
from at.nlu import vocabulary
from at.nlu.interpreter import KINDS, resolve
from at.nlu.normalizer import canonical, fold
from at.nlu.proposal import Proposal
from at.nlu.reading import Question, Reading, Refused, Residue, Value

# What the segmentation writes for a word that carries no meaning at all. It is
# not a canonical — no name of the product is empty, which is what the suite's
# gate over the vocabulary says — so it cannot collide with one.
PARTICLE = ""

# The actions that act upon a row, and cannot be done without naming one.
_ROW_ACTIONS = frozenset({"view", "edit", "cancel", "delete"})


def match(
    text: str,
    *,
    language: str | None = None,
    now: datetime | None = None,
    action: str | None = None,
    table: str | None = None,
) -> Proposal | Question:
    """What one sentence proposes, or the question it comes back as.

    `now` is the clock the grammar hangs its relative phrases from and it is
    injected for the same reason `resolve` injects it: the ruler is
    deterministic. A phrase of a kind that names a value no calendar or clock has
    raises `Refused`, exactly as it does one layer down.

    **`action` e `table` são a leitura PRIMÁRIA** (o Jev, `at.core.assist`):
    quando vêm dadas, o matcher NÃO as procura — ele as usa e lê só os
    ARGUMENTOS (o campo, a data, a linha, o resíduo) do texto. É o que permite
    ao Jev decidir sem reescrever a frase: uma palavra que o vocabulário já lê
    continua sendo GASTA pela segmentação (não vira resíduo), e a gíria que ele
    não lê é o material do campo — o trecho que o Jev apontou já saiu do texto.
    """
    language = language or i18n.active_code()
    now = now if now is not None else datetime.now()

    words = text.split()
    if not words:
        raise Refused("nlu.error.no_action", text=text)

    full_table, words = _full_table(words)
    if not words:
        raise Refused("nlu.error.no_action", text=text)

    marks = _segmented(words, language)
    action = action if action is not None else _action(marks, text)
    table = table if table is not None else _table(marks, text, words, action, language, now)

    # A value of a closed vocabulary fills the field that carries it. The word is
    # spent either way: `alta` names a priority, it is not content.
    values: dict[str, Any] = {}
    # E COMO cada valor se compara ao que a linha guarda (`ranges`): `até` é `<=`,
    # `desde` é `>=`, e o que não tem palavra de intervalo é exato (`=`, o padrão,
    # e por isso não entra aqui). É o que um `list` lê para filtrar.
    ranges: dict[str, str] = {}
    for mark in marks:
        field = _enum_field(table, mark)
        if field is not None:
            values[field] = mark

    runs = _runs([mark is not None for mark in marks])
    row: Any = None
    if action in _ROW_ACTIONS:
        # The row is chosen among the pieces the grammar is not going to read:
        # `dia 3` is a day and stays one, and a bare `3` is a row when — and
        # only when — the action asked for one.
        row, runs = _take_row(table, words, runs)
        if row is None:
            raise Refused("nlu.error.no_row", table=tables.table_name(table))

    leftover: list[str] = []
    for start, end in runs:
        chunk = " ".join(words[start:end])
        field, reading = _read(
            table, chunk, _field_before(table, marks, start), language, now
        )
        if isinstance(reading, Question):
            # Nothing is filled in for what the grammar asked back: the whole
            # sentence comes back as the question, and no row is proposed.
            return reading
        if isinstance(reading, Value):
            values[field] = reading.value
            if reading.op != "=":
                ranges[field] = reading.op
        else:
            leftover.extend(words[start:end])

    residue = " ".join(leftover).strip()
    primary = schema.primary(table)
    if residue and primary:
        values[primary] = residue

    return Proposal(
        action=action, table=table, values=values, row=row, ranges=ranges,
        full_table=full_table,
    )


# The word the person's own convention gives a `list` to ask for the GRID
# instead of the one-line-per-row default (the person's own words, 03/10/2026):
# "listar tarefas" reads as a short line each, "listar tabela tarefa" as every
# declared column. It is neither an action, a table, a field nor a closed
# value — the four shapes `vocabulary.of` names — so it is read here, by the
# literal word in both languages this product speaks, the same way a
# PARTICLE is: spent before anything else looks at the sentence, and never
# residue.
FULL_TABLE_WORDS = ("tabela", "table")


def _full_table(words: list[str]) -> tuple[bool, list[str]]:
    found = [word for word in words if fold(word) in FULL_TABLE_WORDS]
    if not found:
        return False, words
    return True, [word for word in words if fold(word) not in FULL_TABLE_WORDS]


# ------------------------------------------------------------ segmentation ---

def _segmented(words: list[str], language: str) -> list[str | None]:
    """Every word, marked with the canonical it names — or with nothing.

    Three answers, and they are the three the matcher has for a word: the
    canonical the vocabulary knows it by, `PARTICLE` for a word that carries no
    meaning, and `None` for what neither pass could place — which is the material
    the grammar and the residue are made of.
    """
    pairs = vocabulary.of(language)
    widest = max((len(expression.split()) for expression in pairs), default=1)
    particles = {fold(particle) for particle in vocabulary.particles(language)}
    folded = [fold(word) for word in words]

    marks: list[str | None] = []
    position = 0
    while position < len(words):
        size, found = _window(folded, position, widest, language)
        if size:
            marks.extend([found] * size)
        elif folded[position] in particles:
            marks.append(PARTICLE)
        else:
            marks.append(_machine(words[position]))
        position += size or 1
    return marks


def _window(folded: list[str], position: int, widest: int, language: str):
    """The widest window from `position` that the vocabulary knows, and what.

    The widest and not the nearest: a longer expression is a more precise thing
    than the words it is built of, and `em andamento` is one value, never `em`
    and a word about progress.
    """
    for size in range(min(widest, len(folded) - position), 0, -1):
        found = canonical(" ".join(folded[position:position + size]), language)
        if found:
            return size, found
    return 0, None


def _machine(word: str) -> str | None:
    """The machine word a person wrote as it is — a table's id, a field's name.

    The packed vocabulary is the product's, and a table a person declares in
    their own folder names nothing there yet: what still names it is the word the
    declaration itself carries, written as the declaration writes it. A
    per-instance vocabulary is 's, and this is the piece of it that costs
    nothing today — which is how the matcher meets the schema in hand.
    """
    written = fold(word)
    for name, declared in schema.tables().items():
        if fold(name) == written:
            return name
        fields = declared.get("fields")
        if not isinstance(fields, dict):
            continue
        for field in fields:
            if fold(field) == written:
                return field
    return None


# --------------------------------------------------------------- reading ---

def _read(
    table: str,
    chunk: str,
    named: str | None,
    language: str,
    now: datetime,
) -> tuple[str | None, Reading]:
    """What the grammar reads in one piece, and the field it lands in.

    A piece with a field word before it is read as the type THAT FIELD declares.
    A piece with no field word goes to the `day` field the declaration leaves
    open, and a table that declares none is asked about instead.
    """
    if named is not None:
        declared = schema.field(table, named)
        kind = declared.get("type")
        if kind in KINDS:
            return named, resolve(chunk, kind, language=language, now=now)
        # A LIST whose ITEMS are a kind the grammar reads (`at`, the reminder's
        # hours) is read item by item: `18h, 20h` becomes a list of two times.
        # The declaration is what says the items are times — the type alone
        # cannot, since every `list` field stores one.
        if kind == "list" and declared.get("items") in KINDS:
            return named, _list_reading(chunk, declared.get("items"), language, now)
        # A field of a type the grammar has no reader for — a text is the
        # example — is not read at all: its content is residue, and residue is
        # what the primary field is for.
        return None, Residue(chunk)

    field = open_day_field(table)
    reading = resolve(chunk, "day", language=language, now=now)
    if field is None and isinstance(reading, Value):
        return None, Question("nlu.ask.which_field", chunk)
    return field, reading


def _list_reading(
    chunk: str, kind: str, language: str, now: datetime
) -> Reading:
    """A `list` field's value: every comma-separated item, each read as `kind`.

    An item the grammar does not read makes the WHOLE chunk a residue — a list
    half-read is a list guessed at — and residue is what the primary field is
    for. A question an item raises goes back whole, the same as everywhere else.
    """
    items = [piece.strip() for piece in chunk.split(",") if piece.strip()]
    if not items:
        return Residue(chunk)
    values: list[Any] = []
    for piece in items:
        reading = resolve(piece, kind, language=language, now=now)
        if isinstance(reading, Question):
            return reading
        if not isinstance(reading, Value):
            return Residue(chunk)
        values.append(reading.value)
    return Value(values)


def open_day_field(table: str) -> str | None:
    """The `day` field the declaration does NOT fill by itself.

    The rule is read off the DECLARATION and never off a list of names: it is
    the `day` field whose default is null, because a field that declares a value
    is already filled the moment the row is born. `since` declares `today` and is
    out; `deadline` declares `null` and is in — and neither name is written here.
    """
    found = [
        name
        for name, declared in _fields(table).items()
        if isinstance(declared, dict)
        and declared.get("type") == "day"
        and declared.get("default") is None
    ]
    return found[0] if len(found) == 1 else None


def list_field(table: str, kind: str) -> str | None:
    """The `list` field whose items are `kind`, if the table declares one.

    Read off the DECLARATION — `"items": "time"` on the reminder's `at` — and
    never off a list of field names, the same rule `open_day_field` follows.
    """
    for name, declared in _fields(table).items():
        if (
            isinstance(declared, dict)
            and declared.get("type") == "list"
            and declared.get("items") == kind
        ):
            return name
    return None


def _fields(table: str) -> dict:
    declared = schema.of(table) or {}
    fields = declared.get("fields")
    return fields if isinstance(fields, dict) else {}


def _field_before(table: str, marks: list[str | None], start: int) -> str | None:
    """The field the piece at `start` is spoken into, when a word names one.

    The connecting words are stepped over — `com prazo sexta` names the field
    `deadline` — and a word that is not a field of THIS table names nothing.
    """
    index = start - 1
    while index >= 0 and marks[index] == PARTICLE:
        index -= 1
    if index < 0:
        return None
    mark = marks[index]
    return mark if mark and mark in _fields(table) else None


def _enum_field(table: str, mark: str | None) -> str | None:
    """The field of `table` whose closed vocabulary carries `mark`, if one does."""
    if not mark:
        return None
    for name, declared in _fields(table).items():
        if not isinstance(declared, dict):
            continue
        choices = declared.get("enum")
        if isinstance(choices, dict) and mark in choices:
            return name
    return None


# ------------------------------------------------------------- the request ---

def _action(marks: list[str | None], text: str) -> str:
    found = _named(marks, tables.ACTIONS)
    if not found:
        raise Refused("nlu.error.no_action", text=text)
    if len(found) > 1:
        raise Refused(
            "nlu.error.two_actions",
            first=tr(f"table.action.{found[0]}"),
            second=tr(f"table.action.{found[1]}"),
        )
    return found[0]


def _table(
    marks: list[str | None], text: str, words: list[str], action: str,
    language: str, now: datetime,
) -> str:
    found: list[str] = []
    for mark in marks:
        if mark and schema.of(mark) and mark not in found:
            found.append(mark)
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
        if guessed and not _reads_as_a_value(guessed, language, now):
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


def _reads_as_a_value(chunk: str, language: str, now: datetime) -> bool:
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


def _named(marks: list[str | None], universe) -> list[str]:
    """The marks that name a word of `universe`, in the order they were written."""
    found: list[str] = []
    for mark in marks:
        if mark and mark in universe and mark not in found:
            found.append(mark)
    return found


def _runs(spent: list[bool]) -> list[tuple[int, int]]:
    """The pieces the vocabulary did not spend, as `(start, end)` spans."""
    found: list[tuple[int, int]] = []
    start: int | None = None
    for index, done in enumerate([*spent, True]):
        if done and start is not None:
            found.append((start, index))
            start = None
        elif not done and start is None:
            start = index
    return found


def _take_row(table: str, words: list[str], runs: list[tuple[int, int]]):
    """The piece that names a row, and the pieces that are left.

    A row is named the way a person names one — `3`, `TASK-3` — and only a piece
    of one word is looked at, so `dia 3` stays a day.
    """
    kept: list[tuple[int, int]] = []
    found: Any = None
    for start, end in runs:
        if found is None and end - start == 1:
            number = tables.number_of(table, words[start])
            if number is not None:
                found = number
                continue
        kept.append((start, end))
    return found, kept
