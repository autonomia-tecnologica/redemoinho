"""The "which one?" the interpreter asked, and the answer that settles it.

When a title search finds more than one row, the question lists them as
`1. ...`, `2. ...`. The state of that conversation lives HERE and only here: in
the memory of the process, valid for `TTL_SECONDS`. A bare number said next
chooses that option and the previous request runs again, pinned to the row.
"""

from __future__ import annotations

import re
import time
from contextvars import ContextVar
from dataclasses import dataclass

from atchi.nlu.normalizer import fold

# How long a question waits for its answer.
TTL_SECONDS = 600

# `2`, `opcao 2`, `numero 2`, `a 2`: the answer is only a number.
ANSWER = re.compile(r"^(?:(?:opcao|opção|option|numero|number|n|a|the)\s+)?(\d{1,3})$")

clock = time.monotonic


@dataclass(frozen=True)
class Pending:
    text: str
    table: str
    numbers: tuple[int, ...]
    asked_at: float


_pending: Pending | None = None
# Rows offered by the title search being matched right now (set by the matcher).
_offered: ContextVar[tuple[str, tuple[int, ...]] | None] = ContextVar("offered", default=None)
# The row an answer pinned, for the re-run of the previous request.
_pinned: ContextVar[tuple[str, int] | None] = ContextVar("pinned", default=None)


def offer(table: str, numbers: list[int]) -> None:
    """The matcher lists `numbers` of `table` as the options of a question."""
    _offered.set((table, tuple(numbers)))


def begin() -> None:
    _offered.set(None)


def remember(text: str) -> None:
    """Bind the sentence to the options the matcher offered, if it did."""
    global _pending
    offered = _offered.get()
    _offered.set(None)
    _pending = Pending(text, offered[0], offered[1], clock()) if offered else None


def forget() -> None:
    global _pending
    _pending = None


def answer(text: str) -> tuple[str, str, int] | None:
    """`(previous sentence, table, row number)` when `text` answers a live
    question, else `None`. A number out of range is not an answer and keeps the
    question alive; an expired question is dropped."""
    global _pending
    if _pending is None:
        return None
    if clock() - _pending.asked_at > TTL_SECONDS:
        _pending = None
        return None
    found = ANSWER.match(fold(text).strip())
    if not found:
        return None
    index = int(found.group(1))
    if not 1 <= index <= len(_pending.numbers):
        return None
    chosen = _pending
    _pending = None
    return chosen.text, chosen.table, chosen.numbers[index - 1]


def pin(table: str, number: int):
    """Token for `pinned.reset`; the title search of `table` returns `number`."""
    return _pinned.set((table, number))


def unpin(token) -> None:
    _pinned.reset(token)


def pinned(table: str) -> int | None:
    value = _pinned.get()
    return value[1] if value and value[0] == table else None
