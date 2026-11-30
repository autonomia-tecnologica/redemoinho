"""The table engine's ground — the refusal, the identity of a row and the words
of a declaration.

Everything else of `atchi.core.tables` stands on this module and none of it stands
back: it imports the data layer and nothing of its siblings.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

from atchi.data import schema, store
from atchi.i18n import tr

ACTIONS = ("list", "view", "create", "edit", "cancel", "delete")

# The two that only READ, and the rest — the actions that change the folder, and
# the ones a version has to carry (§4, ). It is derived from the six above
# and not written a second time: who writes is the ENGINE's to say, and a list
# beside this one would drift the day a seventh action arrives.
READS = ("list", "view")
WRITES = tuple(action for action in ACTIONS if action not in READS)

# The words a declared default may use instead of a literal: the engine resolves
# them when the row is born, because only then is "today" a day. They resolve to
# ISO TEXT, never to a datetime object — the store is JSON, and a date a person
# reads is a string on every host (§3, Portabilidade).
#
# `now` is a point in time, so it is written the way §4 writes one: UTC, with
# milliseconds. The machine's zone is a property of whoever reads, never of what
# is stored — a naive local instant is a value two machines disagree about.
_WHEN = {
    "today": lambda: date.today().isoformat(),
    "now": lambda: utc(datetime.now(timezone.utc)),
}


class TableError(Exception):
    """Something the declaration refuses. The message is already in the active
    language — every surface prints it as it stands."""

    def __init__(self, key: str, **kw: object):
        self.key = key
        self.kw = kw
        super().__init__(_message(key, kw))


def _message(key: str, kw: dict) -> str:
    return tr(f"table.{key}", **kw)


# ---------------------------------------------------------------- identity ---

def word(table: str) -> str:
    """The table's machine word, as an id spells it: `TASK`."""
    return table.upper()


def format_id(table: str, number: int | None) -> str:
    """The id a person reads and types back. It is the MACHINE word, uppercased,
    and it does not follow the UI language: an id is a datum a person keeps in a
    note or in a commit, and one that changed with the translation would stop
    naming the same row."""
    return f"{word(table)}-{number}"


def number_of(table: str, value: object) -> int | None:
    """The number inside whatever spelling came in: `7`, `TASK-7`, `task-7`."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    prefix = f"{word(table)}-"
    if text.upper().startswith(prefix):
        text = text[len(prefix):]
    return int(text) if text.isdigit() else None


def title(table: str, row: dict) -> str:
    """What a person reads as the row's name: the field the table declares as
    `primary`, and then the id. Never a field guessed here.
    """
    declared = schema.primary(table)
    value = row.get(declared) if declared else None
    if isinstance(value, str) and value.strip():
        return value
    number = store.number_of(row)
    return format_id(table, number) if number is not None else ""


# ------------------------------------------------------------ vocabulary ---

def label(table: str, field: str) -> str:
    """The field's display name — the schema carries the KEY, i18n the text."""
    declared = schema.field(table, field)
    key = declared.get("label")
    return tr(key) if isinstance(key, str) else field


def table_name(table: str, many: bool = False) -> str:
    key = schema.name_key(table, many=many)
    return tr(key) if key else table


def columns(table: str) -> list[str]:
    """The fields a listing shows, in the declared order."""
    return schema.columns(table)


def enum_values(table: str, field: str) -> list[str]:
    declared = schema.field(table, field)
    values = declared.get("enum")
    return list(values) if isinstance(values, dict) else []


def enum_label(table: str, field: str, value: object) -> str:
    declared = schema.field(table, field)
    choices = declared.get("enum")
    key = choices.get(value) if isinstance(choices, dict) else None
    return tr(key) if isinstance(key, str) else str(value)


# ------------------------------------------------------------- the types ---

# §4 fixes the types and each one has its rule; there is no choice per field.
# These two are the ones about time, and they are the ones a string cannot be
# trusted with: a day is a calendar day and an instant is a point in time, and
# the same words mean different things in each — so each shape is checked
# before anything parses it.
_DAY_SHAPE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_INSTANT_SHAPE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")


def utc(value: datetime) -> str:
    """A point in time written the one way §4 allows: UTC, with milliseconds.

    It is public because §4's types are the core's, and whoever must WRITE one —
    the engine here, and the interpreter reading a sentence into an instant —
    writes it through this and not through a second spelling of its own.
    """
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )
